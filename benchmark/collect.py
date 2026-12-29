"""Record time and tokens for the runs of one condition, and audit what each agent touched.

    python collect.py OUTDIR CONDITION TRANSCRIPTS_DIR run[=agentId@duration_ms] ...

TRANSCRIPTS_DIR is the Claude Code "subagents" folder of the session. B outputs are copied from the job folder
(C and D are copied by run_cd.py). A run without "=..." needed no sub-agent.

tokens        input + cache + output, summed over every model request (includes the start-up overhead)
startup       input of the agent's first request: system prompt, tool and skill lists, hooks, the task
net_tokens    context at the last request minus startup: what the run added (page images, inputs, output)
seconds       the agent's reported duration, plus the plan and join script times for C and D
"""
import json
import pathlib
import re
import shutil
import sys

OUT, COND, LOGS = pathlib.Path(sys.argv[1]).resolve(), sys.argv[2], pathlib.Path(sys.argv[3])
jobs = {j["run"]: j for j in json.loads((OUT / f"jobs-{COND}.json").read_text(encoding="utf-8"))}
log = OUT / "runs" / "runs.json"
meta = json.loads(log.read_text(encoding="utf-8"))
(OUT / "runs" / COND).mkdir(parents=True, exist_ok=True)


def inputs(u):
    return sum(u.get(x) or 0 for x in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))


for pair in sys.argv[4:]:
    run, _, rest = pair.partition("=")
    job = jobs[run]
    folder = job["folder"].lower()
    cond, name = run.split("/")
    if cond.startswith("B"):
        src = pathlib.Path(job["folder"]) / "output.md"
        dest = OUT / "runs" / cond / f"{name}.md"
        shutil.copy(src, dest) if src.exists() else dest.write_text("", encoding="utf-8")
    scripts = job.get("plan_seconds", 0) + job.get("join_seconds", 0)
    record = {"seconds": round(scripts, 1), "tokens": 0, "output_tokens": 0, "net_tokens": 0, "agents": 0}
    notes = []
    if rest:
        agent, duration = rest.split("@")
        rows = [json.loads(x) for x in (LOGS / f"agent-{agent}.jsonl").read_text(encoding="utf-8").splitlines()]
        usage, tools, models = {}, [], set()
        for r in rows:
            m = r.get("message")
            if r.get("type") == "assistant" and isinstance(m, dict):
                usage[m.get("id")] = m.get("usage", {})
                models.add(m.get("model"))
                tools += [c for c in m.get("content", []) if c.get("type") == "tool_use"]
        use = list(usage.values())
        startup = inputs(use[0])
        record = {"seconds": round(scripts + int(duration) / 1000, 1),
                  "tokens": sum(inputs(u) + (u.get("output_tokens") or 0) for u in use),
                  "output_tokens": sum(u.get("output_tokens") or 0 for u in use), "startup": startup,
                  "net_tokens": inputs(use[-1]) + (use[-1].get("output_tokens") or 0) - startup, "agents": 1}
        for t in tools:
            if t["name"] in ("Read", "Write", "Edit"):
                path = str(t["input"].get("file_path", "")).replace("\\", "/")
                if not path.lower().startswith(folder):
                    notes.append("outside: " + path)
            elif t["name"] != "SubagentHandback":
                text = json.dumps(t["input"]).replace("\\\\", "/")
                found = re.findall(r"C:[/\\][^\"' ]+", text)
                notes += ["outside: " + p for p in found if not p.lower().startswith(folder)]
                if re.search(r"markitdown|tesseract|ocr|truth|benchmark|pypdfium|\.pdf\b", text, re.I):
                    notes.append("check: " + text[:300])
        for i, path in enumerate(job.get("prompts", []), 1):
            want = pathlib.Path(path).read_text(encoding="utf-8").strip()
            sent = any(want in str(r["message"].get("content", "")) for r in rows
                       if r.get("type") == "user" and isinstance(r.get("message"), dict))
            notes.append("prompt as planned" if sent else "PROMPT DIFFERS")
        notes.append("tools " + ",".join(sorted({t["name"] for t in tools} - {"SubagentHandback"})))
        notes.append(",".join(sorted(models)))
    meta[run] = record
    print(f"{run:28} {record['seconds']:6.1f} s {record['tokens']:8} tok {record['net_tokens']:6} net "
          f"{record['output_tokens']:6} out | {' ; '.join(sorted(set(notes)))}")
log.write_text(json.dumps(meta, indent=1), encoding="utf-8")
