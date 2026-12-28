"""Download the benchmark corpus: FCC consumer and carrier rules, 47 CFR Part 64.

    python -m benchmark.build_corpus --date 2026-12-22

Writes one Markdown file per section plus manifest.json. The date pins the
eCFR edition so the corpus can be rebuilt exactly.
"""

import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx

URL = "https://www.ecfr.gov/api/versioner/v1/full/{date}/title-47.xml?part=64"
CORPUS_DIR = Path(__file__).parent / "corpus"
SUBPARTS = {
    "K": "carrier-changes",
    "L": "telemarketing",
    "O": "pay-per-call",
    "P": "caller-id-privacy",
    "U": "customer-privacy",
    "Y": "billing",
    "BB": "mobile-messages",
    "CC": "account-records",
    "HH": "caller-id-authentication",
    "II": "survivor-protections",
}


def _text(node: ET.Element) -> str:
    return re.sub(r"\s+", " ", "".join(node.itertext())).strip()


def section_to_markdown(section: ET.Element) -> str:
    blocks = [f"# {_text(section.find('HEAD'))}"]
    for child in section:
        if child.tag == "HEAD":
            continue
        # Extracts, notes and tables hold their own blocks; everything else is
        # one paragraph.
        leaves = [n for n in child.iter() if n.tag in {"P", "FP", "HD1", "HD2", "HED", "TR"}]
        for node in leaves or [child]:
            if text := _text(node):
                blocks.append(text)
    return "\n\n".join(blocks) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True, help="eCFR edition, YYYY-MM-DD")
    date = parser.parse_args().date

    url = URL.format(date=date)
    response = httpx.get(url, timeout=120, follow_redirects=True)
    response.raise_for_status()
    root = ET.fromstring(response.content)

    CORPUS_DIR.mkdir(exist_ok=True)
    for old in CORPUS_DIR.glob("*.md"):
        old.unlink()

    documents = []
    for subpart in root.iter("DIV6"):
        topic = SUBPARTS.get(subpart.get("N", ""))
        if topic is None:
            continue
        for section in subpart.iter("DIV8"):
            number = section.get("N", "").replace("§", "").strip()
            body = section_to_markdown(section)
            if "[Reserved]" in body[:200]:
                continue
            name = f"47-cfr-{number}.md"
            (CORPUS_DIR / name).write_text(body, encoding="utf-8")
            documents.append(
                {
                    "file": name,
                    "section": number,
                    "topic": topic,
                    "source": f"https://www.ecfr.gov/on/{date}/title-47/section-{number}",
                    "sha256": hashlib.sha256(body.encode()).hexdigest(),
                }
            )
    manifest = {"source": url, "edition": date, "documents": documents}
    (CORPUS_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"wrote {len(documents)} sections")


if __name__ == "__main__":
    main()
