#!/usr/bin/env python3
"""Read a local Markdown wiki. No network access or persistent index."""
import argparse
from collections import defaultdict
from contextlib import closing
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import sqlite3
import sys
import unicodedata
from urllib.parse import unquote, urlsplit


LINK = re.compile(r"\[([^\]]*)\]\((<[^>]+>[^)]*|(?:[^()]|\([^()]*\))+)\)")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
FENCE = re.compile(r"^\s*(?:(?:[-*+]|\d+[.)])\s+)?(`{3,}(?!.*`)|~{3,})")
TASK_ID = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+|[^\W\d_]+-\d+")
WORD = re.compile(r"[^\W_]+")
LEDGER = "wiki/decisions.json"
REQUIRED = ("id", "subject", "key", "state", "text", "source", "valid_at", "recorded_at")
OPTIONAL = ("supersedes", "invalid_at", "review_on", "decided_by", "why", "alternatives")
STOPWORDS = set("a an and are can did do does for from had has have how i in is it me my of on or "
                "our should that the their this to was we were what when where which who why will "
                "with would you your".split())
START_PAGES = ("AGENTS.md", "wiki/start-here.md", "wiki/about-me.md", "wiki/now.md",
               "wiki/preferences.md")


def is_page(path):
    return path.lower().endswith(".md")


def walk(root):
    """Yield each visible file in one wiki folder, without following symlinks."""
    root = Path(root).resolve(strict=True)
    if not (root / "wiki").is_dir() or (root / "wiki").is_symlink():
        raise ValueError("Select one folder containing wiki/, such as 02-after.")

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
            if "/" in rel or is_page(rel):
                yield rel, path


def read_wiki(root, skipped=None):
    """Load the pages and the ledger. Blank templates are left out."""
    files = {}
    for rel, path in walk(root):
        if path.name == "_template.md" or not (rel == LEDGER or is_page(rel)):
            continue
        try:
            files[rel] = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:
            if rel == LEDGER:
                raise ValueError("Save " + rel + " as UTF-8.") from exc
            print("Skipped " + rel + ". Save it as UTF-8 to include it.", file=sys.stderr)
            if skipped is not None:
                skipped.append(rel)
    if not any(p.startswith("wiki/") and is_page(p) for p in list(files) + (skipped or [])):
        raise ValueError("No Markdown pages in wiki/.")
    return files


def exists(files, root, target, folder=True):
    """Is this a loaded page, or a file or folder in the wiki with exactly this name?"""
    if target in files:
        return True
    if root is None or target.startswith(("/", "../")) or target == "..":
        return False
    here = Path(root)
    try:
        for part in target.split("/"):
            if part == ".":
                continue
            names = {unicodedata.normalize("NFC", n): n for n in os.listdir(here)}
            here = here / names[unicodedata.normalize("NFC", part)]
            if here.is_symlink():
                return False
        return here.is_file() or (folder and here.is_dir())
    except (KeyError, OSError, ValueError):
        return False


def plain(value):
    """Compare names without regard to capitals or extra spaces."""
    return " ".join(value.casefold().split())


def without_code(text):
    """Blank out fenced code. Also return the line of a block that never closes."""
    lines, fence, start = [], None, None
    for n, line in enumerate(text.splitlines(), 1):
        marker = FENCE.match(line)
        if fence:
            lines.append(None)
            if marker and marker[1].startswith(fence) and not line[marker.end():].strip():
                fence, start = None, None
        elif marker:
            fence, start = marker[1], n
            lines.append(None)
        else:
            lines.append(line)
    return lines, start


def sections(text):
    """Yield header line number, heading trail and body, skipping fenced code."""
    trail, body, start = [], [], 1
    for n, line in enumerate(without_code(text)[0], 1):
        if line is None:
            continue
        heading = HEADING.match(line)
        if not heading:
            body.append(line)
            continue
        depth = len(heading[1])
        if any(s.strip() for s in body) or (trail and depth <= trail[-1][0]):
            yield start, trail, "\n".join(body).strip()
        trail = [(d, t) for d, t in trail if d < depth] + [(depth, heading[2])]
        body, start = [], n
    if any(s.strip() for s in body) or trail:
        yield start, trail, "\n".join(body).strip()


def handoffs(text):
    """Yield every "Resume here" section with its subheadings."""
    lines, found = text.splitlines(), None
    for n, line in enumerate(without_code(text)[0], 1):
        heading = HEADING.match(line or "")
        if not heading:
            continue
        depth = len(heading[1])
        if found and depth <= found[1]:
            yield found[0], "\n".join(lines[found[0]:n - 1]).strip()
            found = None
        if not found and re.match(r"resume here\b", plain(heading[2])):
            found = (n, depth)
    if found:
        yield found[0], "\n".join(lines[found[0]:]).strip()


