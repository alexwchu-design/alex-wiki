#!/usr/bin/env python3
"""Read a local Markdown wiki. No network access or persistent index."""
import argparse
from collections import defaultdict
from contextlib import closing
from datetime import date
import json
import os
from pathlib import Path
import posixpath
import re
import sqlite3
import sys
from urllib.parse import unquote, urlsplit


LINK = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
LEDGER = "wiki/decisions.json"


def read_wiki(root):
    """Only load files in a single snapshot, without following symlinks."""
    root = Path(root).resolve(strict=True)
    if not (root / "wiki").is_dir() or (root / "wiki").is_symlink():
        raise ValueError("Select one folder containing wiki/, such as 02-after.")
    files = {}

    def fail(error):
        raise error

    for directory, dirs, names in os.walk(root, onerror=fail):
        here = Path(directory)
        dirs[:] = sorted(d for d in dirs if not d.startswith(".")
                         and not (here / d).is_symlink()
                         and (here != root or d in ("wiki", "raw")))
        for name in sorted(names):
            path = here / name
            rel = path.relative_to(root).as_posix()
            if name.startswith(".") or path.is_symlink() or not path.is_file():
                continue
            if here == root and name not in {"AGENTS.md", "START-HERE.md"}:
                continue
            if rel == LEDGER or path.suffix.lower() == ".md":
                files[rel] = path.read_text(encoding="utf-8-sig")
    if not any(p.startswith("wiki/") and p.endswith(".md") for p in files):
        raise ValueError("No Markdown pages in wiki/.")
    return files


def sections(text):
    """Yield header line number, heading trail and body, skipping fenced code."""
    trail, body = [], []
    start, fence = 1, None
    for n, line in enumerate(text.splitlines(), 1):
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker:
            if not fence:
                fence = marker.group(1)
            elif marker.group(1).startswith(fence):
                fence = None
            continue
        if fence:
            continue
        heading = HEADING.match(line)
        if not heading:
            body.append(line)
            continue
        if any(s.strip() for s in body):
            yield start, trail, "\n".join(body).strip()
        depth = len(heading[1])
        trail = [(d, t) for d, t in trail if d < depth] + [(depth, heading[2])]
        body, start = [], n
    if any(s.strip() for s in body) or trail:
        yield start, trail, "\n".join(body).strip()


def fields(text):
    """Read optional single-line metadata without evaluating YAML."""
    head = text.splitlines()
    meta = {}
    if head and head[0].strip() == "---":
        for line in head[1:]:
            if line.strip() == "---":
                break
            key, sep, value = line.partition(":")
            if sep and key in {"title", "summary", "aliases", "keywords", "tags"}:
                meta[key] = value.strip().strip('"')
    return meta


def source_kind(path):
    if path.startswith("raw/"):
        return "raw"
    if path.startswith("wiki/sources/") or path == "wiki/log.md":
        return "notes"
    return "pages"


def search(files, query, scope="pages", limit=5):
    """Build a section index and use literal search terms, never raw FTS syntax."""
    words = list(dict.fromkeys(re.findall(r"[^\W_]+", query.casefold())))
    if not words or len(words) > 64:
        raise ValueError("Enter between 1 and 64 search terms.")
    expression = " AND ".join('"' + w + '"' for w in words)
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA temp_store=MEMORY")
        try:
            db.execute("""CREATE VIRTUAL TABLE pages USING fts5(
                title, aliases, heading, summary, body, path UNINDEXED, line UNINDEXED,
                tokenize='porter unicode61')""")
        except sqlite3.OperationalError as exc:
            raise ValueError("Search requires Python with SQLite FTS5 support.") from exc
        for path, text in sorted(files.items()):
            if not path.endswith(".md") or not path.startswith(("wiki/", "raw/")):
                continue
            if scope != "all" and scope != source_kind(path):
                continue
            meta = fields(text)
            tags = " ".join(meta.get(k, "") for k in ("aliases", "keywords", "tags"))
            for line, trail, body in sections(text):
                title = meta.get("title") or (trail[0][1] if trail else Path(path).stem)
                heading = " / ".join(t for _, t in trail[1:])
                db.execute("INSERT INTO pages VALUES(?,?,?,?,?,?,?)",
                           (title, tags, heading, meta.get("summary", ""),
                            LINK.sub(r"\1", body), path, line))
        rows = db.execute("""SELECT path, line, title, heading,
                snippet(pages, 4, '[', ']', ' … ', 32)
            FROM pages WHERE pages MATCH ?
            ORDER BY bm25(pages, 4.0, 3.5, 2.5, 2.0, 1.0), path, line LIMIT ?""",
                          (expression, limit))
        return [dict(path=p, line=n, title=t, section=h, text=" ".join(s.split()))
                for p, n, t, h, s in rows]


