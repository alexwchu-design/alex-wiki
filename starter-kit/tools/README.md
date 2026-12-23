# Search your wiki locally

Run these commands from the **unpacked starter kit** or the repository’s `starter-kit` folder. You need Python 3.9 or newer. Search uses SQLite FTS5. The other commands work without the FTS5 extension. No package installation, model key or online account is needed.

## Prepare for a meeting

```sh
python3 tools/wiki.py person 03-six-months "Dr. Mira Vale"
python3 tools/wiki.py person 03-six-months "Mira Vale" --json
```

Try [the meeting test](../test-your-agent.md#six-months-later) before sharing the answer key. The tool returns evidence for the brief. The agent still needs to open the sources, check for later corrections and explain what remains unknown.

Use the [person template](../my-wiki/wiki/people/_template.md) and [example](../03-six-months/wiki/people/mira-vale.md) as a guide.

1. Give each person one Markdown page in `wiki/people/`. Use their full name as the metadata title or first heading. Put known aliases in a comma-separated list like `aliases: [Mira Vale, Dr. Vale]`. Capitalization and extra spaces do not matter. Zero matches or a shared alias, such as “Dr. Vale” in the example, stops the lookup. Confirm the identity first.
2. Under `## Relationship`, record how you met and your last direct contact. Under `## Open questions`, record the unresolved issue. Cite the dated evidence for each. Keep earlier history in a separate section.
3. Under `## Commitments`, link stable IDs like `[FORUM-02](../work-todos/2026-09.md)`. Use the [monthly task table](../my-wiki/wiki/work-todos/_template.md) with six columns. The command finds the most recent matching row through the current month by exact ID. A missing source, duplicate current row or apparent reopening after closure needs review. Always verify the source before relying on the status.
4. Under `## Decisions`, link `[D-17](../decisions.md#d-17)` to a `## D-17` heading, or `[D-01](../decisions.json)` to a ledger entry. For Markdown, update the link when a decision changes. For the ledger, confirmed replacements are followed automatically.

Only the named sections and explicitly linked records are collected. A missing link may leave something out. Use `search` to check recent notes as well. This command does not infer a relationship from name mentions.

## Try the workshop example

```sh
python3 tools/wiki.py --version
python3 tools/wiki.py search 02-after "Did the committee approve printing?"
python3 tools/wiki.py search 02-after "When is the workshop?" --limit 1
python3 tools/wiki.py search 02-after "printing" --scope raw
python3 tools/wiki.py search 02-after "CARD-02" --json
python3 tools/wiki.py resume 02-after
python3 tools/wiki.py check 02-after
python3 tools/wiki.py health 02-after
python3 tools/wiki.py changes 01-before 02-after
```

On Windows, use `py -3` in place of `python3`.

The printing question follows the workshop index to the project page. The committee acknowledged the request and put it on an agenda. Approval is unknown. The next question finds the corrected date, April 25. Use `--scope raw` to check the original notes.

## How questions find their pages

- In `wiki/index.md`, use a linked question like `[Is it approved?](concepts/workshop.md)`. In `wiki/start-here.md`, put the question in the first table column and its link in the second. End the question with a question mark.
- A unique exact match opens the first nonempty section or a linked heading. Case, extra spaces and a final question mark do not affect the match. Use simple lowercase heading anchors with hyphens. The current month’s `work-todos/` link resolves to `YYYY-MM.md`.
- The tool looks only at loaded working pages and the root `AGENTS.md`. It returns an excerpt with `routed: true`. If a target file is missing it names the expected path. Other questions use local full-text search.
- `wiki/now.md` uses a `for_date` field in its opening metadata. A linked priority question for a past, future, missing or invalid date reports unverified priorities. Keyword results carry a date status. The day and month come from the computer’s local clock. Check the owner’s time zone when it differs.
- Exact IDs such as `CARD-02` and `TEAM-REVIEW` remain required in partial matches. Use uppercase codes or hyphenated IDs with digits. A missing code with a common keyword returns no unrelated task.

## Reconstruct what was known

```sh
python3 tools/wiki.py recall 02-after --as-of 2026-03-04
python3 tools/wiki.py recall 02-after --as-of 2026-03-04 --known 2026-03-06
python3 tools/wiki.py recall 02-after --markdown
```

The first two commands ask which workshop date was in effect on March 4. The first uses only information recorded by March 4 and returns **April 18**. The second includes the March 6 correction and returns **April 25**.

The third prints a Markdown view, including the reason and decision maker when recorded. Its links are relative to `wiki/`. Review the result before using it in `wiki/decisions.md`. Keep the ledger as the single editable history for those entries. The command never writes a file.

The [example ledger](../02-after/wiki/decisions.json) has one row per assertion. Each row contains a unique ID, subject, key, state, text, source path, effective date (`valid_at`) and recording date (`recorded_at`). A confirmed correction may point to an earlier ID with `supersedes`. Keep the subject and key identical for the two rows. Record sources relative to the folder containing `raw/` and `wiki/`. Append corrections after the entries they replace.

Five optional fields are worth using. `decided_by`, `why` and `alternatives` explain a decision to someone who was not there. `review_on` marks a fact to recheck, and `invalid_at` is the date it stops applying. When a proposal is approved or declined, add a confirmed row that supersedes it. Each value is one line of text. An end date must be strictly later than the effective date. Expired rows stay in dated recall and are excluded from current decision search. Cite original evidence for a decision. An inbox suggestion cannot serve as its source.

If a row is incomplete, `recall`, `check` and `health` stop and name the row to fix. Skipping a broken correction would bring back the fact it replaced. `search` still covers the pages and tells you the decisions were left out.

The blank wiki does not include this file. Add `wiki/decisions.json` only if you want lookups by date.

## Use your own files

Replace `02-after` with the path to your private wiki, such as a filled-in copy of [my-wiki](../my-wiki/AGENTS.md). Keep it outside the public repository. The folder needs a `wiki/` folder inside it.

| Command | What it does |
| --- | --- |
| `search` | Finds sections in `wiki/` and current decisions. Choose `--scope notes` for dated summaries and the change log, `--scope raw` for original Markdown notes, or `--scope all` for those three together. Only `--scope inbox` returns suggestions, labeled `unapproved`. `--limit` caps the combined output, including ledger hits. |
| `person` | Collects a meeting brief from one name, linked task IDs and decisions. Requires a unique match. |
| `resume` | Shows each “Resume here” section on working pages, including its subheadings. |
| `recall` | Reads `wiki/decisions.json`. Use `--markdown` for a readable view. Without dates it uses today. With only `--as-of`, it uses what was recorded by that date. Add `--about "event date"` to narrow the list. Proposals and disputed facts keep their labels, and conflicting confirmations are flagged. |
| `check` | Checks links to local files and the decision records. External URLs and heading anchors are skipped. |
| `health` | Runs `check`, then lists overdue reviews, long pages, inbox notes, conflicts and pages nothing links to. A link to a folder counts for the pages directly inside it. Use it before a weekly review. |
| `changes` | Compares all visible files in two wiki folders, including PDFs and linked evidence outside `raw/`. Lists added, edited or removed files and flags edits or removals of original notes. |

Add `--json` to any command for an agent to consume. Choose either `--json` or `--markdown` for recall. An empty JSON result is an empty array. Exit code 0 means the command completed, 1 means `check` found a problem and 2 means an invalid argument, folder or decision record. `check` and `health` list any page they could not read.

An empty search does not prove the wiki has no answer. Try another word, then open the page that [Start here](../my-wiki/wiki/start-here.md) names.

## Full-text fallback

[wiki.py](wiki.py) builds a temporary SQLite full-text index for each search. It splits Markdown at headings and uses BM25 to rank titles, aliases, headings, summaries and body text. It reads optional title, aliases, tags, keywords and summary fields between opening and closing `---` lines. Metadata is kept out of body snippets. Search terms are literal words with English stemming. When no section matches every word, partial hits are labeled and ranked by matched word count. Matching decisions can take up to two result slots. A result can mention an old decision. Check the linked source or use the dated ledger to decide what applies.

This portable edition is intended for small text collections. It loads UTF-8 Markdown into memory and skips hidden files, symlinks, fenced code blocks and files named `_template.md`. It names any page it cannot read. It performs no network requests and writes no cache. Pages can link to PDF, Word or spreadsheet files, but search does not read them. It does not infer approvals, edit notes or install recurring jobs.

## Run the tests

```sh
python3 -B tools/test_wiki.py
```

The [test suite](test_wiki.py) checks person matching, commitments across months, the two workshop snapshots, the blank wiki, question links, corrections, date boundaries, inbox isolation, search limits, stable IDs and broken links. The repository also checks the published prompt copies and every file in the ZIP.