def fields(text):
    """Read simple metadata, including short lists, without evaluating YAML."""
    head = text.splitlines()
    meta, last = {}, None
    if head and head[0].strip() == "---":
        for line in head[1:]:
            if line.strip() == "---":
                break
            item = re.match(r"^\s*-\s+(.+)$", line)
            if item and last:
                meta[last] = (meta[last] + " " + item[1].strip().strip("\"'")).strip()
                continue
            key, sep, value = line.partition(":")
            last = None
            if sep and key in {"title", "summary", "aliases", "keywords", "tags", "review_on"}:
                if key == "review_on":
                    value = re.sub(r"\s+#.*$", "", value)
                meta[key] = value.strip().strip("\"'")
                last = key
    return meta


def source_kind(path):
    if path.startswith("raw/"):
        return "raw"
    if path.startswith("wiki/sources/") or path == "wiki/log.md":
        return "notes"
    return "pages"


def terms(query):
    """Split a question into words. An ID such as CARD-02 stays together."""
    query = re.sub(r"['’]s\b", "", query)
    ids = [i.casefold() for i in TASK_ID.findall(query)]
    words = [w.casefold() for w in WORD.findall(TASK_ID.sub(" ", query))]
    words = list(dict.fromkeys(ids + words))
    if not words or len(words) > 64:
        raise ValueError("Enter between 1 and 64 search terms.")
    return words


def rank(rows, words, limit, match):
    """Order rows with BM25. Search terms are literal words, never raw FTS syntax."""
    if match == "any":
        words = [w for w in words if w not in STOPWORDS] or words
    quoted = ['"' + w + '"' for w in words]
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA temp_store=MEMORY")
        try:
            db.execute("""CREATE VIRTUAL TABLE pages USING fts5(
                title, aliases, heading, summary, body, path UNINDEXED, line UNINDEXED,
                tokenize='porter unicode61')""")
        except sqlite3.OperationalError as exc:
            raise ValueError("Search requires Python with SQLite FTS5 support.") from exc
        db.executemany("INSERT INTO pages VALUES(?,?,?,?,?,?,?)", rows)
        matched = defaultdict(int)  # how many of the words each section contains
        if match == "any":
            for word in quoted:
                for (row,) in db.execute("SELECT rowid FROM pages WHERE pages MATCH ?", (word,)):
                    matched[row] += 1
        found = db.execute("""SELECT rowid, path, line, title, heading,
                snippet(pages, 4, '[', ']', ' … ', 32)
            FROM pages WHERE pages MATCH ?
            ORDER BY bm25(pages, 4.0, 3.5, 2.5, 2.0, 1.0), path, line""",
                           ((" OR " if match == "any" else " AND ").join(quoted),)).fetchall()
    found.sort(key=lambda r: -matched[r[0]])
    return [dict(path=p, line=n, title=t, section=h, text=" ".join(s.split()))
            for _, p, n, t, h, s in found[:limit]]


def search(files, query, scope="pages", limit=5, match="all"):
    """Search page sections."""
    rows = []
    for path, text in sorted(files.items()):
        if not is_page(path) or not path.startswith(("wiki/", "raw/")):
            continue
        if scope != "all" and scope != source_kind(path):
            continue
        meta = fields(text)
        tags = " ".join(meta.get(k, "") for k in ("aliases", "keywords", "tags"))
        for line, trail, body in sections(text):
            title = meta.get("title") or (trail[0][1] if trail else Path(path).stem)
            heading = " / ".join(t for _, t in trail if t != title)
            rows.append((title, tags, heading, meta.get("summary", ""),
                         LINK.sub(r"\1", body), path, line))
    return rank(rows, terms(query), limit, match)


def find(files, query, scope="pages", limit=5, root=None):
    """Current decisions first, then pages. Accept any word only if no section has them all."""
    today, ledger = date.today().isoformat(), []
    if scope in ("pages", "all") and LEDGER in files:
        try:
            ledger = [(r["subject"], r["id"], r["key"], r["state"],
                       f"{r['id']} ({r['state']}) {r['text']}", LEDGER, 1)
                      for r in recall(files, today, today, root)]
        except ValueError as exc:
            print("Decisions were not searched. " + str(exc), file=sys.stderr)
    for match in ("all", "any"):
        rows = rank(ledger, terms(query), 2, match) + search(files, query, scope, limit, match)
        if rows:
            return [dict(r, partial=True) for r in rows] if match == "any" else rows
    return []


