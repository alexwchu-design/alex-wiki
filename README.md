# Alex Wiki

**Can a second AI agent pick up your project without reading your previous chat?** This starter kit gives you a way to find out. Give one agent two short notes. Correct a detail. Then ask a fresh agent what changed and which commitments still stand.

[Download the starter kit with code](https://github.com/alexwchu-design/alex-wiki/raw/refs/heads/main/Alex-Wiki-Starter.zip) · [Copy the setup prompt](starter-kit/Start-My-Wiki.txt) · [Browse the Python tools](starter-kit/tools/README.md) · [Read the article](Inside-Alex-Wiki.md)

## Try it with a fictional project

1. Open the [starter guide](starter-kit/README.md) and give your agent the two notes from the first snapshot. It will build a small, linked Markdown wiki.
2. Add the [correction](starter-kit/02-after/raw/2026-03-06-correction.md) and ask the agent to update only what changed.
3. Start a fresh chat with access to the finished folder. Ask for the current event date, the date on file before the correction and the status of the printing request. Check the answers against the guide.

You can also browse the [first wiki](starter-kit/01-before/wiki/index.md) and the [corrected wiki](starter-kit/02-after/wiki/index.md) directly. Every example is fictional.

## Search the example locally

The ZIP includes [the Python code](starter-kit/tools/wiki.py), [usage instructions](starter-kit/tools/README.md) and [tests](starter-kit/tools/test_wiki.py). With Python 3.9 or later and SQLite FTS5, run these commands from the unzipped folder. If you cloned this repository, change to `starter-kit/` first.

```sh
python3 tools/wiki.py search 02-after "printing"
python3 tools/wiki.py resume 02-after
python3 tools/wiki.py recall 02-after --as-of 2026-03-04
python3 tools/wiki.py recall 02-after --as-of 2026-03-04 --known 2026-03-06
```

The two lookups ask about the same day. The first returns April 18, the date in the notes at the time. The second uses the correction received two days later and returns April 25. You can also compare snapshots, check file links and request JSON output for your own agent.

## Build your own

Copy the prompt below into an assistant that works with files. Start with one nonconfidential project. Keep your own notes in a new private folder outside this public repository.

```text
Build me a personal Markdown wiki using Andrej Karpathy’s LLM Wiki
(https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f). If you can’t
open the guide, follow the instructions below.

First, ask me in one message which project to start with, what three questions I
want answered, which two notes to use, what to leave out and where to save the
wiki. Wait for my reply.

Then build the wiki in a new private folder. Use only the notes I approve. If I
need to remove anything, ask me for a clean copy first. Keep those originals
unchanged in raw/. Write a dated summary of each in wiki/sources/ and link it to
the original. Create wiki/index.md with my three questions as links to the pages
that answer them.

Start the project page with “Resume here.” Show what we decided, what’s still a
proposal and what happens next. Link to a page for each person involved, a decision
log and a task list. Give each task a stable ID. Include the owner and due date
when known. Cite each fact and mark gaps as unknown.

For date lookups, also save the decisions as a JSON array in wiki/decisions.json.
Give each entry a unique id, subject, key, text, state (confirmed, proposed or
disputed), source (a Markdown path relative to the project folder), valid_at
(effective date) and recorded_at (date learned). Use YYYY-MM-DD. Leave undated
items in the written log until verified. For a confirmed correction, keep the same
subject and key, and set supersedes to the earlier ID.

Write AGENTS.md so the next agent knows to read the index first, update existing
pages when new notes arrive, link corrections to earlier decisions and record
changes in wiki/log.md. Flag contradictions and check for broken links.

Reopen the files and answer my three questions using only the wiki. Show me the
evidence. If you can’t save files, give me a ZIP or the full contents of each file
with its path.
```

## How it works

I started with [Andrej Karpathy’s LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f). The original notes, linked pages and instructions for updating them are kept separate. I added a “Resume here” section, stable task IDs and a decision history so a correction survives a change of agent.

| When you want to… | Start here |
| --- | --- |
| Understand what another agent should do | [Agent instructions](starter-kit/02-after/AGENTS.md) |
| Pick up a project | [Resume here](starter-kit/02-after/wiki/concepts/postcard-workshop.md) |
| Check an earlier answer against its correction | [Decision history](starter-kit/02-after/wiki/decisions.md) |
| See what’s still open | [Task list](starter-kit/02-after/wiki/work-todos/2026-03.md) |
| Trace an assignment to a person | [Person page](starter-kit/02-after/wiki/people/sam-rivera.md) |
| Review a suggested automation | [Inactive review plan](starter-kit/02-after/wiki/Automations/review.md) |

The [article](Inside-Alex-Wiki.md) explains my larger setup, including agent handoffs and scheduled reviews. The public code is a portable, read-only version of the local tools. The search index stays in memory. There are no external account connections, private records or scheduled jobs in this kit.

## What would you improve?

If you could show me only five changes each morning, how would you choose them? What do you let your agents edit without review? I’d welcome an issue with a fictional example or an anonymized prompt.

The [companion X post](X-post.txt) and [downloadable HTML article](Alex-Wiki-X-Article.html) are included. Save the HTML file and open it locally to copy the headline, post, article or setup prompt.
