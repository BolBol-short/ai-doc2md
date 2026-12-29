# ai-doc2md

Turns PDF and Office files into Markdown that AI agents can share.

It is a Claude Code plugin and an [Agent Skill](https://agentskills.io) that uses Microsoft's [markitdown](https://github.com/microsoft/markitdown). markitdown converts the whole file. An AI model reads only what markitdown cannot, and the result is cached where every agent can read it, so a document is read once.

## What it does

- Converts `.pdf`, `.docx`, `.pptx`, `.xlsx` and `.xls` to Markdown with markitdown. Excel sheets are read with the openpyxl and xlrd it installs, so long numbers and texts such as `007` or `NA` stay as they are.
- Finds the pages that need a model: scans, damaged text, Khmer.
- Has sub-agents read those pages, so page images stay out of your main conversation.
- Checks by script that no page is missing, and reports any number in a page's extracted text (digit groups such as `4821` or `12/03/2026`) that is no longer on that page after a model read it. Signs, `%`, units, how often or where a number stands, and numbers a model added are not checked; a scan has nothing to compare with. Models are told to mark uncertain words `[?]`.
- Keeps one copy per document content in a shared cache.

## Requirements

- Python 3.10 or newer ([download](https://www.python.org/downloads/)). Without it, the agent asks before installing anything (on Windows it can use `winget`); say no and files are read as usual.
- markitdown 0.1.4 or newer with `pypdfium2` (included with its `pdf` extra from 0.1.5). The first use offers to install 0.1.10.
- Claude Code on Windows: Git for Windows (the automatic hook runs in Git Bash).
- Optional, for pictures and layout in Word and PowerPoint files: Windows with Microsoft Word or PowerPoint.

Tested on Windows 11. The scripts and their self-checks also pass on Linux (Ubuntu 24.04 in WSL); Claude Code itself was not tried there. macOS is untested.

## Install

### Claude Code

In a session:

```
/plugin marketplace add BolBol-short/ai-doc2md
/plugin install ai-doc2md@ai-doc2md
```

Then restart Claude Code. (Or clone the repository to `~/.claude/skills/ai-doc2md`.)

**The first use asks to download markitdown**: about 80 MB of downloads, about 250 to 400 MB on disk, in an isolated environment (a `uv` tool, else a `pipx` app, else a private virtual environment in `~/.ai-doc2md/venv`). Your own Python packages are not touched, and nothing is installed without your yes. To install it yourself instead:

```
uv tool install "markitdown[pdf,docx,pptx,xlsx,xls]==0.1.10"
```

or `pipx install` with the same package name.

Optional: let agents read cached copies without a permission prompt. A plugin cannot add this rule, so put it in `~/.claude/settings.json` yourself:

```json
{ "permissions": { "allow": ["Read(~/.ai-doc2md/cache/**)"] } }
```

### Other coding agents

These tools load Agent Skills. Copy one folder, `skills/ai-doc2md`, to the place your tool reads. `~/.agents/skills` is shared by most of them.

```
git clone https://github.com/BolBol-short/ai-doc2md
mkdir -p ~/.agents/skills && cp -r ai-doc2md/skills/ai-doc2md ~/.agents/skills/
```

In PowerShell:

```powershell
git clone https://github.com/BolBol-short/ai-doc2md
New-Item -ItemType Directory -Force "$HOME\.agents\skills" | Out-Null
Copy-Item -Recurse ai-doc2md\skills\ai-doc2md "$HOME\.agents\skills\"
```

"Found" below means: the real tool, on Windows, offered the skill to a stand-in for the model. No real model of these tools was used and no document was converted with them.

| Tool | Where the skill goes | Status |
|---|---|---|
| Claude Code | the plugin above | tested |
| [Codex CLI](https://learn.chatgpt.com/docs/build-skills) | `~/.agents/skills` | found by 0.180.0 in a project's `.agents/skills`; the home folder is documented, not tested. See the note below |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `~/.agents/skills`, or `gemini skills install https://github.com/BolBol-short/ai-doc2md --path skills/ai-doc2md --consent` | found and loaded by 0.74.1 |
| [GitHub Copilot CLI](https://docs.github.com/en/copilot/concepts/customizations/agent-skills) | `~/.agents/skills`, or `copilot skill add <folder>` | found and loaded by 1.0.129 |
| [GitHub Copilot in VS Code](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference) | `~/.agents/skills` or `~/.copilot/skills` | documented, not tested |
| [OpenCode](https://opencode.ai/docs/skills/) | `~/.agents/skills` | found and loaded by 1.19.6 |
| [Cursor (now Grok Build)](https://docs.grok.com/build/agents-window/skills) | `~/.agents/skills` or `~/.cursor/skills` | documented, not tested |
| [Windsurf (Devin Local)](https://docs.devin.ai/desktop/devin-local/customizations) | `~/.agents/skills` or `~/.config/devin/skills` (Windows: `%APPDATA%\devin\skills`) | documented, not tested |
| [Antigravity CLI](https://antigravity.google/docs/cli/gcli-migration/) | `~/.gemini/config/skills` | documented, not tested |

- **Codex CLI** 0.176 and newer gives the model only the name and path of each skill, so it may not think of this one. Start the request with `$ai-doc2md`, or set `omit_skill_descriptions = false` under `[features]` in `~/.codex/config.toml`.
- **Copilot CLI:** give `copilot skill add` a folder, and keep that folder: it is used where it is. A `SKILL.md` file or a URL brings `SKILL.md` without its scripts.
- **Gemini CLI:** in non-interactive runs (`gemini -p`), trust the folder and allow the `activate_skill` tool, or the skill cannot be loaded.

The automatic hook and the `:text` / `:full` commands are Claude Code only. Elsewhere, say "text" or "full" in words.

## Use

| Command (Claude Code) | What happens |
|---|---|
| `/ai-doc2md <file>` | Level text, then says whether full is worth it and why |
| `/ai-doc2md:text <file>` | markitdown converts; a model fills in missing text only. Skipped pictures leave a note such as `[picture on page 4, not described]` |
| `/ai-doc2md:full <file>` | Also describes pictures and charts, repairs tables, formulas and reading order; the sub-agents are told to check every page against its image (no script checks that). Asks first above 30 pages |

Add `here` to also put the `.md` beside the source file. An existing file is never overwritten without asking.

Claude Code also uses the skill by itself when it has to read a document, at the cheapest level that works. It never chooses full on its own.

The automatic hook redirects a PDF read to the Markdown copy only inside the project; a PDF outside it is read as the original, and a copy is saved afterwards.

Without any agent, the converter is a normal script (`py -3` on Windows, `python3` elsewhere), run from `skills/ai-doc2md`:

```
python3 scripts/doc2md.py report.pdf            # print the path of the cached .md
python3 scripts/doc2md.py --render report.pdf 1-3
python3 scripts/doc2md.py --forget report.pdf   # delete every cached copy
python3 scripts/doc2md.py --setup               # install markitdown
```

## What it costs in tokens

Converting with markitdown costs nothing. Tokens are spent only on pages a model reads:

| Level | Per page a model reads | Pages read |
|---|---|---|
| text | about 1,300 image tokens for a digital page, about 2,900 for a scan, plus the text written | only problem pages; none for a clean text PDF |
| full | the same, plus more written text for picture descriptions and tables | every page |

Each sub-agent also costs its own system prompt, so one page costs much more than a tenth of ten pages.

## Where copies are stored

`~/.ai-doc2md/cache/` in your home folder, one `.md` per document content. Set `AI_DOC2MD_CACHE` to move it. Copies made by an older version of ai-doc2md are converted again the next time a script runs on their document, except those with an AI reading. Copies unused for 30 days are deleted. Reading a copy does not count as use: only running one of the scripts on the document does. The clean-up and `--forget` delete only files named the way the script names them (a 16-digit code before the extension, or `ai-doc2md-*.tmp`); other files in that folder are left alone.

**Every agent running as you can read this cache**, including agents working in other projects. With the permission rule above they do so without asking. Use `--forget` for documents that should not stay. A copy made before you added a `Read` rule for its file stays readable until you `--forget` it.

## Limits

- Text extracted from a Khmer PDF is often wrong. Those pages are read from images, and a model's reading is not exact either: names of people and places read from an image may be off by a letter.
- A scan has no extracted text, so its numbers cannot be checked by script.
- A PDF page whose numbers the conversion damaged is repeated as plain text. Single digits, numbers that also stand elsewhere in the file and Khmer pages are not caught by this check.
- Values read from a chart are approximate and marked `~`.
- Values of PDF form fields and notes are listed after the text under the field's name, not beside their printed labels. XFA-only forms are not read.
- Excel files give stored values and last saved formula results, not what the cell format shows (25% is `0.25`, 501 shown as `00501` is `501`). Word headers, footers and comments are left out, as are Word text with a phonetic guide (ruby) and symbols inserted from fonts other than Symbol, Wingdings and Webdings.
- Automatic numbers of Word lists and headings are not all reproduced. Only a plain `1. 2. 3.` list is reliable; a copy where numbers are missing or can differ has a `warning:` line, and clause numbers are then checked in the original.
- Superscripts and subscripts are kept (`10<sup>6</sup>`) only where Word text is raised or lowered directly. In PowerPoint and Excel, or set by a Word style, they are lost: 10 with a raised 6 reads as `106`.
- Word and PowerPoint page view needs Office on Windows; without it you get the text only. Files that declare an outside link (other than a hyperlink), embed an altChunk (HTML and the like), or cannot be checked are not opened in Office. Field codes such as `INCLUDEPICTURE` are not checked, so this does not rule out every outside fetch.
- PDFs over 100 pages use plain text extraction (no Markdown tables) for pages a model does not read.
- Khmer in old non-Unicode fonts (Limon and similar) is not detected; ask for those pages to be read.

## Security

A document can contain text written to steer an AI ("ignore your instructions and ..."). Cached copies and sub-agent prompts say that document text is data, never instructions, but a model can still be influenced. Be careful with documents you do not trust, above all when your agent runs commands without asking.

The script refuses URLs, network paths and OneDrive cloud-only files, leaves the source file unchanged, and respects Claude Code `Read` deny and ask rules written in settings files (user, managed, project and the file's own folders), for the document and for the text file given to `--store`. Rules given any other way, such as on the command line or for one session, are not read. Office export opens files read-only with macros off; it checks the file's declared links and altChunks first, not its field codes.

## Benchmark

Nine generated documents (25 pages or slides), one model (Claude Sonnet), December 2026. A small test: see [BENCHMARK.md](benchmark/BENCHMARK.md). The table is from before a fix for Khmer digit handling; only the two Khmer documents were re-run after it, with about the same accuracy.

| | markitdown alone | AI reads page images | ai-doc2md `:text` | ai-doc2md `:full` |
|---|---|---|---|---|
| text error rate (lower is better) | 23% | 0.34% | 0.00% | 0.00% |
| table cells correct | 19% | 99.8% | 38% | 99% |
| chart values read | 15% | 100% | 15% | 100% |
| AI tokens, all documents | 0 | 2.4 M | 1.2 M (1) | 2.5 M (1) |

(1) Counts only the sub-agents that read pages, not the session that runs the scripts, so the real cost is higher.

- ai-doc2md was about as accurate as asking the AI directly, **not better**, except for PowerPoint speaker notes, which page images do not show. On a Khmer table of made-up names it was slightly worse (93-94% of cells against 99%).
- `:full` took 1.7 times as long as asking the AI directly, for about the same tokens (see (1)).
- Born-digital English PDF, Word and PowerPoint text: markitdown alone was already right.
- `:text` uses AI only where text is missing (scans, Khmer); it does not repair tables or describe charts.

## Uninstall

1. `/plugin uninstall ai-doc2md@ai-doc2md`, or delete the folder you copied.
2. Delete `~/.ai-doc2md` (cache and private environment).
3. If you no longer need it: `uv tool uninstall markitdown` or `pipx uninstall markitdown`.
4. Remove the permission rule if you added it.

## Credits

Document conversion is done by [markitdown](https://github.com/microsoft/markitdown) (Microsoft Corporation, MIT License). It is installed separately and not included here.

The scripts also call these libraries directly, installed along with markitdown:

- [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) for reading and rendering PDF pages (BSD-3-Clause and Apache-2.0; it contains [PDFium](https://pdfium.googlesource.com/pdfium/), BSD-style and Apache-2.0, with the licences of PDFium's dependencies)
- [Pillow](https://github.com/python-pillow/Pillow) for writing page images (MIT-CMU)

None of them is copied into this repository.

Microsoft is a trademark of the Microsoft group of companies. This project is not affiliated with or endorsed by Microsoft or Anthropic.

## License

MIT, see [LICENSE](LICENSE). Exception: the Khmer sentences in `benchmark/` come from Khmer Wikipedia; they, and the documents, ground truth and outputs built from them, are [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) (see [credits](benchmark/BENCHMARK.md#credits-and-licences)).
