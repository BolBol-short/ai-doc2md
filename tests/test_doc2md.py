"""Run: py -3 test_doc2md.py   (needs the markitdown uv tool; uses a throwaway home, never the real cache)"""
import concurrent.futures
import contextlib
import ctypes
import glob
import io
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "ai-doc2md", "scripts", "doc2md.py")
# a throwaway home hides a uv install under the real one, so point at the real tool folder
TOOLS = os.environ.get("UV_TOOL_DIR") or os.path.join(os.path.expanduser("~"), ".local", "share", "uv", "tools")
failed = 0
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def check(name, ok, info=""):
    global failed
    failed += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(info)[:300])


def pdf(path, text):
    body = f"BT /F1 11 Tf 40 750 Td ({text}) Tj ET"
    objs = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Count 1/Kids[4 0 R]>>",
            "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
            "<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Resources<</Font<</F1 3 0 R>>>>/Contents 5 0 R>>",
            f"<</Length {len(body)}>>\nstream\n{body}\nendstream"]
    out, offs = "%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    xref = len(out)
    out += "xref\n0 6\n0000000000 65535 f \n" + "".join(f"{o:010} 00000 n \n" for o in offs)
    out += f"trailer\n<</Size 6/Root 1 0 R>>\nstartxref\n{xref}\n%%EOF\n"
    with open(path, "w", newline="") as f:
        f.write(out)


def pdfn(path, texts):
    """One page per text; a text of capitals only is drawn in a font whose ToUnicode makes A..Y Khmer."""
    cmap = ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /K def 1 begincodespacerange <00> <FF> "
            "endcodespacerange 1 beginbfrange <41> <59> <1780> endbfrange endcmap end end")
    objs = ["<</Type/Catalog/Pages 2 0 R>>", "", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
            "<</Type/Font/Subtype/Type1/BaseFont/Helvetica/ToUnicode 5 0 R>>",
            f"<</Length {len(cmap)}>>\nstream\n{cmap}\nendstream"]
    kids = []
    for text in texts:
        font = "F2" if text.isalpha() and text.isupper() else "F1"
        body = f"BT /{font} 11 Tf 40 750 Td ({text}) Tj ET"
        objs.append("<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Resources<</Font<</F1 3 0 R/F2 4 0 R>>>>"
                    f"/Contents {len(objs) + 2} 0 R>>")
        kids.append(f"{len(objs)} 0 R")
        objs.append(f"<</Length {len(body)}>>\nstream\n{body}\nendstream")
    objs[1] = f"<</Type/Pages/Count {len(texts)}/Kids[{' '.join(kids)}]>>"
    out, offs = "%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010} 00000 n \n" for o in offs)
    out += f"trailer\n<</Size {len(objs) + 1}/Root 1 0 R>>\nstartxref\n{xref}\n%%EOF\n"
    with open(path, "w", newline="") as f:
        f.write(out)


def pdfa(path, pages):
    """(label, [annotation dictionaries]) a page, with a form; "%AP(text)" gives one a ZapfDingbats appearance."""
    def stream(data, head=""):
        return f"<<{head}/Length {len(data)}>>\nstream\n{data}\nendstream"

    def add(obj):
        objs.append(obj)
        return f"{len(objs)} 0 R"

    objs = ["", "", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>", "<</Type/Font/Subtype/Type1/BaseFont/ZapfDingbats>>"]
    kids, fields = [], []
    for label, annots in pages:
        content = add(stream(f"BT /F1 11 Tf 40 750 Td ({label}) Tj ET"))
        refs = []
        for annot in annots:
            if "%AP(" in annot:
                annot, mark = annot.rstrip(")").split("%AP(")
                ap = add(stream(f"BT /Z 12 Tf 2 2 Td ({mark}) Tj ET", "/Type/XObject/Subtype/Form/BBox[0 0 14 14]/Resources<</Font<</Z 4 0 R>>>>"))
                annot += f"/AP<</N<</Yes {ap}>>>>"
            refs.append(add(f"<</Type/Annot/F 4{annot}>>"))
            fields += [refs[-1]] if "/Widget" in annot else []
        kids.append(add("<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Resources<</Font<</F1 3 0 R>>>>"
                        f"/Contents {content}/Annots[{' '.join(refs)}]>>"))
    objs[0] = (f"<</Type/Catalog/Pages 2 0 R/AcroForm<</Fields[{' '.join(fields)}]/NeedAppearances true"
               "/DR<</Font<</Helv 3 0 R>>>>/DA(/Helv 12 Tf 0 g)>>>>")
    objs[1] = f"<</Type/Pages/Count {len(kids)}/Kids[{' '.join(kids)}]>>"
    out, offs = "%PDF-1.7\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010} 00000 n \n" for o in offs)
    out += f"trailer\n<</Size {len(objs) + 1}/Root 1 0 R>>\nstartxref\n{xref}\n%%EOF\n"
    with open(path, "w", newline="") as f:
        f.write(out)


def wr(text, kind=""):
    """A Word run; kind: superscript or subscript."""
    props = f'<w:rPr><w:vertAlign w:val="{kind}"/></w:rPr>' if kind else ""
    return f'<w:r>{props}<w:t xml:space="preserve">{text}</w:t></w:r>'


def docx(path, text="", body="", parts=()):
    """One paragraph of text, or the XML of a body. parts: {"footnotes": XML inside <w:footnotes>, ...}."""
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   f'<Relationship Id="r1" Type="{rel}" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", f'<w:document xmlns:w="{w}"><w:body>{body or f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"}'
                   '</w:body></w:document>')
        for name, xml in dict(parts).items():
            z.writestr(f"word/{name}.xml", f'<w:{name} xmlns:w="{w}">{xml}</w:{name}>')


def xlsx(path, sheets):
    """{sheet name: rows}. A cell is a str, int, float, bool or None, ("e", error), ("f", formula) or ("d", serial number)."""
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    def cell(ref, value):
        if value is None:
            return ""
        kind, value = value if isinstance(value, tuple) else (type(value).__name__, value)
        if kind == "str":
            return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{value}</t></is></c>'
        attrs, tag = {"bool": (' t="b"', "v"), "e": (' t="e"', "v"), "f": ("", "f"), "d": (' s="1"', "v")}.get(kind, ("", "v"))
        return f'<c r="{ref}"{attrs}><{tag}>{int(value) if kind == "bool" else value}</{tag}></c>'

    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   f'<Relationship Id="r1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{ns}" xmlns:r="{rel}"><sheets>' + "".join(
            f'<sheet name="{name}" sheetId="{i}" r:id="r{i}"' + (' state="hidden"' if name == "hid" else "") + "/>"
            for i, name in enumerate(sheets, 1)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="r{i}" Type="{rel}/worksheet" Target="worksheets/s{i}.xml"/>'
                             for i in range(1, len(sheets) + 1))
                   + f'<Relationship Id="st" Type="{rel}/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml", f'<styleSheet xmlns="{ns}"><cellXfs><xf numFmtId="0"/><xf numFmtId="22"/></cellXfs></styleSheet>')
        for i, rows in enumerate(sheets.values(), 1):
            data = "".join(f'<row r="{r}">' + "".join(cell(f"{chr(65 + c)}{r}", v) for c, v in enumerate(row)) + "</row>"
                           for r, row in enumerate(rows, 1))
            # showZeroes: a misspelling some programs write, which openpyxl alone rejects
            z.writestr(f"xl/worksheets/s{i}.xml", f'<worksheet xmlns="{ns}"><sheetViews><sheetView workbookViewId="0" '
                       f'showZeroes="1"/></sheetViews><sheetData>{data}</sheetData></worksheet>')


def xls(path, rows):
    """A one-sheet BIFF2 file, the oldest .xls xlrd reads. A cell is a str, float, bool, None or ("e", error code)."""
    def record(kind, data):
        return struct.pack("<HH", kind, len(data)) + data

    out = record(0x0009, struct.pack("<HH", 2, 0x10))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            at = struct.pack("<HH3x", r, c)
            if isinstance(value, bool):
                out += record(0x0005, at + bytes([value, 0]))
            elif isinstance(value, tuple):
                out += record(0x0005, at + bytes([value[1], 1]))
            elif isinstance(value, str):
                out += record(0x0004, at + bytes([len(value)]) + value.encode("latin-1"))
            elif value is not None:
                out += record(0x0003, at + struct.pack("<d", value))
    with open(path, "wb") as f:
        f.write(out + record(0x000A, b""))


