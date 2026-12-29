"""Run: py -3 test_pages.py   (needs the markitdown uv tool; throwaway home, never the real cache; no Office, no Claude)"""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import zipfile

# a throwaway home hides a uv or pipx install under the real one, so point at the real tool folders
REAL = os.path.expanduser("~")
tool_dirs = {}
for var, sub in (("UV_TOOL_DIR", (".local", "share", "uv", "tools")), ("APPDATA", ("AppData", "Roaming"))):
    tool_dirs[var] = os.environ.get(var) or os.path.join(REAL, *sub)

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "ai-doc2md", "scripts", "pages.py")
failed = 0
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def check(name, ok, info=""):
    global failed
    failed += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(info)[:600])


def pdf(path, pages):
    """One PDF page per string; an empty string is a page with no text (a "scan")."""
    n = len(pages)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(n))
    objs = ["<</Type/Catalog/Pages 2 0 R>>", f"<</Type/Pages/Count {n}/Kids[{kids}]>>",
            "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    for i, text in enumerate(pages):
        body = f"BT /F1 11 Tf 40 750 Td ({text}) Tj ET" if text else ""
        objs.append(f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Resources<</Font<</F1 3 0 R>>>>/Contents {5 + 2 * i} 0 R>>")
        objs.append(f"<</Length {len(body)}>>\nstream\n{body}\nendstream")
    out, offs = "%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010} 00000 n \n" for o in offs)
    out += f"trailer\n<</Size {len(objs) + 1}/Root 1 0 R>>\nstartxref\n{xref}\n%%EOF\n"
    with open(path, "w", newline="") as f:
        f.write(out)


with tempfile.TemporaryDirectory(prefix="pages-test-", ignore_cleanup_errors=True) as tmp:
    tmp = os.path.realpath(tmp)
    home, project, out = (os.path.join(tmp, n) for n in ("home", "project", "out"))
    for folder in (home, project):
        os.makedirs(os.path.join(folder, ".claude"), exist_ok=True)
    cache = os.path.join(home, ".ai-doc2md", "cache")
    env = dict(os.environ, USERPROFILE=home, HOME=home, CLAUDE_PROJECT_DIR=project, **tool_dirs)
    env.pop("CLAUDE_CONFIG_DIR", None)
    env.pop("AI_DOC2MD_CACHE", None)

    def run(command, path, *more):
        r = subprocess.run([sys.executable, SCRIPT, command, path, *more, *(["--out", out] if command != "here" else [])],
                           capture_output=True, env=env, cwd=project, timeout=700)
        return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")

    def read(path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def state():
        return json.loads(read(glob.glob(os.path.join(out, "*.plan.json"))[0]))

    def answer(part, text="Recovered words {n} [?]"):
        with open(part["output"], "w", encoding="utf-8") as f:
            f.write("".join(f"<!-- page {n} -->\n{text.format(n=n)}\n\n" for n in part["pages"]))

    plain = os.path.join(project, "plain.pdf")
    pdf(plain, ["An ordinary page with more than enough words on it, invoice 4821 of 12/03/2026."])
    rc, log = run("plan", plain)
    check("clean PDF: joined by the script, no sub-agent", rc == 0 and "no page needs reading" in log and "DONE " in log, log)
    md = log.split("DONE ")[1].splitlines()[0]
    text = read(md)
    check("level, marker and content", "level: text" in text and "<!-- page 1: extracted -->" in text and "4821" in text, text)
    check("second run is a cache hit", "already in the cache" in run("plan", plain)[1])

    mixed = os.path.join(project, "mixed.pdf")
    pdf(mixed, ["Page one has plenty of ordinary words, total 77 units.", "", "Page three also has plenty of words, 88 units."])
    rc, log = run("plan", mixed)
    check("only the empty page is a work page", "part 1: pages 2" in log and state()["work"] == [2], log)
    check("page image and input written", glob.glob(os.path.join(cache, "mixed-*.p2.png")) and state()["parts"][0]["input"], log)
    rc, log = run("join", mixed)
    check("missing part: reported, nothing written", rc and "FAILED part 1: page(s) 2" in log
          and not glob.glob(os.path.join(cache, "mixed-*[0-9a-f].md")), log)
    part = state()["parts"][0]
    with open(part["output"], "w", encoding="utf-8") as f:
        f.write("<!-- page 2 -->\nfirst half\n\n<!-- page 2 -->\nsecond half\n")
    rc, log = run("join", mixed)
    check("a page written twice fails the part", rc and "FAILED part 1: page(s) 2 more than once" in log
          and not glob.glob(os.path.join(cache, "mixed-*[0-9a-f].md")), log)
    answer(state()["parts"][0])
    rc, log = run("join", mixed)
    text = read(log.split("DONE ")[1].splitlines()[0])
    check("join keeps order", rc == 0 and text.index("77 units") < text.index("Recovered words 2") < text.index("88 units"), log)
    check("[?] counted and recorded", "[?] marks: 1" in log and "marked [?]" in text and "page(s) 2 of 3" in text, log)
    check("a page without extracted text: numbers not called checked", "numbers missing: none; not compared on page(s) 2" in log, log)
    check("parts, inputs and plan removed", not glob.glob(os.path.join(out, "*")) and not glob.glob(os.path.join(cache, "*.in*.txt")))

    rc, log = run("plan", mixed, "--level", "full")
    check("upgrade text to full: every page is work", state()["work"] == [1, 2, 3], log)
    check("upgrade gets the earlier text", "text from an earlier reading by an AI model\nRecovered words 2" in read(state()["parts"][0]["input"]))
    answer(state()["parts"][0], "page {n} with the number dropped")
    rc, log = run("join", mixed)
    check("missing numbers reported", "page 1: 77" in log and "page 3: 88" in log and "level: full" in log, log)
    check("full satisfies a later text request", "level: full (already in the cache)" in run("plan", mixed)[1])

    some = os.path.join(project, "some.pdf")
    pdf(some, ["", "", ""])
    rc, log = run("plan", some, "--pages", "2")
    check("--pages picks the work pages", state()["work"] == [2], log)
    answer(state()["parts"][0])
    rc, log = run("join", some)
    text = read(log.split("DONE ")[1].splitlines()[0])
    check("part of a file: no level, the rest listed", "level: partial" in log and not re.search("^level:", text, re.M)
          and "todo: page(s) 1, 3 " in text, log + text)
    rc, log = run("plan", some)
    check("the next run takes only what is left", state()["work"] == [1, 3], log)
    answer(state()["parts"][0])
    rc, log = run("join", some)
    text = read(log.split("DONE ")[1].splitlines()[0])
    check("earlier page kept, copy now complete", "level: text" in text and all(f"Recovered words {n}" in text for n in (1, 2, 3)), text)

    long = os.path.join(project, "long.pdf")
    pdf(long, [f"Page {i} carries plenty of ordinary words for the test." for i in range(1, 32)])
    rc, log = run("plan", long, "--level", "full")
    check("over 30 pages in full: ask first", "ASK 31 pages in 4 parts" in log and not glob.glob(os.path.join(cache, "long-*.png")), log)
    rc, log = run("plan", long, "--level", "full", "--yes")
    check("after yes: four parts", "part 4: pages 31" in log, log)
    parts = state()["parts"]
    for part in parts[:-1]:
        answer(part, "Page {n} carries words.")
    rc, log = run("join", long)
    check("one failed part of four: named", rc and "FAILED part 4: page(s) 31" in log and "part 1" not in log, log)
    answer(parts[-1], "Page {n} carries words.")
    rc, log = run("join", long)
    check("31 pages all present", "pages: 31, all present" in log, log)
    run("plan", long, "--level", "full", "--pages", "all", "--yes")
    for part in state()["parts"]:
        answer(part, "every number dropped")
    rc, log = run("join", long)
    head = read(log.split("DONE ")[1].splitlines()[0]).split("\n---\n")[0]
    check("the header says how many pages with lost numbers it leaves out", "page 31: 31" in log
          and "page 20: 20; and 11 more page(s)\n" in head, head)

    def saved_during(where, command, path):
        """pages.py with the document saved again just as doc2md's `where` is called."""
        code = ("import sys; sys.path.insert(0, sys.argv.pop(1)); import pages\n"
                "where, target = sys.argv.pop(1), sys.argv[2]; real = getattr(pages.d, where)\n"
                "def save(*a, **k):\n"
                "    open(target, 'ab').write(b'% saved again\\n')\n"
                "    return real(*a, **k)\n"
                "setattr(pages.d, where, save); pages.main()")
        r = subprocess.run([sys.executable, "-c", code, os.path.dirname(SCRIPT), where, command, path, "--out", out],
                           capture_output=True, env=env, cwd=project, timeout=200)
        return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")

    def copies():
        return glob.glob(os.path.join(cache, "saved-*[0-9a-f].md"))

    saved = os.path.join(project, "saved.pdf")
    pdf(saved, [""])
    rc, log = saved_during("child", "plan", saved)
    check("saved while planning: refused, no plan", rc == 1 and "changed during conversion" in log
          and not glob.glob(os.path.join(out, "saved-*")), log + str(os.listdir(out)))
    pdf(saved, [""])
    run("plan", saved)
    answer(state()["parts"][0])
    rc, log = saved_during("store", "join", saved)
    check("saved while joining: the pages are not put into another version's copy", rc == 1
          and "changed during conversion" in log and not any("Recovered" in read(c) for c in copies()), log)
    for leftover in glob.glob(os.path.join(out, "*")):
        os.remove(leftover)

    side = os.path.join(project, "side.pdf")
    pdf(side, ["A page whose side column has enough words on it to count) Tj ET "
               "BT /F1 12 Tf 0 1 -1 0 300 200 Tm (Total 1500 USD Ref 20260412"])
    rc, log = run("plan", side)
    text = read(log.split("DONE ")[1].splitlines()[0]) if rc == 0 else log
    check("damaged numbers need no AI: plan takes PDFium's text", "no page needs reading" in log
          and "Ref 20260412" in text and "warning: numbers" not in text, log + text)
    rc, log = run("plan", side, "--level", "full")
    answer(state()["parts"][0], "Total 1500 USD")
    rc, log = run("join", side)
    check("the number check compares with PDFium's text", "numbers missing: page 1: 20260412" in log, log)

    strips = os.path.join(project, "strips.pdf")
    pieces = "".join(f"q 612 0 0 198 0 {y} cm BI /W 1 /H 1 /CS /G /BPC 8 ID A EI Q " for y in (0, 198, 396, 594))
    pdf(strips, [f"Page 2) Tj ET {pieces}BT /F1 11 Tf 40 20 Td (7"])
    rc, log = run("plan", strips)
    check("a scan in strips is read from its image, and its strips are not pictures", "no text: 1" in log
          and "pictures:" not in log and state()["pictures"] == [0], log)
    answer(state()["parts"][0])
    run("join", strips)

    photo = "q 612 0 0 {} 0 {} cm BI /W 1 /H 1 /CS /G /BPC 8 ID A EI Q "
    album = os.path.join(project, "album.pdf")  # two photos under a long text; a whole-page scan with a thin band
    pdf(album, [f"{'A caption with many words about the photographs. ' * 5}) Tj ET "
                f"{photo.format(378, 414)}{photo.format(378, 0)}BT /F1 11 Tf 40 397 Td (End",
                f"Page 2) Tj ET {photo.format(792, 0)}{photo.format(4, 780)}BT /F1 11 Tf 40 20 Td (7"])
    run("plan", album)
    check("photos on a page with text stay pictures; a band on a scan is not minus one", state()["pictures"] == [2, 0],
          state()["pictures"])
    answer(state()["parts"][0])
    run("join", album)

    def form_pdf(path, value):
        """A scanned page with one filled text field, whose name and tooltip hold digits."""
        scan = photo.format(792, 0)
        objs = ["<</Type/Catalog/Pages 2 0 R/AcroForm<</Fields[5 0 R]>>>>", "<</Type/Pages/Count 1/Kids[3 0 R]>>",
                "<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Annots[5 0 R]>>",
                f"<</Length {len(scan)}>>\nstream\n{scan}\nendstream",
                "<</Type/Annot/Subtype/Widget/FT/Tx/Rect[100 100 300 120]/F 4/T(topmostSubform[0].f1_01[0])"
                f"/TU(Box 17: wages)/V({value})>>"]
        out, offs = "%PDF-1.7\n", []
        for i, o in enumerate(objs, 1):
            offs.append(len(out))
            out += f"{i} 0 obj\n{o}\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010} 00000 n \n" for o in offs)
        out += f"trailer\n<</Size {len(objs) + 1}/Root 1 0 R>>\nstartxref\n{xref}\n%%EOF\n"
        with open(path, "w", newline="") as f:
            f.write(out)

    wages = os.path.join(project, "wages.pdf")
    form_pdf(wages, "5000")
    run("plan", wages)
    answer(state()["parts"][0], "Wages: 5000")
    log = run("join", wages)[1]
    check("a scan with a filled field: not compared, and no digits of the script's list or field names reported",
          "numbers missing: none; not compared on page(s) 1" in log, log)
    form_pdf(wages, "6100")
    run("plan", wages)
    answer(state()["parts"][0], "Wages")
    log = run("join", wages)[1]
    check("a field value the reading lost is still reported", "numbers missing: page 1: 6100;" in log, log)

    form_pdf(wages, "7200")
    run("plan", wages)
    answer(state()["parts"][0], "Wages: 7200")
    plan_file = glob.glob(os.path.join(out, "wages-*.plan.json"))[0]
    for number in (None, 0):
        changed = {k: v for k, v in dict(state(), converter=number).items() if v is not None}
        with open(plan_file, "w", encoding="utf-8") as f:
            json.dump(changed, f)
        rc, log = run("join", wages)
        check(f"a plan of another version ({number}) is not joined", rc == 1 and "run plan again" in log, log)
    run("plan", wages)
    answer(state()["parts"][0], "Wages: 7200")
    check("planned again, it joins", run("join", wages)[0] == 0)

    target = os.path.join(project, "plain.md")
    check("here copies beside the source", run("here", plain)[0] == 0 and read(target).split("\n---\n")[1] == read(md).split("\n---\n")[1])
    head = read(target).split("\n---\n")[0]
    check("here copy: no paths of this computer", "source: plain.pdf" in head and os.path.basename(tmp) not in head
          and "scripts/" not in head, head)
    with open(target, "w") as f:
        f.write("mine")
    rc, log = run("here", plain)
    check("here never overwrites unasked", rc and "already exists" in log and read(target) == "mine", log)
    check("here --overwrite replaces", run("here", plain, "--overwrite")[0] == 0 and read(target) != "mine")

    with open(os.path.join(home, ".claude", "settings.json"), "w") as f:
        json.dump({"permissions": {"deny": ["Read(**/plain.pdf)"]}}, f)
    check("Read deny rule respected", "deny or ask rule" in run("plan", plain)[1])
    check("URL refused", "not a local file" in run("plan", "https://example.com/a.pdf")[1])

    linked = os.path.join(project, "linked.docx")
    with zipfile.ZipFile(linked, "w") as z:
        z.writestr("word/_rels/settings.xml.rels", '<Relationships><Relationship Id="r1" Type="x/attachedTemplate" '
                   'Target="http://example.invalid/t.dotm" TargetMode="External"/></Relationships>')
    with zipfile.ZipFile(linked, "a") as z:
        w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" '
                   'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", f'<w:document xmlns:w="{w}"><w:body><w:p><w:r><w:t>Linked file says 55</w:t></w:r></w:p></w:body></w:document>')
    rc, log = run("plan", linked, "--level", "full")
    check("no page view: says so and goes on with the text", rc == 0 and "note: no page view" in log and "level: text" in log, log)

    sys.path.insert(0, os.path.dirname(SCRIPT))
    import pages  # noqa: E402

    check("outside links are found", pages.external_links(linked))
    chunk = os.path.join(project, "chunk.docx")
    found = []
    for name, data in (("word/_rels/document.xml.rels", '<Relationships><Relationship Id="h" Type="x/aFChunk" Target="c.html"/></Relationships>'),
                       ("word/body.bin", f'<w:document xmlns:w="{w}"><w:body><w:altChunk/></w:body></w:document>'.encode("utf-16")),
                       ("word/document.xml", f'<w:document xmlns:w="{w}"/>')):
        with zipfile.ZipFile(chunk, "w") as z:
            z.writestr("[Content_Types].xml", "<Types/>")
            z.writestr(name, data)
        found.append(pages.external_links(chunk))
    check("altChunk is not opened in Office (relationship or element); a plain file is", found == [True, True, False], found)
    odf = os.path.join(project, "odf.docx")  # OpenDocument has no .rels to declare its outside picture
    with zipfile.ZipFile(odf, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.text")
        z.writestr("content.xml", '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
                   'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" xmlns:xlink="http://www.w3.org/1999/xlink">'
                   '<draw:image xlink:href="http://example.invalid/x.png"/></office:document-content>')
        z.writestr("META-INF/manifest.xml", "<manifest/>")
    found = [pages.external_links(odf)]
    with zipfile.ZipFile(odf, "a") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
    found.append(pages.external_links(odf))
    with zipfile.ZipFile(odf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("/Meta-Inf\\Manifest.xml", "<manifest/>")
    found.append(pages.external_links(odf))
    check("an OpenDocument package named .docx is not opened in Office, also with OOXML parts", found == [True] * 3, found)
    docs = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(SCRIPT)))), "benchmark", "documents")
    if os.path.isdir(docs):  # not part of an installed copy
        found = [pages.external_links(os.path.join(docs, f)) for f in ("handbook-update.docx", "harvest-briefing.pptx")]
        check("real .docx and .pptx files are still opened", found == [False, False], found)
    with open(os.path.join(os.path.dirname(os.path.dirname(SCRIPT)), "SKILL.md"), encoding="utf-8") as f:
        rule = next(line for line in f if line.startswith("- Khmer:"))
    check("prompt: nothing is added to the Khmer line", "Arabic digits go in the English only" in rule
          and "The Khmer line stays exactly as written in the image: never add Arabic digits" in rule
          and "After Khmer digits" not in rule, rule)
    check("numbers: Khmer digits and thousands commas", pages.numbers("១៥ មេសា 1,100") == {"15", "1100"})
    check("numbers: only a thousands form loses its commas",
          pages.numbers("0,125 mg, 12,345.67 and ១,២៣៤,៥៦៧") == {"0", "125", "12345.67", "1234567"}
          and pages.numbers("5,100,2000 05,100 1234,567") == {"5", "100", "2000", "05", "1234", "567"}
          and pages.numbers("lots 5,100,200.") == {"5100200"} and pages.numbers("0,125 mg") - pages.numbers("0125 mg"),
          [pages.numbers(t) for t in ("0,125 mg, 12,345.67", "5,100,2000 05,100 1234,567")])

    os.remove(os.path.join(home, ".claude", "settings.json"))
    def doc2md(*args):
        subprocess.run([sys.executable, os.path.join(os.path.dirname(SCRIPT), "doc2md.py"), *args],
                       capture_output=True, env=env, cwd=project, timeout=200, check=True)

    def copy_of(stem):
        return glob.glob(os.path.join(cache, stem + "-*[0-9a-f].md"))[0]

    def age(path):
        os.utime(path, (time.time() - 31 * 86400,) * 2)

    def read_pages(path, *more, text="Recovered words {n}"):
        """plan, answer every part, join"""
        rc, log = run("plan", path, *more)
        if rc:
            return rc, log
        for part in state()["parts"]:
            answer(part, text)
        return run("join", path)

    old = os.path.join(project, "old.pdf")
    pdf(old, ["", "An ordinary page with more than enough words on it to count as real text here.", ""])
    read_pages(old, "--pages", "1", text="Dear reading {n}")
    age(copy_of("old"))
    run("plan", old)
    fresh = os.path.getmtime(copy_of("old")) > time.time() - 3600
    age(copy_of("old"))
    answer(state()["parts"][0])
    run("join", old)
    check("join keeps the reading in a 31-day-old copy", fresh and "Dear reading 1" in read(copy_of("old"))
          and "level: text" in read(copy_of("old")), read(copy_of("old")))
    age(copy_of("old"))
    doc2md(old)
    check("a 31-day-old copy asked for is not purged", "Dear reading 1" in read(copy_of("old")), read(copy_of("old")))
    check("no-text warning gone once those pages are read", "warning: no text" not in read(copy_of("old")), read(copy_of("old")))

    def paragraphs(path, texts):
        with zipfile.ZipFile(linked) as source, zipfile.ZipFile(path, "w") as z:
            for name in ("[Content_Types].xml", "_rels/.rels"):
                z.writestr(name, source.read(name))
            body = "".join(f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>" for t in texts)
            z.writestr("word/document.xml", f'<w:document xmlns:w="{w}"><w:body>{body}</w:body></w:document>')

    blocks = os.path.join(project, "blocks.docx")
    paragraphs(blocks, ["word " * 700] * 3)
    read_pages(blocks, "--pages", "1-3", text="First reading {n}")
    rc, log = read_pages(blocks, "--pages", "2", text="Second reading {n}")
    text = read(copy_of("blocks"))
    check("Office --pages keeps the other blocks", rc == 0 and text.count(": AI -->") == 3 and "Second reading 2" in text
          and "First reading 1" in text and "First reading 3" in text and "First reading 2" not in text, log + text)
    changed = text.replace("from the extracted text", "from page images")
    with open(copy_of("blocks"), "w", encoding="utf-8") as f:
        f.write(changed)
    rc, log = run("plan", blocks, "--pages", "2")
    check("Office: a part numbered differently is not merged", rc and "numbered differently" in log
          and read(copy_of("blocks")) == changed, log)

    for leftover in glob.glob(os.path.join(out, "*")):
        os.remove(leftover)
    khmer = os.path.join(project, "khmer.docx")
    paragraphs(khmer, ["ព្រះរាជាណាចក្រកម្ពុជា " * 180] * 3)
    rc, log = read_pages(khmer, "--pages", "2", text="English of block {n}")
    head = read(copy_of("khmer")).split("\n---\n")[0]
    check("partly translated Khmer .docx keeps its todo line", rc == 0 and "\ntodo: Khmer file not in English yet" in head
          and "\nlevel:" not in head, log + head)
    rc, log = run("plan", khmer)
    left = state()["work"]
    for part in state()["parts"]:
        answer(part, "English of block {n}")
    run("join", khmer)
    head = read(copy_of("khmer")).split("\n---\n")[0]
    check("the rest read: todo gone, copy complete", left == [1, 3] and "todo:" not in head and "\nlevel: text" in head,
          str(left) + head)

    whole = os.path.join(project, "whole.docx")
    paragraphs(whole, ["ព្រះរាជាណាចក្រកម្ពុជា " * 180] * 3)
    english = os.path.join(tmp, "english.md")
    with open(english, "w", encoding="utf-8") as f:
        f.write("The whole file in English.")
    doc2md("--store", whole, english)
    rc, log = run("plan", whole)
    check("a whole Office text stored by hand is not planned again", rc == 0 and "already in the cache" in log, log)
    stored = read(copy_of("whole"))
    rc, log = run("plan", whole, "--pages", "1")
    check("planning block 1 of a whole translation: refused before any sub-agent", rc and "in one piece" in log
          and read(copy_of("whole")) == stored and not glob.glob(os.path.join(out, "whole-*")), log)
    rc, log = read_pages(whole, "--pages", "2", text="Block {n} read alone")
    text = read(copy_of("whole"))
    check("another block is added beside the whole translation", rc == 0 and "The whole file in English." in text
          and "Block 2 read alone" in text and "in one piece" in text, log + text)
    rc, log = read_pages(whole, "--pages", "all", text="Block {n} of all")
    text = read(copy_of("whole"))
    check("reading every block replaces it", rc == 0 and "in English." not in text and "Block 1 of all" in text
          and "in one piece" not in text, log + text)

    single = os.path.join(project, "single.docx")
    paragraphs(single, ["ព្រះរាជាណាចក្រកម្ពុជា " * 3])
    read_pages(single, text="First reading {n}")
    rc, log = read_pages(single, "--pages", "1", text="Second reading {n}")
    check("one-block document: block 1 can be read again", rc == 0 and "Second reading 1" in read(copy_of("single")), log)
    again = os.path.join(tmp, "again.md")
    with open(again, "w", encoding="utf-8") as f:
        f.write("=== page 1 ===\nThird reading.")
    doc2md("--store", single, again)
    check("and stored again by hand", "Third reading." in read(copy_of("single")))

    picture = os.path.join(project, "picture.docx")
    paragraphs(picture, ["replaced below"])
    code = ("import sys; sys.path.insert(0, sys.argv.pop(1)); import pages\n"
            "pages.office_text = lambda *a: '<!-- Slide number: 1 -->\\n![Picture 1](Picture1.jpg)'; pages.main()")
    for command, more in (("plan", ["--pages", "1"]), ("join", [])):
        if command == "join":
            answer(state()["parts"][0])
        r = subprocess.run([sys.executable, "-c", code, os.path.dirname(SCRIPT), command, picture, *more, "--out", out],
                           capture_output=True, env=env, cwd=project, timeout=200)
    log = r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")
    check("an Office page that is only a picture: numbers not called checked",
          "numbers missing: none; not compared on page(s) 1" in log, log)

    pending = os.path.join(project, "pending.pdf")
    pdf(pending, [""])
    run("plan", pending)
    answer(state()["parts"][0])
    doc2md("--forget", pending)
    check("--forget removes the plan and parts in --out", not glob.glob(os.path.join(out, "pending-*")), os.listdir(out))

    def working(stem):
        return sorted(glob.glob(os.path.join(out, stem + "-*")) + glob.glob(os.path.join(cache, stem + "-*")))

    gone, kept, older = (os.path.join(project, n + ".pdf") for n in ("goné", "kept", "older"))
    for i, path in enumerate((gone, kept, older)):
        pdf(path, ["", f"Source number {i}, with enough words on the page to count."])
        run("plan", path)
        stem = os.path.basename(path)[:-4]
        answer(json.loads(read(glob.glob(os.path.join(out, stem + "-*.plan.json"))[0]))["parts"][0])
    for stem in ("goné", "kept"):  # the Office text a killed `pages` run leaves in --out
        name = glob.glob(os.path.join(out, stem + "-*.plan.json"))[0].removesuffix(".plan.json")
        with open(name + ".office-1234.md", "w", encoding="utf-8") as f:
            f.write("document text")
    others = working("kept")
    os.remove(gone)
    doc2md("--forget", gone)
    check("--forget after the source is gone removes the plan's files", not working("goné"), working("goné"))
    check("another document's files in the same --out folder stay", others and working("kept") == others, working("kept"))
    record = glob.glob(os.path.join(cache, "older-*.plan.txt"))[0]
    folders = [line for line in read(record).splitlines() if not line.startswith("source: ")]
    with open(record, "w", encoding="utf-8") as f:  # as the previous version wrote it
        f.write("".join(line + "\n" for line in folders))
    doc2md("--forget", older)
    check("a plan record without a source line still works", not working("older"), working("older"))

print("FAILED:", failed) if failed else print("all passed")
sys.exit(bool(failed))