def decisions(files, root=None):
    """Validate dated records and links to their predecessors.

    One bad row stops the lookup on purpose. Skipping a broken correction
    would bring back the fact it replaced.
    """
    if LEDGER not in files:
        raise ValueError("Add wiki/decisions.json to use recall. See the example.")
    try:
        rows = json.loads(files[LEDGER])
    except json.JSONDecodeError as exc:
        raise ValueError(f"{LEDGER} is not valid JSON. See line {exc.lineno}: {exc.msg}") from exc
    if not isinstance(rows, list):
        raise ValueError("Expected a list in " + LEDGER)
    by_id = {}
    for n, item in enumerate(rows, 1):
        if not isinstance(item, dict):
            raise ValueError(f"Row {n} in {LEDGER} is not a record")
        uid = item.get("id") or f"row {n}"
        missing = [k for k in REQUIRED if not isinstance(item.get(k), str) or not item[k].strip()]
        if missing:
            raise ValueError(f"Incomplete record {uid} in {LEDGER}: add {', '.join(missing)}")
        for key in OPTIONAL:
            if item.get(key) in (None, ""):
                item.pop(key, None)
        if uid in by_id:
            raise ValueError("Duplicate decision ID " + uid)
        if item["state"] not in {"confirmed", "proposed", "disputed"}:
            raise ValueError(f"Unknown state for {uid}: use confirmed, proposed or disputed")
        if not exists(files, root, posixpath.normpath(item["source"]), folder=False):
            raise ValueError(f"Missing source for {uid}: {item['source']}")
        for key in ("valid_at", "recorded_at", "invalid_at", "review_on"):
            if key not in item:
                continue
            try:
                item[key] = date.fromisoformat(item[key]).isoformat()
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Use YYYY-MM-DD for {key} in {uid}") from exc
        if "supersedes" in item:
            previous = item["supersedes"]
            old = by_id.get(previous) if isinstance(previous, str) else None
            if (not old or old["recorded_at"] > item["recorded_at"]
                    or any(plain(old[k]) != plain(item[k]) for k in ("subject", "key"))
                    or item["state"] != "confirmed"):
                raise ValueError(f"Invalid correction in {uid}: it must be confirmed, come after "
                                 f"{previous} and keep the same subject and key")
        by_id[uid] = item
    return rows


def recall(files, as_of, known, root=None):
    """What applied on as_of, using only evidence recorded by known?"""
    rows = decisions(files, root)
    earlier = {r["id"]: r.get("supersedes") for r in rows}
    observed = [r for r in rows if r["recorded_at"] <= known and r["valid_at"] <= as_of]
    replaced = set()
    for r in observed:  # follow each correction back to the first entry
        previous = r.get("supersedes")
        while previous and previous not in replaced:
            replaced.add(previous)
            previous = earlier[previous]
    groups = defaultdict(list)
    for r in observed:
        if r["id"] not in replaced:
            if r.get("invalid_at", "9999-12-31") <= as_of:
                r = dict(r, state="expired")
            groups[(plain(r["subject"]), plain(r["key"]))].append(r)
    results = []
    for group in groups.values():
        claims = {plain(r["text"]) for r in group if r["state"] == "confirmed"}
        for row in group:
            conflict = row["state"] == "confirmed" and len(claims) > 1
            row = dict(row, state="conflict" if conflict else row["state"])
            if row.get("review_on", "9999-12-31") <= as_of:
                row["review_due"] = True
            results.append(row)
    return results


def about(rows, query):
    """Keep decisions whose ID, subject, key or text contain every word."""
    if not query:
        return rows
    words = {w for w in WORD.findall(query.casefold()) if w not in STOPWORDS}
    if not words:
        raise ValueError("Use a more specific word with --about.")
    return [r for r in rows if words <= set(WORD.findall(
        " ".join((r["id"], r["subject"], r["key"], r["text"])).casefold()))]


def links(path, text):
    """Yield the line and wiki path of each local link on a page."""
    for line, _, body in sections(text):
        for _, uri in LINK.findall(body):
            uri = uri.strip()
            uri = uri[1:].split(">")[0] if uri.startswith("<") else re.sub(r"\s+[\"'].*$", "", uri)
            try:
                ref = urlsplit(uri)
            except ValueError:
                yield line, uri
                continue
            if ref.scheme or ref.netloc or not ref.path:
                continue
            yield line, posixpath.normpath(posixpath.join(posixpath.dirname(path), unquote(ref.path)))


