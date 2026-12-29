"""Make one neutral folder per AI run, holding only what that condition may see, and print the run order.

    python jobs.py OUTDIR CONDITION JOBSDIR      CONDITION: B or B2 (page images), C / D (the source file)
"""
import json
import pathlib
import random
import shutil
import sys

# documents run twice, chosen before the first run
TWICE = {"schedules", "network-charts", "minutes-scan", "khmer-report"}
OUT, COND, JOBS = pathlib.Path(sys.argv[1]).resolve(), sys.argv[2], pathlib.Path(sys.argv[3]).resolve()
rng = random.Random(f"order-{COND}")
runs = [(json.loads(t.read_text(encoding="utf-8")), n) for t in sorted((OUT / "truth").glob("*.json"))
        for n in ((1, 2) if t.stem in TWICE else (1,))]
rng.shuffle(runs)
table = []
for doc, n in runs:
    folder = JOBS / f"{random.SystemRandom().getrandbits(32):08x}"
    folder.mkdir(parents=True)
    if COND.startswith("B"):
        for page in (OUT / "pages" / doc["id"]).glob("page-*.png"):
            shutil.copy(page, folder / page.name)
    else:
        shutil.copy(OUT / "docs" / doc["file"], folder / ("document" + pathlib.Path(doc["file"]).suffix))
    table.append({"run": f"{COND}/{doc['id']}.{n}", "folder": folder.as_posix(), "pages": doc["pages"]})
(OUT / f"jobs-{COND}.json").write_text(json.dumps(table, indent=1), encoding="utf-8")
for row in table:
    print(row["run"], row["folder"], row["pages"])