def decisions(files):
    """Validate dated records and links to their predecessors."""
    if LEDGER not in files:
        raise ValueError("Add wiki/decisions.json to use recall. See the example.")
    rows = json.loads(files[LEDGER])
    if not isinstance(rows, list):
        raise ValueError("Expected a list in " + LEDGER)
    by_id = {}
    for item in rows:
        required = ("id", "subject", "key", "state", "text", "source", "valid_at", "recorded_at")
        if not isinstance(item, dict) or any(not isinstance(item.get(k), str)
                                             or not item[k].strip() for k in required):
            raise ValueError("Incomplete record in " + LEDGER)
        uid = item["id"]
        if uid in by_id:
            raise ValueError("Duplicate decision ID " + uid)
        if item["state"] not in {"confirmed", "proposed", "disputed"}:
            raise ValueError("Unknown state for " + uid)
        if item["source"] not in files or not item["source"].endswith(".md"):
            raise ValueError("Missing source for " + uid)
        for key in ("valid_at", "recorded_at"):
            item[key] = date.fromisoformat(item[key]).isoformat()
        if "supersedes" in item:
            previous = item["supersedes"]
            old = by_id.get(previous) if isinstance(previous, str) else None
            if (not old or old["recorded_at"] > item["recorded_at"]
                    or any(old[k] != item[k] for k in ("subject", "key"))
                    or item["state"] != "confirmed"):
                raise ValueError("Invalid correction in " + uid)
        by_id[uid] = item
    return rows


def recall(files, as_of, known):
    """What applied on as_of, using only evidence recorded by known?"""
    observed = [r for r in decisions(files)
                if r["recorded_at"] <= known and r["valid_at"] <= as_of]
    replaced = {r["supersedes"] for r in observed if "supersedes" in r}
    groups = defaultdict(list)
    for r in observed:
        if r["id"] not in replaced:
            groups[(r["subject"], r["key"])].append(r)
    results = []
    for group in groups.values():
        claims = {r["text"] for r in group if r["state"] == "confirmed"}
        for row in group:
            conflict = row["state"] == "confirmed" and len(claims) > 1
            results.append(dict(row, state="conflict" if conflict else row["state"]))
    return results


def check(files):
    issues = []
    for path, text in sorted(files.items()):
        if not path.endswith(".md"):
            continue
        for line, _, body in sections(text):
            for _, uri in LINK.findall(body):
                ref = urlsplit(uri.strip("<>"))
                if ref.scheme or ref.netloc or not ref.path:
                    continue
                target = posixpath.normpath(posixpath.join(posixpath.dirname(path),
                                                           unquote(ref.path)))
                if target not in files:
                    issues.append(dict(path=path, line=line, text="Unresolved link to " + target))
    if LEDGER in files:
        decisions(files)
    return issues


def changes(before, after):
    result = []
    for path in sorted(set(before) | set(after)):
        if before.get(path) == after.get(path):
            continue
        status = "added" if path not in before else "removed" if path not in after else "edited"
        if path.startswith("raw/") and status != "added":
            status += " original, review needed"
        result.append(dict(path=path, text=status))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, desc in (("search", "Search Markdown sections"),
                       ("resume", "Read project handoffs"),
                       ("recall", "Read dated decisions"),
                       ("check", "Check internal file links and the optional ledger"),
                       ("changes", "Compare two snapshots")):
        cmd = commands.add_parser(name, help=desc)
        cmd.add_argument("root", type=Path, help="A single folder containing wiki/")
        cmd.add_argument("--json", action="store_true", help="Return a JSON array")
        if name == "search":
            cmd.add_argument("query")
            cmd.add_argument("--scope", choices=("pages", "notes", "raw", "all"), default="pages")
            cmd.add_argument("--limit", type=int, default=5)
        if name == "recall":
            cmd.add_argument("--as-of", type=date.fromisoformat, default=date.today())
            cmd.add_argument("--known", type=date.fromisoformat)
        if name == "changes":
            cmd.add_argument("after", type=Path)
    args = parser.parse_args(argv)
    try:
        files = read_wiki(args.root)
        if args.command == "search":
            if not 1 <= args.limit <= 100:
                raise ValueError("Choose a limit from 1 to 100.")
            rows = search(files, args.query, args.scope, args.limit)
        elif args.command == "resume":
            rows = [dict(path=p, line=n, text=body) for p, text in sorted(files.items())
                    if p.startswith("wiki/") and p.endswith(".md") and source_kind(p) == "pages"
                    for n, trail, body in sections(text)
                    if trail and trail[-1][1].strip().casefold() == "resume here"]
        elif args.command == "recall":
            rows = recall(files, args.as_of.isoformat(), (args.known or args.as_of).isoformat())
        elif args.command == "check":
            rows = check(files)
        else:
            rows = changes(files, read_wiki(args.after))
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    elif not rows:
        print({"check": "All checked links and records passed.",
               "changes": "No file changes."}.get(args.command, "No matching records."))
    else:
        for row in rows:
            if args.command == "recall":
                print(f"{row['id']} [{row['state']}] {row['text']}\n"
                      f"  Effective {row['valid_at']} · recorded {row['recorded_at']} · {row['source']}")
            else:
                location = row["path"] + (f":{row['line']}" if "line" in row else "")
                label = " / ".join(row[k] for k in ("title", "section") if row.get(k))
                print(location + ("  " + label if label else "") + "\n  " + row["text"])
    return int(args.command == "check" and bool(rows))


if __name__ == "__main__":
    sys.exit(main())
