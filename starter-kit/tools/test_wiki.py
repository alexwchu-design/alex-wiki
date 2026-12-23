"""Tests for the bundled snapshots and the local wiki commands."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

import wiki


KIT = Path(__file__).resolve().parent.parent
AFTER = KIT / "02-after"
BEFORE = KIT / "01-before"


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

    def test_bad_scope(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as err:
            wiki.main(["search", str(KIT), "printing"])
        self.assertEqual(err.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
