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
from urllib.parse import quote, unquote, urlsplit


VERSION = "1.0.0"
NAVIGATION = ("wiki/index.md", "wiki/start-here.md")
LINK = re.compile(r"\[([^\]]*)\]\((<[^>]+>[^)]*|(?:[^()]|\([^()]*\))+)\)")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
FENCE = re.compile(r"^\s*(?:(?:[-*+]|\d+[.)])\s+)?(`{3,}(?!.*`)|~{3,})")
# Hyphenated codes with a digit, or all-capital codes such as TEAM-REVIEW.
TASK_ID = re.compile(r"(?<![\w-])(?:[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+|"
                     r"(?=[\w-]*\d)[^\W\d_][^\W_]*(?:-[^\W_]+)+)(?![\w-])")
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


def walk(root, all_files=False):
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
                         and (all_files or here != root or d in ("wiki", "raw")))
        for name in sorted(names):
            path = here / name
            rel = path.relative_to(root).as_posix()
            if name.startswith(".") or path.is_symlink() or not path.is_file():
                continue
            if all_files or "/" in rel or is_page(rel):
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


def metadata_end(lines):
    """Count a complete opening metadata block, including the two delimiters."""
    if lines and lines[0].strip() == "---":
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                return index + 1
    return 0


def without_code(text):
    """Mask metadata and fenced code while keeping original line positions."""
    source = text.splitlines()
    offset = metadata_end(source)
    lines, fence, start = [None] * offset, None, None
    for n, line in enumerate(source[offset:], offset + 1):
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
    lines, _ = without_code(text)
    lines = [line or "" for line in lines]
    found = None
    for n, line in enumerate(lines, 1):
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
    end = metadata_end(head)
    if not end:
        return meta
    for line in head[1:end - 1]:
        item = re.match(r"^\s*-\s+(.+)$", line)
        if item and last:
            meta[last] = (meta[last] + " " + item[1].strip().strip("\"'")).strip()
            continue
        key, sep, value = line.partition(":")
        last = None
        if sep and key in {"title", "summary", "aliases", "keywords", "tags", "review_on", "for_date"}:
            if key in ("review_on", "for_date"):
                value = re.sub(r"\s+#.*$", "", value)
            meta[key] = value.strip().strip("\"'")
            last = key
    return meta


def source_kind(path):
    if path.casefold().startswith("wiki/inbox/"):
        return "inbox"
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


