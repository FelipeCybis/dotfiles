# /// script
# requires-python = ">=3.9"
# dependencies = ["pyzotero[cli]~=1.16"]
# ///
"""Compact views of a local Zotero library, built on the pyzotero CLI.

    uv run zot.py collections [FILTER]
    uv run zot.py papers [-c COLLECTION]... [-q QUERY] [--fulltext] [--tag TAG]...
                         [--grep REGEX] [--hits N]
    uv run zot.py pyzotero ARGS...     (any other pyzotero command, unchanged)

Zotero must be running. Run with -h for the details of each option.
Works on Windows, macOS and Linux, and in WSL with Zotero on the Windows side.
"""

import argparse
import functools
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

PDFTOTEXT = shutil.which("pdftotext")  # ships with Git for Windows and poppler
HINT = (
    "Is Zotero running? It must be open, with Settings > Advanced > "
    "'Allow other applications on this computer to communicate with Zotero' on. "
    "In WSL with Zotero on Windows, uv must be installed on Windows too."
)


@functools.cache
def pyzotero():
    """The start of a pyzotero command line, on the side where Zotero answers.

    Zotero answers only on the localhost of its own system. WSL usually has a
    localhost of its own, so from there run pyzotero with the Windows uv.
    """
    if os.name != "nt" and shutil.which("uvx.exe"):
        with socket.socket() as s:
            s.settimeout(1)
            if s.connect_ex(("127.0.0.1", 23119)) != 0:
                # Keep the version equal to the dependency at the top of the file.
                return ["uvx.exe", "--from", "pyzotero[cli]~=1.16", "pyzotero"]
    return ["pyzotero"]


def run(args, **options):
    # Without PYTHONUTF8, pyzotero crashes on Windows on a character outside the
    # Windows code page. WSLENV carries the variable from WSL to Windows.
    wslenv = os.environ.get("WSLENV", "") + ":PYTHONUTF8"
    env = {**os.environ, "PYTHONUTF8": "1", "WSLENV": wslenv.lstrip(":")}
    return subprocess.run([*pyzotero(), *args], env=env, stdin=subprocess.DEVNULL, **options)


def cli(*args):
    """Run one pyzotero command and return its JSON output."""
    r = run(args, capture_output=True, encoding="utf-8")
    try:
        return json.loads(r.stdout)
    except ValueError:
        sys.exit(f"pyzotero {' '.join(args)} failed:\n{r.stdout}{r.stderr}\n{HINT}")


@functools.cache
def mount(drive):
    """Where WSL shows a Windows drive: 'C:' gives '/mnt/c/' by default."""
    r = subprocess.run(["wslpath", "-u", drive + "\\"], capture_output=True, text=True)
    return r.stdout.strip().rstrip("/") + "/"


def local_path(url):
    """The path of a file:// URL as this system writes it."""
    path = url2pathname(urlparse(url).path)
    windows = re.match(r"/([A-Za-z]:)/(.*)", path, re.DOTALL)
    if os.name != "nt" and windows and shutil.which("wslpath"):
        return mount(windows[1]) + windows[2]
    return path


def search(query):
    found = cli(*query)
    return found["items"] if isinstance(found, dict) else found  # no results: []


def load_collections():
    cols = cli("listcollections")
    by_id = {c["id"]: c for c in cols}
    kids = defaultdict(list)
    for c in cols:
        kids[c["parent"]["id"] if c["parent"] else None].append(c)

    def path(c):
        up = c["parent"]
        return (path(by_id[up["id"]]) + " / " if up else "") + c["name"]

    for c in cols:
        c["path"] = path(c)
    for group in kids.values():
        group.sort(key=lambda c: c["name"].lower())
    return cols, kids


def collections(args):
    cols, kids = load_collections()

    def show(c, depth, label):
        print(f"{'  ' * depth}{label}  [{c['id']}]  {c['items']} items")
        for k in kids[c["id"]]:
            show(k, depth + 1, k["name"])

    want = args.filter
    roots = kids[None]
    if want:
        roots = [c for c in cols if want.lower() in c["name"].lower() or want == c["id"]]
    if not roots:
        sys.exit(f"No collection matches {want!r}. Run without a filter to see all.")
    for c in sorted(roots, key=lambda c: c["path"].lower()):
        show(c, 0, c["path"])


