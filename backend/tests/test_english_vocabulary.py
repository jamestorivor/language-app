from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.import_english_dictionary import (
    CURATED_SUPPLEMENT, DEFAULT_SOURCE, DEFAULT_SUPPLEMENT, import_entries,
    import_supplement, lookup_key, read_entries, read_supplement,
)
from app.db.models.english_vocab import EnglishDictionary, EnglishWordFamiliarity
from app.db.models.english_study import EnglishStudyFamiliarity
from app.db.models.user import User
from app.db.session import get_db
from app.main import app
from app.services.english_vocab import _dictionary_senses, parse_english_text


def test_import_combines_variants_and_preserves_saved_word_ids(tmp_path):
    source = tmp_path / "dictionary.txt"
    source.write_text("color,colour\t色\ncolor\t彩色\n", encoding="utf-8")
    entries = read_entries(source)
    assert entries == {"color": "色\n彩色", "colour": "色"}
    engine = create_engine("sqlite://")
    for table in (User.__table__, EnglishDictionary.__table__, EnglishWordFamiliarity.__table__):
        table.create(engine)
    with Session(engine) as session:
        session.add(User(id=1, name="test"))
        assert import_entries(session, entries) == (2, 0)
        word = session.scalar(select(EnglishDictionary).where(EnglishDictionary.headword == "color"))
        word_id = word.word_id
        session.add(EnglishWordFamiliarity(user_id=1, word_id=word_id, familiarity_score=4))
        session.commit()
        assert import_entries(session, {"color": "色彩", "colour": "色"}) == (0, 1)
        session.commit()
        assert session.get(EnglishDictionary, word_id).meaning == "色彩"
        assert session.get(EnglishWordFamiliarity, (1, word_id)).familiarity_score == 4


def test_dictionary_alternatives_keep_usage_annotations():
    assert _dictionary_senses("《米》色 / 彩り\n色彩") == [
        {"glosses": ["《米》色"]}, {"glosses": ["彩り"]}, {"glosses": ["色彩"]}
    ]


def test_supplement_does_not_replace_existing_headwords_or_progress():
    engine = create_engine("sqlite://")
    for table in (User.__table__, EnglishDictionary.__table__, EnglishWordFamiliarity.__table__):
        table.create(engine)
    with Session(engine) as session:
        session.add(User(id=1, name="test"))
        import_entries(session, {"color": "色"})
        original = session.scalar(select(EnglishDictionary).where(EnglishDictionary.headword == "color"))
        session.add(EnglishWordFamiliarity(user_id=1, word_id=original.word_id, familiarity_score=4))
        session.flush()
        assert import_supplement(session, {"COLOR": "別の意味", "Internet": "ネット", "internet": "インターネット"}) == 1
        assert import_supplement(session, {"internet": "変更"}) == 0
        assert original.meaning == "色"
        assert session.get(EnglishWordFamiliarity, (1, original.word_id)).familiarity_score == 4
        assert session.scalar(select(EnglishDictionary).where(EnglishDictionary.lookup_key == "internet")).meaning == "インターネット"


def test_real_dictionary_covers_reported_words_and_contexts():
    engine = create_engine("sqlite://")
    for table in (User.__table__, EnglishDictionary.__table__, EnglishWordFamiliarity.__table__):
        table.create(engine)
    with Session(engine) as session:
        entries = read_entries(DEFAULT_SOURCE)
        session.execute(EnglishDictionary.__table__.insert(), [
            {"headword": word, "lookup_key": lookup_key(word), "meaning": meaning}
            for word, meaning in entries.items()
        ])
        import_supplement(session, read_entries(CURATED_SUPPLEMENT))
        assert import_supplement(session, read_supplement(DEFAULT_SUPPLEMENT)) > 50000
        texts = [
            "We can find reflections of some of those traits in other animals, perhaps due to shared ancestry or shared circumstances.",
            "After hearing the threat-based music, the monkeys were more active and showed more cuddling behavior.",
            "screechy playlist optimized internet takedown playing undergrads branched zookeepers touchscreen statistically dancing aggressively bonding predictability tuning vocalizations reconfigures testable cuddling meaningfully shared anthropomorphizing nuanced",
        ]
        for text in texts:
            groups = parse_english_text(session, text, 1)
            assert "".join(group.text for group in groups) == text
            assert all(text[group.start_idx:group.end_idx] == group.text for group in groups)
            assert all(group.display for group in groups if any(c.isalpha() for c in group.text))
        shared = [group for group in parse_english_text(session, texts[0], 1) if group.text == "shared"]
        assert len(shared) == 2
        assert {group.lookup_form for group in shared} == {"share"}
        assert len({group.word_id for group in shared}) == 1
        for word in ("nuanced", "meaningfully", "testable", "reconfigures", "anthropomorphizing"):
            group = parse_english_text(session, word, 1)[0]
            assert group.senses and group.senses[0]["glosses"]


