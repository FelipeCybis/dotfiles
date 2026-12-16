---
name: zotero
description: Search and read the user's local Zotero library. Shows the collections as a tree so the user can pick which ones to cover, finds papers by collection, tag, author, title, or words inside the PDFs, prints the matching passages, and reads the attached PDFs, figures and tables included. Use this skill whenever the user mentions Zotero, "my library", "my papers", "my references", "my collections", or one of their collection names, and whenever they ask what the papers they saved say about a topic, or want a saved paper found, summarized, compared, quoted, or checked against a claim, even if they never say "Zotero".
---

# Zotero library

The Zotero desktop app serves the library to other programs on the same
computer. The `pyzotero` command line tool reads it. Zotero must be open for
any of this to work. The PDFs are plain files in the Zotero data folder
(`~/Zotero/storage/<attachment key>/` by default), and beside each PDF Zotero
keeps the text it already extracted from it.

The only program to install is `uv`, which fetches the rest. The skill works on
Windows, macOS and Linux. It also works in WSL with Zotero on the Windows side:
the script then calls the Windows `uv`, and prints the PDF paths as WSL sees
them (`/mnt/c/...`). Always use the paths that the script prints.

The collection names, keys and papers below are examples. They are not in the
user's library unless a command shows them.

`scripts/zot.py`, in this skill's folder, wraps pyzotero. Use it for the two
common jobs, because raw pyzotero output has three traps:

- It is too long. One collection of 100 papers is about 80,000 characters of
  JSON, and Bash cuts output off at 30,000.
- A collection filter does not include subcollections.
- A wrong collection key does not fail. It returns the whole library.

The script gives one short entry per paper, walks subcollections, and stops
with a clear message when a collection name is wrong or ambiguous.

```bash
uv run "<this skill's folder>/scripts/zot.py" collections [FILTER]
uv run "<this skill's folder>/scripts/zot.py" papers [options]
```

If a command reports that it cannot connect, Zotero is closed or its local
connection is off. Ask the user to open Zotero and to turn on Settings >
Advanced > "Allow other applications on this computer to communicate with
Zotero". In WSL, the cause can also be that `uv` is not installed on Windows. Do not try to work around it by opening the database file. Zotero
locks that file while it runs.

## 1. Let the user pick collections

```bash
uv run ".../zot.py" collections          # whole tree
uv run ".../zot.py" collections imaging  # only branches whose name contains "imaging"
```

```
fMRI  [AAAA1111]  6 items
  Analysis  [BBBB2222]  10 items
  Principles  [CCCC3333]  5 items
```

Each line is name, key, and the number of items filed directly in that
collection. An item is one library entry (a paper, a book, a thesis). Notes
and attached files are not counted. The count leaves out subcollections. A
paper can also be filed in several collections, so the counts of a branch add
up to more than the papers it holds. `papers -c` prints the real number of
distinct papers on its last line.

When the user has not said which part of the library to cover, show them the
tree (or the branches that fit their topic) and let them choose. Their
collections are how they think about their papers, and a search limited to the
right branch is faster and cleaner than one over the whole library. When they
already named a collection, skip this step and pass the name to `papers`.

Names can repeat across branches ("Principles"), and some can differ
only in capitals ("fUS", "FUS"). Refer to a collection by its key, or by its
full path with exact capitals, such as `"fMRI / Principles"`. When you show
the tree to the user, names and counts are enough. Keep the keys for your own
commands.

## 2. Find papers

```bash
uv run ".../zot.py" papers -c "fMRI"                    # the collection and all its subcollections
uv run ".../zot.py" papers -c BBBB2222 -c "ML / Decoding"   # several collections
uv run ".../zot.py" papers -c fMRI -q "Power"           # -q: words in title, authors, or year
uv run ".../zot.py" papers -q "motion artifact" --fulltext  # --fulltext: -q also looks inside PDFs
uv run ".../zot.py" papers --tag "review"               # tag filter (repeat for AND)
```

```
DDDD4444  Afyouni & Nichols (2018) Insight and inference for DVARS. NeuroImage  {fMRI / Analysis}
          /home/me/Zotero/storage/EEEE5555/Afyouni-Nichols_2018_insight-and-inference-for-dvars.pdf
```