with tempfile.TemporaryDirectory(prefix="doc2md-test-", ignore_cleanup_errors=True) as tmp:
    tmp = os.path.realpath(tmp)
    home, project, outside = (os.path.join(tmp, n) for n in ("home", "project", "outside"))
    for folder in (home, project, outside, os.path.join(home, ".claude")):
        os.makedirs(folder, exist_ok=True)
    cache = os.path.join(home, ".ai-doc2md", "cache")
    env = dict(os.environ, USERPROFILE=home, HOME=home, CLAUDE_PROJECT_DIR=project)
    if os.name != "nt":
        env["UV_TOOL_DIR"] = TOOLS
    env.pop("CLAUDE_CONFIG_DIR", None)
    env.pop("AI_DOC2MD_CACHE", None)

    def run(*args, payload=None):
        r = subprocess.run([sys.executable, SCRIPT, *args], input=json.dumps(payload).encode() if payload else b"",
                           capture_output=True, env=env, cwd=project, timeout=200)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")

    def hook(path, **tool_input):
        rc, out, err = run(payload={"hook_event_name": "PreToolUse", "tool_name": "Read", "cwd": project,
                                    "tool_input": {"file_path": path, **tool_input}})
        check("hook exits 0 " + os.path.basename(path), rc == 0, err)
        return json.loads(out)["hookSpecificOutput"] if out else {}

    def batch(path, mode="default"):
        rc, out, err = run(payload={"hook_event_name": "PostToolBatch", "cwd": project, "permission_mode": mode, "tool_calls": [
            {"tool_name": "Read", "tool_input": {"file_path": path},
             "tool_response": "<tool_use_error>This tool cannot read binary files.</tool_use_error>"}]})
        check("batch exits 0 " + os.path.basename(path), rc == 0, err)
        return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""

    def cached():
        return glob.glob(os.path.join(cache, "*.md"))

    def rules(**permissions):
        with open(os.path.join(home, ".claude", "settings.json"), "w") as f:
            json.dump({"permissions": permissions}, f)

    report = os.path.join(project, "My Report ខ្មែរ.PDF")
    pdf(report, "An ordinary page of text with more than enough words to count, number 4821.")
    out = hook(report, offset=2, limit=5)
    md = out.get("updatedInput", {}).get("file_path", "")
    check("uppercase ext, spaces and Khmer in name: rewritten", md.startswith(cache) and md.endswith(".md"), out)
    check("other input fields kept", out.get("updatedInput", {}).get("offset") == 2)
    check("never answers allow", "permissionDecision" not in out)
    with open(md, encoding="utf-8") as f:
        text = f.read()
    check("header and content", text.startswith("source: " + report) and "4821" in text and "--render" in text, text)
    stamp = os.stat(md).st_mtime - 86400
    os.utime(md, (stamp, stamp))
    hook(report)
    check("cache hit: one file, touched", len(cached()) == 1 and os.stat(md).st_mtime > stamp + 3600)
    check("pages goes to the original", hook(report, pages="1") == {})
    for bad in (r"\\server\share\a.pdf", "//server/share/a.pdf", r"\\?\C:\a.pdf", "https://example.com/a.pdf"):
        out = hook(bad)
        check("refuses " + bad, "updatedInput" not in out and "not a local file" in out.get("additionalContext", ""), out)
    check("command line refuses URL", run("https://example.com/a.pdf")[0] != 0)

    pdf(report, "A changed page of text with more than enough words to count, number 9999.")
    md2 = hook(report).get("updatedInput", {}).get("file_path", "")
    check("changed file converted again", md2 and md2 != md)

    rc, out, err = run("--forget", report)
    check("--forget removes current and older copies", rc == 0 and not cached(), out + err + str(cached()))

    # a save between the hash and the conversion must not put the new text under the old content's key
    saved = os.path.join(project, "saved.pdf")
    pdf(saved, "Version one of the price list says 1000, with enough words to count.")
    english = os.path.join(tmp, "saved.md")
    with open(english, "w", encoding="utf-8") as f:
        f.write("=== page 1 ===\nA reading of version one.")

    def saved_during(kind, *args, payload=None):
        """Run the script, with the document saved again just as the child `kind` starts."""
        code = ("import importlib.util as u, sys\n"
                "s = u.spec_from_file_location('doc2md', sys.argv.pop(1)); d = u.module_from_spec(s); s.loader.exec_module(d)\n"
                "kind, target, child = sys.argv.pop(1), sys.argv.pop(1), d.child\n"
                "def save(*a):\n"
                "    if a[0] == kind:\n"
                "        open(target, 'ab').write(b'% saved again\\n')\n"
                "    return child(*a)\n"
                "d.child = save; d.main()")
        r = subprocess.run([sys.executable, "-c", code, SCRIPT, kind, saved, *args], capture_output=True, env=env, cwd=project,
                           input=json.dumps(payload).encode() if payload else b"", timeout=200)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")

    def copies():
        return glob.glob(os.path.join(cache, "saved-*.md"))

    rc, out, err = saved_during("--child", saved)
    check("saved while converting: refused, nothing cached", rc == 1 and "changed during conversion" in err
          and not copies() and not glob.glob(os.path.join(cache, "*.tmp")), out + err + str(copies()))
    rc, out, err = saved_during("--child", payload={"hook_event_name": "PreToolUse", "tool_name": "Read", "cwd": project,
                                                   "tool_input": {"file_path": saved}})
    check("saved while converting: the hook leaves the Read alone and says why",
          rc == 0 and "changed during conversion" in out and "updatedInput" not in out and not copies(), out + err)
    rc, out, err = saved_during("--child-pages", "--store", saved, english)
    check("saved while storing: the reading is not put into the old copy", rc == 1 and "changed during conversion" in err
          and copies() and not any("A reading of" in open(c, encoding="utf-8").read() for c in copies()), out + err)
    run("--forget", saved)

    # --forget with read-only files, and with one that cannot be deleted at all
    locked_pdf = os.path.join(project, "readonly.pdf")
    pdf(locked_pdf, "A page with more than enough words on it to count as real text here.")
    copy = run(locked_pdf)[1].strip()
    name, work = os.path.basename(copy)[:-3], os.path.join(tmp, "work")
    os.makedirs(work)
    with open(os.path.join(cache, name + ".plan.txt"), "w", encoding="utf-8") as f:  # as `pages plan` leaves it
        f.write(f"source: {locked_pdf}\n{work}\n")
    parts = [os.path.join(work, f"{name}.{end}") for end in ("plan.json", "out01.md", "out02.md")]
    for path in parts:
        with open(path, "w") as f:
            f.write("document text")
    for path in (copy, parts[0]):
        os.chmod(path, 0o444)
    with open(parts[1]) if os.name == "nt" else contextlib.nullcontext():  # Windows cannot delete an open file
        rc, out, err = run("--forget", locked_pdf)
        left = [p for p in [copy, *parts] if os.path.exists(p)]
    if os.name == "nt":
        check("--forget: one file that stays does not stop the rest, and is named",
              rc == 1 and left == [parts[1]] and parts[1] in err and "Traceback" not in err, out + err + str(left))
        os.remove(parts[1])
    else:
        check("--forget deletes read-only files", rc == 0 and not left, out + err + str(left))

    scan = os.path.join(project, "scan.pdf")
    pdf(scan, "x")
    for attempt in ("first", "cached"):
        out = hook(scan)
        check(f"scan passes through with a reason ({attempt})", "updatedInput" not in out and "no text" in out.get("additionalContext", ""), out)
    broken = os.path.join(project, "broken.pdf")
    with open(broken, "wb") as f:
        f.write(b"%PDF-1.7\nnot a pdf")
    out = hook(broken)
    check("corrupt file passes through with a reason", "updatedInput" not in out and "failed" in out.get("additionalContext", ""), out)
    check("no temp files left", not glob.glob(os.path.join(cache, "*.tmp")))

    if os.name == "nt":
        offline = os.path.join(project, "cloud.pdf")
        pdf(offline, "cloud only placeholder stand-in with plenty of words on the page")
        ctypes.windll.kernel32.SetFileAttributesW(offline, 0x1000)
        out = hook(offline)
        check("offline/cloud-only file not converted", "cloud-only" in out.get("additionalContext", ""), out)

    doc = os.path.join(project, "notes.DocX")
    docx(doc, "Pangolin paragraph ខ្មែរ")
    note = batch(doc)
    check("office file converted after Read refused it", "Read this instead" in note, note)
    with open(note.rsplit(": ", 1)[1].strip(), encoding="utf-8") as f:
        check("docx Khmer exact", "Pangolin paragraph ខ្មែរ" in f.read())
    far = os.path.join(outside, "far.docx")
    docx(far, "Outside the project")
    before = len(cached())
    note = batch(far)
    check("outside the project: asks for the command, converts nothing", "outside the project" in note and len(cached()) == before, note)
    check("bypassPermissions converts outside", "Read this instead" in batch(far, "bypassPermissions"))

    farpdf = os.path.join(outside, "far.pdf")
    pdf(farpdf, "A page outside the project with more than enough words on it to count.")
    before = len(cached())
    check("PDF outside the project: Read left alone", hook(farpdf) == {} and len(cached()) == before)
    rc, out, err = run(payload={"hook_event_name": "PostToolBatch", "cwd": project, "tool_calls": [
        {"tool_name": "Read", "tool_input": {"file_path": farpdf}, "tool_response": "<tool_use_error>permission denied</tool_use_error>"}]})
    check("refused outside PDF is not converted", not out and len(cached()) == before, out + err)
    rc, out, err = run(payload={"hook_event_name": "PostToolBatch", "cwd": project, "tool_calls": [
        {"tool_name": "Read", "tool_input": {"file_path": farpdf}, "tool_response": [{"type": "text", "text": "PDF file read: x"}]}]})
    check("allowed outside PDF is then converted", "for other agents" in out and len(cached()) == before + 1, out + err)

    farscan = os.path.join(outside, "farscan.pdf")
    pdf(farscan, "y")
    rc, out, err = run(payload={"hook_event_name": "PostToolBatch", "cwd": project, "tool_calls": [
        {"tool_name": "Read", "tool_input": {"file_path": farscan}, "tool_response": [{"type": "text", "text": "PDF file read: x"}]}]})
    check("allowed outside scan: told the reading route", "pages.py" in out and "for other agents" not in out, out + err)

    def body(path):
        rc, out, err = run(path)
        if rc:
            return err
        with open(out.strip(), encoding="utf-8") as f:
            return f.read().split("\n---\n\n", 1)[1]

    book = os.path.join(project, "money.xlsx")
    xlsx(book, {"Money": [["name", "account", 2024, 2024, None, "a|b"],
                          ["007", 1000200030004, 12345678.25, 1.5, "NA", "N/A"],
                          ["None", None, 0.000012345, 3.0, "null", "two\nlines"],
                          [True, ("e", "#DIV/0!"), ("f", "A1+1"), ("d", 46024), ("d", 46024.5732638889), 0.1 + 0.2]],
                "hid": [[], ["after a blank row", 9007199254740991]], "empty": []})
    got, want = body(book), """## Money
| name | account | 2024 | 2024 |  | a\\|b |
| --- | --- | --- | --- | --- | --- |
| 007 | 1000200030004 | 12345678.25 | 1.5 | NA | N/A |
| None | NaN | 0.000012345 | 3 | null | two lines |
| TRUE | #DIV/0! | NaN | 2026-01-02 | 2026-01-02 13:45:30 | 0.3 |

## hid
| after a blank row | 9007199254740991 |
| --- | --- |

## empty"""
    check("xlsx: values as Excel stores them", got.strip() == want, got)
    old_book = os.path.join(project, "old.xls")
    xls(old_book, [["id", "qty", "ok", "err"], ["007", 1000200030004.0, True, ("e", 0x2A)], ["NA", 0.000012345, None, 1.5]])
    got = body(old_book)
    check("xls: values as Excel stores them", got.strip().split("\n")[1:] == [
        "| id | qty | ok | err |", "| --- | --- | --- | --- |", "| 007 | 1000200030004 | TRUE | #N/A |",
        "| NA | 0.000012345 | NaN | 1.5 |"], got)
    for name, data, why in (("broken.xlsx", b"PK\x03\x04 junk", "not a zip file"), ("broken.xls", b"junk" * 9, "corrupt file"),
                            ("locked.xlsx", b"\xd0\xcf\x11\xe0" + b"0" * 99, "password-protected")):
        with open(os.path.join(project, name), "wb") as f:
            f.write(data)
        got = body(os.path.join(project, name))
        check(f"{name}: says why", "conversion failed" in got and why in got, got)
    shutil.copy(book, os.path.join(project, "renamed.xls"))
    got = body(os.path.join(project, "renamed.xls"))
    check("an .xlsx named .xls: says why", "xlsx file; not supported" in got, got)
    bomb = os.path.join(project, "bomb.xlsx")
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z, z.open("xl/workbook.xml", "w") as f:
        for _ in range(300):
            f.write(bytes(1 << 20))
    got = body(bomb)
    check("zip bomb refused", "unpacks to" in got, got)

    raised = os.path.join(project, "raised.docx")
    note_ref = '<w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:footnoteReference w:id="1"/></w:r>'
    docx(raised, body="<w:p>" + wr("Area 10") + wr("6", "superscript") + wr(" m2, H") + wr("2", "subscript") + wr("O")
         + note_ref + wr(" 5") + wr("7", "superscript") + note_ref + "</w:p>", parts={"footnotes": '<w:footnote w:id="1"><w:p>' + wr("Measured") + "</w:p></w:footnote>"})
    got = body(raised)
    check("docx: superscripts and subscripts stay apart from the number",
          got.startswith("Area 10<sup>6</sup> m2, H<sub>2</sub>O[[1]](#footnote-1) 5<sup>7")
          and got.count("<sup>") == got.count("</sup>") == 2, got)

    def para(*xml):
        return "<w:p>" + "".join(xml) + "</w:p>"

    def inside(tag, xml, attrs=""):
        return f"<w:{tag}{attrs}>{xml}</w:{tag}>"

    boxed = ('<w:r><mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"><mc:Choice Requires="wps"/>'
             '<mc:Fallback><w:pict><v:textbox xmlns:v="urn:schemas-microsoft-com:vml"><w:txbxContent>' + para(wr("boxed 66"))
             + "</w:txbxContent></v:textbox></w:pict></mc:Fallback></mc:AlternateContent></w:r>")
    cell = inside("sdt", inside("sdtContent", inside("tc", para(wr("cell 44")))))
    wrapped = os.path.join(project, "wrapped.docx")
    docx(wrapped, body=para(wr("Total due: "), inside("fldSimple", wr("8450"), ' w:instr=" IF a > 1 "'))
         + para(wr("In "), inside("customXml", wr("22")), inside("dir", wr(" 77"), ' w:val="rtl"'),
                inside("bdo", wr(" 88"), ' w:val="rtl"'), inside("smartTag", wr(" 11")), inside("ins", wr(" 55")),
                inside("sdt", inside("sdtContent", wr(" 33"))))
         + para('<w:r><w:t>12</w:t><w:cr/><w:t>34</w:t><w:ptab w:alignment="right" w:relativeTo="margin" w:leader="none"/>'
                '<w:t>56</w:t><w:noBreakHyphen/><w:t>78</w:t><w:sym w:font="Symbol" w:char="F02D"/><w:t>9</w:t></w:r>')
         + para('<w:r><w:t>21</w:t><w:br w:type="page"/><w:t>43</w:t>'
                "<w:br w:clear='all' w:type='column' /><w:t>65</w:t></w:r>")
         + para(boxed) + inside("tbl", inside("sdt", inside("sdtContent", inside("tr", cell))))
         + para(wr("Noted"), '<w:r><w:footnoteReference w:id="1"/></w:r>'),
         parts={"footnotes": '<w:footnote w:id="1">' + para(wr("Rate "), inside("fldSimple", wr("7.5"), ' w:instr="x"'))
                + "</w:footnote>"})
    with open(wrapped, "rb") as f:
        before = f.read()
    got = body(wrapped)
    for name, text in (("field result", "Total due: 8450"), ("wrapped runs", "In 22 77 88 11 55 33"),
                       ("carriage return and position tab keep numbers apart", "12\n34 56"),
                       ("page and column breaks keep numbers apart", "21\n43\n65"),
                       ("no-break hyphen and symbol", "56\u201178\u22129"), ("text box", "boxed 66"),
                       ("content control around rows and cells", "| cell 44 |"), ("field in a footnote", "Rate 7.5")):
        check("docx: " + name, text in got, got)
    with open(wrapped, "rb") as f:
        check("docx: the source file is left as it is", f.read() == before)
    cased = os.path.join(project, "cased.docx")  # some programs name a part differently in its two places
    docx(cased, "Still read")
    with zipfile.ZipFile(cased) as z:
        at = z.getinfo("word/document.xml").header_offset + 30  # the name in the part's own header
    with open(cased, "r+b") as f:
        f.seek(at)
        f.write(b"word/Document.xml")
    got = body(cased)
    # older markitdown cannot read such a file at all, and says so
    check("docx: part names that differ in case", "Still read" in got or "and header" in got, got)

    def level(ilvl, fmt="decimal", text=None, start=1, style=""):
        link = f'<w:pStyle w:val="{style}"/>' if style else ""
        return (f'<w:lvl w:ilvl="{ilvl}"><w:start w:val="{start}"/><w:numFmt w:val="{fmt}"/>{link}'
                f'<w:lvlText w:val="{text or f"%{ilvl + 1}."}"/></w:lvl>')

    def item(text, num=1, ilvl=0, style=""):
        style = f'<w:pStyle w:val="{style}"/>' if style else ""
        numbered = f'<w:numPr><w:ilvl w:val="{ilvl}"/><w:numId w:val="{num}"/></w:numPr>' if num else ""
        return f"<w:p><w:pPr>{style}{numbered}</w:pPr>{wr(text) if text else ''}</w:p>"

    # lists 1, 2 and 6 are one kind (6 starts again at 1), 3 starts at 5, 4 is (a), 5 is bullets, 7 is a List Number style
    lists = [level(0) + level(1), level(0), level(0, start=5), level(0, "lowerLetter", "(%1)"), level(0, "bullet", "*") + level(1, "bullet", "*"),
             level(0, style="ListNumber")]
    numbering = ("".join(f'<w:abstractNum w:abstractNumId="{i}">{xml}</w:abstractNum>' for i, xml in enumerate(lists, 1))
                 + "".join(f'<w:num w:numId="{n}"><w:abstractNumId w:val="{a}"/></w:num>'
                           for n, a in ((1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (7, 6), (8, 1)))
                 + '<w:num w:numId="6"><w:abstractNumId w:val="1"/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/>'
                   "</w:lvlOverride></w:num>")
    styles = "".join(f'<w:style w:type="paragraph" w:styleId="{i}"><w:name w:val="{n}"/>{x}</w:style>' for i, n, x in (
        ("Heading1", "heading 1", ""), ("ListNumber", "List Number", '<w:pPr><w:numPr><w:numId w:val="7"/></w:numPr></w:pPr>'),
        ("Loose", "Loose", '<w:pPr><w:numPr><w:numId w:val="1"/></w:numPr></w:pPr>')))
    cell = lambda text: "<w:tc>" + item(text) + "</w:tc>"
    cases = (
            ("no list", False, para(wr("Plain."))),
            ("a list from 1", False, item("a") + item("b") + item("c") + para(wr("After."))),
            ("sublists restarting under each item", False, item("a") + item("a1", ilvl=1) + item("b") + item("b1", ilvl=1)),
            ("two separate lists", False, item("a") + item("b") + para(wr("Then.")) + item("c", 2)),
            ("a restarted list after text", False, item("a") + para(wr("Then.")) + item("b", 6)),
            ("bullets", False, item("a", 5) + para(wr("Then.")) + item("b", 5)),
            ("bullets under an item", False, item("a") + item("x", 5, 1) + item("b")),
            ("blank lines between items", False, item("a") + para() + item("b")),
            ("a List Number style", True, item("a", 0, style="ListNumber") + item("b", 0, style="ListNumber")),
            ("restarted after a blank line", True, item("a") + para() + item("b", 6)),
            ("continued through another num", True, item("a") + para(wr("Then.")) + item("b", 8)),
            ("a num that is not defined", True, item("a", 99)),
            ("a level that is not a number", True, item("a", 1, "x")),
            ("continued after a paragraph", True, item("a") + para(wr("Then.")) + item("b")),
            ("continued after bullets", True, item("a") + item("x", 5) + item("b")),
            ("restarted with no text between", True, item("a") + item("b", 6)),
            ("starts at 5", True, item("a", 3)),
            ("letters", True, item("a", 4)),
            ("an empty item takes a number", True, item("a") + item("") + item("c")),
            ("numbered heading", True, item("Terms", style="Heading1")),
            ("numbered table cells", True, "<w:tbl><w:tr>" + cell("a") + cell("b") + "</w:tr></w:tbl>"),
            ("numbering from a style only", True, item("a", 0, style="Loose")))
    for name, _, xml in cases:
        docx(os.path.join(project, f"list {name}.docx"), body=xml, parts={"numbering": numbering, "styles": styles})
    code = ("import json, runpy, sys; odd = runpy.run_path(sys.argv[1])['odd_numbering']; "
            "print(json.dumps([odd(path) for path in sys.argv[2:]]))")
    r = subprocess.run([sys.executable, "-c", code, SCRIPT, *(os.path.join(project, f"list {c[0]}.docx") for c in cases)],
                       capture_output=True, text=True)
    for (name, odd, _), got in zip(cases, json.loads(r.stdout) if r.stdout else [None] * len(cases)):
        check(f"numbering, {name}: " + ("warned" if odd else "no warning"), got == odd, r.stderr or got)
    for name, odd in (("starts at 5", True), ("a list from 1", False)):
        rc, out, err = run(os.path.join(project, f"list {name}.docx"))
        check(f"numbering header, {name}", rc == 0 and ("warning: automatic numbers" in err) == odd, out + err)
    listed = os.path.join(project, "list starts at 5.docx")
    whole = os.path.join(tmp, "whole.md")
    with open(whole, "w", encoding="utf-8") as f:
        f.write("The whole list in English.")
    rc, out, err = run("--store", listed, whole)
    with open(out.strip(), encoding="utf-8") as f:
        head = f.read().split("\n---\n")[0]
    check("a whole store keeps the numbering warning", rc == 0 and "warning: automatic numbers" in head, head + err)
    note = batch(listed)
    check("numbering warning reaches the agent", "Read this instead" in note and "automatic numbers" in note, note)

    secret = os.path.join(project, "secret", "plan.docx")
    os.makedirs(os.path.dirname(secret))
    docx(secret, "Do not convert")
    slashed = "//" + secret[0].lower() + secret[2:].replace("\\", "/") if os.name == "nt" else "/" + secret
    for kind in ("deny", "ask"):
        for rule in (f"Read({slashed})", "Read(secret/**)", "Read(**/*.docx)", "Read"):
            rules(**{kind: [rule]})
            before = len(cached())
            check(f"{kind} {rule[:24]} skips", batch(secret) == "" and run(secret)[0] != 0 and len(cached()) == before)
    rules(deny=["Read(**/*.env)", "Edit(secret/**)"])
    check("unrelated rules do not skip", "Read this instead" in batch(secret))

    same = os.path.join(project, "parallel.docx")
    docx(same, "Parallel " * 2000)
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda _: run(same), range(6)))
    check("six readers at once: one complete copy", len({r[1] for r in results}) == 1 and all(r[0] == 0 for r in results)
          and len(glob.glob(os.path.join(cache, "parallel-*"))) == 1, results)

    keep = os.path.join(cache, "my-notes.txt")  # AI_DOC2MD_CACHE may point at a folder with other files
    with open(keep, "w") as f:
        f.write("mine")
    os.utime(keep, (time.time() - 99 * 86400,) * 2)
    old = os.path.join(cache, "stale-0000000000000000.md")
    with open(old, "w") as f:
        f.write("stale")
    os.utime(old, (time.time() - 31 * 86400,) * 2)
    run(report)
    check("copies unused for 30 days purged", not os.path.exists(old))
    check("other files in the cache folder are never purged", os.path.exists(keep))
    # B3: a user's own files that only look a little like ours
    theirs = [os.path.join(cache, n) for n in ("main-0123456789abcdef.js", "tmpdata.tmp")]
    for path in theirs:
        with open(path, "w") as f:
            f.write("mine")
        os.utime(path, (time.time() - 99 * 86400,) * 2)
    run(report)
    check("purge deletes only the script's own names", all(map(os.path.exists, theirs)))

    # B2: --forget with the cache pointed at a documents folder
    env["AI_DOC2MD_CACHE"] = docs = os.path.join(tmp, "docs")
    os.makedirs(docs)
    theirs = [os.path.join(docs, n) for n in ("report.md", "annual-report.docx", "q3-report.xlsx")]
    for path in theirs:
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"source: {report}\n\nmy own note\n")
    run(report)
    run("--forget", report)
    check("--forget leaves the user's files", sorted(n for n in os.listdir(docs) if not n.endswith(".lock"))
          == sorted(map(os.path.basename, theirs)), os.listdir(docs))

    env["AI_DOC2MD_CACHE"] = os.path.join(tmp, "elsewhere")
    rc, out, err = run(report)
    check("AI_DOC2MD_CACHE moves the cache", out.strip().startswith(env["AI_DOC2MD_CACHE"]), out + err)
    del env["AI_DOC2MD_CACHE"]

    rc, out, err = run("--render", report, "1-3")
    check("--render makes PNG pages", rc == 0 and out.strip().endswith(".p1.png") and os.path.isfile(out.strip()), out + err)
    run("--forget", report)
    check("--forget removes rendered pages too", not glob.glob(os.path.join(cache, "*.png")))
    os.remove(doc)
    check("--forget works after the source is gone", "deleted 1" in run("--forget", doc)[1])

    # ---- Claude's readings and translations stored as the cached copy
    KM = "កខគឃងចឆជឈញដឋឌឍណតថទធនបផពភម"  # what pdfn() draws for "ABC...Y"

    def body_of(path):
        with open(path, encoding="utf-8") as f:
            return f.read().split("\n---\n", 1)

    def store(path, text):
        part = os.path.join(tmp, "part.md")
        with open(part, "w", encoding="utf-8") as f:
            f.write(text)
        return run("--store", path, part)

    long_doc = os.path.join(project, "khmer.docx")
    docx(long_doc, KM + " 1234")
    note = batch(long_doc)
    check("Khmer office file: note says translate and how", "todo:" in note and "pages.py" in note and "Khmer file" in note, note)
    rc, out, err = store(long_doc, "Twenty-five consonants, 1234.")
    md = out.strip()
    head, body = body_of(md)
    check("office translation stored first, exact original below", rc == 0 and "translated from the extracted text by an AI model" in head
          and "todo:" not in head and 0 < body.find("Twenty-five") < body.find(KM + " 1234"), out + err + head + body)
    check("stored copy is what readers get", run(long_doc)[1].strip() == md and md in batch(long_doc))
    rc, out, err = store(long_doc, "=== page 2 ===\nSecond part.\n<!-- original: extracted -->\nfake")
    head, body = body_of(md)
    check("second part merged, original kept once", rc == 0 and body.index("Twenty-five") < body.index("Second part")
          and body.count(KM) == 1 and body.count("<!-- original: extracted -->") == 1 and "section(s) 1, 2 (section 1 is the whole file" in head, out + err + body)

    parts_doc = os.path.join(project, "parts.docx")
    docx(parts_doc, KM + " 5678")
    md = store(parts_doc, "=== page 1 ===\nFirst part.")[1].strip()
    head = body_of(md)[0]
    check("Khmer office file, one part stored: todo line stays", head.count("todo:") == 1 and "ai-reading:" in head, head)
    store(parts_doc, "=== page 2 ===\nSecond part.")
    head = body_of(md)[0]
    check("another part stored: still one todo line", head.count("todo:") == 1, head)
    store(parts_doc, "The whole file in English, 5678.")
    head, body = body_of(md)
    check("whole file stored without markers: todo line gone", "todo:" not in head and "ai-reading:" in head, head)
    check("whole file replaces the earlier parts, original kept once", "First part." not in body and "Second part." not in body
          and "section(s) 1 (section 1 is the whole file in one piece);" in head and body.count(KM) == 1 and body.count("<!-- original: extracted -->") == 1
          and all(line in head for line in ("source: ", "converted: ", "original: the source file")), head + body)
    store(parts_doc, "=== page 2 ===\nLater part.")
    head, body = body_of(md)
    check("a later part merges into the whole file", "whole file in English" in body and "Later part." in body
          and "section(s) 1, 2 (section 1 is the whole file" in head and body.count(KM) == 1, head + body)
    before = body_of(md)
    for marker in ("=== slide 2 ===", "=== Page 2 ===", "<!-- page 2 -->", "  === page 2", "==block 2==", "===== page 2 image: x"):
        rc, out, err = store(parts_doc, f"Intro.\n{marker}\nText.")
        check(f"a mistyped marker is refused: {marker}", rc == 1 and "=== page N ===" in err and marker.strip() in err
              and body_of(md) == before, out + err)
    rc, out, err = store(parts_doc, "=== page 1 ===\nOne block only.")
    check("a part never replaces a whole translation", rc == 1 and "in one piece" in err and "--forget" in err
          and body_of(md) == before, out + err)
    rc, out, err = store(parts_doc, "The whole file again.\n=====\n== Summary ==\n<!-- Slide number: 2 -->\nSee page 2.")
    check("the complete text can be stored again", rc == 0 and "The whole file again." in body_of(md)[1], out + err)
    with open(md, encoding="utf-8") as f:
        old = f.read().replace("section(s) 1 (section 1 is the whole file in one piece)", "part(s) 1")
    with open(md, "w", encoding="utf-8") as f:  # as version 1.0.1 wrote it: whole or one block, it cannot be told
        f.write(old)
    rc, out, err = store(parts_doc, "=== page 1 ===\nOne block only.")
    check("an older copy that may hold a whole translation is not overwritten either", rc == 1 and "in one piece" in err
          and "The whole file again." in body_of(md)[1], out + err)
    store(parts_doc, "=== page 2 ===\nLater part.")
    check("and stays protected after another part",
          store(parts_doc, "=== page 1 ===\nOne block only.")[0] == 1, body_of(md)[0])

    with open(md, encoding="utf-8") as f:
        full = f.read().replace("level: text", "full-would-add: nothing, this is a full copy\nlevel: full")
    with open(md, "w", encoding="utf-8") as f:  # as a join at level full leaves it
        f.write(full)
    store(parts_doc, "A new whole text.")
    head = body_of(md)[0]
    check("a whole store over a full copy no longer claims to be one", "level: text" in head and "full copy" not in head
          and "level: full" not in head, head)

    printed = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "benchmark", "documents", "en-report.pdf")
    if os.path.isfile(printed):  # not part of an installed copy
        body = body_of(run(printed)[1].strip())[1]
        check("PDF printed by Edge, with spaces encoded as tabs: phrases can be searched", "Tevan Valley Water" in body and "\t" not in body, body[:200])

    mixed = os.path.join(project, "mixed.pdf")
    pdfn(mixed, ["English page one with quite enough words on it to count as a page of real text, number 5150.", "ABCDEFGHIJKLMNOPQRSTUVWXY", ""])
    out = hook(mixed)
    md = out.get("updatedInput", {}).get("file_path", "")
    head = body_of(md)[0]
    check("Khmer and textless PDF pages listed, English page not", "todo: page(s) 2, 3 are Khmer" in head and "pages.py" in out["additionalContext"], head)
    check("--store refuses no page markers", store(mixed, "English only")[0] != 0)
    rc, out, err = store(mixed, "=== page 2 ===\nFirst text.\n=== page 2 ===\nSecond text.")
    check("--store refuses the same page twice", rc == 1 and "=== page 2 ===" in err and "twice" in err, out + err)
    check("--store refuses a page that does not exist", store(mixed, "=== page 9 ===\nnothing")[0] != 0)
    check("--store refuses Khmer without English", store(mixed, f"=== page 2 ===\n{KM}")[0] != 0)
    check("refused stores change nothing", "ai-reading:" not in body_of(md)[0])
    rc, out, err = store(mixed, f"=== page 2 ===\nEnglish:\nConsonants.\n\nOriginal:\n{KM}")
    head, body = body_of(md)
    check("per page: extracted page kept, Claude page replaced", rc == 0 and out.strip() == md and "5150" in body
          and "<!-- page 1: extracted -->" in body and "<!-- page 2: AI -->" in body and "Consonants." in body, out + err + body)
    check("header says who, which pages; no status", "translated and transcribed from page images by an AI model" in head
          and "page(s) 2 of 3" in head and "status:" not in head and "todo: page(s) 3 " in head, head)
    out = hook(mixed)
    check("hook serves the stored copy and says so", out.get("updatedInput", {}).get("file_path") == md
          and "by an AI model" in out["additionalContext"], out)

    scan2 = os.path.join(project, "scan2.pdf")
    pdfn(scan2, ["", ""])
    out = hook(scan2)
    check("scan: note gives the reading route", "updatedInput" not in out and "pages.py" in out.get("additionalContext", ""), out)
    md = store(scan2, "=== page 1 ===\nFirst scanned page.")[1].strip()
    head = body_of(md)[0]
    check("partly stored scan: served, rest listed", "todo: page(s) 2 " in head and "status:" not in head
          and "transcribed from page images by an AI model" in head and "translated and" not in head, head)
    store(scan2, "=== page 2 ===\nSecond scanned page.")
    head, body = body_of(md)
    check("later pages merged", "First scanned" in body and "Second scanned" in body and "todo:" not in head
          and "page(s) 1, 2 of 2" in head, head + body)
    longpdf = os.path.join(project, "long.pdf")
    pdfn(longpdf, [f"Long document page {i} with more than enough words on it to count." for i in range(1, 102)])
    rc, out, err = store(longpdf, "=== page 2 ===\nRead by Claude.")
    body = body_of(out.strip())[1] if rc == 0 else ""
    check("PDF over 100 pages stored without splitting", "page 101 with" in body and "Read by Claude" in body
          and body.count(": extracted -->") == 100, err)
    run("--forget", longpdf)

    def read(path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def age(path, number=""):
        """Make a copy look like an earlier version's: its converter number, and text that is not the file's."""
        text = re.sub(r"(?m)^(converted: .{16}).*$", lambda m: m[1] + number, read(path), count=1)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text + "STALE\n")

    def current(path):
        return bool(re.search(r"(?m)^converted: .{16} \(converter \d+\)$", read(path))) and "STALE" not in read(path)

    aged = os.path.join(project, "aged.docx")
    docx(aged, "Total 8450")
    moved = os.path.join(project, "aged elsewhere.docx")
    shutil.copy(aged, moved)
    md = run(aged)[1].strip()
    run(moved)
    check("a new copy names its converter", current(md), read(md))
    for label, number in (("no number", ""), ("a lower number", " (converter 0)")):
        age(md, number)
        rc, out, err = run(aged)
        head = read(md).split("\n---\n")[0]
        check(f"copy with {label}: converted again under the same name", out.strip() == md and current(md)
              and aged in head and moved in head, out + err + read(md))
    age(md, " (converter 999)")
    run(aged)
    check("copy from a newer converter is left alone", "STALE" in read(md))
    age(md)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: run(aged), range(4)))
    check("four readers of an old copy at once: one new copy", current(md) and {r[1].strip() for r in results} == {md}, results)

    def plan(path):
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(SCRIPT), "pages.py"), "plan", path, "--out",
                            os.path.join(project, "work")], capture_output=True, env=env, cwd=project, timeout=200)
        return r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")

    log = plan(aged)
    check("a level: copy without an AI reading", "\nlevel: text" in read(md) and current(md), log + read(md))
    age(md)
    log = plan(aged)
    check("an old level: copy is not 'already in the cache'", "already in the cache" not in log
          and "\nlevel: text" in read(md) and current(md), log + read(md))
    age(md)
    run(aged)
    check("an old level: copy is converted again", current(md) and "\nlevel:" not in read(md), read(md))
    age(md)
    part = os.path.join(tmp, "aged-part.md")
    with open(part, "w", encoding="utf-8") as f:
        f.write("=== page 2 ===\nRead by a model.")
    rc, out, err = run("--store", aged, part)
    check("a store onto an old copy starts from a new conversion", rc == 0 and current(md) and "ai-reading:" in read(md),
          out + err + read(md))
    age(md)
    before = read(md)
    run(aged)
    check("an old copy with an AI reading is never touched", read(md) == before, read(md))

    bad = os.path.join(project, "unreadable.xlsx")
    with open(bad, "wb") as f:
        f.write(b"not a workbook")
    md = os.path.join(cache, f"unreadable-{hashlib.sha256(b'.xlsxnot a workbook').hexdigest()[:16]}.md")
    with open(md, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"source: {bad}\nconverted: 2026-01-01 00:00\n---\n\nwhat an earlier version read\n")
    before = read(md)
    rc, out, err = run(bad)
    check("converting again fails: the usual message, the old copy stays", rc != 0 and "conversion failed" in err
          and read(md) == before and not glob.glob(os.path.join(cache, "ai-doc2md-*.tmp")), out + err)

    both = os.path.join(project, "both.pdf")
    pdfn(both, ["", "", "", ""])
    run(both)

    def one(n):
        part = os.path.join(tmp, f"part{n}.md")
        with open(part, "w", encoding="utf-8") as f:
            f.write(f"=== page {n} ===\nWriter {n} was here.")
        return run("--store", both, part, f"model {n}")

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        results = list(pool.map(one, range(1, 5)))
    body = body_of(results[0][1].strip())[1]
    check("four stores at the same moment keep every page", all(r[0] == 0 for r in results)
          and all(f"Writer {n} was here." in body for n in range(1, 5)), str(results) + body)

    def field(y, name, value, more="", kind="Tx"):
        return f"/Subtype/Widget/FT/{kind}/T({name})/V{value}/Rect[300 {y} 500 {y + 18}]/DA(/Helv 12 Tf 0 g){more}"

    def filled(amount):
        path = os.path.join(project, f"form{amount}.pdf")
        pdfa(path, [("A loan application form with its labels and enough words to count", [
            field(700, "amount", f"({amount})", "/TU(Loan amount)"), field(680, "b", "(two\\nlines)"),
            field(660, "c", "(secretpw)", "/Ff 8192"), field(640, "d", "(31337)", "/F 2"), field(620, "empty", "()"),
            "/Subtype/Widget/FT/Btn/T(agree)/V/Yes/AS/Yes/Rect[300 600 314 614]%AP(4)",
            "/Subtype/Widget/FT/Btn/T(insured)/V/Off/AS/Off/Rect[300 580 314 594]%AP(4)",
            "/Subtype/Widget/FT/Btn/Ff 65536/T(send)/Rect[300 560 400 574]",
            field(540, "term", "(m36)", "/Ff 131072/Opt[[(m36)(36 months)]]", "Ch"),
            field(480, "fees", "(200)", "/Opt[(100)(200)]", "Ch"),
            "/Subtype/FreeText/Rect[40 420 400 440]/Contents(CORRECTED to 12000)/DA(/Helv 12 Tf 0 g)"]),
            ("The second page of the form, with more than enough words to count", [
                field(700, "f", "<FEFF178017811782>"), "/Subtype/Stamp/Rect[40 500 200 520]/Contents(Paid 555)"])])
        return path

    form = filled(48250)
    rc, out, err = run(form)
    head, body = body_of(out.strip()) if rc == 0 else ("", err)
    listed = [line for line in body.splitlines() if line.startswith("- page ")]
    check("form fields and notes listed after the text", listed == [
        "- page 1, Loan amount: 48250", "- page 1, b: two lines", "- page 1, agree: ticked",
        "- page 1, insured: not ticked", "- page 1, term: 36 months", "- page 1, fees: 200",
        "- page 1, note: CORRECTED to 12000", "- page 2, f: \u1780\u1781\u1782", "- page 2, note: Paid 555"]
          and "not in the page text:" in body and body.index("second page") < body.index("- page 1,"), body)
    check("password and hidden values left out", "secretpw" not in body and "31337" not in body, body)
    head, body = body_of(store(form, "=== page 2 ===\nSecond page read by a model.")[1].strip())
    check("a page taken from the PDF again keeps its own list", "- page 1, Loan amount: 48250" in body
          and "- page 2," not in body, body)
    pngs = []
    for amount in (48250, 11111):
        with open(run("--render", filled(amount), "1")[1].strip(), "rb") as f:
            pngs.append(f.read())
    check("--render draws form values", pngs[0] != pngs[1])

    pairs = os.path.join(project, "pairs.pdf")  # one field, two boxes: Yes and No
    pdfa(pairs, [("Are you married? Tick one of the two boxes, and leave the other empty", [
        f"/Subtype/Widget/FT/Btn/T(married)/V/No/AS/{state}/Rect[{x} 700 {x + 14} 714]/AP<</N<</{on} 3 0 R/Off 3 0 R>>>>"
        for x, on, state in ((100, "Yes", "Off"), (200, "No", "No"))])])
    body = body_of(run(pairs)[1].strip())[1]
    check("check boxes that share a name say which each one is",
          "- page 1, married (Yes): not ticked\n- page 1, married (No): ticked" in body, body)

    side = os.path.join(project, "side.pdf")
    sideways = ") Tj ET BT /F1 12 Tf 0 1 -1 0 300 200 Tm (Total 1500 USD Ref 20260412"
    pdfn(side, ["An ordinary page with enough words on it, 1,250,000 riel on 12/03/2026, item 4821.",
                "A page whose side column has enough words on it to count" + sideways])
    head, body = body_of(run(side)[1].strip())
    check("numbers lost by the conversion: said, and the page repeated as plain text", "todo:" not in head
          and "warning: numbers on page(s) 2 are damaged in the text; use the plain text of the page(s) at the end" in head
          and "Total 1500 USD Ref 20260412" in body.partition("Page 2 again as plain text")[2], head + body)
    head, body = body_of(store(side, "=== page 1 ===\nPage one read by a model.")[1].strip())
    check("after a store that page is PDFium's text and not called damaged", "warning: numbers" not in head
          and "Total 1500 USD Ref 20260412" in body and "again as plain text" not in body, head + body)
    bold = os.path.join(project, "bold.pdf")
    pdfn(bold, ["A page with a heading drawn twice to look bold, more than enough words) Tj ET "
                "BT /F1 11 Tf 40 700 Td (Total 48250) Tj ET BT /F1 11 Tf 40.3 700 Td (Total 48250"])
    head = body_of(run(bold)[1].strip())[0]
    check("text drawn twice for bold is not called damaged", "warning:" not in head, head)
    longside = os.path.join(project, "longside.pdf")
    pdfn(longside, ["A side column page with enough words on it to count" + sideways]
         + [f"Long document page {i} with more than enough words on it to count." for i in range(2, 103)])
    head, body = body_of(run(longside)[1].strip())
    check("damage found in a PDF over 100 pages", "warning: numbers on page(s) 1 are" in head
          and "Ref 20260412" in body.partition("Page 1 again as plain text")[2], head)
    head, body = body_of(store(longside, "=== page 2 ===\nRead by a model.")[1].strip())
    check("and its page is right after a store", "Ref 20260412" in body and "warning: numbers" not in head, head)
    run("--forget", longside)

    def pictured(text, boxes):
        """Text for pdfn() that also draws a picture in each (width, height, x, y)."""
        images = "".join(f"q {w} 0 0 {h} {x} {y} cm BI /W 1 /H 1 /CS /G /BPC 8 ID A EI Q " for w, h, x, y in boxes)
        return f"{text}) Tj ET {images}BT /F1 11 Tf 40 20 Td (7"

    strips = os.path.join(project, "strips.pdf")
    pdfn(strips, [pictured("Page 2", [(612, 198, 0, y) for y in (0, 198, 396, 594)]),
                  pictured("Four photographs and a report about them " * 8, [(280, 380, x, y) for x in (0, 300) for y in (0, 390)])])
    head = body_of(run(strips)[1].strip())[0]
    check("a scan cut into strips is noticed, a page of text and pictures is not",
          "warning: little text on scanned page(s) 1;" in head, head)
    check("the header says pictures and charts are not in the text", "pictures and charts are not in the extracted text" in head, head)

    rules(deny=["Read(**/*.pdf)"])
    check("--store respects Read deny rules", store(scan2, "=== page 1 ===\nx")[0] != 0)
    secret = os.path.join(outside, "secret.txt")
    with open(secret, "w", encoding="utf-8") as f:
        f.write("=== page 1 ===\nTOP SECRET")
    for kind in ("deny", "ask"):
        rules(**{kind: ["Read(**/secret.txt)"]})
        rc, out, err = run("--store", scan2, secret)
        check(f"--store: a text file under a Read {kind} rule is not copied into the cache",
              rc == 1 and "deny or ask rule covers the text file" in err
              and not any("TOP SECRET" in open(c, encoding="utf-8").read() for c in cached()), out + err)
    rules()
    rc, out, err = run("--store", scan2, secret)
    check("--store takes a text file from a folder outside the project", rc == 0, out + err)

    rc, out, err = run("--render", mixed, "1", "1100")
    png = out.strip()
    with open(png, "rb") as f:
        size = f.read(24)[16:]
    check("--render with a long edge", rc == 0 and max(int.from_bytes(size[:4], "big"), int.from_bytes(size[4:], "big")) == 1100, out + err)
    for path in (mixed, long_doc, scan2):
        run("--forget", path)
    check("--forget deletes stored readings", not glob.glob(os.path.join(cache, "mixed-*")) + glob.glob(os.path.join(cache, "khmer-*"))
          + glob.glob(os.path.join(cache, "scan2-*")))