def branch(spec, cols, kids):
    """Return the collection named by spec, followed by all its subcollections."""
    low = spec.lower()
    # Exact capitals win, because a library can hold both "fUS" and "FUS".
    found = [c for c in cols if spec in (c["id"], c["name"], c["path"])] or [
        c for c in cols if low in (c["name"].lower(), c["path"].lower())
    ]
    if len(found) != 1:
        options = "".join(f"\n  {c['path']}  [{c['id']}]" for c in found)
        sys.exit(
            f"{len(found)} collections match {spec!r}. Give the key in brackets, or the "
            f"full path ('A / B') with exact capitals. The 'collections' command "
            f"lists them all.{options}"
        )
    out = []

    def walk(c):
        out.append(c)
        for k in kids[c["id"]]:
            walk(k)

    walk(found[0])
    return out


def label(item):
    """'Afyouni & Nichols (2018) Title. Journal' from one search result."""
    last = [name.split()[-1] for name in item.get("creators") or [] if name.strip()]
    who = last[0] + " et al." if len(last) > 2 else " & ".join(last)
    year = re.search(r"\d{4}", item.get("date") or "")
    head = f"{who} ({year.group() if year else 'n.d.'})".strip()
    tail = f". {item['publication']}" if item.get("publication") else ""
    return f"{head} {item.get('title') or '(no title)'}{tail}"


def find(pages, rx, numbered, width):
    hits = []
    for number, page in enumerate(pages, 1):
        page = " ".join(page.split())  # a phrase can run across a line break
        end = 0
        for m in rx.finditer(page):
            if m.start() < end:
                continue  # already inside the passage before it
            end = m.end() + width
            hits.append((number if numbered else "?", page[max(0, m.start() - width) : end]))
    return hits


def passages(pdf, rx, width=150):
    """(PDF page, text around the match) for each passage that matches rx.

    The text comes from the file Zotero keeps beside the PDF. Recent Zotero
    versions put a form feed between pages. Older files have none, and some
    PDFs have no file at all. For those, pdftotext supplies the pages if it is
    installed. Without it the page is "?".
    Return None when there is no text to search (a scan, for example).
    """
    cache = Path(pdf).parent / ".zotero-ft-cache"
    text = cache.read_text("utf-8", errors="replace") if cache.exists() else None
    if text and "\f" in text:
        return find(text.split("\f"), rx, True, width)
    sources = []
    # pdftotext is slower than the stored text, so call it only for a PDF that
    # the stored text says will match, or that has no stored text.
    # The PDF can be missing, for example when Zotero has not downloaded it yet.
    wanted = text is None or find([text], rx, False, width)
    if PDFTOTEXT and wanted and Path(pdf).is_file():
        # pdftotext jumps around in the file. From WSL that takes 10 s for a 4 MB
        # PDF on a Windows drive, so let it read a copy.
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run(
                [PDFTOTEXT, "-enc", "UTF-8", shutil.copyfile(pdf, Path(d) / "copy.pdf"), "-"],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
            )
        if r.returncode == 0 and r.stdout.strip():
            sources.append((r.stdout.split("\f"), True))
    if text:
        sources.append(([text], False))
    for pages, numbered in sources:
        hits = find(pages, rx, numbered, width)
        if hits:
            return hits
    return [] if sources else None


