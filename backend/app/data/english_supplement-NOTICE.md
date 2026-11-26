# English dictionary supplement

`data/english_supplement.tsv.gz` is an extract of the English–Japanese
KOReader dictionary from [koreader-dicts v1.3.0](https://github.com/DanielGregorini/koreader-dicts/releases/tag/v1.3.0),
by the koreader-dicts contributors, released under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
The original archive `en-ja.zip` has SHA-256
`a5d44c2d25611aff9c50debe5f3626f7de38a99b5cfe6b14932fcad74ce61121`.
It credits Japanese WordNet via Open Multilingual WordNet 1.4, Princeton
WordNet 3.0, and English Wiktionary via kaikki.org and wiktextract. We retained
only English headwords and bold Japanese translations, removed source markup
and plus signs in Japanese words, and combined translations from each entry.
The extract is licensed under CC BY-SA 4.0. Recreate it using
`backend/scripts/extract_english_supplement.py` and the original archive.
The Wiktionary material is by [English Wiktionary contributors](https://en.wiktionary.org/);
individual entries and their revision histories are available on that site.

WordNet Release 3.0 Copyright 2006 by Princeton University. All rights reserved.
This copyright notice must be retained on all copies, including modified copies.
The name of Princeton University or Princeton may not be used in advertising or
publicity pertaining to distribution of the software and/or database without
specific, written prior permission. See the [WordNet license](https://wordnet.princeton.edu/license-and-commercial-use).

`backend/app/data/english_supplement.tsv` contains separately authored additions.
