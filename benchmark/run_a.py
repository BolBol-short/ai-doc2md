"""Condition A: markitdown alone.   python run_a.py OUTDIR [markitdown executable]"""
import json
import pathlib
import subprocess
import sys
import time

OUT = pathlib.Path(sys.argv[1]).resolve()
EXE = sys.argv[2] if len(sys.argv) > 2 else "markitdown"
(OUT / "runs" / "A").mkdir(parents=True, exist_ok=True)
log = OUT / "runs" / "runs.json"
meta = json.loads(log.read_text(encoding="utf-8")) if log.exists() else {}
print(subprocess.run([EXE, "--version"], capture_output=True, text=True).stdout.strip())
for t in sorted((OUT / "truth").glob("*.json")):
    doc = json.loads(t.read_text(encoding="utf-8"))
    target = OUT / "runs" / "A" / f"{doc['id']}.1.md"
    start = time.perf_counter()
    r = subprocess.run([EXE, str(OUT / "docs" / doc["file"]), "-o", str(target)], capture_output=True, timeout=300)
    seconds = time.perf_counter() - start
    if r.returncode or not target.exists():
        target.write_text("", encoding="utf-8")
    meta[f"A/{doc['id']}.1"] = {"seconds": round(seconds, 2), "tokens": 0, "exit": r.returncode}
    print(f"{doc['id']:18} exit {r.returncode} {seconds:5.1f} s {target.stat().st_size} bytes")
log.write_text(json.dumps(meta, indent=1), encoding="utf-8")
