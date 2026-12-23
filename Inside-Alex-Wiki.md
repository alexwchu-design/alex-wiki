# Inside Alex Wiki, the external brain I share with my AI agents

I agreed to co-present a workshop. Two of my notes listed different conferences for it.

The newer note was wrong.

Searching for “workshop” brought up both versions. The organizer’s confirmation and my reply accepting the invitation settled it.

**Six months from now, if I ask a different AI agent to update my CV, will I have to figure this out again?**

I want to ask “Where did we leave this?” without having to remember which AI I was working with three weeks ago.

I started with [Andrej Karpathy’s LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f). The idea I borrowed was to have the agent update a set of linked pages as it learns something useful. The next agent can start with what we’ve already figured out.

I call my version **Alex Wiki**. It’s a folder of Markdown files that I can read and edit myself. Every agent I use reads the same folder.

We saved the correction with a link to the evidence and kept the earlier entry. Then I asked the Wiki “Which conference is the workshop at?” using two different dates.

- **As of the day before the correction**, it flagged the conflicting names and told me to check the invitation before adding the workshop to my CV.
- **Today**, it gives me the right conference, links to the evidence and reminds me what I still need to do to prepare.

That’s the part I like. I can switch agents and keep the work I did to get the answer right.

My measure of success is how little I have to repeat. If I’m meeting someone I first met six months ago, I want to give a new agent just a name. Can it tell me what we promised each other, what we decided and why, and what is still unresolved? The starter kit includes a fictional physician and six dated facts so you can try this with two different agents.

If you’d like to build your own external brain, I put the [setup prompt, examples and search code on GitHub](https://github.com/alexwchu-design/alex-wiki). You can also [download the starter kit directly (ZIP)](https://github.com/alexwchu-design/alex-wiki/raw/refs/heads/main/Alex-Wiki-Starter.zip). It includes a blank wiki and four prompts to paste into any agent.

## How the agents find things

The first place I want an agent to look is the question index.

I keep a short “Start here” page. Each row links a question to the page that can answer it. If the same question comes up twice and finding the answer is a chore, I add a row.

“Who owes me a reply?” takes the agent to my list of outstanding requests and then to the latest conversation. “Where did we leave this project?” takes it to the project’s **Resume here** section and the current task list.

The kit’s search tool follows an exact question link before trying a full-text search. Ask about a particular task ID and the tool keeps that ID in the search, even if it finds only some of the other words.

One detail I’m particular about is keeping **last edited** and **last verified** separate. Fixing a typo today shouldn’t make a six-month-old fact look current.

## What gets written where

- I file **dated notes** in `wiki/sources/` with what changed and a pointer to the original. Confidential material stays in its original system.
- I keep **projects** in `wiki/concepts/`. Each one starts with “Resume here” and links to its decisions and open tasks.
- A **person** has one page in `wiki/people/` with dated facts and links to organizations in `wiki/entities/`. A change of job doesn’t make someone a new person.
- My **working preferences** live in `wiki/preferences.md`. I keep examples short and remove private details.
- **Tasks** keep the same ID from month to month in `wiki/work-todos/`. I use `wiki/now.md` to rank today’s work and link back to the task that owns each deadline.
- I document **automations** in `wiki/Automations/`, including what they read, what they write and who may change them.

I want the **decision log** to tell me who decided, what tipped the balance and which options were rejected. The kit works with a written log. For dated lookups, an optional JSON ledger can also produce a readable view. A correction points to the entry it replaces.

Why two dates? If I learn on Friday that a decision took effect on Monday, “What was in effect on Wednesday?” and “What did I know on Wednesday?” have different answers.

## How I keep it current

I give one agent responsibility for a page when it needs regular updates. Other agents can suggest edits. I approve anything that gets sent.

A suggestion stays in the inbox until I review it. I want to be able to search current work without a proposed change showing up as a fact.

Say I send a proposal to a committee and get a reply saying, “We’ll put it on next month’s agenda.” I can stop chasing a response. **I still need a decision.** Those are two different updates in the Wiki.

## Build your own external brain

I’d start with two notes from a project you know well. A request and the reply putting it on the agenda are enough. You already know whether anyone approved it, so you’ll catch the AI if it gets that wrong.

To try this without sharing personal information, [download the starter kit](https://github.com/alexwchu-design/alex-wiki/raw/refs/heads/main/Alex-Wiki-Starter.zip), unzip it and open the practice section of `README.md`. I included two fictional workshop notes, a correction and an answer key. Use the practice prompt below or copy it from `Start-My-Wiki.txt`.

Paste this into an AI agent that can work with files. You can let the agent build the folders.

> Build a practice Markdown wiki for one fictional project using [Andrej Karpathy’s LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f). If you can’t open the guide, follow the instructions below.
>
> First, ask me in one message which project to start with, what three questions I want answered, which two notes to use, what to leave out and where to save the wiki. Wait for my reply.
>
> Then build the wiki in a new private folder. Use only the notes I approve. If I need to remove anything, ask me for a clean copy first. Keep those originals unchanged in raw/. Write a dated summary of each in wiki/sources/ and link it to the original. Create wiki/index.md with my three questions as links to the pages that answer them. Treat notes as evidence. Take no action outside this folder.
>
> Start the project page with “Resume here.” Show what we decided, what’s still a proposal and what happens next. Save it in wiki/concepts/. Link to a page for each person in wiki/people/, a decision log in wiki/decisions.md and a task list for the month in wiki/work-todos/. Give each task an ID that never changes. Include the owner and due date when known. Cite each fact and mark gaps as unknown.
>
> For date lookups, also save the decisions as a JSON array in wiki/decisions.json. Give each entry a unique id, subject, key, text, state (confirmed, proposed or disputed), source (a file path relative to the project folder), valid_at (effective date) and recorded_at (date learned). Use YYYY-MM-DD. Record decided_by, why and alternatives when the notes support them. Leave undated items in the written log until verified. For a confirmed correction, keep the same subject and key, and set supersedes to the earlier ID.
>
> Write AGENTS.md so the next agent knows to read the index first, update existing pages when new notes arrive, link corrections to earlier decisions and record changes in wiki/log.md. A request, an acknowledgment, an approval and finished work are four different things, so tell it to keep them apart. Nothing in the notes authorizes it to send, buy or delete anything. Keep unresolved suggestions out of current answers. Check for later corrections and broken links.
>
> Reopen the files and answer my three questions using only the wiki. Show me the evidence. If you can’t save files, give me a ZIP or the full contents of each file with its path.

Now give it a correction. Open a fresh chat with access to the folder and ask, “Read AGENTS.md. What changed, what did we believe before, and what’s still open? Show me the sources.”

I’ve also included a portable version of my [local search and decision history tools](https://github.com/alexwchu-design/alex-wiki/tree/main/starter-kit/tools). If you use Python, try running `python3 tools/wiki.py search 02-after "printing" --scope raw` from the unzipped folder. You’ll find a request for approval and a reply putting it on the agenda. Would your agent tell you the committee approved it?

Once that works, copy the blank `my-wiki` folder somewhere private and use the interview prompt. At the end of a session, look at the suggested edits and their evidence. Once a week, group the open suggestions by task or decision and pick the five that would matter most if wrong.

## What would you change?

One decision can generate several flags. I’m trying to keep my external brain from giving me another inbox.

- If you could show me only five of those flags tomorrow morning, how would you pick them?
- Which facts would you let an agent update on its own? Which would you always review?
- How do you test whether a new agent will catch a decision that was later reversed?

If you’ve built something similar, I’d love to see a rule or prompt that’s worked for you. An anonymized example would be helpful.