The first code is the item key. The braces show where the paper is filed, and
appear only with `-c`. The second line is the PDF, and the folder name in its
path (`EEEE5555`) is the attachment key. Some items have no PDF. Say so when
it matters, because you cannot read those. The last line of the output gives
the number of distinct papers and how many have no PDF.

Things to know:

- `-q` matches words literally. It does not understand meaning. Try synonyms
  and spelling variants ("fUS", "functional ultrasound") before you conclude
  that the library has nothing.
- Without `-c`, the command covers the whole library. That is fine with `-q`.
  Without any filter it lists every paper, which takes about a minute.
- For a branch with more than about 100 papers, send the output to a file in a
  scratch folder (`> list.txt`) and read the file, so that Bash does not cut
  it off.

## 3. Search inside the PDFs

`--grep REGEX` keeps only the papers whose PDF text matches, and prints each
passage. Case is ignored. It reads the text Zotero stored beside each PDF, so
it is fast and needs no extra tool.

```bash
uv run ".../zot.py" papers -c fMRI --grep "framewise displacement"
uv run ".../zot.py" papers -c fMRI --grep "frame-?\s?wise displacement|\bFD\b" --hits 6
uv run ".../zot.py" papers -q "motion" --fulltext --grep "scrubbing|censoring"
```

```
DDDD4444  Afyouni & Nichols (2018) Insight and inference for DVARS. NeuroImage  {fMRI / Analysis}
          /home/me/Zotero/storage/EEEE5555/Afyouni-Nichols_2018_insight-and-inference-for-dvars.pdf
            p.8: ...The upper panel shows four plots, framewise displacement (FD), the DSE plot...
            (9 passages in total on pages 7, 8, 10, 12, 13, 15, 16, 17)

4 of 19 papers match /framewise displacement/. Text searched: 19 papers. No PDF: 0. PDF without text: 0.
```

- `--hits N` sets how many passages to print per PDF (default 3). The summary
  line under them gives the total and every page with a match, so you can see
  whether the term sits in one section or runs through the paper.
- `p.N` is the page of the PDF file, counted from 1. It is the number that the
  Read tool's `pages` option takes. It is usually not the number printed on
  the page: an article that starts on printed page 291 has that page as p.1,
  and some PDFs start with a cover page. When you cite, give the printed page
  if you saw it, and otherwise say "PDF page N".
- `p.?` means the page is unknown. This happens only when Zotero stored the
  text without page breaks and the `pdftotext` program is not installed.
- PDF text breaks words at line ends ("frame- wise") and turns "fi" into one
  character in some papers. Write patterns that allow for it, as in the second
  example. Short abbreviations such as `\bFD\b` also match axis labels and
  table headers, so read the passage before you count it.
- The search covers what Zotero indexed, which by default is the first 100
  pages of each PDF. For a thesis or a book, a miss past page 100 proves
  nothing.
- The last line says how many papers had their text searched. Papers with no
  PDF, and PDFs with no text (scans), were not checked. The command lists the
  second group. Tell the user about both when the gap matters, or read those
  PDFs directly.