def id_patterns(words):
    return [re.compile(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", re.I)
            for w in words if "-" in w]


def contains_ids(patterns, parts):
    return all(any(pattern.search(part) for part in parts) for pattern in patterns)


def rank(rows, words, limit, match):
    """Order rows with BM25. Search terms are literal words, never raw FTS syntax."""
    if match == "any":
        words = [w for w in words if w not in STOPWORDS] or words
    # FTS splits hyphens and stems tokens. Both full and partial matches must
    # contain every requested ID literally, including its boundaries.
    required = id_patterns(words)
    if required:
        rows = [row for row in rows if contains_ids(required, row[:5])]
    if not rows:
        return []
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
        kind = source_kind(path)
        if kind != scope and (scope != "all" or kind == "inbox"):
            continue
        meta = fields(text)
        tags = " ".join(meta.get(k, "") for k in ("aliases", "keywords", "tags"))
        for line, trail, body in sections(text):
            title = meta.get("title") or (trail[0][1] if trail else Path(path).stem)
            heading = " / ".join(t for _, t in trail if t != title)
            rows.append((title, tags, heading, meta.get("summary", ""),
                         LINK.sub(r"\1", body), path, line))
    hits = rank(rows, terms(query), limit, match)
    if scope == "inbox":
        for hit in hits:
            hit["unapproved"] = True
    return hits


def question_links(text):
    """Read linked questions and the first two columns of a Start here table."""
    for line in without_code(text)[0]:
        if not line:
            continue
        if line.lstrip().startswith("|"):
            cells = line.strip().strip("|").split("|")
            if len(cells) >= 2 and cells[0].strip().endswith("?"):
                link = LINK.search(cells[1])
                if link:
                    yield cells[0].strip(), link[2]
        else:
            for label, uri in LINK.findall(line):
                if label.strip().endswith("?"):
                    yield label, uri


def route(files, query, today):
    """Follow a unique, exact local question link. Never open a path from a query."""
    key = plain(query).rstrip("?").strip()
    targets = set()
    for index in NAVIGATION:
        for question, uri in question_links(files.get(index, "")):
            if plain(question).rstrip("?").strip() != key:
                continue
            try:
                target, anchor = local_target(index, uri)
            except ValueError:
                continue
            if target == "wiki/work-todos":
                target += "/" + today[:7] + ".md"
            if target and (target == "AGENTS.md" or target.startswith("wiki/")):
                if is_page(target) and target not in NAVIGATION and source_kind(target) == "pages":
                    targets.add((target, anchor))
    if len(targets) != 1:
        return None
    path, anchor = targets.pop()
    if path not in files:
        return dict(path=path, title="Missing linked page", section="", routed=True,
                    text="No record at the expected path. Check the index and the date.")
    meta = fields(files[path])
    for line, trail, body in sections(files[path]):
        if not body:
            continue
        if anchor and (not trail or plain(trail[-1][1]).replace(" ", "-") != anchor):
            continue
        title = meta.get("title") or (trail[0][1] if trail else Path(path).stem)
        heading = " / ".join(t for _, t in trail if t != title)
        excerpt = " ".join(LINK.sub(r"\1", body).split())
        return dict(path=path, line=line, title=title, section=heading, routed=True,
                    text=excerpt[:480] + (" …" if len(excerpt) > 480 else ""))
    return None


def priority_status(text, today):
    """A page's intended date is separate from its edit or verification date."""
    value = fields(text).get("for_date", "")
    if not value:
        return "undated"
    try:
        day = date.fromisoformat(value).isoformat()
    except ValueError:
        return "invalid date"
    return "today" if day == today else ("future" if day > today else "past") + " " + day


def details(row):
    return " · ".join(label + " " + row[key] for key, label in (
        ("decided_by", "Decided by"), ("why", "Reason"), ("alternatives", "Alternatives")
    ) if row.get(key))


def find(files, query, scope="pages", limit=5, root=None):
    """Try a question link, then dated decisions and sections within one result limit."""
    today, ledger = date.today().isoformat(), []
    words = terms(query)
    current = scope in ("pages", "all")
    direct = route(files, query, today) if current and not id_patterns(words) else None
    if direct:
        hits = [direct]
    else:
        if current and LEDGER in files:
            try:
                for r in recall(files, today, today, root):
                    if r["state"] == "expired":
                        continue
                    status = r["state"] + (", review due" if r.get("review_due") else "")
                    body = f"{r['id']} ({status}) {r['text']}"
                    if details(r):
                        body += " · " + details(r)
                    ledger.append((r["subject"], r["id"], r["key"], status, body, LEDGER, 1))
            except ValueError as exc:
                print("Decisions were not searched. " + str(exc), file=sys.stderr)
        for match in ("all", "any"):
            pages = search(files, query, scope, limit, match)
            # Reserve room for a page when the caller asks for multiple hits.
            decisions_limit = min(2, limit - 1 if pages and limit > 1 else limit)
            hits = (rank(ledger, words, decisions_limit, match) + pages)[:limit]
            if hits:
                if match == "any":
                    for hit in hits:
                        hit["partial"] = True
                break
    for hit in hits:
        if hit["path"] == "wiki/now.md" and "wiki/now.md" in files:
            status = priority_status(files[hit["path"]], today)
            hit["priority_status"] = status
            if hit.get("routed") and status != "today":
                hit["text"] = f"Priorities for {today} are unverified. Check the dated task records."
    return hits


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
            elif not isinstance(item[key], str) or "\n" in item[key] or "\r" in item[key]:
                raise ValueError(f"Use one line of text for {key} in {uid}")
        if uid in by_id:
            raise ValueError("Duplicate decision ID " + uid)
        if item["state"] not in {"confirmed", "proposed", "disputed"}:
            raise ValueError(f"Unknown state for {uid}: use confirmed, proposed or disputed")
        source = posixpath.normpath(item["source"])
        if source_kind(source) == "inbox":
            raise ValueError(f"Unapproved inbox source for {uid}. Cite the original evidence.")
        if not exists(files, root, source, folder=False):
            raise ValueError(f"Missing source for {uid}: {item['source']}")
        for key in ("valid_at", "recorded_at", "invalid_at", "review_on"):
            if key not in item:
                continue
            try:
                if date.fromisoformat(item[key]).isoformat() != item[key]:
                    raise ValueError("Nonstandard date")
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Use YYYY-MM-DD for {key} in {uid}") from exc
        if "invalid_at" in item and item["invalid_at"] <= item["valid_at"]:
            raise ValueError(f"invalid_at must be later than valid_at in {uid}")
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
    """Search the original decision and its rationale, preserving any exact IDs."""
    if not query:
        return rows
    words = {w for w in WORD.findall(query.casefold()) if w not in STOPWORDS}
    if not words:
        raise ValueError("Use a more specific word with --about.")
    ids = id_patterns(terms(query))
    found = []
    for r in rows:
        parts = (r["id"], r["subject"], r["key"], r["text"], details(r))
        if contains_ids(ids, parts) and words <= set(WORD.findall(" ".join(parts).casefold())):
            found.append(r)
    return found


def markdown_decisions(rows):
    """Render a dated view for wiki/decisions.md. The ledger owns the history."""
    def literal(value):
        return re.sub(r"([\\\x60*_{}\[\]()<>#!|~&])", r"\\\1", " ".join(value.split()))

    lines = ["# Decisions"]
    if not rows:
        lines.extend(["", "No matching records."])
    for row in sorted(rows, key=lambda r: r["recorded_at"], reverse=True):
        status = row["state"] + (", review due" if row.get("review_due") else "")
        lines.extend(["", "## " + literal(row["id"]) + " · " + literal(row["subject"]),
                      "", f"**{status}** · " + literal(row["text"]), "",
                      f"- Effective {row['valid_at']} · recorded {row['recorded_at']}"])
        for key, label in (("decided_by", "Decided by"), ("why", "Reason"),
                           ("alternatives", "Alternatives"), ("supersedes", "Replaces"),
                           ("invalid_at", "Stops applying"), ("review_on", "Review on")):
            if row.get(key):
                lines.append(f"- **{label}** " + literal(row[key]))
        lines.append("- [Source](../" + quote(posixpath.normpath(row["source"])) + ")")
    lines.extend(["", "[Full decision history](decisions.json)"])
    return "\n".join(lines)


def local_target(path, uri):
    """Resolve a Markdown link relative to its page without accessing the network."""
    uri = uri.strip()
    uri = uri[1:].split(">")[0] if uri.startswith("<") else re.sub(r"\s+[\"'].*$", "", uri)
    ref = urlsplit(uri)
    if ref.scheme or ref.netloc or not ref.path:
        return None, ""
    target = posixpath.normpath(posixpath.join(posixpath.dirname(path), unquote(ref.path)))
    return target, unquote(ref.fragment).casefold()


def links(path, text):
    """Yield the line and wiki path of each local link on a page."""
    for line, _, body in sections(text):
        for _, uri in LINK.findall(body):
            try:
                target, _ = local_target(path, uri)
            except ValueError:
                target = uri
            if target:
                yield line, target


def person_names(text):
    """Use only an explicit title or H1 and individual aliases, never mentions."""
    title = fields(text).get("title") or next(
        (line[2:].strip() for line in without_code(text)[0] if line and line.startswith("# ")), "")
    names = [title]
    lines = text.splitlines()
    listing = False
    end = metadata_end(lines)
    for line in lines[1:end - 1] if end else ():
        if line.startswith("aliases:"):
            listing = True
            names.extend(line.partition(":")[2].strip().strip("[]").split(","))
        elif listing and re.match(r"^\s*-\s+", line):
            names.append(line.split("-", 1)[1])
        elif line.strip():
            listing = False
    return {plain(n.strip().strip("\"'")) for n in names} - {""}


def evidence_gap(files, path, text, root):
    """An unresolved reference or inbox note cannot substantiate a commitment."""
    for _, uri in LINK.findall(text):
        try:
            target, _ = local_target(path, uri)
        except ValueError:
            return True
        if target and (source_kind(target) == "inbox"
                       or not exists(files, root, target, folder=False)):
            return True
    return False


def task_record(files, uid, today, root):
    """Read the newest monthly table row for this exact ID. Keep closures visible."""
    records = []
    for path in sorted(files, reverse=True):
        month = re.fullmatch(r"wiki/work-todos/(\d{4}-(?:0[1-9]|1[0-2]))\.md", path)
        if not month or month[1] > today[:7]:
            continue
        for n, line in enumerate(without_code(files[path])[0], 1):
            if not line or not line.lstrip().startswith("|"):
                continue
            cells = [cell.strip().strip("*`") for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
            if cells and plain(cells[0]) == plain(uid):
                records.append((path, n, cells))
    if not records:
        return []
    path, line, cells = records[0]
    closed = re.compile(r"^(done|dropped)\b", re.I)
    if (len(cells) != 6 or not cells[4] or not cells[5]
            or (len(records) > 1 and records[1][0] == path)):
        text = f"{uid} · Status unknown. Check the missing fields or duplicate rows in {path}."
    elif evidence_gap(files, path, cells[5], root):
        text = f"{uid} · Status unknown. Check the missing or unapproved source."
    else:
        _, task, owner, due, state, source = cells
        text = (f"{uid} · {task} · Owner {owner or 'unknown'} · Due {due or 'unknown'} "
                f"· {state} · {source}")
        for old_path, old_line, old in records[1:]:
            if not closed.match(state) and len(old) == 6 and closed.match(old[4]):
                text = (f"{uid} · Status unknown. A closure at {old_path}:{old_line} "
                        "precedes an active row. Check for an explicit reopening.")
                break
    return [dict(path=path, line=line, title="Commitments", id=uid, text=text)]


def decision_record(files, uid, target, today, root):
    """Read a decision heading or follow confirmed ledger corrections."""
    if target == LEDGER and LEDGER in files:
        live = recall(files, today, today, root)
        chain = {uid}
        for row in decisions(files, root):
            if (row.get("supersedes") in chain and row["valid_at"] <= today
                    and row["recorded_at"] <= today):
                chain.add(row["id"])
        result = []
        for row in live:
            if row["id"] in chain:
                status = row["state"] + (", review due" if row.get("review_due") else "")
                text = " · ".join(filter(None, (
                    f"{row['id']} [{status}] {row['text']}", details(row),
                    f"Effective {row['valid_at']}, recorded {row['recorded_at']}", row["source"])))
                result.append(dict(path=target, title="Decisions", id=row["id"], text=text))
        return result
    if target != "wiki/decisions.md":
        return []
    entries = [dict(path=target, line=n, title="Decisions", id=uid, text=f"{uid} · {body}")
               for n, trail, body in sections(files.get(target, ""))
               if trail and plain(trail[-1][1].split(" · ")[0]) == plain(uid) and body]
    if len(entries) != 1 or evidence_gap(files, target, entries[0]["text"], root):
        return []
    return entries


def person(files, name, root=None, today=None):
    """Collect a person's dated context and linked records without guessing identity."""
    today = today or date.today().isoformat()
    matches = [p for p in sorted(files) if p.startswith("wiki/people/") and is_page(p)
               and plain(name) in person_names(files[p])]
    if len(matches) != 1:
        reason = "More than one person matches" if matches else "No exact person match"
        raise ValueError(reason + ". Check the full name or a unique alias in wiki/people/.")
    path, = matches
    rows, seen = [], set()
    for line, trail, body in sections(files[path]):
        if not body:
            continue
        label = trail[-1][1] if trail else "Relationship"
        if plain(label) not in ("commitments", "decisions"):
            if not trail or trail[-1][0] == 1:
                label = "Relationship"
            if plain(label) in ("relationship", "open questions"):
                if evidence_gap(files, path, body, root):
                    body = "Unknown. Check the missing or unapproved source."
                rows.append(dict(path=path, line=line, title=label, text=body))
            continue
        for link, uri in LINK.findall(body):
            uid = link.strip()
            key = plain(label), uid
            if not TASK_ID.fullmatch(uid) or key in seen:
                continue
            seen.add(key)
            try:
                target, _ = local_target(path, uri)
            except ValueError:
                target = None
            records = []
            if plain(label) == "commitments" and re.fullmatch(
                    r"wiki/work-todos/\d{4}-\d{2}\.md", target or ""):
                records = task_record(files, uid, today, root)
            elif plain(label) == "decisions":
                records = decision_record(files, uid, target, today, root)
            rows.extend(records or [dict(path=path, line=line, title=label, id=uid,
                                         text=f"{uid} · Unknown. Check the linked record.")])
    found = {plain(r["title"]) for r in rows}
    for label in ("Relationship", "Commitments", "Decisions", "Open questions"):
        if plain(label) not in found:
            rows.append(dict(path=path, title=label, text="Unknown. Check the person page and sources."))
    return rows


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
        if path == "wiki/now.md" and fields(text).get("for_date"):
            status = priority_status(text, today)
            if status != "today":
                issues.append(dict(path=path, text="Check priority date (" + status + ")"))
        due = fields(text).get("review_on", "")
        if due:
            try:
                if date.fromisoformat(due).isoformat() <= today:
                    issues.append(dict(path=path, text="Review was due " + due))
            except ValueError:
                issues.append(dict(path=path, text="Use YYYY-MM-DD for review_on"))
        if source_kind(path) == "inbox":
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
    return {rel: hashlib.sha256(path.read_bytes()).hexdigest() for rel, path in walk(root, all_files=True)}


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
    parser.add_argument("--version", action="version", version="Alex Wiki " + VERSION)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, desc in (("search", "Search Markdown sections"),
                       ("person", "Read a person page and its linked tasks and decisions"),
                       ("resume", "Read project handoffs"),
                       ("recall", "Read dated decisions"),
                       ("check", "Check internal file links and the optional ledger"),
                       ("health", "List broken links, overdue reviews, long and unlinked pages"),
                       ("changes", "Compare two snapshots")):
        cmd = commands.add_parser(name, help=desc)
        cmd.add_argument("root", type=Path, help="A single folder containing wiki/")
        output = cmd.add_mutually_exclusive_group()
        output.add_argument("--json", action="store_true", help="Return a JSON array")
        if name == "person":
            cmd.add_argument("name", help="Exact name or alias")
        if name == "search":
            cmd.add_argument("query")
            cmd.add_argument("--scope", choices=("pages", "notes", "raw", "all", "inbox"), default="pages")
            cmd.add_argument("--limit", type=int, default=5)
        if name == "recall":
            output.add_argument("--markdown", action="store_true",
                                help="Print a decision view with links relative to wiki/")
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
        elif args.command == "person":
            if any(p.startswith(("wiki/people/", "wiki/work-todos/")) for p in skipped):
                raise ValueError("Check unreadable people or task pages before matching a person.")
            rows = person(files, args.name, args.root)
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
    elif args.command == "recall" and args.markdown:
        print(markdown_decisions(rows))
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
                if details(row):
                    print("  " + details(row))
            else:
                location = row["path"] + (f":{row['line']}" if "line" in row else "")
                label = " / ".join(row[k] for k in ("title", "section") if row.get(k))
                label += " (linked answer)" if row.get("routed") else ""
                label += " (unapproved suggestion)" if row.get("unapproved") else ""
                if row.get("priority_status"):
                    label += " (priorities, " + row["priority_status"] + ")"
                label += " (partial match)" if row.get("partial") else ""
                print(location + ("  " + label if label else "") + "\n  " + row["text"])
    return int(args.command == "check" and bool(rows))


if __name__ == "__main__":
    sys.exit(main())
