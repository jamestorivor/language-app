"""Extract Japanese translations from the attributed KOReader StarDict archive."""
import argparse
import gzip
from html.parser import HTMLParser
from pathlib import Path
import struct
from zipfile import ZipFile


class BoldText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_bold = False
        self.current = []
        self.translations = []

    def handle_starttag(self, tag, attrs):
        if tag == "b":
            self.in_bold = True
            self.current = []

    def handle_data(self, data):
        if self.in_bold:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag == "b" and self.in_bold:
            text = "".join(self.current).replace("+", "").strip()
            if text and text not in self.translations:
                self.translations.append(text)
            self.in_bold = False


def extract(source: Path, destination: Path):
    with ZipFile(source) as archive:
        index = archive.read("en-ja/en-ja.idx")
        data = gzip.decompress(archive.read("en-ja/en-ja.dict.dz"))
    rows = []
    position = 0
    while position < len(index):
        end = index.index(b"\0", position)
        word = index[position:end].decode("utf-8")
        offset, size = struct.unpack(">II", index[end + 1:end + 9])
        position = end + 9
        parser = BoldText()
        parser.feed(data[offset:offset + size].decode("utf-8"))
        if parser.translations and all(c not in word for c in "\t\r\n"):
            meaning = " / ".join(parser.translations).replace("\t", " ").replace("\n", " ")
            rows.append(f"{word}\t{meaning}\n")
    with destination.open("wb") as output:
        with gzip.GzipFile(filename="", mode="wb", fileobj=output, mtime=0) as compressed:
            compressed.write("".join(rows).encode("utf-8"))
    print(f"Extracted {len(rows)} headwords with Japanese translations")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    extract(args.source, args.destination)