def test_fallback_forms_accents_and_hyphenated_phrases():
    engine = create_engine("sqlite://")
    for table in (User.__table__, EnglishDictionary.__table__, EnglishWordFamiliarity.__table__):
        table.create(engine)
    with Session(engine) as session:
        import_entries(session, {"share": "共有する", "cuddle": "寄り添う", "zookeeper": "飼育員",
                                 "cafe": "喫茶店", "well-known": "有名な", "well": "よく", "know": "知る"})
        for text, surface, lookup in [
            ("shared circumstances", "shared", "share"),
            ("more cuddling behavior", "cuddling", "cuddle"),
            ("zookeepers touchscreen", "zookeepers", "zookeeper"),
            ("a café", "café", "cafe"),
            ("well-known", "well-known", "well-known"),
        ]:
            groups = parse_english_text(session, text, 1)
            group = next(group for group in groups if group.text == surface)
            assert group.display and group.lookup_form == lookup
        assert all(group.text != "well-known" for group in parse_english_text(session, "well - known", 1))


def test_shared_occurrences_use_share_entry_and_its_rating():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for table in (User.__table__, EnglishDictionary.__table__, EnglishWordFamiliarity.__table__,
                  EnglishStudyFamiliarity.__table__):
        table.create(engine)
    sentence = "We can find reflections of some of those traits in other animals, perhaps due to shared ancestry or shared circumstances."
    with Session(engine) as session:
        session.add(User(id=1, name="test"))
        import_entries(session, {"share": "分け合う", "shared": "共有の"})
        share = session.scalar(select(EnglishDictionary).where(EnglishDictionary.headword == "share"))
        adjective = session.scalar(select(EnglishDictionary).where(EnglishDictionary.headword == "shared"))
        session.add(EnglishWordFamiliarity(user_id=1, word_id=share.word_id, familiarity_score=2))
        session.add(EnglishWordFamiliarity(user_id=1, word_id=adjective.word_id, familiarity_score=5))
        session.commit()
        def db_override():
            yield session

        app.dependency_overrides[get_db] = db_override
        try:
            with TestClient(app) as client:
                def occurrences():
                    response = client.post("/eng/parse", json={"text": sentence})
                    assert response.status_code == 200
                    return [group for group in response.json() if group["text"] == "shared"]

                groups = occurrences()
                assert len(groups) == 2
                assert {group["word_id"] for group in groups} == {share.word_id}
                assert {group["familiarity_score"] for group in groups} == {2}
                assert client.patch("/eng/update_familiarity_score", json={"word_id": groups[1]["word_id"], "new_score": 4}).status_code == 200
                assert {group["familiarity_score"] for group in occurrences()} == {4}
                assert session.get(EnglishWordFamiliarity, (1, adjective.word_id)).familiarity_score == 5
        finally:
            app.dependency_overrides.clear()
    engine.dispose()


def test_english_parsing_and_familiarity_endpoints():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for table in (User.__table__, EnglishDictionary.__table__, EnglishWordFamiliarity.__table__):
        table.create(engine)
    EnglishStudyFamiliarity.__table__.create(engine)
    with Session(engine) as session:
        session.add(User(id=1, name="test"))
        import_entries(session, {"go": "行く", "word": "単語", "New York": "ニューヨーク"})
        session.commit()

        def db_override():
            yield session

        app.dependency_overrides[get_db] = db_override
        try:
            with TestClient(app) as client:
                text = "🐱 She went to New York. Words!"
                response = client.post("/api/eng/parse", json={"text": text})
                assert response.status_code == 200
                groups = response.json()
                assert "".join(group["text"] for group in groups) == text
                assert all(text[group["start_idx"]:group["end_idx"]] == group["text"] for group in groups)
                by_text = {group["text"]: group for group in groups}
                assert by_text["went"]["lookup_form"] == "go"
                assert by_text["went"]["senses"][0]["glosses"] == ["行く"]
                assert by_text["New York"]["lookup_form"] == "New York"
                assert by_text["Words"]["lookup_form"] == "word"
                word_id = by_text["went"]["word_id"]
                assert client.patch("/eng/update_familiarity_score", json={"word_id": word_id, "new_score": 4}).status_code == 200
                assert client.post("/eng/parse", json={"text": "went"}).json()[0]["familiarity_score"] == 4
                assert client.patch("/eng/update_familiarity_score", json={"word_id": word_id, "new_score": -1}).status_code == 200
                assert client.post("/eng/parse", json={"text": "went"}).json()[0]["familiarity_score"] == -1
                assert client.patch("/eng/update_familiarity_score", json={"word_id": word_id, "new_score": 0}).status_code == 422
                assert client.patch("/eng/update_familiarity_score", json={"word_id": word_id, "new_score": 6}).status_code == 422
                assert client.patch("/eng/update_familiarity_score", json={"word_id": 99999, "new_score": 2}).status_code == 404
                assert parse_english_text(session, "", 1) == []
        finally:
            app.dependency_overrides.clear()
    engine.dispose()