# markitdown nowhere to be found: the hook stays quiet and installs nothing; the command line says what to do
if subprocess.run([sys.executable, "-I", "-c", "import markitdown"], capture_output=True).returncode:
    with tempfile.TemporaryDirectory(prefix="doc2md-bare-", ignore_cleanup_errors=True) as bare:
        nothing = dict(os.environ, **{v: bare for v in ("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA", "UV_TOOL_DIR",
                                                        "PIPX_HOME", "XDG_DATA_HOME", "CLAUDE_PROJECT_DIR")})
        nothing.pop("AI_DOC2MD_CACHE", None)
        doc = os.path.join(bare, "a.pdf")
        pdf(doc, "A page with more than enough words on it to count as real text.")
        read = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Read", "cwd": bare, "tool_input": {"file_path": doc}})
        r = subprocess.run([sys.executable, SCRIPT], input=read.encode(), capture_output=True, env=nothing, cwd=bare)
        check("no markitdown: hook says nothing", r.returncode == 0 and not r.stdout, r.stdout + r.stderr)
        r = subprocess.run([sys.executable, SCRIPT, doc], capture_output=True, env=nothing, cwd=bare)
        check("no markitdown: command line points to --setup", r.returncode and b"--setup" in r.stderr, r.stderr)
        check("no markitdown: nothing installed", not os.path.exists(os.path.join(bare, ".ai-doc2md", "venv")))

