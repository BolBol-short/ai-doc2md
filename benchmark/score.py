"""Score Markdown outputs against ground truth.

    python score.py --selfcheck [TRUTH_DIR]
    python score.py sheet TRUTH_DIR RUNS_DIR        anonymous yes/no sheet for pictures and formulas
    python score.py report TRUTH_DIR RUNS_DIR       tables; reads RUNS_DIR/runs.json and verdicts.json

RUNS_DIR/<condition>/<document id>.<run>.md holds each output; a missing or empty file scores as a failure.
These metrics are our own definitions; they are not OmniDocBench's NED / TEDS / CDM.
"""
import collections
import hashlib
import html
import json
import pathlib
import random
import re
import sys
import unicodedata

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
KM_MONTHS = "មករា|កុម្ភៈ|មីនា|មេសា|ឧសភា|មិថុនា|កក្កដា|សីហា|កញ្ញា|តុលា|វិច្ឆិកា|ធ្នូ"
DATE = re.compile(rf"\b\d{{1,2}} (?:{MONTHS}) \d{{4}}|[០-៩]{{1,2}} ?(?:{KM_MONTHS}) ?[០-៩]{{4}}")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
KHMER = re.compile("[\u1780-\u17ff]")
NOT_KHMER = re.compile("[^\u1780-\u17ff]")
TAGS = re.compile(r"</?(?:br|sub|sup|table|thead|tbody|tr|td|th|p|b|i|u|em|strong|div|span|figure|figcaption|img)\b[^>]*>", re.I)
TO_LATIN = str.maketrans("០១២៣៤៥៦៧៨៩", "0123456789")


def clean(text):
    """Line-preserving normalisation, applied to reference and output alike."""
    s = unicodedata.normalize("NFC", text)
    s = re.sub(r"\[picture(?: on \w+)? \d+, not described\]|[ \t]*\[check name\]", "", s)  # the plugin's own marks
    s = re.sub(r"(?<=[\u17e0-\u17e9])\s*\(\d[\d,.]*\)", "", s)  # "Khmer digits (Arabic digits)": score the Khmer
    s = re.sub(r"<!--.*?-->", " ", s, flags=re.S)
    for a, b in (("\ufb00", "ff"), ("\ufb01", "fi"), ("\ufb02", "fl"), ("\ufb03", "ffi"), ("\ufb04", "ffl"),
                 ("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"), ("–", "-"), ("—", "-"), ("−", "-"),
                 ("\u00ad", ""), ("\u200b", ""), ("\ufeff", ""), ("\u00a0", " "),
                 ("\u17d2\u178f", "\u17d2\u178a")):  # subscript ta and da are drawn identically
        s = s.replace(a, b)
    s = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"^\s*(?:#+\s*)?(?:=+\s*)?(?:page|slide)\s*\d+(?:\s*(?:of|/)\s*\d+)?(?:\s*=+)?\s*$", "", s, flags=re.M | re.I)
    s = re.sub(r"^[ \t]*\|?(?:[ \t]*:?-{2,}:?[ \t]*\|)+(?:[ \t]*:?-{2,}:?)?[ \t\r]*(?:\n|\Z)", "", s, flags=re.M)
    s = re.sub(r"^\s*(?:#{1,6}|>|[-*+•])\s+", "", s, flags=re.M)
    return s


def flat(text):
    s = TAGS.sub(" ", html.unescape(clean(text)))
    s = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|])", r"\1", s)
    s = re.sub(r"[*`_|]", " ", s)
    return " ".join(s.split())


def search(pattern, text):
    """(edit distance, end) of the best match of pattern inside text (Myers bit-parallel)."""
    m = len(pattern)
    if not m:
        return 0, 0
    peq = collections.defaultdict(int)
    for i, c in enumerate(pattern):
        peq[c] |= 1 << i
    mask, high = (1 << m) - 1, 1 << (m - 1)
    pv, mv, score, best, end = mask, 0, m, m, 0
    for j, c in enumerate(text, 1):
        eq = peq.get(c, 0)
        xv = eq | mv
        xh = (((eq & pv) + pv) ^ pv) | eq
        ph = mv | (mask & ~(xh | pv))
        mh = pv & xh
        if ph & high:
            score += 1
        elif mh & high:
            score -= 1
        ph, mh = (ph << 1) & mask, (mh << 1) & mask
        pv = mh | (mask & ~(xv | ph))
        mv = ph & xv
        if score < best:
            best, end = score, j
    return best, end


