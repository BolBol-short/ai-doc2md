"""The "real documents" group: three scanned pages from olmOCR-bench (allenai/olmOCR-bench, ODC-BY-1.0;
old_scans: Library of Congress material with verified transcriptions). Downloads them; none is redistributed.

    python -E -P real.py OUTDIR        (after gen.py)
"""
import collections
import json
import pathlib
import random
import sys
import urllib.request

import pypdfium2

REV = "54a96a6fb6a2bd3b297e59869491db4d3625b711"
BASE = f"https://huggingface.co/datasets/allenai/olmOCR-bench/resolve/{REV}/bench_data/"
OUT = pathlib.Path(sys.argv[1]).resolve()
DL = OUT / "dl-olmocr"
DL.mkdir(parents=True, exist_ok=True)


def fetch(name, dest):
    if not dest.exists():
        req = urllib.request.Request(BASE + name, headers={"User-Agent": "doc-to-markdown-benchmark/1.0"})
        dest.write_bytes(urllib.request.urlopen(req, timeout=120).read())
    return dest


rows = [json.loads(l) for l in fetch("old_scans.jsonl", DL / "old_scans.jsonl").read_text(encoding="utf-8").splitlines()]
# only present / order tests: the "absent" ones ask to drop page headers, which none of the conditions is told to do
by_pdf = collections.defaultdict(list)
for r in rows:
    if r["type"] in ("present", "order") and r.get("checked") == "verified":
        by_pdf[r["pdf"]].append(r)
pick = random.Random(20261228).sample(sorted(p for p, t in by_pdf.items() if len(t) >= 4), 3)
merged = pypdfium2.PdfDocument.new()
for k, name in enumerate(pick):
    src = pypdfium2.PdfDocument(fetch("pdfs/" + name, DL / f"scan{k + 1}.pdf"))
    merged.import_pages(src)
target = OUT / "docs" / "loc-papers.pdf"
merged.save(target)
folder = OUT / "pages" / "loc-papers"
folder.mkdir(parents=True, exist_ok=True)
with pypdfium2.PdfDocument(target) as doc:
    for i in range(len(doc)):
        page = doc[i]
        page.render(scale=1684 / max(page.get_size())).to_pil().save(folder / f"page-{i + 1}.png")
    pages = len(doc)
tests = [t for name in pick for t in by_pdf[name]]
(OUT / "truth" / "loc-papers.json").write_text(json.dumps(
    {"id": "loc-papers", "type": "real scanned pages (olmOCR-bench)", "file": "loc-papers.pdf", "khmer": False,
     "segments": [], "tables": [], "charts": [], "extra_visible": "", "facts": [], "tests": tests, "pages": pages,
     "sources": pick}, ensure_ascii=False, indent=1), encoding="utf-8")
print(pick, "pages", pages, "tests", dict(collections.Counter(t["type"] for t in tests)))