sys.path.insert(0, os.path.dirname(SCRIPT))
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("doc2md", SCRIPT)
doc2md = importlib.util.module_from_spec(spec)
spec.loader.exec_module(doc2md)
check("broken Khmer noticed", bool(doc2md.BROKEN_KHMER.search("ក ាំ")))
check("good Khmer accepted", not doc2md.BROKEN_KHMER.search("កម្ពុជាជាប្រទេសមួយ សេដ្ឋកិច្ច ខ្ញុំ ស្ត្រី"))
# pandas and magika's onnxruntime cost seconds, and no PDF, Word or PowerPoint conversion uses them
with tempfile.TemporaryDirectory(prefix="doc2md-light-", ignore_cleanup_errors=True) as tmp:
    python = doc2md.find_markitdown()[0]
    paged, word, out = (os.path.join(tmp, n) for n in ("paged.pdf", "repaired.docx", "out.md"))
    pdfn(paged, ["The first page, with words on it.", "The second page, with words on it."])
    docx(word, body="<w:p><w:r><w:t>One</w:t><w:cr/><w:t>two</w:t></w:r></w:p>")  # goes through repaired()
    slides = os.path.join(os.path.dirname(SCRIPT), "..", "..", "..", "benchmark", "documents", "harvest-briefing.pptx")

    def heavy(setup, *args):
        code = (f"import runpy, sys; d = runpy.run_path(sys.argv.pop(1)); {setup}d['main'](); "
                "print([n for n in ('pandas', 'onnxruntime') if sys.modules.get(n)])")
        r = subprocess.run([python, "-I", "-c", code, SCRIPT, *args], capture_output=True)
        return r.stdout.decode().split("\n")[-2].strip() if r.returncode == 0 else r.stderr

    for args in (("--child", paged, out), ("--child-pages", paged, "0"), ("--child", word, out),
                 *([("--child", slides, out)] if os.path.isfile(slides) else [])):  # installed copies have no benchmark/
        got = heavy("", *args)
        check(f"no pandas or onnxruntime: {args[0]} {os.path.basename(args[1])}", got == "[]", got)
    got = heavy("d['NEEDS'].update({'.docx': (), '': ('mammoth',)}); ", "--child", word, out)  # mammoth is skipped
    with open(out, encoding="utf-8") as f:
        check("a needed package left out: converted with the ordinary import", "pandas" in str(got) and "two" in f.read(), got)

