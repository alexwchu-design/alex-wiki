"""Tests for the bundled snapshots and the local wiki commands."""
from contextlib import redirect_stderr, redirect_stdout
from html import unescape
from io import StringIO
import json
from pathlib import Path
import re
import tempfile
import unittest
import zipfile

import wiki


KIT = Path(__file__).resolve().parent.parent
AFTER = KIT / "02-after"
BEFORE = KIT / "01-before"
PEOPLE = KIT / "03-six-months"


def run(*args):
    output = StringIO()
    with redirect_stdout(output):
        status = wiki.main([str(a) for a in args] + ["--json"])
    return status, json.loads(output.getvalue())


class WikiTests(unittest.TestCase):
    def setUp(self):
        self.files = wiki.read_wiki(AFTER)

    def test_example_links(self):
        for root in (BEFORE, AFTER):
            self.assertEqual(run("check", root), (0, []))

    def test_search_scopes(self):
        status, hits = run("search", AFTER, "printing")
        self.assertEqual(status, 0)
        self.assertTrue(any(h["path"].startswith("wiki/concepts/") for h in hits))
        self.assertTrue(all(wiki.source_kind(h["path"]) == "pages" for h in hits))
        self.assertEqual(run("search", AFTER, "printing", "--scope", "raw")[1][0]["path"].split("/")[0], "raw")
        self.assertEqual(run("search", AFTER, "printing", "--limit", 1)[1], hits[:1])
        self.assertEqual(run("search", AFTER, "unfindableterm")[1], [])

    def test_alias_and_heading(self):
        pages = {"wiki/notes.md": "---\naliases: [postcards]\n---\n# Plans\n## Supplies\nInk"}
        hit = wiki.search(pages, "postcards ink")[0]
        self.assertEqual(hit["section"], "Supplies")
        self.assertEqual(hit["line"], 5)

    def test_task_id(self):
        rows = wiki.search(self.files, "CARD-02")
        self.assertTrue(any("work-todos/" in row["path"] for row in rows))

    def test_quoted_input_is_literal(self):
        self.assertEqual(wiki.search(self.files, 'printing" OR nonexistent*'), [])
        with self.assertRaises(ValueError):
            wiki.search(self.files, "???")

    def test_resume(self):
        rows = run("resume", AFTER)[1]
        self.assertEqual(len(rows), 1)
        self.assertIn("April 25", rows[0]["text"])
        self.assertIn("approval is still unknown", rows[0]["text"])

    def test_knowledge_cutoff(self):
        early = run("recall", AFTER, "--as-of", "2026-03-04")[1]
        later = run("recall", AFTER, "--as-of", "2026-03-04", "--known", "2026-03-06")[1]
        self.assertEqual([r["id"] for r in early], ["D-01"])
        self.assertEqual([r["id"] for r in later], ["D-02"])
        self.assertIn("April 18", early[0]["text"])
        self.assertIn("April 25", later[0]["text"])
        self.assertIn("April 25", self.files[later[0]["source"]])
        self.assertEqual(run("recall", AFTER, "--as-of", "2026-02-28")[1], [])

    def test_unchanged_tasks_and_originals(self):
        changed = run("changes", BEFORE, AFTER)[1]
        self.assertEqual([r["path"] for r in changed if r["path"].startswith("raw/")],
                         ["raw/2026-03-06-correction.md"])
        self.assertFalse(any("work-todos" in r["path"] for r in changed))
        self.assertEqual(run("changes", AFTER, AFTER), (0, []))

    def test_proposal_cannot_replace_a_decision(self):
        records = wiki.decisions(self.files)
        records[-1]["state"] = "proposed"
        self.files[wiki.LEDGER] = json.dumps(records)
        with self.assertRaisesRegex(ValueError, "Invalid correction"):
            wiki.decisions(self.files)

    def test_distinct_properties_stay_separate(self):
        records = wiki.decisions(self.files)
        records[-1]["key"] = "unrelated"
        self.files[wiki.LEDGER] = json.dumps(records)
        with self.assertRaisesRegex(ValueError, "Invalid correction"):
            wiki.decisions(self.files)

    def test_conflicting_confirmations(self):
        records = wiki.decisions(self.files)
        del records[-1]["supersedes"]
        self.files[wiki.LEDGER] = json.dumps(records)
        rows = wiki.recall(self.files, "2026-03-07", "2026-03-07")
        self.assertEqual([r["state"] for r in rows], ["conflict", "conflict"])

    def test_missing_evidence(self):
        del self.files["raw/2026-03-06-correction.md"]
        with self.assertRaisesRegex(ValueError, "Missing source"):
            wiki.check(self.files)

    def test_broken_links_and_hidden_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            pages = Path(tmp) / "wiki"
            pages.mkdir()
            (pages / "home.md").write_text("[broken](gone.md)", encoding="utf-8")
            (pages / ".hidden.md").write_text("unlisted", encoding="utf-8")
            code, rows = run("check", tmp)
            self.assertEqual(code, 1)
            self.assertIn("gone.md", rows[0]["text"])
            self.assertEqual(run("search", tmp, "unlisted")[1], [])

    def make(self, tmp, pages, ledger=None):
        root = Path(tmp)
        for name, text in pages.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
        if ledger is not None:
            (root / "wiki").mkdir(exist_ok=True)
            (root / wiki.LEDGER).write_text(json.dumps(ledger), encoding="utf-8")
        return root

    def row(self, uid="D-01", **extra):
        return dict(dict(id=uid, subject="Venue", key="room", state="confirmed", text="Room A.",
                         source="raw/note.txt", valid_at="2026-01-05", recorded_at="2026-01-05"), **extra)

    def test_resume_keeps_subheadings_and_loose_titles(self):
        for title in ("## Resume here", "## Resume here.", "## Resume here (March 6)"):
            page = f"# Plan\n{title}\nFirst.\n### Decided\nRoom A.\n### Next\nBook it.\n## History\nOld."
            with tempfile.TemporaryDirectory() as tmp:
                rows = run("resume", self.make(tmp, {"wiki/plan.md": page}))[1]
            self.assertEqual(len(rows), 1, title)
            self.assertIn("Room A.", rows[0]["text"])
            self.assertIn("Book it.", rows[0]["text"])
            self.assertNotIn("Old.", rows[0]["text"])

    def test_other_file_types_count_as_evidence(self):
        page = '[note](../raw/note.txt) [scan](<../raw/a scan.pdf>) [titled](../raw/note.txt "Note") [folder](../raw/)'
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make(tmp, {"wiki/home.md": page, "raw/note.txt": "Room A.",
                                   "raw/a scan.pdf": b"%PDF"}, [self.row()])
            self.assertEqual(run("check", root), (0, []))
            self.assertEqual(run("recall", root)[1][0]["id"], "D-01")

    def test_links_cannot_leave_the_wiki(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "secret.txt").write_text("x", encoding="utf-8")
            root = self.make(Path(tmp) / "w", {"wiki/home.md": "[out](../../secret.txt)"})
            self.assertEqual(run("check", root)[0], 1)

    def test_empty_optional_fields_and_clear_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make(tmp, {"wiki/home.md": "x", "raw/note.txt": "x"},
                             [self.row(supersedes=None, review_on="")])
            self.assertEqual(len(run("recall", root)[1]), 1)
            for bad, words in ((self.row(source=""), "D-01.*source"),
                               (self.row(valid_at="Jan 5"), "valid_at in D-01")):
                self.make(tmp, {}, [bad])
                with self.assertRaisesRegex(ValueError, words):
                    wiki.decisions(wiki.read_wiki(root), root)
            self.make(tmp, {}, [self.row(supercedes="D-00")])
            self.assertIn("supercedes", run("check", root)[1][0]["text"])

    def test_expiry_and_review_dates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make(tmp, {"wiki/home.md": "x", "raw/note.txt": "x"},
                             [self.row(invalid_at="2026-02-01", review_on="2026-01-20")])
            before = run("recall", root, "--as-of", "2026-01-31")[1][0]
            after = run("recall", root, "--as-of", "2026-02-01")[1][0]
        self.assertEqual((before["state"], before["review_due"]), ("confirmed", True))
        self.assertEqual(after["state"], "expired")

    def test_conflict_ignores_capital_letters(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make(tmp, {"wiki/home.md": "x", "raw/note.txt": "x"},
                             [self.row(), self.row("D-02", subject="venue ", text="Room B.")])
            self.assertEqual({r["state"] for r in run("recall", root)[1]}, {"conflict"})

    def test_approval_replaces_a_proposal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make(tmp, {"wiki/home.md": "x", "raw/note.txt": "x"},
                             [self.row(state="proposed"), self.row("D-02", supersedes="D-01")])
            self.assertEqual([r["id"] for r in run("recall", root)[1]], ["D-02"])

    def test_plain_questions_find_partial_matches(self):
        rows = run("search", AFTER, "When is the workshop?")[1]
        self.assertTrue(rows and all(r["partial"] for r in rows))
        self.assertTrue(any("April 25" in r["text"] for r in rows))
        ledger = [r for r in run("search", AFTER, "event date")[1] if r["path"] == wiki.LEDGER]
        self.assertEqual(len(ledger), 1)
        self.assertIn("D-02", ledger[0]["text"])

    def test_recall_about(self):
        self.assertEqual([r["id"] for r in run("recall", AFTER, "--about", "event date")[1]], ["D-02"])
        self.assertEqual(run("recall", AFTER, "--about", "budget")[1], [])
        self.assertEqual(run("recall", AFTER, "--about", "art")[1], [])
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            run("recall", AFTER, "--about", "what is it")

    def test_unreadable_page_is_named_and_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make(tmp, {"wiki/home.md": "# Home\n## Resume here\nGo.", "raw/old.md": b"caf\xe9"})
            with redirect_stderr(StringIO()) as err:
                self.assertEqual(len(run("resume", root)[1]), 1)
                self.assertEqual(run("check", root)[0], 1)
            self.assertIn("raw/old.md", err.getvalue())

    def test_open_code_block_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make(tmp, {"wiki/home.md": "text\n```\n[broken](gone.md)"})
            self.assertEqual(run("check", root)[0], 1)
            fine = self.make(Path(tmp) / "b", {
                "wiki/home.md": "```pip install x```\n- ```sh\n  run\n  ```\nzebra",
                "raw/chat.md": "Pasted\n```\ncode"})
            self.assertEqual(run("check", fine), (0, []))
            self.assertTrue(run("search", fine, "zebra")[1])

    def test_alias_list(self):
        pages = {"wiki/sam.md": "---\naliases:\n  - Sammy\n  - S. Rivera\n---\n# Sam\nHello"}
        self.assertTrue(wiki.search(pages, "sammy"))
        self.assertFalse(wiki.search({"wiki/sam.md": "---\ntitle: Sam\nowner: Zanzibar\n---"}, "zanzibar"))

    def test_health(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make(tmp, {"wiki/start-here.md": "word " * 1300,
                                   "wiki/a.md": "---\nreview_on: 2020-01-01\n---\n[start](start-here.md)",
                                   "wiki/b.md": "---\nreview_on: Jan 2020\n---\n[people](people/)",
                                   "wiki/people/sam.md": "Sam", "wiki/inbox/2026-01-05-note.md": "Try this.",
                                   "wiki/_template.md": "[blank](nowhere.md)"})
            code, rows = run("health", root)
        text = " ".join(r["path"] + " " + r["text"] for r in rows)
        self.assertEqual(code, 0)
        self.assertIn("start-here.md About 1,625 tokens", text)
        self.assertIn("a.md Review was due 2020-01-01", text)
        self.assertIn("a.md No other page links here", text)
        self.assertIn("b.md Use YYYY-MM-DD", text)
        self.assertIn("note.md Note in the inbox", text)
        self.assertNotIn("sam.md", text)
        self.assertNotIn("_template", text)

    def test_links_need_the_exact_name(self):
        page = "[s](Sam.md) [long](" + "a" * 300 + ") [null](x%00y.md) [odd](//[oops)"
        good = "[p](<../raw/scan (1).pdf>) [n](../raw/note_(v2).txt)"
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make(tmp, {"wiki/home.md": page, "wiki/sam.md": "Sam"})
            self.assertEqual(len(run("check", root)[1]), 4)
            root = self.make(Path(tmp) / "b", {"wiki/home.md": good, "raw/scan (1).pdf": b"%PDF",
                                               "raw/note_(v2).txt": "x"})
            self.assertEqual(run("check", root), (0, []))

    def test_changes_include_every_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = self.make(Path(tmp) / "a", {"wiki/home.md": "x", "raw/deal.pdf": b"one", "raw/_call.md": "a"})
            new = self.make(Path(tmp) / "b", {"wiki/home.md": "x", "raw/deal.pdf": b"two"})
            self.assertEqual([(r["path"], r["text"].split()[0]) for r in run("changes", old, new)[1]],
                             [("raw/_call.md", "removed"), ("raw/deal.pdf", "edited")])

    def test_decisions_do_not_crowd_out_pages(self):
        ledger = [self.row(f"D-0{n}", subject="Community garden", key=f"k{n}") for n in range(1, 7)]
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make(tmp, {"wiki/garden.md": "# Community garden\n## Goal\nFood.",
                                   "raw/note.txt": "x"}, ledger)
            paths = [r["path"] for r in run("search", root, "community garden")[1]]
            self.assertIn("wiki/garden.md", paths)
            self.assertEqual(paths.count(wiki.LEDGER), 2)
            self.make(tmp, {}, [self.row(source="")])
            with redirect_stderr(StringIO()) as err:
                self.assertTrue(run("search", root, "community garden")[1])
            self.assertIn("D-01", err.getvalue())

    def test_missing_ids_and_possessives_find_nothing(self):
        for query in ("CARD-99", "D-03", "What's the budget?"):
            self.assertEqual(run("search", AFTER, query)[1], [], query)

    def test_section_names_are_searchable(self):
        pages = {"wiki/a.md": "---\ntitle: Garden\n---\n## Supplies\nInk",
                 "wiki/b.md": "# Tasks\n## CARD-07 Order stamps\n## CARD-08 Mail"}
        self.assertEqual(wiki.search(pages, "supplies")[0]["section"], "Supplies")
        self.assertEqual(wiki.search(pages, "stamps")[0]["line"], 2)

    def test_correction_that_moves_a_date_earlier(self):
        rows = [self.row(valid_at="2026-03-01", recorded_at="2026-03-01"),
                self.row("D-02", text="Room B.", valid_at="2026-03-20", recorded_at="2026-03-02", supersedes="D-01"),
                self.row("D-03", text="Room B.", valid_at="2026-03-10", recorded_at="2026-03-03", supersedes="D-02")]
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make(tmp, {"wiki/home.md": "x", "raw/note.txt": "x"}, rows)
            found = run("recall", root, "--as-of", "2026-03-15")[1]
            self.assertEqual([(r["id"], r["state"]) for r in found], [("D-03", "confirmed")])

    def test_blank_wiki_is_ready_to_use(self):
        self.assertEqual(run("check", KIT / "my-wiki"), (0, []))
        self.assertEqual(run("health", KIT / "my-wiki"), (0, []))

    @unittest.skipUnless((KIT.parent / "Alex-Wiki-Starter.zip").exists(), "Only in the full repository")
    def test_published_copies_match(self):
        def words(text):
            text = re.sub(r"\]\([^)]*\)|\(https?://[^)]*\)|<[^>]+>|^> ?|[\[\]]", "", text, flags=re.M)
            return "".join(unescape(text).split())

        repo = KIT.parent
        setup = words((KIT / "Start-My-Wiki.txt").read_text(encoding="utf-8"))
        for name in ("Inside-Alex-Wiki.md", "Alex-Wiki-X-Article.html"):
            self.assertTrue(setup in words((repo / name).read_text(encoding="utf-8")), "Update " + name)
        agent = (KIT / "prompts/2-new-agent.txt").read_text(encoding="utf-8").strip()
        self.assertTrue(agent in (repo / "README.md").read_text(encoding="utf-8"), "Update README.md")
        with zipfile.ZipFile(repo / "Alex-Wiki-Starter.zip") as archive:
            packed = {n.split("/", 1)[1]: archive.read(n) for n in archive.namelist() if not n.endswith("/")}
        kept = {p.relative_to(KIT).as_posix(): p.read_bytes() for p in KIT.rglob("*")
                if p.is_file() and p.name != ".DS_Store" and "__pycache__" not in p.parts}
        self.assertEqual(sorted(packed), sorted(kept))
        self.assertEqual([n for n in kept if packed[n] != kept[n]], [], "Rebuild the ZIP")

    def test_workshop_questions_route_before_full_text(self):
        for snapshot, day in ((BEFORE, "April 18"), (AFTER, "April 25")):
            for question, path, facts in [
                    ("Which date should go on the invitation?", "wiki/decisions.md", [day]),
                    ("Did the committee approve printing?", "wiki/concepts/postcard-workshop.md",
                     ["March 12", "approval is still unknown"]),
                    ("Who owes what next, and by when?", "wiki/work-todos/2026-03.md",
                     ["Sam Rivera", "March 10", "CARD-02"])]:
                hit, = run("search", snapshot, question, "--limit", 1)[1]
                self.assertTrue(hit["routed"])
                self.assertEqual(hit["path"], path)
                for fact in facts:
                    self.assertIn(fact, hit["text"])
        q = "  did the COMMITTEE  approve printing "
        self.assertTrue(wiki.find(self.files, q)[0]["routed"])
        self.assertFalse(any(h.get("routed") for h in wiki.find(self.files, q, scope="raw")))

    def test_routes_require_one_allowed_destination(self):
        index = "wiki/index.md"
        pages = {"wiki/garden.md": "# Garden\nFirst.\n## Budget\nSecond.",
                 "wiki/other.md": "Other.", "raw/note.md": "Original.",
                 "wiki/inbox/note.md": "Suggestion."}
        query, day = "Where is it?", "2026-03-05"
        for link in ("https://example.org/", "../raw/note.md", "inbox/note.md",
                     "sources/note.md", "index.md", "../../secret.md", "garden.md#unknown"):
            pages[index] = f"- [{query}]({link})"
            self.assertIsNone(wiki.route(pages, query, day), link)
        pages[index] = f"- [{query}](garden.md#budget)\n- [{query}](other.md)"
        self.assertIsNone(wiki.route(pages, query, day))
        pages[index] = f"- [{query}](garden.md#budget)\n~~~\n- [{query}](other.md)\n~~~"
        self.assertEqual(wiki.route(pages, query, day)["text"], "Second.")
        self.assertIsNone(wiki.route(pages, query + " For tomorrow?", day))

    def test_start_here_routes_and_month_rollover(self):
        files = wiki.read_wiki(KIT / "my-wiki")
        files["wiki/about-me.md"] = "# Me\nIntro\n## Who I am\nA volunteer."
        self.assertEqual(wiki.find(files, "Who am I?")[0]["text"], "A volunteer.")
        self.assertEqual(wiki.find(files, "Who may edit the wiki?")[0]["path"], "AGENTS.md")
        query = "Who owes what, and by when?"
        files["wiki/work-todos/2026-12.md"] = "Old list."
        hit = wiki.route(files, query, "2027-01-01")
        self.assertEqual(hit["path"], "wiki/work-todos/2027-01.md")
        self.assertNotIn("Old list", hit["text"])
        files[hit["path"]] = "New list."
        self.assertEqual(wiki.route(files, query, "2027-01-01")["text"], "New list.")

    def test_priorities_use_effective_date(self):
        today = wiki.date.today().isoformat()
        files = wiki.read_wiki(KIT / "my-wiki")
        for value, label in (("", "undated"), ("later", "invalid date"), ("1999-04-05", "past"),
                             ("2999-04-05", "future"), (today, "today")):
            files["wiki/now.md"] = (f"---\nfor_date: {value}\nupdated: {today}\n---\n"
                                    "# Now\nIntro.\n## Top five\nBuy stamps.")
            row = wiki.find(files, "What matters today?")[0]
            self.assertTrue(row["priority_status"].startswith(label))
            self.assertEqual("Buy stamps" in row["text"], label == "today")
            if value and value != today:
                self.assertIn("Check priority date", str(wiki.health(files, KIT / "my-wiki")))

    def test_unapproved_inbox_is_review_only(self):
        note = "wiki/inbox/2026-03-06-budget.md"
        pages = {"wiki/concepts/garden.md": "# Garden\n## Resume here\nSeed budget is pending.",
                 note: "# Draft\n## Resume here\nSeed budget was approved."}
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make(tmp, pages)
            for scope in ("pages", "all", "notes", "raw"):
                rows = run("search", root, "seed budget approved", "--scope", scope)[1]
                self.assertFalse(any(r["path"] == note for r in rows))
            self.assertIn("pending", run("search", root, "seed budget approved")[1][0]["text"])
            hit, = run("search", root, "approved", "--scope", "inbox")[1]
            self.assertTrue(hit["unapproved"])
            self.assertEqual(hit["path"], note)
            self.assertEqual([r["text"] for r in run("resume", root)[1]], ["Seed budget is pending."])
            self.assertIn("Note in the inbox", str(run("health", root)[1]))
            self.make(tmp, {}, [self.row(source=note)])
            with self.assertRaisesRegex(ValueError, "Unapproved inbox"):
                wiki.decisions(wiki.read_wiki(root), root)

    def test_ids_never_fall_back_to_other_tasks(self):
        for q in ("What is the deadline for CARD-99?", "printing card-99", "event date D-99",
                  "CARD-02 and CARD-99", "deadline for NORTH-CARD-02"):
            self.assertEqual(run("search", AFTER, q)[1], [], q)
        for q in ("card-02", "What is the deadline for CARD-02?"):
            self.assertIn("CARD-02", run("search", AFTER, q)[1][0]["text"])
        pages = {"wiki/tasks.md": "CARD 02, CARD-020, CARD-02-OLD and NORTH-CARD-02."}
        self.assertFalse(wiki.find(pages, "CARD-02"))
        self.assertFalse(wiki.about([self.row(text="D 99")], "D-99"))

    def test_limit_applies_across_sources(self):
        for q in ("workshop", "When is the workshop?", "D-02", "Which date should go on the invitation?"):
            for limit in (1, 2, 5):
                hits = run("search", AFTER, q, "--limit", limit)[1]
                self.assertTrue(0 < len(hits) <= limit)
        self.assertEqual(run("search", AFTER, "workshop", "--limit", 1)[1][0]["path"], wiki.LEDGER)

    def test_metadata_is_never_a_section(self):
        page = ("---\nowner: Zanzibar\naliases: [postcards]\nsummary: Printmaking\n"
                "review_on: 2026-01-01\n---\n# Workshop\nOrder stamps.")
        pages = {"wiki/workshop.md": page}
        for q in ("zanzibar", "review_on", "aliases"):
            self.assertEqual(wiki.search(pages, q), [])
        for q in ("postcards", "Printmaking", "stamps"):
            hit, = wiki.search(pages, q)
            self.assertEqual(hit["line"], 7)
            self.assertNotIn("owner", hit["text"])
        self.assertEqual(wiki.fields("---\ntitle: a fragment"), {})
        self.assertFalse(wiki.find(wiki.read_wiki(KIT / "my-wiki"), "garden"))

    def test_invalid_interval_cannot_silence_a_decision(self):
        for end in ("2026-03-01", "2026-03-02"):
            rows = wiki.decisions(self.files)
            rows[1]["invalid_at"] = end
            bad = dict(self.files, **{wiki.LEDGER: json.dumps(rows)})
            for operation in (wiki.check, wiki.health, lambda f: wiki.recall(f, "2026-03-07", "2026-03-07")):
                with self.assertRaisesRegex(ValueError, "invalid_at.*valid_at.*D-02"):
                    operation(bad)
            with redirect_stderr(StringIO()) as err:
                hits = wiki.find(bad, "workshop")
            self.assertNotIn(wiki.LEDGER, [hit["path"] for hit in hits])
            self.assertIn("invalid_at", err.getvalue())

    def test_reasons_and_readable_history(self):
        hit = run("search", AFTER, "transcription error")[1][0]
        self.assertEqual(hit["path"], wiki.LEDGER)
        self.assertIn("Program chair", hit["text"])
        self.assertEqual(run("recall", AFTER, "--about", "transcription")[1][0]["id"], "D-02")
        for cutoff, expected, absent in (("2026-03-04", "April 18", "April 25"),
                                         ("2026-03-06", "April 25", "April 18")):
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(wiki.main(["recall", str(AFTER), "--as-of", "2026-03-04",
                                            "--known", cutoff, "--markdown"]), 0)
            rendered = output.getvalue()
            self.assertIn(expected, rendered)
            self.assertNotIn(absent, rendered)
            self.assertIn("[Source](../raw/", rendered)
            if cutoff == "2026-03-06":
                self.assertIn("transcription error", rendered)
                self.assertIn("**Replaces** D-01", rendered)
        row = self.row(why="A [link](bad) <tag>", source="raw/note (2).pdf")
        view = wiki.markdown_decisions([row])
        self.assertNotIn("[link](bad)", view)
        self.assertNotIn("<tag>", view)
        self.assertIn("../raw/note%20%282%29.pdf", view)

    def test_inactive_decisions_stay_out_of_current_search(self):
        rows = wiki.decisions(self.files)
        rows[-1].update(invalid_at="2026-04-26", text="RetiredRoom")
        self.files[wiki.LEDGER] = json.dumps(rows)
        self.assertEqual(wiki.find(self.files, "RetiredRoom"), [])
        self.assertEqual(wiki.recall(self.files, "2026-04-26", "2026-04-26")[0]["state"], "expired")

    def test_handoffs_exclude_code_examples(self):
        text = "# Plan\n## Resume here\nPending.\n~~~\n## Resume here\nApproved.\n~~~\n## History\nOld."
        self.assertEqual(list(wiki.handoffs(text)), [(2, "Pending.")])

    def test_changes_include_linked_files_outside_raw(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = {"wiki/home.md": "See [note](../proof/note.pdf).", "proof/note.pdf": b"A"}
            first = self.make(Path(tmp) / "a", args, [self.row(source="proof/note.pdf")])
            second = self.make(Path(tmp) / "b", {**args, "proof/note.pdf": b"B"},
                               [self.row(source="proof/note.pdf")])
            self.assertEqual(run("check", first), (0, []))
            self.assertEqual(run("changes", first, second)[1],
                             [{"path": "proof/note.pdf", "text": "edited"}])

    def test_meeting_brief_from_a_name_alone(self):
        self.assertEqual(run("check", PEOPLE), (0, []))
        self.assertEqual(run("health", PEOPLE), (0, []))
        brief = run("person", PEOPLE, "Dr. Mira Vale")[1]
        self.assertEqual(brief, run("person", PEOPLE, "  MIRA    vale ")[1])
        self.assertEqual([r["title"] for r in brief],
                         ["Relationship", "Commitments", "Commitments", "Decisions", "Open questions"])
        self.assertEqual([r["id"] for r in brief if "id" in r], ["FORUM-01", "FORUM-02", "D-17"])
        for row, required in zip(brief, [
                ("March 10, 2026", "co-organizer", "physician", "September 8, 2026"),
                ("outline", "Owner Me", "Done on 2026-03-16"),
                ("two panelists", "Owner Dr. Mira Vale", "2026-09-18", "Open"),
                ("June 4, 2026", "live Q&A", "follow-up questions"),
                ("captioning", "acknowledged", "unknown", "September 10, 2026")]):
            for fact in required:
                self.assertIn(fact, row["text"])
            self.assertIn("/raw/", row["text"])
            self.assertTrue((PEOPLE / row["path"]).is_file())
        self.assertNotIn("2026-09-12", str(brief))
        self.assertNotIn("Jonah", str(brief))
        self.assertNotIn("book drive", str(brief))
        self.assertNotIn("test-your-agent", str(brief))

    def test_person_requires_one_exact_identity(self):
        for name, problem in (("Dr. Vale", "More than one"), ("Vale", "No exact"),
                              ("Mira V", "No exact"), ("", "No exact")):
            err, out = StringIO(), StringIO()
            with redirect_stderr(err), redirect_stdout(out), self.assertRaises(SystemExit) as exc:
                wiki.main(["person", str(PEOPLE), name])
            self.assertEqual(exc.exception.code, 2)
            self.assertIn(problem, err.getvalue())
            self.assertEqual(out.getvalue(), "")
        rows = run("person", PEOPLE, "Jonah Vale")[1]
        self.assertIn("book drive", rows[0]["text"])
        self.assertEqual(sum(r["text"].startswith("Unknown") for r in rows), 3)

    def test_person_never_joins_inbox_or_example_rows(self):
        pages = wiki.read_wiki(PEOPLE)
        pages["wiki/inbox/draft.md"] = "# Mira Vale\n| FORUM-02 | Wrong | Me | Now | Done | Note |"
        pages["wiki/sources/idea.md"] = "# Mira Vale\nApproved."
        pages["wiki/work-todos/2026-09.md"] += (
            "\n~~~\n| FORUM-02 | Draft | Me | Now | Done | Note |\n~~~\n"
            "| FORUM-020 | Wrong | Me | Now | Done | Note |\n")
        pages["wiki/people/mira-vale.md"] += "\n## History\nFormer chair.\n"
        rows = wiki.person(pages, "Mira Vale", today="2026-09-10")
        self.assertIn("Open", rows[2]["text"])
        self.assertNotRegex(str(rows), "Wrong|Approved|Draft|Former chair")

    def test_person_resolves_rollover_by_id_and_preserves_closures(self):
        pages = wiki.read_wiki(PEOPLE)
        who = "wiki/people/mira-vale.md"
        pages[who] = pages[who].replace("2026-09.md", "2026-03.md")
        pages["wiki/work-todos/2026-10.md"] = (
            "| FORUM-01 | Outline | Me | October | Open | Old copy |\n"
            "| FORUM-02 | Names | Mira | October | Done | Confirmation |\n")
        def tasks(today):
            return {r["id"]: r["text"] for r in wiki.person(pages, "Mira Vale", today=today)
                    if r["title"] == "Commitments"}
        sept = tasks("2026-09-10")
        self.assertIn("Done on", sept["FORUM-01"])
        self.assertIn("2026-09-18", sept["FORUM-02"])
        oct_tasks = tasks("2026-10-02")
        self.assertIn("closure", oct_tasks["FORUM-01"])
        self.assertIn("Status unknown", oct_tasks["FORUM-01"])
        self.assertIn("Done", oct_tasks["FORUM-02"])

    def test_person_flags_missing_or_unapproved_evidence(self):
        pages = wiki.read_wiki(PEOPLE)
        pages["wiki/inbox/suggestion.md"] = "Approved."
        month = "wiki/work-todos/2026-09.md"
        pages[month] = pages[month].replace("../../raw/2026-09-08-correction.md",
                                            "../inbox/suggestion.md")
        del pages["raw/2026-06-04-format.md"]
        del pages["raw/2026-09-10-reply.md"]
        brief = wiki.person(pages, "Mira Vale", today="2026-09-10")
        for row in brief[2:]:
            self.assertIn("unknown", row["text"].lower())
        self.assertNotIn("Approved.", str(brief))

    def test_missing_or_duplicate_records_stay_unknown(self):
        pages = wiki.read_wiki(PEOPLE)
        pages["wiki/work-todos/2026-09.md"] *= 2
        del pages["wiki/decisions.md"]
        pages["wiki/people/mira-vale.md"] = pages["wiki/people/mira-vale.md"].replace(
            "FORUM-01", "FORUM-77")
        rows = wiki.person(pages, "Mira Vale", today="2026-09-10")
        for row in rows[1:4]:
            self.assertIn("unknown", row["text"].lower())

    def test_person_follows_confirmed_ledger_correction(self):
        self.files["wiki/people/chair.md"] = (
            "---\ntitle: Committee chair\naliases:\n  - Board chair\n  - Event chair\n---\n"
            "# Chair\n## Decisions\n[D-01](../decisions.json)")
        for cutoff, uid, expected in (("2026-03-04", "D-01", "April 18"),
                                       ("2026-03-06", "D-02", "April 25")):
            rows = wiki.person(self.files, "Event chair", today=cutoff)
            choice, = [row for row in rows if row["title"] == "Decisions"]
            self.assertEqual(choice["id"], uid)
            self.assertIn(expected, choice["text"])
        self.assertIn("transcription error", choice["text"])

    def test_person_does_not_follow_unrelated_links(self):
        pages = wiki.read_wiki(PEOPLE)
        contact = "wiki/people/mira-vale.md"
        pages[contact] = pages[contact].replace("../decisions.md", "../inbox/claim.md").replace(
            "../work-todos/", "https://example.invalid/")
        pages["wiki/inbox/claim.md"] = "## D-17\nApproved."
        rows = wiki.person(pages, "Mira Vale")
        self.assertTrue(all("Unknown" in r["text"] for r in rows[1:4]))
        self.assertNotIn("Approved", str(rows))

    def test_bad_scope(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as err:
            wiki.main(["search", str(KIT), "printing"])
        self.assertEqual(err.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
