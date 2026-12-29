# Benchmark: ai-doc2md against markitdown alone and an AI alone

**Short version.** On these documents ai-doc2md was not more accurate than asking an AI model to read the page images,
with one exception: a PowerPoint's speaker notes, which page images do not show. On made-up names in a Khmer table it
was slightly worse (93-94% of cells against 99%). What it adds is that documents
[markitdown](https://github.com/microsoft/markitdown) (by Microsoft) can already read cost no AI at all at level
`:text`, and the scans and Khmer it cannot read are then handled by AI. At `:full` it took 1.7 times as long as the AI
alone and used about the same tokens, far more than an AI alone that is not allowed to crop and enlarge the images.

One small test set, mostly synthetic, one laptop, one model, one or two runs per cell. Read the limits before
quoting a number.

## Conditions

| | what ran |
|---|---|
| markitdown | markitdown 0.1.10, no AI |
| AI alone | a fresh sub-agent gets page images and a short prompt (`prompts/ai-alone.txt`), no skill, no markitdown |
| :text | ai-doc2md 1.0.0 at level `text` (scripts plus its reader sub-agents, with the skill's own prompt) |
| :full | the same at level `full` |

AI runs: Claude Sonnet (`claude-sonnet-5-6`) sub-agents in Claude Code 2.1.358, default effort, Windows 11,
December 2026. Every run got an empty cache.

## Documents

Nine generated documents (25 pages or slides): English text PDF, two-column PDF with six formulas, tables PDF,
charts and pictures PDF, scan-like image PDF, Khmer PDF, mixed Khmer/English PDF, Word, PowerPoint. Ground truth
comes from the generator. A separate real group: 3 scanned Library of Congress pages from
[olmOCR-bench](https://huggingface.co/datasets/allenai/olmOCR-bench), 16 "present" and "order" tests.

Tables, charts, the scan and the Khmer PDF were run twice per AI condition; the rest once. Where two runs differ,
both ends are shown.

## Results: all synthetic documents

| | markitdown | AI alone | :text | :full |
|---|---|---|---|---|
| character error rate (lower is better) | 23.0% | 0.34% | 0.00% | 0.00% |
| numbers and dates exact | 87.0% | 99.5% | 100% | 100% |
| table cells correct | 19.0% | 99.8% | 37.9% | 99.0% |
| paragraphs found, in order | 73.5% | 99.0% | 100% | 100% |
| chart values within tolerance | 15.2% | 100% | 15.2% | 100% |
| picture and formula facts (yes/no) | 0% | 100% | 0% | 100% |
| invented numbers (count) | 4 | 0 | 0 | 0 |
| time, sum over the documents | 31 s | 242 s | 282 s | 413 s |
| tokens, total | 0 | 2.40 M | 1.19 M | 2.52 M |
| tokens above start-up overhead | 0 | 202 k | 91 k | 179 k |
| of which output tokens | 0 | 33 k | 24 k | 43 k |

The AI-alone error rate and missing numbers come almost entirely from the PowerPoint speaker notes (see below).
Without that document the text accuracy of the three AI conditions is the same for practical purposes.

## Results by document type

| document | measure | markitdown | AI alone | :text | :full |
|---|---|---|---|---|---|
| English text PDF | error rate / numbers | 0% / 100% | 0% / 100% | 0% / 100% | 0% / 100% |
| Two columns + formulas | error rate; formulas right | 0%; 0 of 6 | 0%; 6 of 6 | 0%; 0 of 6 | 0%; 6 of 6 |
| Tables PDF | table cells | 7.0% | 100% | 7.0% | 100% |
| Charts and pictures | chart values; picture facts | 0%; 0 of 7 | 100%; 7 of 7 | 0%; 0 of 7 | 100%; 7 of 7 |
| Scan-like PDF | error rate / table cells | 100% / 0% | 0% / 100% | 0% / 100% | 0% / 100% |
| Khmer PDF | error rate | 44.2% | 0.00% | 0.00% | 0.00% |
| Khmer PDF | table cells (names are made up) | 22.2% | 99.1% (98.1-100) | 92.6% (90.7-94.4) | 94.4% (92.6-96.3) |
| Mixed Khmer/English | error rate / numbers | 15.3% / 90.8% | 0.10% / 100% | 0.00% / 100% | 0.00% / 100% (1) |
| Word | text, tables / chart values | 100% / 0% | 100% / 100% | 100% / 0% | 100% / 100% |
| PowerPoint | error rate / numbers | 0% / 100% | 12.4% / 87.5% | 0% / 100% | 0% / 100% |
| Real scans (olmOCR-bench) | tests passed of 16 | 0 | 5 (6) (2) | 7 | 6 |

(1) 87.7% if Arabic digits that the reader inserted inside the original Khmer are counted as damage; see "Found while
testing".
(2) 6 with the earlier, restricted AI-alone prompt. One run each and a difference of one or two tests: these four AI
results cannot be told apart.

Full tables with every metric per document: `results.md` (there `B2` is "AI alone", `B` the restricted variant,
`C` is `:text`, `D` is `:full`, `A` is markitdown).

## Cost per document (seconds; tokens total / above start-up, in thousands)

| document | markitdown | AI alone | :text | :full |
|---|---|---|---|---|
| English text PDF | 8 s | 14 s; 157 / 17 | 13 s; no AI | 25 s; 204 / 15 |
| Two columns + formulas | 4 s | 15 s; 152 / 14 | 11 s; no AI | 27 s; 201 / 13 |
| Tables PDF | 2 s | 15 s; 158 / 17 | 12 s; no AI | 24 s; 204 / 15 |
| Charts and pictures | 3 s | 14 s; 157 / 17 | 10 s; no AI | 25 s; 199 / 13 |
| Scan-like PDF | 2 s | 23 s; 335 / 20 | 30 s; 208 / 17 | 25 s; 208 / 17 |
| Khmer PDF | 3 s | 62 s; 415 / 39 | 107 s; 529 / 46 | 103 s; 477 / 41 |
| Mixed Khmer/English | 3 s | 78 s; 709 / 44 | 69 s; 457 / 27 | 121 s; 622 / 37 |
| Word | 3 s | 10 s; 151 / 14 | 16 s; no AI | 35 s; 200 / 13 |
| PowerPoint | 3 s | 11 s; 163 / 20 | 14 s; no AI | 28 s; 203 / 15 |
| Real scans (3 pages) | 3 s | 47 s; 376 / 38 | 85 s; 621 / 48 | 88 s; 623 / 50 |

- **Token totals** are summed over every model request. Each sub-agent on this laptop starts with about 41,000 tokens
  of system prompt, tool and skill lists (mostly the owner's own setup), re-sent on every request, mostly from cache.
  "Above start-up" is what the run itself added: page images, input text and output.
- **:text and :full are undercounted.** Only the reader sub-agents are counted, not the session that runs the scripts.
  In a separate check, one agent running the whole skill by itself used 374 k tokens / 39 s for the charts PDF at
  `:full` (reader only: 199 k / 25 s) and 452 k / 49 s for the scan at `:text` (reader only: 208 k / 30 s).
- An AI-alone agent allowed only to read and write (`prompts/ai-alone-read-only.txt`) was about as accurate and
  cheaper on the hard documents: Khmer PDF 36 s and 167 k tokens, table cells 97.2%.

## When to use what

| you have | use | why |
|---|---|---|
| Born-digital English PDF, Word or PowerPoint, and you need the text and numbers | markitdown alone (or `:text`, which is the same plus a shared cache) | 100% here, no AI, seconds |
| PowerPoint with speaker notes or native charts | markitdown or ai-doc2md | the file holds them; exported page images do not show notes |
| Tables in a PDF that must keep their rows and columns | `:full` or ask the AI directly | markitdown kept every number but only 7% of cells; `:text` does not repair this |
| Charts, pictures or formulas that matter | `:full` or ask the AI directly | markitdown and `:text` give none of them |
| Scans and Khmer PDFs | `:text` or ask the AI directly | markitdown alone is unusable; `:text` was no more accurate than the AI alone, used about as many tokens as an AI that zooms and over twice as many as one that does not |

ai-doc2md is meant to keep page images out of the main conversation and to cache one copy that other agents reuse.
Neither effect was measured here.

## How things were measured

All scoring is in `score.py` (`python score.py --selfcheck truth`). Same normalisation for every condition: NFC,
Markdown and HTML markup removed, quotes and dashes unified, whitespace collapsed.

- **Error rate:** for each source paragraph, the edit distance to the best matching stretch of the output. Extra text
  between paragraphs is not counted here (see invented content). Khmer paragraphs are compared on Khmer characters
  only, so a translation above them neither helps nor hurts. Subscript ta and da, which are drawn alike, count as equal.
- **Numbers and dates:** share of the source's numbers and dates present exactly. **Table cells:** right value in the
  right column; for "English (Khmer)" cells the Khmer part. **Order:** share of paragraphs found (at most 30% errors)
  and in the source's order. **Chart values:** exact where the chart prints them, else within 3% of the axis maximum.
- **Invented content:** numbers in the output that are nowhere in the source (and, for documents without pictures or
  Khmer, words).
- **Facts:** a yes/no list per picture and formula, fixed before any run, judged by the author of the benchmark on
  shuffled outputs without their condition names (the format often gives the condition away).
- These are our own definitions, not those of OmniDocBench (edit distance, TEDS, CDM) or the official olmOCR-bench
  runner.

Documents, ground truth and metric definitions were fixed before the first AI run. Changes after that, all followed by
re-scoring every saved output:

1. Before any ai-doc2md output was opened: its header lines, `[picture ... not described]` and `[check name]` marks are
   not treated as document text, and only the Khmer part of "English (Khmer)" table cells is compared.
2. After seeing results, two scorer faults that hit only `:full`: a chart value written `180.0` was counted as an
   invented number (5 false ones), and Arabic digits inserted after Khmer digits broke 8 Khmer dates (mixed
   document, 87.7% before, 100% after).
3. The first AI-alone prompt allowed only reading and writing files, while ai-doc2md's readers could crop and enlarge
   images. All AI-alone runs were repeated with the same freedom; that repeat is "AI alone" above.

## Found while testing

- **Original Khmer is sometimes altered.** The reader prompt asks for the exact Khmer and also to add Arabic digits
  after Khmer digits. In 4 of 6 Khmer runs the digits were added inside the original line
  (`ថ្ងៃទី ២៦ (26) វិច្ឆិកា ២០១៣ (2013)`), so a search for the Khmer date fails. To reproduce: convert
  `documents/mixed-notes.pdf` at `:full` and search the Khmer lines for `(`. It does not happen every time.
  The prompt was changed after this benchmark ran (Arabic digits now go in the English only). All numbers above are from
  before that fix; the next section re-runs the Khmer documents with it.
- Khmer copies carried 17 to 35 `[check name]` marks on 2 or 3 pages.
- An agent that runs the skill while itself being a sub-agent reads the page images itself, as the skill says.

## Re-run after the Khmer digit fix

The two documents the fix can change were run again on 29 December 2026 with the corrected prompt, same model and
settings: the Khmer PDF twice and the mixed PDF once, at `:text` and at `:full`, 6 runs in all. The other conditions and
documents were not re-run. Outputs, time and tokens are in `outputs-khmer-fix/`.

| | :text before | :text after | :full before | :full after |
|---|---|---|---|---|
| runs with Arabic digits added inside the Khmer | 2 of 3 | 0 of 3 | 2 of 3 | 0 of 3 |
| Khmer PDF: error rate | 0.00% | 0.00% | 0.00% | 0.00% |
| Khmer PDF: table cells (names are made up) | 92.6% (90.7-94.4) | 93.5% (92.6-94.4) | 94.4% (92.6-96.3) | 96.3% (94.4-98.1) |
| Mixed PDF: error rate / numbers | 0.00% / 100% | 0.00% / 100% | 0.00% / 100% | 0.00% / 100% |

- The digit damage is gone in these 6 runs. That is a small number: it shows the prompt works, not that it never happens.
- The table cell differences are within what two runs of the same condition differ by. They are not an improvement.
- Times and tokens were higher than before (for example 140 s against 107 s for the Khmer PDF at `:text`), but other work
  ran on the laptop at the same time, and agents enlarged a different number of image parts. Do not compare them.

## Limits

- **Small and synthetic.** Clean generated documents favour every method. Differences of a few points are noise.
- **The Khmer sentences are from Wikipedia**, which the model has very likely seen, so Khmer accuracy of the AI
  conditions is probably optimistic. Made-up names are the part that cannot be guessed, and there the errors show up.
- **The agents could see that a benchmark was going on.** The harness copied earlier messages of the session that
  started them, which mentioned benchmarking and the conditions. They never saw the answers or where they were kept.
  This applied to AI alone, `:text` and `:full` alike.
- AI alone was given page images only. A model that reads the PDF file itself also gets its text layer.
- ai-doc2md's hooks and slash commands were not active in the test session. The session that ran the benchmark ran the
  skill's scripts and started the reader sub-agents with the skill's prompt, one part per document.
- Translation quality (Khmer to English) was not scored. The cache's reuse by later agents was not measured.
- The first batch of the restricted AI-alone runs started 6 agents at once instead of 4, which may affect its times.
- Times come from one laptop. 50 sub-agent runs for the main benchmark (the 6 of the re-run not counted); none failed. 48 of
  them are in `outputs/runs.json`: 14 each for `B`, `B2` and `D`, and 6 for `C`, whose other 8 runs needed no AI. The
  last 2 are the whole-skill checks described under the cost table; their files are not published.
- Docling, Marker, MinerU and other converters were not run, so nothing here compares with them. We found no published
  Khmer PDF-to-Markdown benchmark.

## Reproduce

Re-score the saved outputs: `python score.py report truth outputs` (the Khmer re-run: `outputs-khmer-fix` instead of
`outputs`). This covers the nine generated documents; the text
and outputs of the real scans are not included here, so their rows cannot be re-scored from this folder.

Run again (Windows with Edge, Word, PowerPoint; Python with matplotlib, pillow, pypdfium2, python-docx, python-pptx):

```
python gen.py OUT            # documents, truth, page images (scan noise differs from documents/)
python real.py OUT           # downloads the olmOCR-bench pages
python run_a.py OUT          # markitdown
python jobs.py OUT B2 WORK   # folders for the AI-alone runs; give each agent prompts/ai-alone.txt
python jobs.py OUT C WORK2   # then: python run_cd.py plan OUT C <skill folder>, start one agent per prompt file,
                             #       python run_cd.py join OUT C <skill folder> <runs>   (same for D)
python collect.py ...        # time and tokens from the agents' transcripts
python score.py report OUT/truth OUT/runs
```

## Credits and licences

- [markitdown](https://github.com/microsoft/markitdown), Microsoft, MIT licence: the converter ai-doc2md builds on.
- [olmOCR-bench](https://huggingface.co/datasets/allenai/olmOCR-bench), Allen Institute for AI, ODC-BY-1.0: the real
  scans and their tests. Not redistributed here; `real.py` downloads them.
- Khmer sentences and article titles: [Khmer Wikipedia](https://km.wikipedia.org), CC BY-SA 4.0, listed in
  `data/khmer.json`. The Khmer and mixed documents, their ground truth and outputs are under the same licence.
- The scripts and the English text are original; organisations, people and places in them are invented. They fall
  under this repository's licence.