doc2md.TIMEOUT = 0.01
try:
    doc2md.child("--child", "x.pdf", "x.md")
    check("conversion timeout", False)
except doc2md.Skip as e:
    check("conversion timeout", "took over" in str(e), e)

# B1: a file name that would run as code is not put into a command; control characters are refused
for name in ("q3$(touch X).pdf", "a`b.pdf", 'a"b.pdf', "a\u201db.pdf"):
    check(f"not quoted into a command: {name!a}", name not in doc2md.todo_line(name, [1]) + doc2md.quoted(name))
check("ordinary path still quoted", doc2md.quoted("C:\\a b\\c.pdf") == '"C:\\a b\\c.pdf"')
try:
    doc2md.resolve("a\nb.pdf", ".")
    check("control characters refused", False)
except doc2md.Skip as e:
    check("control characters refused", "control" in str(e), e)

# B4: --setup must not run venv or pip from the folder it was started in
ran_in, was = [], (os.getcwd(), subprocess.run)
with tempfile.TemporaryDirectory(prefix="doc2md-setup-", ignore_cleanup_errors=True) as data:
    doc2md.DATA, doc2md.PRIVATE = data, os.path.join(data, "venv")
    doc2md.find_markitdown = lambda: (None, "0.0.1")
    subprocess.run = lambda step, **_: ran_in.append(os.getcwd()) or subprocess.CompletedProcess(step, 1)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            doc2md.setup()
    except SystemExit:
        pass
    finally:
        subprocess.run = was[1]
        os.chdir(was[0])
    check("--setup runs in its own folder", ran_in and os.path.samefile(ran_in[0], data), ran_in)