def lis(seq):
    tails = []
    for x in seq:
        lo, hi = 0, len(tails)
        while lo < hi:
            mid = (lo + hi) // 2
            if tails[mid] < x:
                lo = mid + 1
            else:
                hi = mid
        tails[lo:lo + 1] = [x]
    return len(tails)


def text_scores(truth, out):
    latin, khmer = flat(out), NOT_KHMER.sub("", flat(out))
    at = [i for i, c in enumerate(latin) if KHMER.match(c)]
    errors = chars = 0
    positions, long_total = [], 0
    for seg in truth["segments"]:
        is_km = bool(KHMER.search(seg))
        ref = flat(seg)
        hay = latin
        if is_km:  # only Khmer characters count, so a translation or spacing cannot help or hurt
            ref, hay = NOT_KHMER.sub("", ref), khmer
        d, end = search(ref, hay)
        errors += d
        chars += len(ref)
        if len(flat(seg)) >= 30:
            long_total += 1
            if d <= 0.3 * len(ref):
                # position in the full text, so Khmer and English segments are comparable
                if is_km:
                    end = at[end - 1] + 1 if end else 0
                positions.append(end)
    return {"cer_err": errors, "cer_chars": chars, "order_ok": lis(positions), "order_n": long_total}


def cell(s):
    s = flat(s)
    return "".join(s.split()) if KHMER.search(s) else s


def tables_in(out):
    """Every Markdown or HTML table of the output as lists of rows of normalised cells."""
    found = []
    for t in re.findall(r"<table\b.*?</table>", out, flags=re.S | re.I):
        found.append([[cell(c) for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", r, flags=re.S | re.I)]
                      for r in re.findall(r"<tr\b.*?</tr>", t, flags=re.S | re.I)])
    block = []
    for line in out.splitlines() + [""]:
        s = line.strip()
        if s.count("|") >= 2 or (s.startswith("|") and s.endswith("|") and len(s) > 1):
            if re.fullmatch(r"[|:\-\s]+", s) and "-" in s:
                continue
            parts = re.split(r"(?<!\\)\|", s)
            if s.startswith("|"):
                parts = parts[1:]
            if s.endswith("|"):
                parts = parts[:-1]
            block.append([cell(p.replace("\\|", "|")) for p in parts])
        elif block:
            found.append(block)
            block = []
    for i, t in enumerate(found):
        width = max((len(r) for r in t), default=0)
        rows = [r + [""] * (width - len(r)) for r in t]
        keep = [j for j in range(width) if any(r[j] for r in rows)]
        found[i] = [[r[j] for j in keep] for r in rows if any(r)]
    return found


def same(want, got):
    """A Khmer cell may carry a translation, "English (Khmer)": only its Khmer part is compared."""
    if want == got or not KHMER.search(want):
        return want == got
    hits = [m.start() for m in KHMER.finditer(got)]
    return bool(hits) and got[hits[0]:hits[-1] + 1] == want


def table_scores(truth, out):
    pool = [r for t in tables_in(out) for r in t]
    ok = total = 0
    used = set()
    for table in truth["tables"]:
        for row in table:
            want = [cell(c) for c in row]
            total += len(want)
            best, pick = 0, None
            for i, got in enumerate(pool):
                if i in used:
                    continue
                hits = sum(1 for w, g in zip(want, got) if w and same(w, g))
                if hits > best:
                    best, pick = hits, i
            if pick is not None:
                used.add(pick)
                got = pool[pick]
                ok += sum(1 for j, w in enumerate(want) if j < len(got) and same(w, got[j]))
    return {"cell_ok": ok, "cell_n": total}


def numbers(s):
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s)
    return NUMBER.findall(s)


def dates_and_numbers(s):
    s = flat(s)
    dates = ["".join(d.split()) for d in DATE.findall(s)]  # spaces inside a Khmer date do not matter
    return collections.Counter(dates), collections.Counter(numbers(DATE.sub(" ", s)))


