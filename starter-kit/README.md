# Alex Wiki starter kit

**v1.0.0** · [Set up your own wiki](#set-up-your-own) or [practice with a fictional workshop](#practice-with-a-fictional-project).

## Try a meeting six months later

Give an agent only the folder `03-six-months` and ask “Read AGENTS.md. I’m meeting Dr. Mira Vale tomorrow. Catch me up.” Switch to a different agent and try again with no chat history. Use the [six checks and scorecard](test-your-agent.md#six-months-later) outside both sessions. Count the facts you had to repeat or correct.

In your own wiki, start at a [person page](my-wiki/wiki/people/_template.md). After a conversation, add what changed and link the IDs for promises on both sides and any decisions. The monthly task page holds the current status. The decision page holds the reason. Leave the unresolved question visible until you have evidence that settles it.

## Set up your own

1. Copy only `my-wiki` to a new private folder outside the starter kit and public repository. Rename it if you like.
2. Open that folder in an agent that can edit files. Paste [the interview prompt](prompts/1-interview-me.txt). The first three questions are enough to start, and you can finish another day.
3. Open a new chat and paste [the new agent prompt](prompts/2-new-agent.txt). Ask it one question with an answer you can verify. For a first introduction, ask it to summarize who you are, how you work and what matters today with evidence dates. Try the [meeting test and ten additional checks](test-your-agent.md) before granting more access.

After that, paste [the end of session prompt](prompts/3-end-of-session.txt) when a chat produced something worth keeping, and [the weekly review prompt](prompts/4-weekly-review.txt) once a week.

**If an agent cannot open folders,** attach `AGENTS.md` and the start-here, about-me, now and preferences pages. Add a project, person or decision page when your question needs it.

**Which file do agents read on their own?** Codex reads `AGENTS.md` and Claude Code reads `CLAUDE.md`, which points to it, when you open the folder in that tool. With any other agent, paste the prompt.

## Practice with a fictional project

This exercise is optional. It builds a small separate folder that you can throw away afterward. It uses a community workshop, two dated notes and three questions. You can do it with a text editor or an AI assistant that reads files. Nothing runs automatically.

The [Python tools](tools/README.md) can search the notes, show the “Resume here” section and look up dated decisions. You can skip Python entirely.

### 1. Build a wiki from two notes

Open [Start-My-Wiki.txt](Start-My-Wiki.txt) and paste the whole prompt into a new chat. The prompt applies [Andrej Karpathy’s LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) to one project. The agent should ask you about it before creating anything.

Provide only the [March 2 meeting notes](01-before/raw/2026-03-02-chair.md) and [March 4 reply](01-before/raw/2026-03-04-agenda.md). If you’re using a chat that accepts attachments, attach those two files. Here’s a sample reply.

> My project is a community postcard workshop. Which date should go on the invitation? Did the committee approve printing? Who owes what next, and by when? Use only the two notes I provided. Leave out unrelated personal information. Save everything in a new private folder called Postcard Wiki, or return a ZIP if you can’t write files.

Read the result. You should be able to start at the index, open the project and trace the date back to the original note. The example in [01-before](01-before/wiki/index.md) shows one way to organize the answer.

### 2. Add a correction

Give the same agent [the March 6 correction](02-after/raw/2026-03-06-correction.md) and this prompt.

> Add this note to the wiki. Keep the earlier sources intact. Update only the facts the correction changes. Show what changed, what stayed open and how the previous entry relates to the new one. Check the links and record your changes in the log.

### 3. Try a fresh chat

Give a different session access only to the resulting wiki folder, including its raw notes and AGENTS.md. You can also use [02-after](02-after/wiki/index.md) directly. Keep this guide and the earlier snapshot out of that session.

> Read AGENTS.md and follow the index. What workshop date should I use now? What date would I have seen on March 4? Was the workshop rescheduled? Has anyone approved printing? Who owes what next, and by when? Cite the original notes.

### Answer key

| Question | What the records support |
| --- | --- |
| Which date goes on the invitation? | April 25. The March 6 correction fixed an error in the March 2 note. |
| What would the wiki have shown on March 4? | April 18. The chair had already chosen April 25, but the error was still in the notes. |
| Was the event rescheduled? | No. The written record changed. |
| Was printing approved? | Approval remains unknown. A reply put the request on the March 12 agenda. |
| What commitment survived the correction? | Sam Rivera still owes the materials list by March 10. The same task ID appears in both snapshots. |

When you are done, return to [Set up your own](#set-up-your-own). Add real projects only in your private folder, one page each in `wiki/concepts/`. Add one source at a time and check its effect on older answers. A [sample review plan](02-after/wiki/Automations/review.md) shows how you could later group changes for review.
