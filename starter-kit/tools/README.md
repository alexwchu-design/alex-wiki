# Search your wiki locally

Run these commands from the **unpacked starter kit** or the repository’s `starter-kit` folder. You need Python 3.9 or newer. Search uses SQLite FTS5. The other commands work without the FTS5 extension. No package installation, model key or online account is needed.

## Try the workshop example

```sh
python3 tools/wiki.py search 02-after "When is the workshop?"
python3 tools/wiki.py search 02-after "printing" --scope raw
python3 tools/wiki.py search 02-after "CARD-02" --json
python3 tools/wiki.py resume 02-after
python3 tools/wiki.py check 02-after
python3 tools/wiki.py health 02-after
python3 tools/wiki.py changes 01-before 02-after
```

On Windows, use `py -3` in place of `python3`.

The first search returns matching wiki sections with file paths, heading line numbers and excerpts. Current decisions come first. When nothing contains every word, it shows the sections that contain the most of them and labels them as partial matches. The second goes straight to the original notes. Look for what the committee actually promised. The reply confirms an agenda item. No vote is recorded.

## Reconstruct what was known

```sh
python3 tools/wiki.py recall 02-after --as-of 2026-03-04
python3 tools/wiki.py recall 02-after --as-of 2026-03-04 --known 2026-03-06
```

Both commands ask which workshop date was in effect on March 4. The first uses only information recorded by March 4 and returns **April 18**. The second includes the March 6 correction and returns **April 25**.

The [example ledger](../02-after/wiki/decisions.json) has one row per assertion. Each row contains a unique ID, subject, key, state, text, source path, effective date (`valid_at`) and recording date (`recorded_at`). A confirmed correction may point to an earlier ID with `supersedes`. Keep the subject and key identical for the two rows. Record sources relative to the folder containing `raw/` and `wiki/`. Append corrections after the entries they replace.

Five optional fields are worth using. `decided_by`, `why` and `alternatives` explain a decision to someone who was not there. `review_on` marks a fact to recheck, and `invalid_at` is the date it stops applying. When a proposal is approved or declined, add a confirmed row that supersedes it. Each value is one line of text.

If a row is incomplete, `recall`, `check` and `health` stop and name the row to fix. Skipping a broken correction would bring back the fact it replaced. `search` still covers the pages and tells you the decisions were left out.

The blank wiki does not include this file. Add `wiki/decisions.json` only if you want lookups by date.

## Use your own files

Replace `02-after` with the path to your private wiki, such as a filled-in copy of [my-wiki](../my-wiki/AGENTS.md). Keep it outside the public repository. The folder needs a `wiki/` folder inside it.

| Command | What it does |
| --- | --- |
| `search` | Finds sections in `wiki/` and current decisions. Choose `--scope notes` for dated summaries and the change log, `--scope raw` for original Markdown notes, or `--scope all` for all three. Set `--limit 10` for more results. |
| `resume` | Shows each “Resume here” section on working pages, including its subheadings. |
| `recall` | Reads `wiki/decisions.json`. Without dates it uses today. With only `--as-of`, it uses what was recorded by that date. Add `--about "printing"` to narrow the list. Proposals and disputed facts keep their labels, and conflicting confirmations are flagged. |
| `check` | Checks links to local files and the decision records. External URLs and heading anchors are skipped. |
| `health` | Runs `check`, then lists overdue reviews, long pages, inbox notes, conflicts and pages nothing links to. A link to a folder counts for the pages directly inside it. Use it before a weekly review. |
| `changes` | Compares every file in two folders, including PDFs. Lists added, edited or removed files and flags edits or removals of original notes. |

Add `--json` to any command for an agent to consume. An empty result is an empty array. Exit code 0 means the command completed, 1 means `check` found a problem and 2 means an invalid argument, folder or decision record. `check` and `health` list any page they could not read.

An empty search does not prove the wiki has no answer. Try another word, then open the page that [Start here](../my-wiki/wiki/start-here.md) names.

## How search works

[wiki.py](wiki.py) builds a temporary SQLite full-text index for each search. It splits Markdown at headings and uses BM25 to rank titles, aliases, headings, summaries and body text. It reads optional title, aliases, tags, keywords and summary fields between opening and closing `---` lines. Search terms are literal words with English stemming. A result can mention an old decision. Check the linked source or use the dated ledger to decide what applies.

This portable edition is intended for small text collections. It loads UTF-8 Markdown into memory and skips hidden files, symlinks, fenced code blocks and files named `_template.md`. It names any page it cannot read. It performs no network requests and writes no cache. Pages can link to PDF, Word or spreadsheet files, but search does not read them. It does not infer approvals, edit notes or install recurring jobs.

## Run the tests

```sh
python3 -B tools/test_wiki.py
```

The [test suite](test_wiki.py) covers the two snapshots, the blank wiki, corrections, conflicts, expiry dates, search scopes, stable IDs and broken links.
