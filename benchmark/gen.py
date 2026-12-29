"""Generate the synthetic documents and their ground truth.

    python gen.py OUTDIR

Writes OUTDIR/docs (the documents), OUTDIR/pages (page PNGs, what the "AI alone" condition sees) and
OUTDIR/truth (ground truth). Needs Windows with Microsoft Edge, Word and PowerPoint, plus
matplotlib, pillow, pypdfium2, python-docx, python-pptx. All English text is original; organisations,
places and people are invented. Khmer text: data/khmer.json (km.wikipedia, CC BY-SA 4.0).
"""
import io
import json
import os
import pathlib
import random
import subprocess
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pypdfium2
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
OUT = pathlib.Path(sys.argv[1]).resolve()
DOCS, PAGES, TRUTH, BUILD = (OUT / n for n in ("docs", "pages", "truth", "build"))
for d in (DOCS, PAGES, TRUTH, BUILD):
    d.mkdir(parents=True, exist_ok=True)
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
rng = random.Random(20261228)
MONTHS = "January February March April May June July August September October November December".split()


def num(lo, hi):
    return f"{rng.randint(lo, hi):,}"


def dec(lo, hi, places=1):
    return f"{rng.uniform(lo, hi):.{places}f}"


def date(year=2025):
    return f"{rng.randint(1, 28)} {rng.choice(MONTHS)} {year}"


def code(prefix):
    return f"{prefix}-{rng.randint(1000, 9999)}"


def truth(ident, kind, file, **kw):
    base = {"id": ident, "type": kind, "file": file, "khmer": False, "segments": [], "tables": [],
            "charts": [], "extra_visible": "", "facts": []}
    base.update(kw)
    (TRUTH / f"{ident}.json").write_text(json.dumps(base, ensure_ascii=False, indent=1), encoding="utf-8")


# ------------------------------------------------------------------ HTML -> PDF
CSS = """<meta charset="utf-8"><style>
@page{size:A4;margin:0} body{margin:0;font-family:Cambria,serif;font-size:11.5pt;line-height:1.4}
.page{width:210mm;height:296mm;padding:18mm;box-sizing:border-box;overflow:hidden;page-break-after:always}
h1{font-size:18pt;margin:0 0 8px} h2{font-size:13pt;margin:12px 0 6px} p{margin:0 0 9px;text-align:left}
table{border-collapse:collapse;margin:8px 0 14px;font-size:10pt;font-family:Calibri,sans-serif}
th,td{border:1px solid #444;padding:3px 7px} img{display:block;margin:8px auto;max-width:100%}
.cols{column-count:2;column-gap:9mm;font-size:10.5pt}
math{font-size:12pt} .eq{margin:8px 0;text-align:center}
</style>"""


def html_pdf(name, pages, dest=None):
    html = BUILD / f"{name}.html"
    html.write_text(CSS + "".join(f'<div class="page">{p}</div>' for p in pages), encoding="utf-8")
    dest = dest or DOCS / f"{name}.pdf"
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={BUILD / 'edge'}",
                    "--no-pdf-header-footer", f"--print-to-pdf={dest}", html.as_uri()],
                   timeout=120, check=True, capture_output=True)
    with pypdfium2.PdfDocument(dest) as doc:
        assert len(doc) == len(pages), f"{name}: {len(doc)} PDF pages, expected {len(pages)}"
    return dest


class Flow:
    """HTML of one document plus the reading-order segments it contains."""

    def __init__(self):
        self.seg, self.tables = [], []

    def h1(self, t):
        self.seg.append(t)
        return f"<h1>{t}</h1>"

    def h2(self, t):
        self.seg.append(t)
        return f"<h2>{t}</h2>"

    def p(self, t):
        t = " ".join(t.split())
        self.seg.append(t)
        return f"<p>{t}</p>"

    def table(self, rows):
        self.tables.append(rows)
        head = "".join(f"<th>{c}</th>" for c in rows[0])
        body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows[1:])
        return f"<table><tr>{head}</tr>{body}</table>"


# ------------------------------------------------------------------ pictures
def save_fig(fig, name):
    path = BUILD / f"{name}.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def img(path, width="165mm"):
    return f'<img src="{path.as_uri()}" style="width:{width}">'


def bar_labelled(name, title, cats, values, ylabel):
    fig, ax = plt.subplots(figsize=(7, 3.6), layout="constrained")
    bars = ax.bar(cats, values, color="#4472a8")
    ax.bar_label(bars)
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.set_ylim(0, max(values) * 1.15)
    return save_fig(fig, name), {"name": title, "cats": cats, "series": [values], "tol": 0}