def papers(args):
    try:
        rx = re.compile(args.grep, re.IGNORECASE) if args.grep else None
    except re.error as e:
        sys.exit(f"Bad --grep pattern: {e}")
    query = ["search", "--json"]
    if args.query:
        query += ["-q", args.query]
    if args.fulltext:
        query.append("--fulltext")
    for tag in args.tag:
        query += ["--tag", tag]

    items, where = {}, defaultdict(list)
    if args.collection:
        cols, kids = load_collections()
        scope = {c["id"]: c for spec in args.collection for c in branch(spec, cols, kids)}
        # One CLI call per collection, about 2 s each and 4 s from WSL.
        with ThreadPoolExecutor(6) as pool:
            found = pool.map(lambda c: search([*query, "--collection", c["id"]]), scope.values())
            for c, papers_in_c in zip(scope.values(), found):
                for item in papers_in_c:
                    items[item["key"]] = item
                    where[item["key"]].append(c["path"])
        print("Collections searched:", "; ".join(c["path"] for c in scope.values()))
    else:
        for item in search(query):
            items[item["key"]] = item

    pad = " " * 10
    shown, no_pdf, no_text = 0, 0, []
    for key, item in items.items():
        pdfs = [local_path(u) for u in item.get("pdfAttachments") or []]
        no_pdf += not pdfs
        lines = [pad + p for p in pdfs] or [pad + "(no PDF attached)"]
        if rx:
            found = [(p, passages(p, rx)) for p in pdfs]
            if pdfs and all(hits is None for _, hits in found):
                no_text.append(f"{key}  {label(item)}")
            lines = []
            for p, hits in found:
                if not hits:
                    continue
                lines.append(pad + p)
                lines += [f"{pad}  p.{n}: ...{text}..." for n, text in hits[: args.hits]]
                if len(hits) > args.hits:
                    on = sorted({n for n, _ in hits if n != "?"})
                    on = " on pages " + ", ".join(map(str, on)) if on else ""
                    lines.append(f"{pad}  ({len(hits)} passages in total{on})")
            if not lines:
                continue
        shown += 1
        tail = f"  {{{'; '.join(where[key])}}}" if where[key] else ""
        print(f"{key}  {label(item)}{tail}")
        print("\n".join(lines))

    if rx:
        searched = len(items) - no_pdf - len(no_text)
        print(
            f"\n{shown} of {len(items)} papers match /{args.grep}/. Text searched: "
            f"{searched} papers. No PDF: {no_pdf}. PDF without text: {len(no_text)}."
        )
        if no_text:
            print("These have a PDF with no text to search (a scan, or not indexed):")
            print("\n".join("  " + u for u in no_text))
    else:
        print(f"\n{shown} papers. No PDF: {no_pdf}.")


def selftest(_):
    item = {"creators": ["Ana B. Silva", "Li Wei", "Bo Xu"], "date": "05/2018", "title": "T"}
    assert label(item) == "Silva et al. (2018) T", label(item)
    assert label({"creators": ["A One", "B Two"], "title": "T"}) == "One & Two (n.d.) T"
    with tempfile.TemporaryDirectory() as d:
        pdf = Path(d) / "x.pdf"
        assert passages(pdf, re.compile("x")) is None
        (Path(d) / ".zotero-ft-cache").write_text("one\ftwo frame\nwise\fthree", "utf-8")
        assert passages(pdf, re.compile("frame wise")) == [(2, "two frame wise")]
        (Path(d) / ".zotero-ft-cache").write_text("x FD y FD z\fpage two", "utf-8")
        assert passages(pdf, re.compile("FD")) == [(1, "x FD y FD z")]  # one passage, not two
        (Path(d) / ".zotero-ft-cache").write_text("old cache, no page breaks", "utf-8")
        assert passages(pdf, re.compile("cache")) == [("?", "old cache, no page breaks")]
    if os.name == "nt":
        assert local_path("file:///C:/a%20b.pdf") == r"C:\a b.pdf"
    else:
        assert local_path("file:///home/a%20b.pdf") == "/home/a b.pdf"
        if shutil.which("wslpath"):
            got = local_path("file:///C:/a%20b.pdf")
            assert Path(got).parent.is_dir() and got.endswith("/a b.pdf"), got
    print("ok")


def main():
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows defaults to cp1252
    if sys.argv[1:2] == ["pyzotero"]:  # before argparse, which would take its options
        sys.exit(run(sys.argv[2:]).returncode)
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(required=True)

    p = sub.add_parser("collections", help="print the collection tree with keys and counts")
    p.add_argument("filter", nargs="?", help="part of a collection name, or a key")
    p.set_defaults(run=collections)

    p = sub.add_parser("papers", help="list papers, one per entry, with their PDF paths")
    p.add_argument(
        "-c",
        "--collection",
        action="append",
        default=[],
        help="key, name or full path ('fMRI / Analysis'). Subcollections are "
        "included. Repeat the option to cover several collections.",
    )
    p.add_argument("-q", "--query", help="words to find in title, authors or year")
    p.add_argument("--fulltext", action="store_true", help="make -q also look inside the PDFs")
    p.add_argument("--tag", action="append", default=[], help="keep only papers with this tag")
    p.add_argument(
        "--grep",
        metavar="REGEX",
        help="keep only papers whose PDF text matches (case is ignored), "
        "and print each passage with its page number",
    )
    p.add_argument("--hits", type=int, default=3, help="passages to print per PDF (default 3)")
    p.set_defaults(run=papers)

    sub.add_parser("selftest").set_defaults(run=selftest)
    args = ap.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