def source_text(truth):
    return "\n".join(truth["segments"] + [" | ".join(r) for t in truth["tables"] for r in t])


def number_scores(truth, out):
    rd, rn = dates_and_numbers(source_text(truth))
    od, on = dates_and_numbers(out)
    ok = sum((rd & od).values()) + sum((rn & on).values())
    return {"num_ok": ok, "num_n": sum(rd.values()) + sum(rn.values())}


def chart_scores(truth, out):
    """Share of chart values that appear next to their category label, within the stated tolerance.
    Returns the matched numbers too, so a good estimate is not counted as invented."""
    lines = clean(TAGS.sub(" ", out)).splitlines()
    ok = total = 0
    matched = []
    for chart in truth["charts"]:
        labels = {c: re.compile(rf"\b{c}(?:[a-z]{{3,}}\b)?\b" if len(c) == 3 else rf"\b{c}\b", re.I)
                  for c in chart["cats"]}
        any_label = re.compile("|".join(p.pattern for p in labels.values()), re.I)
        for k, cat in enumerate(chart["cats"]):
            found, header = {}, None
            for n, line in enumerate(lines):
                if line.count("|") >= 2:
                    cells = [c.strip() for c in line.strip().strip("|").split("|")]
                    if header is None:  # first row of a table
                        header = []
                        if sum(bool(any_label.search(c)) for c in cells) >= 2:
                            # categories across the header: values are below, in the same column
                            header = [j for j, c in enumerate(cells) if labels[cat].search(c)]
                            continue
                    if header:
                        for j in header:
                            if j < len(cells):
                                for x, v in enumerate(numbers(cells[j])):
                                    found[n, j, x] = v
                    elif any(labels[cat].search(c) for c in cells):
                        for j, c in enumerate(cells):
                            for x, v in enumerate(numbers(c)):
                                found[n, j, x] = v
                else:
                    header = None
                    for hit in labels[cat].finditer(line):
                        rest = line[hit.end():]
                        nxt = any_label.search(rest)
                        for x, v in enumerate(numbers(rest[:nxt.start()] if nxt else rest)):
                            found[n, hit.start(), x] = v
            cands = list(found.values())
            for series in chart["series"]:
                value = series[k]
                total += 1
                close = [(abs(float(v) - value), i) for i, v in enumerate(cands)
                         if v.count(".") <= 1 and "," not in v]
                close = [c for c in close if c[0] <= chart["tol"]]
                if close:
                    ok += 1
                    matched += [cands[i] for _, i in close]
                    cands.pop(min(close)[1])
    return {"chart_ok": ok, "chart_n": total}, matched


def invented(truth, out, estimates):
    src = flat(source_text(truth) + "\n" + truth["extra_visible"]).translate(TO_LATIN)
    allowed = set(numbers(src)) | set(estimates) | {str(v) for c in truth["charts"] for s in c["series"] for v in s}
    text = flat(out).translate(TO_LATIN)
    whole = lambda x: x[:-2] if x.endswith(".0") else x  # 180.0 is 180
    allowed = {whole(x) for x in allowed}
    res = {"inv_num": sum(1 for x in numbers(text) if whole(x) not in allowed)}
    # words: only where a faithful copy needs no added description, formula markup or translation
    if not (truth["khmer"] or truth["charts"] or truth["facts"]):
        word = re.compile(r"[A-Za-z]{2,}")
        known = {w.lower() for w in word.findall(src)}
        res["inv_word"] = sum(1 for w in word.findall(text) if w.lower() not in known)
    return res


def test_scores(truth, out):
    """Our re-implementation of olmOCR-bench's "present" and "order" tests (not the official runner)."""
    text = flat(out)

    def end_of(needle, hay, max_diffs):
        d, end = search(flat(needle), hay)
        return end if d <= max_diffs else None

    ok = 0
    for t in truth["tests"]:
        fold = (lambda x: x) if t.get("case_sensitive", True) else str.lower
        hay = fold(text)
        if t["type"] == "present":
            if t.get("first_n"):
                hay = hay[:t["first_n"]]
            if t.get("last_n"):
                hay = hay[-t["last_n"]:]
            ok += end_of(fold(t["text"]), hay, t.get("max_diffs", 0)) is not None
        else:
            a = end_of(fold(t["before"]), hay, t.get("max_diffs", 0))
            b = end_of(fold(t["after"]), hay, t.get("max_diffs", 0))
            ok += a is not None and b is not None and a < b
    return {"test_ok": ok, "test_n": len(truth["tests"])}