def bar_grouped(name, title, cats, series, names, top, ylabel):
    fig, ax = plt.subplots(figsize=(7, 3.4), layout="constrained")
    for i, (vals, label) in enumerate(zip(series, names)):
        ax.bar([x + (i - 0.5) * 0.38 for x in range(len(cats))], vals, 0.38, label=label)
    ax.set_xticks(range(len(cats)), cats)
    ax.set_ylim(0, top)
    ax.set_yticks(range(0, top + 1, top // 10))
    ax.grid(axis="y", alpha=0.3)
    ax.set_axisbelow(True)
    ax.legend()
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    return save_fig(fig, name), {"name": title, "cats": cats, "series": series, "tol": 0.03 * top, "top": top}


def line_chart(name, title, cats, values, top, ylabel):
    fig, ax = plt.subplots(figsize=(7, 3.4), layout="constrained")
    ax.plot(cats, values, marker="o", color="#a8443f")
    ax.set_ylim(0, top)
    ax.set_yticks(range(0, top + 1, top // 10))
    ax.grid(alpha=0.3)
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    return save_fig(fig, name), {"name": title, "cats": cats, "series": [values], "tol": 0.03 * top, "top": top}


def pie(name, title, cats, values):
    fig, ax = plt.subplots(figsize=(6, 3.6), layout="constrained")
    ax.pie(values, labels=cats, autopct="%d%%", startangle=90)
    ax.set_title(title)
    return save_fig(fig, name), {"name": title, "cats": cats, "series": [values], "tol": 0}


def font(size):
    return ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", size)


def arrow(d, a, b, colour="black"):
    import math
    d.line([a, b], fill=colour, width=4)
    t = math.atan2(b[1] - a[1], b[0] - a[0])
    for s in (2.6, -2.6):
        d.line([b, (b[0] + 18 * math.cos(t + s), b[1] + 18 * math.sin(t + s))], fill=colour, width=4)


def boxes(name, labels, back=None):
    im = Image.new("RGB", (1100, 300 if back else 180), "white")
    d = ImageDraw.Draw(im)
    w = 1100 // len(labels)
    for i, t in enumerate(labels):
        x = i * w + 25
        d.rectangle([x, 50, x + w - 70, 140], outline="black", width=4)
        d.text((x + (w - 70) / 2, 95), t, fill="black", font=font(26), anchor="mm")
        if i:
            arrow(d, (x - 45, 95), (x - 2, 95))
    if back:
        i, j, text = back
        xi, xj = i * w + 25 + (w - 70) // 2, j * w + 25 + (w - 70) // 2
        d.line([(xi, 140), (xi, 230), (xj, 230)], fill="#b00000", width=4)
        arrow(d, (xj, 230), (xj, 144), "#b00000")
        d.text(((xi + xj) / 2, 260), text, fill="#b00000", font=font(26), anchor="mm")
    path = BUILD / f"{name}.png"
    im.save(path)
    return path


def site_map(name):
    im = Image.new("RGB", (900, 560), "white")
    d = ImageDraw.Draw(im)
    d.rectangle([330, 40, 580, 140], fill="#3b6fd4")
    d.text((455, 160), "Reservoir", fill="black", font=font(24), anchor="mm")
    for k, (x, y) in enumerate(((100, 250), (190, 370), (110, 470)), 1):
        d.ellipse([x - 28, y - 28, x + 28, y + 28], fill="#2e9e4f")
        d.text((x, y + 45), f"Well {k}", fill="black", font=font(22), anchor="mm")
    d.polygon([(740, 390), (690, 480), (790, 480)], fill="#c0392b")
    d.text((740, 505), "Pump station", fill="black", font=font(24), anchor="mm")
    for x in range(590, 735, 26):
        t = (x - 590) / 145
        d.line([(x, 130 + 260 * t), (x + 14, 130 + 260 * (t + 14 / 145))], fill="black", width=5)
    path = BUILD / f"{name}.png"
    im.save(path)
    return path


# ------------------------------------------------------------------ 1. English report
def en_report():
    f = Flow()
    p1 = (f.h1("Tevan Valley Water Cooperative: Annual Operations Review")
          + f.p(f"This review covers the twelve months that ended on {date()}. The cooperative served {num(8000, 9999)} households across {num(11, 29)} villages, an increase of {dec(2, 9)} percent on the year before. Members approved the operating plan at the general meeting held on {date(2024)}, and the board met {num(10, 14)} times to follow it.")
          + f.h2("Supply and demand")
          + f.p(f"Total water delivered reached {num(1200000, 1900000)} cubic metres. Average daily demand was {num(3300, 5200)} cubic metres, while the highest single day, recorded on {date()}, was {num(6100, 7900)} cubic metres. The treatment works ran at {num(61, 79)} percent of its design capacity, which leaves less margin than engineers would like for a dry season that arrives early.")
          + f.p(f"Losses between the works and the customer meter fell from {dec(24, 29)} percent to {dec(17, 21)} percent. Most of the gain came from replacing {num(3, 9)} kilometres of thin-walled pipe along the Orchard Road and from a night-time survey that located {num(40, 95)} leaks, several of them beneath paved yards where no water had ever surfaced.")
          + f.h2("Water quality")
          + f.p(f"Field officers took {num(900, 1500)} samples. Of these, {num(5, 19)} failed the turbidity limit and were followed by a second sample within {num(12, 36)} hours. No sample failed the bacterial standard after chlorination. The laboratory reference for the quarterly audit is {code('LAB')}, and the auditor's visit took place on {date()}.")
          + f.p("Two villages at the far end of the network continue to report discoloured water after heavy rain. The cause appears to be sediment disturbed when pressure changes suddenly, and a programme of slow flushing will begin once the new valve chambers are finished."))
    p2 = (f.h2("Finance")
          + f.p(f"Operating income was USD {num(410000, 690000)}, of which tariff payments made up USD {num(300000, 399000)}. Operating costs came to USD {num(350000, 409000)}. Electricity remained the largest single item at USD {num(90000, 140000)}, followed by staff costs and then treatment chemicals.")
          + f.p(f"The cooperative collected {dec(88, 96)} percent of amounts billed. Arrears older than ninety days stood at USD {num(11000, 29000)} at year end. The finance committee recommends a payment plan for households in arrears, in place of disconnection, wherever the debt is below USD {num(40, 90)}.")
          + f.h2("Capital works")
          + f.p(f"Construction of the second sedimentation tank started on {date()} under contract {code('CW')}. The contract sum is USD {num(120000, 260000)} with a completion date of {date(2026)}. By the end of the year the contractor had finished the base slab and {num(45, 70)} percent of the walls.")
          + f.p("Solar panels were proposed for the roof of the pump house. A study found that daytime pumping matches the likely output well, but that the roof needs strengthening first. The board will decide after the structural report has been received and discussed with members.")
          + f.h2("Staff and training")
          + f.p(f"The cooperative employed {num(18, 34)} people at year end. Seven of them completed a course in safe chlorine handling, and the meter readers moved from paper sheets to handheld devices. Errors found at the billing check dropped from {num(210, 320)} to {num(35, 80)} per cycle."))
    p3 = (f.h2("Risks for the coming year")
          + f.p("The most serious risk is a failure of the single raw water pump. A spare motor is held in store, but no spare impeller, and the supplier quotes a long delivery time. The engineering team advises buying one now and testing the changeover procedure before the dry season.")
          + f.p(f"A second risk is the price of electricity. A rise of {num(8, 15)} percent would add about USD {num(9000, 18000)} to annual costs and would use up the whole planned surplus. Shifting more pumping into off-peak hours could offset part of that rise, provided that the reservoir level is managed with care.")
          + f.h2("Decisions requested")
          + f.p(f"Members are asked to approve a tariff of USD {dec(0.35, 0.59, 2)} per cubic metre from {date(2026)}, to authorise the purchase of a spare impeller at a price not above USD {num(3200, 5800)}, and to renew the mandate of the finance committee for {num(2, 4)} years.")
          + f.p("The review was prepared by the operations office and checked by the finance committee. Questions may be raised at the general meeting or left in writing at the cooperative office during opening hours."))
    html_pdf("en-report", [p1, p2, p3])
    truth("en-report", "English text PDF", "en-report.pdf", segments=f.seg)


# ------------------------------------------------------------------ 2. two columns with formulas
def m(body):
    return f'<div class="eq"><math display="block">{body}</math></div>'


def two_col():
    f = Flow()
    eqs = [
        "<mi>Q</mi><mo>=</mo><mo>&#x2212;</mo><mi>k</mi><mi>A</mi><mfrac><mrow><msub><mi>h</mi><mn>2</mn></msub><mo>&#x2212;</mo><msub><mi>h</mi><mn>1</mn></msub></mrow><mi>L</mi></mfrac>",
        "<mi>C</mi><mo>(</mo><mi>x</mi><mo>,</mo><mi>t</mi><mo>)</mo><mo>=</mo><mfrac><mi>M</mi><msqrt><mrow><mn>4</mn><mi>&#x3C0;</mi><mi>D</mi><mi>t</mi></mrow></msqrt></mfrac><mi>exp</mi><mrow><mo>(</mo><mo>&#x2212;</mo><mfrac><msup><mrow><mo>(</mo><mi>x</mi><mo>&#x2212;</mo><mi>v</mi><mi>t</mi><mo>)</mo></mrow><mn>2</mn></msup><mrow><mn>4</mn><mi>D</mi><mi>t</mi></mrow></mfrac><mo>)</mo></mrow>",
        "<mover><mi>q</mi><mo>&#xAF;</mo></mover><mo>=</mo><mfrac><mrow><munderover><mo>&#x2211;</mo><mrow><mi>i</mi><mo>=</mo><mn>1</mn></mrow><mi>N</mi></munderover><msub><mi>w</mi><mi>i</mi></msub><msub><mi>q</mi><mi>i</mi></msub></mrow><mrow><munderover><mo>&#x2211;</mo><mrow><mi>i</mi><mo>=</mo><mn>1</mn></mrow><mi>N</mi></munderover><msub><mi>w</mi><mi>i</mi></msub></mrow></mfrac>",
        "<mi>V</mi><mo>(</mo><mi>T</mi><mo>)</mo><mo>=</mo><msub><mi>V</mi><mn>0</mn></msub><mo>+</mo><msubsup><mo>&#x222B;</mo><mn>0</mn><mi>T</mi></msubsup><mrow><mo>(</mo><msub><mi>Q</mi><mi>in</mi></msub><mo>(</mo><mi>t</mi><mo>)</mo><mo>&#x2212;</mo><msub><mi>Q</mi><mi>out</mi></msub><mo>(</mo><mi>t</mi><mo>)</mo><mo>)</mo></mrow><mi>d</mi><mi>t</mi>",
        "<mi>r</mi><mo>=</mo><mfrac><mrow><mo>&#x2212;</mo><mi>b</mi><mo>+</mo><msqrt><mrow><msup><mi>b</mi><mn>2</mn></msup><mo>&#x2212;</mo><mn>4</mn><mi>a</mi><mi>c</mi></mrow></msqrt></mrow><mrow><mn>2</mn><mi>a</mi></mrow></mfrac>",
        "<mrow><mo>[</mo><mtable><mtr><mtd><mn>3</mn></mtd><mtd><mrow><mo>&#x2212;</mo><mn>1</mn></mrow></mtd></mtr><mtr><mtd><mn>2</mn></mtd><mtd><mn>5</mn></mtd></mtr></mtable><mo>]</mo></mrow><mrow><mo>[</mo><mtable><mtr><mtd><msub><mi>h</mi><mn>1</mn></msub></mtd></mtr><mtr><mtd><msub><mi>h</mi><mn>2</mn></msub></mtd></mtr></mtable><mo>]</mo></mrow><mo>=</mo><mrow><mo>[</mo><mtable><mtr><mtd><mn>7</mn></mtd></mtr><mtr><mtd><mn>16</mn></mtd></mtr></mtable><mo>]</mo></mrow>",
    ]
    wording = [
        "equation 1 (Darcy flow): Q = -k A (h2 - h1) / L",
        "equation 2 (dispersion): C(x,t) = M / sqrt(4 pi D t) * exp( -(x - v t)^2 / (4 D t) )",
        "equation 3 (weighted mean): q-bar = sum(i=1..N) w_i q_i / sum(i=1..N) w_i",
        "equation 4 (storage): V(T) = V_0 + integral from 0 to T of (Q_in(t) - Q_out(t)) dt",
        "equation 5 (root): r = (-b + sqrt(b^2 - 4ac)) / (2a)",
        "equation 6 (matrix): [[3, -1], [2, 5]] [h1; h2] = [7; 16]",
    ]
    # column order in the file is top-to-bottom left, then right: the order segments are added
    p1 = ('<div>' + f.h1("A Field Note on Seepage and Storage in Small Earth Reservoirs") + '</div><div class="cols">'
          + f.h2("1. Purpose")
          + f.p(f"Small earth reservoirs lose water by seepage through the bank and through the floor. This note gives the working relations that a district technician needs in order to estimate those losses from a few measurements. It draws on readings taken at {num(12, 25)} sites between {date(2023)} and {date(2024)}.")
          + f.h2("2. Flow through the bank")
          + f.p("For a saturated bank of roughly uniform soil, the discharge through a section is proportional to the head difference and inversely proportional to the length of the flow path. The constant of proportionality is the hydraulic conductivity of the soil.")
          + m(eqs[0])
          + f.p(f"Here the head is measured in standpipes set {dec(1.5, 4.5)} metres apart. The negative sign records that water moves from the higher head towards the lower one. A conductivity between {num(2, 4)} and {num(6, 9)} millimetres per day was typical of the compacted clays examined.")
          + f.h2("3. Movement of a tracer")
          + f.p("A dye released upstream of the bank does not arrive all at once. It spreads about a centre that travels with the pore velocity, and the concentration at a distance and a time follows a bell-shaped curve.")
          + m(eqs[1])
          + f.p(f"The dispersion coefficient is fitted to the observed peak. In the trial at the eastern site the peak arrived after {num(30, 70)} hours, and the tail was still detectable {num(5, 9)} days later.")
          + f.h2("4. Averaging readings")
          + f.p("Readings from several standpipes are not equally reliable. Where a pipe is known to be partly blocked, its reading should count for less, and a weighted mean serves the purpose.")
          + m(eqs[2])
          + f.p("Weights are chosen before the readings are taken, from the result of a simple recovery test in each pipe, so that the choice cannot be influenced by the values themselves.")
          + "</div>")
    p2 = ('<div class="cols">'
          + f.h2("5. Keeping the account")
          + f.p("The volume in storage at the end of a period is the starting volume plus everything that came in, less everything that went out. Inflow includes rain on the water surface, and outflow includes draw-off, seepage and evaporation.")
          + m(eqs[3])
          + f.p(f"In practice the integral is replaced by a daily sum. An error of {num(3, 8)} percent in the area of the water surface changes the evaporation term more than any plausible error in the gauge readings.")
          + f.h2("6. Depth from volume")
          + f.p("For a reservoir with sides of constant slope the stored volume grows with a quadratic in depth. Recovering depth from a known volume therefore means taking the positive root of that quadratic.")
          + m(eqs[4])
          + f.p("The other root is negative and has no physical meaning. Technicians who use a spreadsheet should check that the cell takes the root with the plus sign.")
          + f.h2("7. Two linked standpipes")
          + f.p("When two standpipes influence each other, their heads are found together. The relation measured at the western site may be written in matrix form as follows.")
          + m(eqs[5])
          + f.p("Solving the pair gives the heads in metres above the toe drain. The result should be compared with a direct reading on a dry day before it is used for design.")
          + f.h2("8. Advice")
          + f.p(f"Measure twice, at least {num(2, 6)} weeks apart, and record the weather. A bank whose seepage rises while the reservoir level stays steady needs inspection without delay, since the change may mark the start of internal erosion.")
          + "</div>")
    html_pdf("field-note", [p1, p2])
    truth("field-note", "two-column PDF with formulas", "field-note.pdf", segments=f.seg,
          facts=[{"id": f"eq{i}", "q": f"Is {w} reproduced completely and correctly (every term, sign, subscript, exponent, limit)?"}
                 for i, w in enumerate(wording, 1)],
          extra_visible="1 2 3 4 5 6 7 8 16 0")


# ------------------------------------------------------------------ 3. tables
def tables():
    f = Flow()
    items = ["Gate valve", "Flow meter", "Pipe coupling", "Pressure gauge", "Dosing pump", "Float switch", "Air release valve", "Hydrant key", "Filter nozzle"]
    stores = ["Lower yard", "Pump house", "Main store", "Hill depot"]
    inv = [["Code", "Item", "Store", "Quantity", "Unit price (USD)", "Last counted"]]
    for it in items:
        inv.append([code("TV"), it, rng.choice(stores), num(2, 480), dec(3, 900, 2), date()])
    p1 = (f.h1("Stores and Accounts Schedule")
          + f.p(f"The schedules below were extracted from the stores register on {date()}. Quantities are physical counts; prices are the latest purchase price excluding tax.")
          + f.h2("Table 1. Spare parts held") + f.table(inv)
          + f.p("Items with fewer than ten units in any store are to be reordered at the next purchasing round."))
    wide = [["Line", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Total"]]
    for line in ["Tariffs", "Connections", "Grants", "Power", "Chemicals", "Wages", "Repairs", "Transport"]:
        vals = [rng.randint(120, 9800) for _ in range(8)]
        wide.append([line] + [f"{v:,}" for v in vals] + [f"{sum(vals):,}"])
    p2 = (f.h2("Table 2. Income and spending by month (USD)") + f.table(wide)
          + f.p("Lines from Tariffs to Grants are income. The remaining lines are spending. Totals cover the eight months shown."))
    leak = [["Zone", "Pipes laid", "Leaks found", "Leaks repaired", "Loss %"]]
    for z in ["Acacia", "Bamboo", "Cedar", "Durian", "Ebony"]:
        leak.append([z, num(1200, 9900), num(5, 60), "" if z == "Cedar" else num(1, 40), dec(9, 34)])
    hours = [["Pump", "Run hours", "Starts", "Next service"]]
    for pn in ["P1", "P2", "P3", "B1"]:
        hours.append([pn, num(800, 7600), num(90, 990), date(2026)])
    p3 = (f.h2("Table 3. Leakage by zone") + f.table(leak)
          + f.p("The repair count for the Cedar zone had not been returned when the schedule was closed, so the cell is left empty.")
          + f.h2("Table 4. Pump duty") + f.table(hours)
          + f.p(f"Pump P2 is due for a bearing replacement after {num(8000, 9000)} run hours."))
    html_pdf("schedules", [p1, p2, p3])
    truth("schedules", "tables PDF", "schedules.pdf", segments=f.seg, tables=f.tables)


# ------------------------------------------------------------------ 4. charts and pictures
def charts():
    f = Flow()
    chart = []
    a, c = bar_labelled("ch-a", "New connections by town", ["Arden", "Belmor", "Corvis", "Dunmow", "Elsby", "Fenwick"],
                        [rng.randint(120, 980) for _ in range(6)], "connections")
    chart.append(c)
    p1 = (f.h1("Network Growth: Charts and Site Drawings")
          + f.p("The figures in this paper summarise the growth of the network. They are intended for the members who prefer a picture to a table, and each is followed by the point the operations office draws from it.")
          + img(a)
          + f.p("Growth was uneven. The towns with new main lines gained the most connections, while those still served by the old line gained few."))
    b, c = bar_grouped("ch-b", "Delivered volume by district", ["North", "East", "South", "West"],
                       [[rng.randint(15, 95) for _ in range(4)], [rng.randint(15, 95) for _ in range(4)]],
                       ["2024", "2025"], 100, "thousand cubic metres")
    chart.append(c)
    l, c = line_chart("ch-c", "Complaints logged per month", ["Jan", "Feb", "Mar", "Apr", "May", "Jun"],
                      [rng.randint(40, 470) for _ in range(6)], 500, "complaints")
    chart.append(c)
    p2 = (f.p("District volumes are shown for two years side by side so that the change can be seen at a glance.")
          + img(b) + f.p("Complaints follow the weather closely and rise when the source turns cloudy.") + img(l))
    d, c = pie("ch-d", "Where the water goes", ["Household", "Farming", "Industry", "Losses"], [46, 27, 9, 18])
    chart.append(c)
    flow = boxes("dg-flow", ["Intake", "Filter", "Chlorinate", "Storage"], back=(1, 0, "backwash"))
    mp = site_map("dg-map")
    p3 = (img(d, "125mm") + f.p("The treatment sequence has not changed this year and is shown below.")
          + img(flow) + f.p("The drawing of the eastern site is not to scale.") + img(mp, "130mm"))
    html_pdf("network-charts", [p1, p2, p3])
    facts = [
        {"id": "flow1", "q": "Flow diagram: are all four stages named (Intake, Filter, Chlorinate, Storage)?"},
        {"id": "flow2", "q": "Flow diagram: is the forward order Intake, Filter, Chlorinate, Storage stated or shown?"},
        {"id": "flow3", "q": "Flow diagram: is there a backwash arrow/path stated as going from Filter back to Intake?"},
        {"id": "map1", "q": "Site drawing: are exactly three wells reported?"},
        {"id": "map2", "q": "Site drawing: is the reservoir said to be at the top/north, or shown as a blue rectangle?"},
        {"id": "map3", "q": "Site drawing: is the pump station said to be at the lower right, or shown as a red triangle?"},
        {"id": "map4", "q": "Site drawing: is a dashed line/connection between the reservoir and the pump station reported?"},
    ]
    truth("network-charts", "charts and pictures PDF", "network-charts.pdf", segments=f.seg, charts=chart, facts=facts,
          extra_visible=" ".join(c["name"] + " " + " ".join(c["cats"]) for c in chart)
          + " connections thousand cubic metres complaints 2024 2025 Intake Filter Chlorinate Storage backwash"
          + " Reservoir Well 1 Well 2 Well 3 Pump station "
          + " ".join(str(v) for v in [*range(0, 101, 10), *range(0, 501, 50), *range(0, 1001, 100)]))


# ------------------------------------------------------------------ 5. scan
def scan():
    f = Flow()
    p1 = (f.h1("Minutes of the Members' Committee")
          + f.p(f"A meeting of the committee was held at the Stilt House hall on {date()} with {num(21, 48)} members present. The chair, Mrs Ilse Varadan, opened the meeting at half past eight and confirmed that a quorum had been reached. Apologies were received from {num(3, 9)} members.")
          + f.h2("1. Previous minutes")
          + f.p("The minutes of the last meeting were read aloud. Mr Obed Karvonen asked that his objection to the borrowing proposal be recorded more fully, and the secretary agreed to add one sentence. The minutes were then approved without a vote.")
          + f.h2("2. Road access to the upper intake")
          + f.p(f"The treasurer reported that the gravel road to the upper intake had washed out in two places. A contractor quoted USD {num(2400, 8800)} for repair, to be completed within {num(10, 30)} days of the order. Members asked for a second quotation, and it was agreed that one would be obtained before {date()}.")
          + f.p(f"Until the repair is done, chlorine cylinders will be carried the last {num(300, 900)} metres by hand. Two volunteers offered to help on delivery days, and the committee thanked them for it."))
    p2 = (f.h2("3. Connection fees")
          + f.p(f"The committee considered a request to spread the connection fee of USD {num(85, 160)} over several months. After discussion it was resolved, by {num(19, 27)} votes to {num(2, 8)}, that new members may pay in {num(3, 6)} equal instalments with no added charge. The resolution takes effect on {date(2026)}.")
          + f.h2("4. Meter reading dates")
          + f.p("Several members said that readings had been taken on different days each month, which made bills hard to compare. The office will publish a fixed calendar and post it beside the door of the hall and at both schools.")
          + f.h2("5. Officers")
          + f.table([["Office", "Name", "Term ends", "Votes"],
                     ["Chair", "Ilse Varadan", date(2027), num(20, 40)],
                     ["Treasurer", "Obed Karvonen", date(2026), num(20, 40)],
                     ["Secretary", "Nia Thackeray", date(2028), num(20, 40)],
                     ["Auditor", "Rasmus Oyelaran", date(2027), num(20, 40)]])
          + f.p("The elections were held by show of hands. No office was contested except that of treasurer."))
    p3 = (f.h2("6. Complaints")
          + f.p(f"The secretary had logged {num(12, 44)} complaints since the last meeting. Most concerned low pressure in the early morning. The engineer explained that the reservoir is drawn down overnight by irrigation along the {num(2, 5)} kilometre branch, and proposed a timed valve costing USD {num(600, 1900)}.")
          + f.p("A member objected that the farms had paid for that branch and should not lose their supply without notice. The chair asked the engineer to meet the farmers first and to report back with an agreed timetable.")
          + f.h2("7. Any other business")
          + f.p(f"The annual cleaning of the reservoir was fixed for {date()}. Households are asked to store water the evening before. The work should take about {num(5, 11)} hours, after which the lines will be flushed from the highest point downward.")
          + f.p("There being no further business, the chair thanked those present and closed the meeting shortly before noon."))
    clean = html_pdf("scan-source", [p1, p2, p3], dest=BUILD / "scan-source.pdf")
    noise_rng = Image.effect_noise  # pixel noise is not seeded; the frozen PDF is what every condition gets
    pages = []
    with pypdfium2.PdfDocument(clean) as doc:
        for i, (dpi, angle, blur, noise, quality) in enumerate(((150, 0.6, 0.4, 14, 55), (130, -1.3, 0.6, 20, 42), (105, 1.7, 0.7, 26, 32))):
            im = doc[i].render(scale=dpi / 72).to_pil().convert("L")
            im = im.rotate(angle, fillcolor=255, resample=Image.BICUBIC).filter(ImageFilter.GaussianBlur(blur))
            im = im.point(lambda v: 40 + v * 190 // 255)
            im = ImageChops.add(im, noise_rng(im.size, noise), 1, -128)
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=quality)
            pages.append((Image.open(buf).convert("RGB"), dpi))
    # one resolution per PDF save; rescale pages 2 and 3 so the sheet stays A4 while keeping their lost detail
    size = pages[0][0].size
    pages[0][0].save(DOCS / "minutes-scan.pdf", "PDF", resolution=150, save_all=True,
                     append_images=[p.resize(size, Image.BICUBIC) for p, _ in pages[1:]])
    truth("minutes-scan", "scan-like image PDF", "minutes-scan.pdf", segments=f.seg, tables=f.tables)


# ------------------------------------------------------------------ 6, 7. Khmer and mixed (Word)
KD = str.maketrans("0123456789", "\u17e0\u17e1\u17e2\u17e3\u17e4\u17e5\u17e6\u17e7\u17e8\u17e9")
KM_MONTHS = "មករា កុម្ភៈ មីនា មេសា ឧសភា មិថុនា កក្កដា សីហា កញ្ញា តុលា វិច្ឆិកា ធ្នូ".split()
CONS = [chr(c) for c in range(0x1780, 0x17A3) if c not in (0x179D, 0x179E)]
VOW = [chr(c) for c in range(0x17B6, 0x17C6)]


def pseudo():
    """A made-up Khmer name, so a name cannot be guessed from context."""
    def syl():
        s = rng.choice(CONS)
        if rng.random() < .3:
            s += "\u17d2" + rng.choice([c for c in CONS if c not in "\u17a1\u17a2"])
        if rng.random() < .85:
            s += rng.choice(VOW)
        if rng.random() < .4:
            s += rng.choice(CONS)
        return s
    return "".join(syl() for _ in range(rng.randint(1, 2))) + " " + "".join(syl() for _ in range(2))


def km_date():
    return f"{rng.randint(1, 28)} {KM_MONTHS[rng.randrange(12)]} {rng.randint(1995, 2030)}".translate(KD)


def khmer_docs():
    corpus = json.loads((HERE / "data" / "khmer.json").read_text(encoding="utf-8"))
    sent, titles = corpus["sentences"][:], corpus["titles"][:]
    rng.shuffle(sent)
    rng.shuffle(titles)

    def take(n):
        got, size = [], 0
        while size < n:
            got.append(sent.pop())
            size += len(got[-1])
        return got

    seg, blocks = [], []

    def para(chars):
        t = " ".join(take(chars))
        seg.append(t)
        blocks.append({"p": t})

    def head(t):
        seg.append(t)
        blocks.append({"h": t})

    head("របាយការណ៍ប្រចាំឆ្នាំ")
    for _ in range(4):
        para(230)
    blocks.append({"break": True})
    head("ព័ត៌មានបន្ថែម")
    for _ in range(4):
        para(230)
    blocks.append({"break": True})
    head("តារាងចំណាយ")
    para(150)
    rows = [["ល.រ", "ឈ្មោះ", "ទីកន្លែង", "ថ្ងៃខែឆ្នាំ", "ចំនួនទឹកប្រាក់", "Code"]]
    for k in range(1, 9):
        money = f"{rng.randint(1000, 9999999):,}"
        rows.append([str(k).translate(KD), pseudo(), titles.pop(), km_date(), money.translate(KD) if k % 2 else money,
                     f"{rng.choice('ABCDEFGH')}{rng.choice('JKLMNPRS')}-{rng.randint(1000, 9999)}"])
    blocks.append({"table": rows})
    para(150)
    truth("khmer-report", "Khmer PDF", "khmer-report.pdf", khmer=True, segments=seg, tables=[rows])
    jobs = [{"id": "khmer-report", "font": "Khmer OS Battambang", "size": 11, "blocks": blocks, "pages": 3}]

    seg2, blocks2 = [], []
    english = ["The purchase order {ref} was issued for a total of USD {m}, and the supplier can be reached on {ph}.",
               "Delivery of invoice {ref} amounting to USD {m} is confirmed by telephone {ph} before noon.",
               "Audit item {ref} records USD {m} in spare parts; the contact number on file is {ph}.",
               "Payment {ref} of USD {m} was received and acknowledged on line {ph} the same week."]
    for page in range(2):
        for k in range(4):
            money = f"{rng.randint(1000, 9999999):,}"
            km = f"{take(60)[0]} លោក {pseudo()} បានទៅ {titles.pop()} នៅថ្ងៃទី {km_date()} ដោយចំណាយ {money.translate(KD)} រៀល។"
            en = english[k].format(ref=f"INV-{rng.randint(10000, 99999)}", m=f"{rng.randint(1000, 99999):,}",
                                   ph=f"0{rng.randint(10, 99)} {rng.randint(100, 999)} {rng.randint(100, 999)}")
            seg2 += [km, en]
            blocks2 += [{"p": km}, {"p": en}]
        if not page:
            blocks2.append({"break": True})
    truth("mixed-notes", "mixed Khmer/English PDF", "mixed-notes.pdf", khmer=True, segments=seg2)
    jobs.append({"id": "mixed-notes", "font": "Khmer OS", "size": 12, "blocks": blocks2, "pages": 2})
    return jobs


# ------------------------------------------------------------------ 8. Word
def word_doc():
    import docx
    from docx.enum.text import WD_BREAK
    from docx.shared import Inches
    f = Flow()
    d = docx.Document()
    d.sections[0].header.paragraphs[0].text = "Marrow Hill Growers Association - Ref MHGA/HR-2291 - Internal"

    def para(t):
        f.p(t)
        d.add_paragraph(" ".join(t.split()))

    def head(t, level=1):
        f.h2(t)
        d.add_heading(t, level)

    head("Staff Handbook Update: Field Work and Leave", 0)
    para(f"This update replaces the field work section of the handbook from {date(2026)}. It applies to the {num(24, 68)} permanent staff and to seasonal workers engaged for more than {num(30, 75)} days.")
    head("Working hours in the hot season")
    para(f"Between {date(2026)} and {date(2026)} outdoor work stops for at least {num(2, 3)} hours around midday. Supervisors record the air temperature every hour, and when it reaches {num(36, 39)} degrees they move crews into shade and lengthen rest breaks.")
    para("Each crew carries drinking water, oral rehydration salts and a charged telephone. A worker who feels dizzy or stops sweating must be taken out of the sun at once, and nobody is to be left alone while waiting for help.")
    head("Leave")
    para(f"Permanent staff earn {dec(1.2, 2.3)} days of annual leave for each month worked. Up to {num(5, 12)} unused days may be carried into the next year, and they lapse if not taken before the end of March.")
    rows = [["Type of leave", "Days per year", "Notice required", "Paid share"],
            ["Annual", num(15, 22), "14 days", "100%"], ["Sick", num(8, 14), "Same day", "100%"],
            ["Family", num(4, 9), "3 days", "75%"], ["Study", num(2, 6), "30 days", "50%"]]
    f.tables.append(rows)
    t = d.add_table(rows=len(rows), cols=4, style="Table Grid")
    for i, r in enumerate(rows):
        for j, c in enumerate(r):
            t.cell(i, j).text = c
    d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    head("Training completed")
    para("The chart below shows how many staff in each team finished the safety course during the year. Teams that fell short are booked on the first sessions of the new year.")
    path, c = bar_labelled("ch-docx", "Safety course completions", ["Nursery", "Orchard", "Packing", "Haulage"],
                           [rng.randint(6, 39) for _ in range(4)], "staff")
    d.add_picture(str(path), width=Inches(5.8))
    head("Reporting an incident")
    para(f"Report every injury and every near miss to a supervisor before the end of the shift. The supervisor completes form {code('IR')} and sends it to the office within {num(24, 72)} hours. The office reviews all reports on the first Monday of the month.")
    para("Nobody will be penalised for reporting honestly. The purpose of a report is to find what made the event possible and to change it, not to assign blame to the person who was nearest.")
    d.save(DOCS / "handbook-update.docx")
    truth("handbook-update", "Word document", "handbook-update.docx", segments=f.seg, tables=f.tables, charts=[c],
          extra_visible="Marrow Hill Growers Association - Ref MHGA/HR-2291 - Internal Safety course completions staff "
          + " ".join(c["cats"]) + " " + " ".join(str(v) for v in range(0, 46)))


# ------------------------------------------------------------------ 9. PowerPoint
def slides():
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Inches, Pt
    f = Flow()
    p = Presentation()

    def slide(layout, title):
        s = p.slides.add_slide(p.slide_layouts[layout])
        s.shapes.title.text = title
        f.seg.append(title)
        return s

    s = slide(0, "Harvest Season Briefing")
    sub = f"Marrow Hill Growers Association, {date()}"
    s.placeholders[1].text = sub
    f.seg.append(sub)
    s = slide(1, "What changed this season")
    bullets = [f"Collection points increased from {num(5, 9)} to {num(11, 16)}",
               f"Average waiting time at weighing fell to {num(12, 40)} minutes",
               f"Spoilage in transit dropped to {dec(3, 8)} percent",
               f"{num(130, 290)} members now receive payment by mobile transfer",
               f"Cold storage lease {code('CS')} runs until {date(2027)}"]
    s.placeholders[1].text = "\n".join(bullets)
    f.seg += bullets
    note = f"Remind members that the grading fee of USD {dec(1, 4, 2)} per sack is waived until {date(2026)}."
    s.notes_slide.notes_text_frame.text = note
    f.seg.append(note)
    s = slide(5, "Tonnes delivered by crop")
    cats = ["Cassava", "Maize", "Mango", "Pepper", "Sesame"]
    vals = [rng.randint(40, 460) for _ in cats]
    data = CategoryChartData()
    data.categories = cats
    data.add_series("Tonnes", vals)
    g = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.8), Inches(1.7), Inches(8.4), Inches(5), data)
    g.chart.has_legend = False
    top = 500
    g.chart.value_axis.maximum_scale = top
    g.chart.value_axis.minimum_scale = 0
    g.chart.value_axis.major_unit = 50
    g.chart.value_axis.has_major_gridlines = True
    s = slide(5, "Prices and next steps")
    rows = [["Crop", "Price per kg (USD)", "Change"], ["Cassava", dec(0.1, 0.4, 2), "+" + dec(1, 9) + "%"],
            ["Mango", dec(0.5, 1.6, 2), "-" + dec(1, 9) + "%"], ["Pepper", dec(2.4, 5.9, 2), "+" + dec(1, 9) + "%"]]
    f.tables.append(rows)
    t = s.shapes.add_table(len(rows), 3, Inches(0.8), Inches(1.7), Inches(8.4), Inches(2.2)).table
    for i, r in enumerate(rows):
        for j, c in enumerate(r):
            t.cell(i, j).text = c
            t.cell(i, j).text_frame.paragraphs[0].font.size = Pt(16)
    s.shapes.add_picture(str(boxes("dg-pay", ["Weigh", "Grade", "Record", "Pay"], back=(1, 0, "reject"))),
                         Inches(0.8), Inches(4.5), width=Inches(8.4))
    p.save(DOCS / "harvest-briefing.pptx")
    facts = [{"id": "pay1", "q": "Process diagram: are all four steps named (Weigh, Grade, Record, Pay)?"},
             {"id": "pay2", "q": "Process diagram: is the forward order Weigh, Grade, Record, Pay stated or shown?"},
             {"id": "pay3", "q": "Process diagram: is a reject path stated as going from Grade back to Weigh?"}]
    truth("harvest-briefing", "PowerPoint", "harvest-briefing.pptx", segments=f.seg, tables=f.tables, facts=facts,
          charts=[{"name": "Tonnes delivered by crop", "cats": cats, "series": [vals], "tol": 0.03 * top, "top": top}],
          extra_visible="Tonnes Weigh Grade Record Pay reject " + " ".join(cats) + " " + " ".join(str(v) for v in range(0, 501, 50)))


def main():
    en_report()
    two_col()
    tables()
    charts()
    scan()
    jobs = khmer_docs()
    word_doc()
    slides()
    (BUILD / "office.json").write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "office.ps1"), str(OUT)],
                   check=True, timeout=600)
    # page images of every document (office files through their exported PDF)
    for t in sorted(TRUTH.glob("*.json")):
        meta = json.loads(t.read_text(encoding="utf-8"))
        name = meta["file"]
        src = DOCS / name if name.endswith(".pdf") else BUILD / (pathlib.Path(name).stem + ".pdf")
        folder = PAGES / meta["id"]
        folder.mkdir(exist_ok=True)
        with pypdfium2.PdfDocument(src) as doc:
            for i in range(len(doc)):
                page = doc[i]
                page.render(scale=1684 / max(page.get_size())).to_pil().save(folder / f"page-{i + 1}.png")
            meta["pages"] = len(doc)
        t.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{meta['id']:18} {meta['pages']} pages")


main()