def check(files, root=None, skipped=()):
    issues = [dict(path=path, text="Not checked. Save it as UTF-8") for path in skipped]
    for path, text in sorted(files.items()):
        if not is_page(path):
            continue
        for line, target in links(path, text):
            if not exists(files, root, target):
                issues.append(dict(path=path, line=line, text="Unresolved link to " + target))
        fence = without_code(text)[1]
        if fence and source_kind(path) != "raw":  # originals stay as they are
            issues.append(dict(path=path, line=fence, text="Code block is never closed"))
    if LEDGER in files:
        for row in decisions(files, root):
            for key in sorted(set(row) - set(REQUIRED) - set(OPTIONAL)):
                issues.append(dict(path=LEDGER, text=f"Unknown field {key} in {row['id']}"))
    return issues


def health(files, root=None, limit=5000, today=None, skipped=()):
    """List what a weekly review should look at. Nothing is changed."""
    today = (today or date.today()).isoformat()
    issues = check(files, root, skipped)
    linked = {target for path, text in files.items() if is_page(path)
              for _, target in links(path, text) if target != path}
    for path, text in sorted(files.items()):
        if not is_page(path):
            continue
        size, target = len(text) // 4, 1500 if path in START_PAGES else limit
        if size > target and source_kind(path) == "pages":
            issues.append(dict(path=path, text=f"About {size:,} tokens. Aim for {target:,} or fewer"))
        due = fields(text).get("review_on", "")
        if due:
            try:
                if date.fromisoformat(due).isoformat() <= today:
                    issues.append(dict(path=path, text="Review was due " + due))
            except ValueError:
                issues.append(dict(path=path, text="Use YYYY-MM-DD for review_on"))
        if path.startswith("wiki/inbox/"):
            if path != "wiki/inbox/README.md":
                issues.append(dict(path=path, text="Note in the inbox"))
        elif (path.startswith("wiki/") and source_kind(path) == "pages"
              and not {path, posixpath.dirname(path)} & linked):
            issues.append(dict(path=path, text="No other page links here"))
    if LEDGER in files:
        for row in recall(files, today, today, root):
            if row.get("review_due") and row["state"] != "expired":
                issues.append(dict(path=LEDGER, text=f"{row['id']} review was due {row['review_on']}"))
            if row["state"] in ("conflict", "disputed"):
                issues.append(dict(path=LEDGER, text=f"{row['id']} is " + (
                    "in conflict" if row["state"] == "conflict" else "disputed")))
    return issues


def snapshot(root):
    """Fingerprint every file, including PDFs and other originals."""
    return {rel: hashlib.sha256(path.read_bytes()).hexdigest() for rel, path in walk(root)}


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
                       ("health", "List broken links, overdue reviews, long and unlinked pages"),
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
            cmd.add_argument("--about", default="", help="Only decisions containing these words")
        if name == "health":
            cmd.add_argument("--limit", type=int, default=5000, help="Largest page, in tokens")
        if name == "changes":
            cmd.add_argument("after", type=Path)
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        skipped = []
        files = {} if args.command == "changes" else read_wiki(args.root, skipped)
        if args.command == "search":
            if not 1 <= args.limit <= 100:
                raise ValueError("Choose a limit from 1 to 100.")
            rows = find(files, args.query, args.scope, args.limit, args.root)
        elif args.command == "resume":
            rows = [dict(path=p, line=n, text=body) for p, text in sorted(files.items())
                    if p.startswith("wiki/") and is_page(p) and source_kind(p) == "pages"
                    for n, body in handoffs(text)]
        elif args.command == "recall":
            rows = about(recall(files, args.as_of.isoformat(),
                                (args.known or args.as_of).isoformat(), args.root), args.about)
        elif args.command == "check":
            rows = check(files, args.root, skipped)
        elif args.command == "health":
            rows = health(files, args.root, args.limit, skipped=skipped)
        else:
            rows = changes(snapshot(args.root), snapshot(args.after))
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    elif not rows:
        print({"check": "All checked links and records passed.",
               "health": "Nothing needs review.",
               "resume": "No page has a “Resume here” heading.",
               "changes": "No file changes."}.get(
                   args.command, "No matching records. The wiki may use different words."))
    else:
        for row in rows:
            if args.command == "recall":
                due = ", review due" if row.get("review_due") else ""
                print(f"{row['id']} [{row['state']}{due}] {row['text']}\n"
                      f"  Effective {row['valid_at']} · recorded {row['recorded_at']} · {row['source']}")
            else:
                location = row["path"] + (f":{row['line']}" if "line" in row else "")
                label = " / ".join(row[k] for k in ("title", "section") if row.get(k))
                label += " (partial match)" if row.get("partial") else ""
                print(location + ("  " + label if label else "") + "\n  " + row["text"])
    return int(args.command == "check" and bool(rows))


if __name__ == "__main__":
    sys.exit(main())