def score(truth, out):
    if truth.get("tests"):
        return test_scores(truth, out)
    r = text_scores(truth, out)
    r.update(number_scores(truth, out))
    r.update(table_scores(truth, out))
    charts, estimates = chart_scores(truth, out)
    r.update(charts)
    r.update(invented(truth, out, estimates))
    return r


# ------------------------------------------------------------------ report
def load(truth_dir):
    return {t["id"]: t for t in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(pathlib.Path(truth_dir).glob("*.json")))}


def outputs(runs):
    for p in sorted(pathlib.Path(runs).glob("*/*.md")):
        doc, run = p.stem.rsplit(".", 1)
        text = p.read_text(encoding="utf-8", errors="replace")
        if text.startswith("source: ") and "\n---\n" in text:  # the plugin's header lines
            text = text.split("\n---\n", 1)[1]
        yield p.parent.name, doc, int(run), text


def blind_id(cond, doc, run):
    return hashlib.sha256(f"{cond}/{doc}/{run}".encode()).hexdigest()[:10]


def sheet(truth_dir, runs):
    truths = load(truth_dir)
    entries = [(blind_id(c, d, n), d, text) for c, d, n, text in outputs(runs) if truths[d]["facts"] and text.strip()]
    done = pathlib.Path(runs) / "verdicts.json"
    seen = json.loads(done.read_text(encoding="utf-8")) if done.exists() else {}
    entries = [e for e in entries if e[0] not in seen]
    random.Random(7).shuffle(entries)
    for key, doc, text in entries:
        print(f"\n######## {key} ({doc})")
        for f in truths[doc]["facts"]:
            print(f"  {f['id']}: {f['q']}")
        print("--------")
        print(text)


METRICS = [("CER %", "cer_err", "cer_chars", 2), ("numbers/dates %", "num_ok", "num_n", 1),
           ("table cells %", "cell_ok", "cell_n", 1), ("paragraphs found in order %", "order_ok", "order_n", 1),
           ("chart values %", "chart_ok", "chart_n", 1), ("yes/no facts %", "fact_ok", "fact_n", 1),
           ("olmOCR-bench tests %", "test_ok", "test_n", 1)]
COUNTS = [("invented numbers", "inv_num"), ("invented words", "inv_word"), ("seconds", "seconds"), ("tokens", "tokens"), ("output tokens", "output_tokens"), ("tokens above start-up", "net_tokens")]