- To search the whole library by content, combine `-q "words" --fulltext`
  (Zotero's own index picks the candidates) with `--grep` (prints the passages).

## 4. Read a paper

Pick the source by what you need:

- **Figures, tables, equations, layout, or a scanned PDF:** Read the PDF with
  the Read tool and its `pages` option (at most 20 pages per call). The pages
  arrive as images, so you see what the author drew. Use the page numbers from
  `--grep` to open only the pages you need.
- **Plain text of a whole paper, cheaply:** Read the file `.zotero-ft-cache`
  in the same folder as the PDF. It is the extracted text, with no figures,
  and it costs far fewer tokens than the page images. Read long ones in parts.
  To jump to a section, search the file for its heading and read from that
  line. Figure captions sit in the middle of body text, where the figure was
  on the page.

Page images are small. If a detail decides the answer and you cannot make it
out (an axis label, a subscript, a hat against a tilde), render that page
larger and read the image. `pdftoppm` does it, if it is installed:

```bash
pdftoppm -f 3 -l 3 -r 200 -png "<the PDF>" "<scratch>/page"   # page 3 at 200 dpi
```

If you cannot enlarge it, say which detail you could not read. Do not guess.

When the user asks you to open a paper, they want to see it as well as hear
about it. Give them the link `zotero://open-pdf/library/items/<attachment
key>?page=<PDF page>`, which opens the PDF in Zotero at that page.

Try the Read tool on the Zotero path first. In some sessions it refuses,
because the files sit outside the working directory. The first time it refuses
in a session, ask the user once how to proceed (with the question tool, if you
have one). The storage folder is the folder that holds the attachment folders
in the PDF paths. Give the user four choices:

1. The user types `/add-dir <storage folder>`. The access lasts until the
   session ends. You cannot type it for them, because only the user can run a
   slash command.
2. You add the storage folder to `permissions.additionalDirectories` in
   `~/.claude/settings.json`. The access applies in every folder where Claude
   Code runs.
3. You add the storage folder to the same key in `.claude/settings.local.json`
   inside the working directory. The access applies only when Claude Code runs
   in that folder. Do not use `.claude/settings.json` there, because projects
   commit that file to version control and share it.
4. You copy the files to a scratch folder, as below. Nothing changes.

For choice 2 or 3, make the change only after the user chooses it. Read the
file first and add the folder to the list that is already there, because a
replaced file loses the user's other settings. If you create
`.claude/settings.local.json` in a git repository, add it to `.gitignore`. If
the Read tool still refuses after the change, copy the files for the rest of
the session.

Until the user answers, and if they choose 4, copy what you need to a scratch
folder with Bash and read the copy:

```bash
cp "<the PDF>" "<scratch>/paper.pdf"
cp "<the folder of the PDF>/.zotero-ft-cache" "<scratch>/paper.txt"
```

Use the session scratchpad if there is one, otherwise a temporary folder
inside the working directory. If the user chooses 4, do not ask again in the
same session.

## 5. Work from narrow to wide

A full paper is 15,000 to 25,000 tokens as text and more as page images. Ten
papers read in full fill most of a context window. So go in this order, and
stop as soon as you can answer:

1. Titles from `papers` to see what is there.
2. Passages from `--grep` to see which papers speak to the question.
3. The pages or sections around the best passages.
4. Whole papers, only for the few that the answer depends on.

If the user asks for something that needs many papers read in full (a review
of a 40-paper collection, for example), say how large the job is before you
start, and propose a narrower filter or a split across subagents with one
paper or a few papers each.

## 6. Answer from the papers

- Cite each claim to its paper as Author (year), and give the page when you
  have it. Add the item key once per paper so the user can find it:
  `zotero://select/library/items/<item key>` opens the item in Zotero.
- Keep apart what you read and what you only saw in a search passage. "The
  search found the phrase on p.8, but I did not read the section" is useful to
  a researcher. A summary that sounds as if you read the whole paper when you
  did not is harmful.
- Say what you did not cover: papers with no PDF, papers with no stored text,
  collections you left out.
- Quote exactly when you quote. Text from PDFs has broken words and odd
  characters, so check a quote against the page image if it will be reused.

## Other pyzotero commands

The script covers collections and paper search. For other needs, pass a
pyzotero command through the script. Do not call pyzotero directly, because the
script also handles WSL and the Windows character encoding.

```bash
uv run ".../zot.py" pyzotero tags                  # all tags
uv run ".../zot.py" pyzotero item <KEY> --json     # full record: abstract, tags, dates
uv run ".../zot.py" pyzotero children <KEY> --json # notes and attachments of one item
uv run ".../zot.py" pyzotero --help                # everything else
```

The tool can also change the library (`createitem`, `addtocollection`,
`movetocollection`, `removefromcollection`, `createcollection`). This skill is
for search and reading. Run a command that changes the library only when the
user asks for that change in plain words, and tell them exactly what you will
change first.

The commands were tested with pyzotero 1.16 and 1.18. If an option is refused, check
`--help`, because the tool may be newer.
