# Instructions for agents working in this repository

This is a **public template**, not anyone’s live wiki. The starter kit uses fictional examples only. The article describes its author’s setup in general terms. If someone sent you here to learn about them, ask for the location of their private wiki and read the `AGENTS.md` in that folder.

## If you are helping someone set up a wiki

Copy [starter-kit/my-wiki](starter-kit/my-wiki/AGENTS.md) to a new private folder outside this repository. Then follow [the interview prompt](starter-kit/prompts/1-interview-me.txt).

## If you are editing this repository

- Use fictional examples only. Never add real names, workplaces, messages, account details or text copied from a private wiki.
- Keep it general. The guide describes one wiki in one folder. Leave out details of any one person’s setup.
- Show the owner the full diff before you push. Work on a branch.
- The practice prompt appears in `starter-kit/Start-My-Wiki.txt` and both versions of the article. The new agent prompt also appears in `README.md`. Change every copy together.
- After changing `starter-kit/`, review any new files and add only public examples and tools to Git. Run `python3 -B tools/build_starter.py` to pack the tracked starter files, then `python3 -B starter-kit/tools/test_wiki.py` to verify the ZIP and prompts.