def report(truth_dir, runs_dir):
    truths = load(truth_dir)
    runs_dir = pathlib.Path(runs_dir)
    read = lambda name: json.loads((runs_dir / name).read_text(encoding="utf-8")) if (runs_dir / name).exists() else {}
    meta, verdicts = read("runs.json"), read("verdicts.json")
    res = collections.defaultdict(list)
    for cond, doc, run, text in outputs(runs_dir):
        t = truths[doc]
        r = score(t, text)
        v = verdicts.get(blind_id(cond, doc, run), {})
        if t["facts"] and (v or not text.strip()):
            r.update(fact_ok=sum(bool(v.get(f["id"])) for f in t["facts"]), fact_n=len(t["facts"]))
        elif t["facts"]:
            print(f"warning: no verdicts yet for {cond}/{doc}.{run}", file=sys.stderr)
        r.update(meta.get(f"{cond}/{doc}.{run}", {}))
        res[cond, doc].append(r)
    conds = sorted({c for c, _ in res})
    docs = [d for d in truths if any((c, d) in res for c in conds)]

    def fmt(values, digits):
        if not values:
            return "-"
        text = f"{sum(values) / len(values):.{digits}f}"
        if max(values) != min(values):
            text += f" ({min(values):.{digits}f}-{max(values):.{digits}f})"
        return text

    def table(title, rows):
        print(f"\n### {title}\n")
        print("| metric | " + " | ".join(conds) + " |")
        print("|---" * (len(conds) + 1) + "|")
        for name, cols in rows:
            if any(c != "-" for c in cols):
                print(f"| {name} | " + " | ".join(cols) + " |")

    for d in docs:
        rows = [(n, [fmt([100 * r[a] / r[b] for r in res.get((c, d), []) if r.get(b)], digits) for c in conds])
                for n, a, b, digits in METRICS]
        rows += [(n, [fmt([r[k] for r in res.get((c, d), []) if k in r], 0) for c in conds]) for n, k in COUNTS]
        table(f"{d} ({truths[d]['type']}), runs per condition: " + "/".join(str(len(res.get((c, d), []))) for c in conds), rows)

    # overall: average the runs of a document first, then pool; only documents every condition ran
    shared = [d for d in docs if not truths[d].get("tests") and all((c, d) in res for c in conds)]
    rows = []
    for n, a, b, digits in METRICS:
        cols = []
        for c in conds:
            num = den = 0
            for d in shared:
                rs = [r for r in res[c, d] if r.get(b)]
                if rs:
                    num += sum(r[a] for r in rs) / len(rs)
                    den += sum(r[b] for r in rs) / len(rs)
            cols.append(f"{100 * num / den:.{digits}f}" if den else "-")
        rows.append((n, cols))
    for n, k in COUNTS:
        cols = []
        for c in conds:
            means = [sum(r[k] for r in rs) / len(rs) for d in shared if (rs := [r for r in res[c, d] if k in r])]
            cols.append(f"{sum(means):.0f}" if means else "-")
        rows.append((n + " (total)", cols))
    table(f"Overall, synthetic documents ({len(shared)} run by every condition)", rows)


# ------------------------------------------------------------------ self-check
def perfect(t):
    parts = [f"## {s}" if len(s) < 60 else s for s in t["segments"]]
    for tab in t["tables"]:
        parts.append("\n".join(["| " + " | ".join(tab[0]) + " |", "|" + "---|" * len(tab[0])]
                               + ["| " + " | ".join(r) + " |" for r in tab[1:]]))
    for c in t["charts"]:
        parts.append("\n".join(["| Category | " + " | ".join(f"S{chr(65 + i)}" for i in range(len(c["series"]))) + " |",
                                "|" + "---|" * (len(c["series"]) + 1)]
                               + [f"| {cat} | " + " | ".join(str(s[k]) for s in c["series"]) + " |"
                                  for k, cat in enumerate(c["cats"])]))
    return "\n\n".join(parts)


