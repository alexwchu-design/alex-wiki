# Search your wiki locally

Run these commands from the **unpacked starter kit** or the repository’s `starter-kit` folder. You need Python 3.9 or newer. Search uses SQLite FTS5. The other commands work without the FTS5 extension. No package installation, model key or online account is needed.

## Try the workshop example

```sh
python3 tools/wiki.py search 02-after "printing"
python3 tools/wiki.py search 02-after "printing" --scope raw
python3 tools/wiki.py search 02-after "CARD-02" --json
python3 tools/wiki.py resume 02-after
python3 tools/wiki.py check 02-after
python3 tools/wiki.py changes 01-before 02-after
```

The first search returns matching wiki sections with file paths, heading line numbers and excerpts. The second goes straight to the original notes. Look for what the committee actually promised. The reply confirms an agenda item. No vote is recorded.

## Reconstruct what was known

```sh
python3 tools/wiki.py recall 02-after --as-of 2026-03-04
python3 tools/wiki.py recall 02-after --as-of 2026-03-04 --known 2026-03-06
```

Both commands ask which workshop date was in effect on March 4. The first uses only information recorded by March 4 and returns **April 18**. The second includes the March 6 correction and returns **April 25**.

The [example ledger](../02-after/wiki/decisions.json) has one row per assertion. Each row contains a unique ID, subject, key, state, text, source path, effective date (`valid_at`) and recording date (`recorded_at`). A confirmed correction may point to an earlier ID with `supersedes`. Keep the subject and key identical for the two rows. Record sources relative to the folder containing `raw/` and `wiki/`. Append corrections after the entries they replace.

## Use your own files

Replace `02-after` with the path to your private project folder. Keep it outside the public repository. Use the Markdown layout created by the [setup prompt](../Start-My-Wiki.txt). The example’s [instructions](../02-after/AGENTS.md) describe how a writing agent can maintain the files.

| Command | What it reads |
| --- | --- |
| `search` | Markdown sections in `wiki/`. The default scope is `pages`. Choose `--scope notes` for dated summaries and the change log, `--scope raw` for original Markdown notes, or `--scope all` for all three. Set `--limit 10` for more results. |
| `resume` | Sections headed “Resume here” on working pages. |
| `recall` | Optional `wiki/decisions.json`. Without dates it uses today. With only `--as-of`, the recording cutoff defaults to that date. Proposals and disputed facts retain their labels. Conflicting confirmations are flagged. |
| `check` | Simple inline links to local Markdown files and the optional ledger. Validates unique decision IDs, source paths and correction targets. External URLs and heading anchors are skipped. |
| `changes` | Two folders. Lists added, edited or removed files and flags edits or removals of original notes. |

Add `--json` to any command for an agent to consume. An empty result is an empty array. Exit code 0 means the command completed, 1 signals broken links and 2 indicates an invalid argument, unreadable file or invalid ledger.

## How search works

[wiki.py](wiki.py) builds a temporary SQLite full-text index for each search. It splits Markdown at headings and uses BM25 to rank titles, aliases, headings, summaries and body text. It reads optional single-line title, aliases, tags, keywords and summary fields between opening and closing `---` lines. Search terms are literal words matched together in one section using English stemming. A result can mention an old decision. Check the linked source or use the dated ledger to decide what applies.

This portable edition is intended for small text collections. It loads UTF-8 Markdown into memory and skips hidden files, symlinks and fenced code blocks. It performs no network requests and writes no cache. It does not read PDF, Word or spreadsheet files, infer approvals, edit notes or install recurring jobs.

## Run the tests

```sh
python3 -B tools/test_wiki.py
```

The [test suite](test_wiki.py) covers the two snapshots, corrections, conflicts, search scopes, stable IDs and broken links.
