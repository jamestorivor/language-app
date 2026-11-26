"""English tokenization and dictionary lookup."""
from collections import defaultdict
from functools import lru_cache
import unicodedata

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.import_english_dictionary import lookup_key
from app.db.models.english_vocab import EnglishDictionary, EnglishWordFamiliarity
from app.schemas import GroupToken, JapaneseTokenizedResponse

MAX_PHRASE_TOKENS = 4
QUERY_BATCH_SIZE = 500
# spaCy can classify the same participle differently in adjacent phrases. Use
# the established verb entry so both occurrences share existing word progress.
PREFERRED_SINGLE_WORD_LEMMAS = {"shared": "share"}


@lru_cache(maxsize=1)
def english_pipeline():
    import spacy
    return spacy.load("en_core_web_sm", disable=["ner", "parser"])


def _token(text: str, lemma: str, pos: str, start: int, end: int) -> JapaneseTokenizedResponse:
    return JapaneseTokenizedResponse(text=text, dictionary_form=lemma, katakana_reading="",
                                     start_idx=start, end_idx=end,
                                     part_of_speech=(pos, "", "", "", "", ""))


def _dictionary_senses(meaning: str) -> list[dict]:
    # EJDict uses a spaced slash for alternatives; keep its other annotations intact.
    return [{"glosses": [part.strip()]} for line in meaning.splitlines()
            for part in line.split(" / ") if part.strip()]


def _unaccented_key(form: str) -> str | None:
    key = lookup_key(form)
    unaccented = "".join(c for c in unicodedata.normalize("NFD", key)
                         if unicodedata.category(c) != "Mn")
    return unaccented if unaccented != key and unaccented.isascii() else None


def _fallback_candidates(token, pipeline) -> list[str]:
    # Participles often function as adjectives or nouns. Restrict the fallback
    # to these forms and only use it after a direct dictionary lookup fails.
    if token.pos_ in {"ADJ", "NOUN"} and token.text.lower().endswith(("ed", "ing")):
        fallback_pos = "VERB"
    elif token.pos_ == "PROPN" and token.text.lower().endswith("s"):
        fallback_pos = "NOUN"
    else:
        return []
    from spacy.tokens import Doc
    word = Doc(pipeline.vocab, words=[token.text.casefold()])[0]
    word.pos_ = fallback_pos
    return list(dict.fromkeys(lemma for lemma in pipeline.get_pipe("lemmatizer").lemmatize(word)
                              if lookup_key(lemma) != lookup_key(token.text)))