# a Python that does not run (the Microsoft Store stubs in WindowsApps) is passed over
with tempfile.TemporaryDirectory(prefix="doc2md-stub-", ignore_cleanup_errors=True) as tmp:
    stubs = os.path.join(tmp, "WindowsApps")
    os.mkdir(stubs)

    def fake(folder, name, text):
        os.makedirs(os.path.join(tmp, folder), exist_ok=True)
        with open(os.path.join(tmp, folder, name), "w", newline="\n") as f:
            f.write(text)
        os.chmod(os.path.join(tmp, folder, name), 0o755)
        return os.path.join(tmp, folder)

    for name in ("python3", "python"):
        fake("WindowsApps", name, "#!/bin/sh\nexit 49\n")
        fake("WindowsApps", name + ".bat", "@exit /b 49\n")

    def python_for(path, setup=""):
        code = f"import runpy, sys; {setup}print(runpy.run_path(sys.argv[1])['PYTHON'])"
        r = subprocess.run([sys.executable, "-X", "utf8", "-c", code, SCRIPT], capture_output=True,
                           env=dict(os.environ, PATH=path), cwd=tmp)
        return r.stdout.decode().strip() or r.stderr.decode()

    out = python_for(stubs)
    check("stub python3 is not put into commands", out.strip('"') == sys.executable.replace("\\", "/"), out)
    out = python_for(stubs, "sys.executable = 'C:\\\\a b\\\\python.exe'; ")
    check("interpreter path with a space is quoted", out == '"C:/a b/python.exe"', out)
    out = python_for(stubs, "sys.executable = '/usr/bin/python3.13'; ")
    check("plain interpreter path is not quoted", out == "/usr/bin/python3.13", out)
    real = fake("real py", "python", "#!/bin/sh\necho later-python\n")
    fake("real py", "python.bat", "@echo later-python\n")
    out = python_for(real)
    check("a python that runs stays a bare name", out == "python", out)

    git = shutil.which("git")
    if os.name != "nt":
        sh = shutil.which("sh")
    else:  # Git Bash, not the WSL bash.exe in System32
        core = subprocess.run([git, "--exec-path"], capture_output=True, text=True).stdout.strip() if git else ""
        sh = os.path.join(core, "..", "..", "..", "bin", "bash.exe")
    if sh and os.path.isfile(sh):
        with open(os.path.join(os.path.dirname(SCRIPT), "..", "..", "..", "hooks", "hooks.json")) as f:
            hooks = json.load(f)["hooks"]
        nothing = os.path.join(tmp, "empty")
        os.mkdir(nothing)
        for label, path in (("only a stub", stubs), ("no python", nothing)):
            pre, post = (subprocess.run([sh, "-c", hooks[event][0]["hooks"][0]["command"]], input=b"{}",
                                        capture_output=True, env=dict(os.environ, PATH=path), cwd=tmp)
                         for event in ("PreToolUse", "PostToolBatch"))
            try:
                out = json.loads(pre.stdout)
                agent = out["hookSpecificOutput"]
                asks = (agent["hookEventName"] == "PreToolUse" and "permissionDecision" not in agent
                        and "Ask the user once" in agent["additionalContext"] and "not found" in out["systemMessage"])
            except (ValueError, KeyError):
                asks = False
            check(f"{label}: agent told to ask first, as JSON", pre.returncode == 0 and asks, pre.stdout + pre.stderr)
            check(f"{label}: PostToolBatch silent", post.returncode == 0 and not post.stdout, post.stdout + post.stderr)
        third = fake("third", "python3", "#!/bin/sh\necho third-python3\n")
        store = fake(os.path.join("store", "WindowsApps"), "python", '#!/bin/sh\n[ "$1" = -V ] || echo store-python\n')
        os.makedirs(os.path.join(tmp, "dirs", "python"))
        for label, folders, marker in (("a later python is found behind a stub", [stubs, "", real], b"later-python"),
                                       ("python3 anywhere comes before python", [real, third], b"third-python3"),
                                       ("a Store Python that runs is used", [store, real], b"store-python"),
                                       ("a folder named python is not taken", [os.path.join(tmp, "dirs"), real], b"later-python")):
            for event in ("PreToolUse", "PostToolBatch"):
                r = subprocess.run([sh, "-c", hooks[event][0]["hooks"][0]["command"]], input=b"{}", capture_output=True,
                                   env=dict(os.environ, PATH=os.pathsep.join(folders)), cwd=tmp)
                check(f"{label}: {event}", r.returncode == 0 and r.stdout.strip() == marker, r.stdout + r.stderr)

print("FAILED:", failed) if failed else print("all passed")
sys.exit(bool(failed))
