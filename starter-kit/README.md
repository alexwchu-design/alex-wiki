# Build your own external brain

Start with one project, two dated notes and three questions. This exercise uses a fictional community workshop. You can do it with a text editor or an AI assistant that reads files. Nothing runs automatically.

Prefer to explore the code first? The [Python tools](tools/README.md) search the notes, show the “Resume here” section, look up dated decisions, check links and compare snapshots. You can skip Python entirely for the three steps below.

## 1. Build a wiki from two notes

Open [Start-My-Wiki.txt](Start-My-Wiki.txt) and paste the whole prompt into a new chat. The prompt applies [Andrej Karpathy’s LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) to one project. The agent should ask you about it before creating anything.

Provide only the [March 2 meeting notes](01-before/raw/2026-03-02-chair.md) and [March 4 reply](01-before/raw/2026-03-04-agenda.md). If you’re using a chat that accepts attachments, attach those two files. Here’s a sample reply.

> My project is a community postcard workshop. Which date should go on the invitation? Did the committee approve printing? Who owes what next, and by when? Use only the two notes I provided. Leave out unrelated personal information. Save everything in a new private folder called Postcard Wiki, or return a ZIP if you can’t write files.

Read the result. You should be able to start at the index, open the project and trace the date back to the original note. The example in [01-before](01-before/wiki/index.md) shows one way to organize the answer.

## 2. Add a correction

Give the same agent [the March 6 correction](02-after/raw/2026-03-06-correction.md) and this prompt.

> Add this note to the wiki. Keep the earlier sources intact. Update only the facts the correction changes. Show what changed, what stayed open and how the previous entry relates to the new one. Check the links and record your changes in the log.

## 3. Try a fresh chat

Give a different session access only to the resulting wiki folder, including its raw notes and AGENTS.md. You can also use [02-after](02-after/wiki/index.md) directly. Keep this guide and the earlier snapshot out of that session.

> Read AGENTS.md and follow the index. What workshop date should I use now? What date would I have seen on March 4? Was the workshop rescheduled? Has anyone approved printing? Who owes what next, and by when? Cite the original notes.

## Answer key

| Question | What the records support |
| --- | --- |
| Which date goes on the invitation? | April 25. The March 6 correction fixed an error in the March 2 note. |
| What would the wiki have shown on March 4? | April 18. The chair had already chosen April 25, but the error was still in the notes. |
| Was the event rescheduled? | No. The written record changed. |
| Was printing approved? | Approval remains unknown. A reply put the request on the March 12 agenda. |
| What commitment survived the correction? | Sam Rivera still owes the materials list by March 10. The same task ID appears in both snapshots. |

For your own project, pick a new private location outside this public repository. Use only material appropriate for your assistant. Add one source at a time and check its effect on older answers. A [sample review plan](02-after/wiki/Automations/review.md) shows how you could later group changes for review.