def parse_english_text(session: Session, text: str, user_id: int) -> list[GroupToken]:
    pipeline = english_pipeline()
    doc = pipeline(text)
    words = [token for token in doc if not token.is_space]
    candidates: dict[int, list[tuple[int, str, str]]] = defaultdict(list)
    keys = set()
    keys.update(lookup_key(PREFERRED_SINGLE_WORD_LEMMAS[key]) for token in words
                if (key := lookup_key(token.text)) in PREFERRED_SINGLE_WORD_LEMMAS)
    fallback_candidates = {index: _fallback_candidates(token, pipeline) for index, token in enumerate(words)}
    for forms in fallback_candidates.values():
        keys.update(lookup_key(form) for form in forms)
    for start, first in enumerate(words):
        if first.is_punct or first.is_space:
            continue
        for end in range(start + 1, min(len(words), start + MAX_PHRASE_TOKENS) + 1):
            span = words[start:end]
            if any("\n" in text[a.idx + len(a.text):b.idx] for a, b in zip(span, span[1:])):
                break
            if span[-1].is_punct:
                # A contiguous hyphen can be inside a dictionary expression,
                # but punctuation never ends a candidate or bridges spaces.
                if (span[-1].text == "-" and end < len(words)
                        and span[-2].idx + len(span[-2].text) == span[-1].idx
                        and span[-1].idx + 1 == words[end].idx):
                    continue
                break
            surface = text[first.idx:span[-1].idx + len(span[-1].text)]
            lemma_parts = []
            for idx, token in enumerate(span):
                if idx:
                    previous = span[idx - 1]
                    lemma_parts.append(text[previous.idx + len(previous.text):token.idx])
                lemma_parts.append(token.lemma_ or token.text)
            lemma = "".join(lemma_parts)
            candidates[start].append((end, surface, lemma))
            keys.update((lookup_key(surface), lookup_key(lemma)))
            for form in (surface, lemma):
                if unaccented := _unaccented_key(form):
                    keys.add(unaccented)

    by_key: dict[str, list[EnglishDictionary]] = defaultdict(list)
    all_keys = list(keys)
    for start in range(0, len(all_keys), QUERY_BATCH_SIZE):
        for entry in session.scalars(select(EnglishDictionary).where(
            EnglishDictionary.lookup_key.in_(all_keys[start:start + QUERY_BATCH_SIZE])
        )):
            by_key[entry.lookup_key].append(entry)

    def choose(form: str):
        matches = by_key.get(lookup_key(form), [])
        return min(matches, key=lambda entry: (entry.headword != form, entry.headword != form.casefold(), entry.word_id), default=None)

    def choose_unaccented(form: str):
        key = _unaccented_key(form)
        matches = by_key.get(key, []) if key else []
        # Avoid choosing between distinct entries that normalize identically.
        return matches[0] if len(matches) == 1 else None

    groups: list[GroupToken] = []
    position = 0
    index = 0
    while index < len(words):
        first = words[index]
        if position < first.idx:
            gap = text[position:first.idx]
            groups.append(GroupToken(text=gap, lookup_form=gap, start_idx=position, end_idx=first.idx,
                                     tokens=[_token(gap, gap, "SPACE", position, first.idx)], display=False))
        selected = None
        for end, surface, lemma in reversed(candidates.get(index, [])):
            preferred = PREFERRED_SINGLE_WORD_LEMMAS.get(lookup_key(surface)) if end == index + 1 else None
            entry = ((choose(preferred) if preferred else None) or choose(lemma) or choose(surface)
                     or choose_unaccented(lemma) or choose_unaccented(surface))
            if entry is None and end == index + 1:
                fallback = {lookup_key(form) for form in fallback_candidates[index] if choose(form)}
                if len(fallback) == 1:
                    entry = choose(next(iter(fallback)))
            if entry is not None:
                selected = (end, entry)
                break
        end, entry = selected or (index + 1, None)
        span = words[index:end]
        end_pos = span[-1].idx + len(span[-1].text)
        token_data = [_token(t.text, t.lemma_ or t.text, t.pos_, t.idx, t.idx + len(t.text)) for t in span]
        groups.append(GroupToken(text=text[first.idx:end_pos], lookup_form=entry.headword if entry else (first.lemma_ or first.text),
                                 start_idx=first.idx, end_idx=end_pos, tokens=token_data,
                                 word_id=entry.word_id if entry else None,
                                 senses=_dictionary_senses(entry.meaning) if entry else None,
                                 familiarity_score=0 if entry else None, display=entry is not None))
        position = end_pos
        index = end
    if position < len(text):
        gap = text[position:]
        groups.append(GroupToken(text=gap, lookup_form=gap, start_idx=position, end_idx=len(text),
                                 tokens=[_token(gap, gap, "SPACE", position, len(text))], display=False))

    ids = {group.word_id for group in groups if group.word_id is not None}
    scores = {}
    id_list = list(ids)
    for start in range(0, len(id_list), QUERY_BATCH_SIZE):
        scores.update(session.execute(select(EnglishWordFamiliarity.word_id, EnglishWordFamiliarity.familiarity_score).where(
            EnglishWordFamiliarity.user_id == user_id,
            EnglishWordFamiliarity.word_id.in_(id_list[start:start + QUERY_BATCH_SIZE]),
        )).all())
    for group in groups:
        if group.word_id is not None:
            group.familiarity_score = scores.get(group.word_id, 0)
    return groups