def selfcheck(truth_dir=None):
    rng = random.Random(1)
    for _ in range(300):  # bit-parallel search against the textbook dynamic programme
        p = "".join(rng.choice("abcd") for _ in range(rng.randint(1, 12)))
        s = "".join(rng.choice("abcd") for _ in range(rng.randint(0, 30)))
        prev = list(range(len(p) + 1))
        best = len(p)
        for ch in s:
            cur = [0]
            for i, x in enumerate(p, 1):
                cur.append(min(prev[i] + 1, cur[-1] + 1, prev[i - 1] + (x != ch)))
            prev = cur
            best = min(best, cur[-1])
        assert search(p, s)[0] == best, (p, s)
    a = "The committee met on 3 May 2025 and approved USD 1,250 for repairs."
    b = "A second paragraph reports that 40 households joined the scheme this year."
    km = "កម្ពុជាជាប្រទេសមួយនៅតំបន់អាស៊ីអាគ្នេយ៍ ដែលមានប្រជាជន ១៧ លាននាក់។"
    t = {"segments": [a, b, km], "tables": [[["Item", "Qty"], ["Valve", "12"], ["Pipe", ""]]], "facts": [],
         "khmer": False, "extra_visible": "", "charts": [{"cats": ["Arden", "Jan"], "series": [[218, 40]], "tol": 3}]}
    good = score(t, perfect(t))
    assert good["cer_err"] == 0 and good["num_ok"] == good["num_n"] == 5, good  # 1 date, 1250, 40, 17, 12
    assert good["cell_ok"] == good["cell_n"] == 6 and good["order_ok"] == good["order_n"] == 3, good
    assert good["chart_ok"] == good["chart_n"] == 2 and good["inv_num"] == 0, good
    # formatting that must cost nothing: translation above the Khmer, page marks, bold, estimates within tolerance
    styled = perfect(t).replace(km, "Cambodia has 17 million people.\n\n" + km).replace("committee", "**committee**")
    styled = "<!-- page 1 -->\n## Page 1\n" + styled.replace("| 218 |", "| 220 |").replace("| Jan |", "| January |")
    s = score(t, styled)
    assert s["cer_err"] == 0 and s["chart_ok"] == 2 and s["inv_num"] == 0 and s["order_ok"] == 3, s
    # damage that must cost something
    bad = score(t, "\n\n".join([b, a.replace("1,250", "1,260").replace("committee", "comittee"), "Zebra 999."])
                + "\n| Item | Qty |\n|---|---|\n| Valve | 13 |\n\nArden: about 250. Jan 40\n")
    assert bad["cer_err"] >= 2 and bad["num_ok"] < bad["num_n"] and bad["cell_ok"] == 3, bad
    assert bad["order_ok"] == 1 and bad["chart_ok"] == 1 and bad["inv_num"] >= 3, bad
    marked = perfect(t).replace("committee", "committee [check name]") + "\n\n[picture on page 7, not described]"
    m = score(t, marked)
    assert m["cer_err"] == 0 and m["inv_num"] == 0, m
    s = score(t, perfect(t).replace("១៧", "១៧ (17)").replace("| 218 |", "| 218.0 | 219 |"))
    assert s["cer_err"] == 0 and s["num_ok"] == s["num_n"] and s["inv_num"] == 0, s
    km_t = {"tables": [[["ឈ្មោះ", "Code"], ["សុខ", "AB-1"]]]}
    assert table_scores(km_t, "| Name (ឈ្មោះ) | Code |\n|---|---|\n| Sok (សុខ) | AB-1 |")["cell_ok"] == 4
    assert table_scores(km_t, "| Name | Code |\n|---|---|\n| Sok (សុក) | AB-1 |")["cell_ok"] == 2
    words = dict(t, charts=[], segments=[a, b], tables=[])
    assert score(words, a + " " + b)["inv_word"] == 0 and score(words, a + " Zebra crossing. " + b)["inv_word"] == 2
    prose = score(t, "In the chart, Arden reaches 217 and Jan shows 41.")
    assert prose["chart_ok"] == 2, prose
    across = score(t, "| Town | Arden | Jan |\n|---|---|---|\n| value | 218 | 40 |\n")
    assert across["chart_ok"] == 2, across
    empty = score(t, "")
    assert empty["cer_err"] == empty["cer_chars"] and empty["num_ok"] == empty["cell_ok"] == empty["chart_ok"] == 0, empty
    real = {"tests": [{"type": "present", "text": "Voting for whoever", "max_diffs": 1, "case_sensitive": True},
                      {"type": "order", "before": "served through", "after": "Then He Left", "max_diffs": 0}]}
    assert score(real, "I served through it. Voting for whomever. Then He Left us.")["test_ok"] == 2
    assert score(real, "Then He Left us. I served through it.")["test_ok"] == 0
    if truth_dir:  # an ideal copy of every real document must score full marks
        for ident, t in load(truth_dir).items():
            if t.get("tests"):
                ideal = "\n".join(x.get("text") or x["before"] + " " + x["after"] for x in t["tests"])
                print(f"{ident:18} {score(t, ideal)}  (ideal copy approximated; order tests may overlap)")
                continue
            r = score(t, perfect(t))
            print(f"{ident:18} {r}")
            assert r["cer_err"] == 0 and r["num_ok"] == r["num_n"] and r["cell_ok"] == r["cell_n"] \
                and r["order_ok"] == r["order_n"] and r["chart_ok"] == r["chart_n"] \
                and r["inv_num"] == 0 and r.get("inv_word", 0) == 0, ident
    print("self-check passed")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "--selfcheck":
        selfcheck(*sys.argv[2:])
    else:
        {"sheet": sheet, "report": report}[sys.argv[1]](*sys.argv[2:])
