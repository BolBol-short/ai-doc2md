"""Conditions C (level text) and D (level full): the script half of the ai-doc2md skill, as its SKILL.md
says, with a new empty cache for every run.

    python run_cd.py plan OUTDIR C|D SKILLDIR          runs `pages.py plan`, writes one prompt file per part
    ... start one sub-agent per prompt file, with that file's text as its whole prompt ...
    python run_cd.py join OUTDIR C|D SKILLDIR run...   runs `pages.py join` and copies the result to OUTDIR/runs

SKILLDIR is the folder that holds SKILL.md. Script times go to OUTDIR/jobs-<condition>.json.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time

STEP, OUT, COND, SKILL = sys.argv[1], pathlib.Path(sys.argv[2]).resolve(), sys.argv[3], pathlib.Path(sys.argv[4])
LEVEL = {"C": "text", "D": "full"}[COND]
table = OUT / f"jobs-{COND}.json"
jobs = json.loads(table.read_text(encoding="utf-8"))


def pages(job, command, *extra):
    folder = pathlib.Path(job["folder"])
    source = next(folder.glob("document.*"))
    env = dict(os.environ, AI_DOC2MD_CACHE=str(folder / "cache"))
    start = time.perf_counter()
    r = subprocess.run([sys.executable, str(SKILL / "scripts" / "pages.py"), command, str(source),
                        "--out", str(folder / "out"), *extra], capture_output=True, env=env, cwd=folder, timeout=600)
    text = (r.stdout + r.stderr).decode("utf-8", "replace")
    job.setdefault("script_output", []).append(text)
    job[command + "_seconds"] = round(time.perf_counter() - start, 1)
    return r.returncode, text


def keep(job, path):
    cond, name = job["run"].split("/")
    (OUT / "runs" / cond).mkdir(parents=True, exist_ok=True)
    dest = OUT / "runs" / cond / f"{name}.md"
    if path:
        shutil.copy(path, dest)
    else:
        dest.write_text("", encoding="utf-8")


if STEP == "plan":
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    prompt = re.search(r"## Sub-agent prompt\n\n```text\n(.*?)\n```", skill, re.S)[1]
    rules = re.search(rf"LEVEL RULES for \*\*{LEVEL}\*\*:\n\n```text\n(.*?)\n```", skill, re.S)[1]
    for job in jobs:
        code, text = pages(job, "plan", "--level", LEVEL)
        parts = list(zip(re.findall(r"^  INPUT  (.+)$", text, re.M), re.findall(r"^  OUTPUT (.+)$", text, re.M)))
        job["prompts"] = []
        for i, (inp, out) in enumerate(parts, 1):
            path = pathlib.Path(job["folder"]) / f"prompt{i}.txt"
            path.write_text(prompt.replace("<INPUT path>", inp).replace("<OUTPUT path>", out)
                            .replace("<LEVEL RULES>", rules), encoding="utf-8")
            job["prompts"].append(path.as_posix())
        done = re.search(r"^DONE (.+)$", text, re.M)
        if done:
            keep(job, done[1])
        elif not parts:
            keep(job, None)
        print(f"{job['run']:28} exit {code} {job['plan_seconds']:5.1f} s "
              + ("done, no reading needed" if done else f"{len(parts)} part(s) {job['prompts']}"))
else:
    for job in jobs:
        if job["run"] in sys.argv[5:]:
            code, text = pages(job, "join", "--by", "Claude Sonnet")
            done = re.search(r"^DONE (.+)$", text, re.M)
            keep(job, done[1] if done else None)
            print(f"{job['run']:28} exit {code} {job['join_seconds']:5.1f} s\n{text.strip()}")
table.write_text(json.dumps(jobs, indent=1, ensure_ascii=False), encoding="utf-8")
