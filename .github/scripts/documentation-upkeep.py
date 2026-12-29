"""Keep the parts of the documentation that follow from the pages in step with them, offer each
change for review, and name the links to other repositories that lead nowhere.

The Documentation Upkeep workflow runs this once for each of its jobs, on a checkout of the default
branch:

- Documentation index writes the block that a README.md under docs/ holds between these two lines:

      <!-- documentation index: written from the pages, so change a page and not this block -->
      <!-- end of generated block -->

  It lists the pages beside that README, then each folder below it that holds a page: the folder's
  own README gives the section its name, its emoji and its opening line. A page's row comes from its
  file name and its description. A README without the block is left as it is.

- Related links fills the See Also section of the root README and each page under docs/, where
  docs/README.md holds the block above: with a line to the repository's home on GitHub and the index
  above it, and with the pages closest to it. Those change with each quarter of the year, or in a
  run a person starts. The links a person wrote there stay, and a block below them holds the rest:

      <!-- see also: picked from the pages, so write a link of your own above this block -->
      <!-- end of generated block -->

- License section writes what the license at the root allows in the License section of the root
  README, between these two lines, and adds the section where there is none:

      <!-- license: written from the license file, so change that file and not this block -->
      <!-- end of generated block -->

- Status notices tells a reader, under the title of a page of docs/, what its metadata alone says:
  that it is a draft, deprecated or archived, that a decision is not in force, or that a report's
  claims were last checked over three months ago. The notice goes between two lines of its own, and
  goes away with its cause:

      <!-- status notice: written from the metadata above, so change that and not this block -->
      <!-- end of generated block -->

- Repository links follows each link a page has to one of the owner's repositories, and keeps one
  issue that lists those that lead nowhere. It changes no page: only a person knows where a link
  should lead now.

On a daily schedule each does its work on Mondays, in UTC, and in any other run at once.

The jobs write nothing to the default branch. When a job's part is out of date, it puts the fresh
one on a branch of its own, in one commit, and keeps one issue with a link that opens the pull
request, filled in. A person opens it, so its checks run as they do for anyone's.

With no REPOSITORY in the environment, as on a computer, it does the work of the jobs that need no
answer from GitHub, in the folder it runs in, and calls no API: all but the License section and the
Repository links.
"""

import base64
import calendar
import collections
import datetime
import difflib
import json
import math
import os
import pathlib
import re
import subprocess
import sys
import textwrap
import unicodedata
import urllib.parse
from collections.abc import Callable
from typing import NamedTuple

START = "<!-- documentation index: written from the pages, so change a page and not this block -->"
END = "<!-- end of generated block -->"
BLOCK = re.compile(re.escape(START) + r"\n.*?" + re.escape(END), re.S)
# Where a description turns from what a page covers to its details.
DETAIL = re.compile(r"(?<=\w): |\. |\.$")
# A page's title: an emoji, then its name in capitals.
NAMED = re.compile(r"([^\w\s]+)\s+(.+)")


def field(text, name):
    """A field of the metadata comment that opens a page, or an empty string."""
    header = re.match(r"\s*<!--\n(.*?)\n-->", text, re.S)
    line = re.search(rf"^{name}:[ ]*(.+?)[ ]*$", header[1], re.M) if header else None
    if not line:
        return ""
    value = line[1]
    if len(value) > 1 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    if len(value) > 1 and value[0] == value[-1] == '"':
        return re.sub(r"\\(.)", r"\1", value[1:-1])
    return value


def lead(text):
    """The first line in bold on a line of its own: what a page says it is."""
    body = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    line = re.search(r"^\*\*(.+)\*\*$", body, re.M)
    # A link in it is relative to its own page, so only its words move to another.
    return re.sub(r"\[([^\]]+)\](?:\([^)]*\)|\[[^\]]*\])", r"\1", line[1]) if line else ""


def words(name):
    """A file or folder name as a reader sees it."""
    return re.sub(r"\S+", lambda w: w[0][:1].upper() + w[0][1:], re.sub(r"[-_]+", " ", name))


def called(folder):
    """What a folder is called: the title of its README without the emoji, or its own name."""
    readme = folder / "README.md"
    text = readme.read_text(encoding="utf-8") if readme.is_file() else ""
    title = NAMED.match(field(text, "title"))
    if not title:
        return words(folder.name)
    return words(title[2].lower() if title[2].isupper() else title[2])


# What a page's status can say: that it does not hold, or, for a decision, that it does.
UNSETTLED = ("draft", "deprecated", "archived", "proposed", "rejected", "superseded")
IN_FORCE = "accepted"


def cell(text):
    """Text as one table cell: on one line, with nothing that ends the cell or opens a tag."""
    text = " ".join(text.split())
    return re.sub(r"(?<!\\)\|", r"\\|", text).replace("<", "&lt;")


def covers(text):
    """What a page covers: its description up to the first detail, and any status."""
    said = DETAIL.split(field(text, "description"), maxsplit=1)[0] or lead(text).rstrip(".")
    status = field(text, "status").lower()
    if status in (*UNSETTLED, IN_FORCE):
        said = f"{status.capitalize()}: {said}" if said else status.capitalize()
    return cell(said)


def width(text):
    """How wide Prettier takes a cell to be."""
    return sum(
        0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1
        for c in text
    )


def table(rows, head=("Document", "Covers")):
    """The table of ROWS under HEAD, laid out as Prettier lays one out."""
    rows = [head, *rows]
    wide = [max(3, *(width(row[i]) for row in rows)) for i in (0, 1)]

    def line(row):
        cells = (c + " " * (w - width(c)) for c, w in zip(row, wide, strict=True))
        return f"| {' | '.join(cells)} |"

    rule = f"| {' | '.join(':' + '-' * (w - 1) for w in wide)} |"
    return "\n".join([line(rows[0]), rule, *map(line, rows[1:])])


def address(path, base):
    """The address of PATH in a link on a page in the folder BASE."""
    relative = pathlib.PurePath(os.path.relpath(path, base)).as_posix()
    return urllib.parse.quote(relative, safe="/&+,;=@!$'*~")


def link(page, base):
    """A page's name, linked from the folder BASE."""
    name = re.sub(r"([\\\[\]`*_])", r"\\\1", words(page.stem))
    return f"[{cell(name)}]({address(page, base)})"


def pages(folder):
    """The pages in a folder, by name, without its README."""
    found = [
        p
        for p in folder.glob("*.md")
        if p.is_file() and not p.is_symlink() and p.name.lower() != "readme.md"
    ]
    return sorted(found, key=lambda p: p.name.lower())


def block(base):
    """The block for the README in the folder BASE, and each page that says nothing of itself."""
    parts, silent = [], []

    def rows(folder):
        for page in pages(folder):
            said = covers(page.read_text(encoding="utf-8"))
            if not said:
                silent.append(page)
            yield link(page, base), said

    if pages(base):
        parts.append(table(rows(base)))
    folders = (p for p in base.rglob("*") if p.is_dir())
    for folder in sorted(folders, key=lambda p: p.as_posix().lower()):
        readme = folder / "README.md"
        if not pages(folder) and not readme.is_file():
            continue
        text = readme.read_text(encoding="utf-8") if readme.is_file() else ""
        emoji = NAMED.match(field(text, "title"))
        inside = [folder, *folder.parents][: len(folder.relative_to(base).parts)]
        name = " / ".join(called(each) for each in reversed(inside))
        parts.append(f"## {emoji[1] if emoji else '📁'} {name}")
        if readme.is_file():
            its = f"[{cell(called(folder))} index]({address(readme, base)})"
            parts.append(f"{lead(text)} {its}".strip())
        if pages(folder):
            parts.append(table(rows(folder)))
        parts.append("---")
    if parts and parts[-1] == "---":
        parts.pop()
    return "\n\n".join([START, *(parts or ["None yet."]), END]), silent


# The line that starts the links picked for a page. The block ends as the index does.
PICKED = "<!-- see also: picked from the pages, so write a link of your own above this block -->"
# What a reader is told of them, the same on every page.
TOLD = (
    "_Related pages, picked automatically. "
    "Up to four show at a time, and change every three months._"
)
# The line that says when a page's links were picked, and which of its turns they are.
TURN = "<!-- picked for {}, quarter {}: turn {} -->"
TURNED = re.compile(r"<!-- picked for (\d+), quarter (\d): turn (\d+) -->")
# How many links a See Also section shows. The ones a person wrote count, and always stay.
LINKS = 4
# How many characters of a link and what it covers fit on one line of a page on GitHub, on a
# computer's screen.
WIDE = 100
# How close a page must be to be picked: about where one of the two links the other, or they share
# many of the words few pages hold. Every page past it takes its turn.
CLOSE = 0.45
COMMON = set(
    "a all an and any are as at be been before by can do does for from get gets has have how if in "
    "into is it its may more must no not of on one only or other page read same see so than that "
    "the their them then there these they this to use used what when where which who why will "
    "with without you your".split()
)


def outline(text):
    """Each line of TEXT with whether it is Markdown to read: not code and not a comment."""
    fence, comment = "", False
    for line in text.split("\n"):
        mark = re.match(r"\s*(`{3,}|~{3,})", line)
        plain = not fence and not comment and not mark
        if mark and not comment:
            if not fence:
                fence = mark[1]
            elif mark[1].startswith(fence) and line.strip() == mark[1]:
                fence = ""
        elif not fence and (comment or re.match(r" {0,3}<!--", line)):
            comment, plain = "-->" not in line, False
        yield line, plain


def section(text):
    """Where the See Also section of a page starts and ends, by line, or None."""
    lines, start = list(outline(text)), None
    for n, (line, plain) in enumerate(lines):
        if plain and re.match(r"## (\S+ )?See Also\s*$", line):
            start = n
    if start is None:
        return None
    ends = (n for n in range(start + 1, len(lines)) if lines[n][1] and ends_section(lines[n][0]))
    return start, next(ends, len(lines))


def ends_section(line):
    return bool(re.match(r"(#{1,2} |-{3,}\s*$|<div)", line))


def without_picks(lines):
    """LINES without the block of picked links."""
    if PICKED not in lines:
        return lines
    start = lines.index(PICKED)
    if END not in lines[start:]:
        raise ValueError(f"a See Also block starts, but has no '{END}' after it")
    after = lines[lines.index(END, start) + 1 :]
    while after and not after[0].strip():
        after = after[1:]
    before = lines[:start]
    while before and not before[-1].strip():
        before = before[:-1]
    return [*before, "", *after]


def targets(text, defined, page):
    """The files the links in TEXT lead to, as often as each is linked."""
    text = "\n".join(line for line, plain in outline(text) if plain)
    found = re.findall(r"\]\(<?([^)\s>]+)>?\)", text)
    found += [defined[name] for name in re.findall(r"\]\[([^\]]+)\]", text) if name in defined]
    count = collections.Counter()
    for url in found:
        path = urllib.parse.unquote(url.split("#")[0])
        if path and "://" not in path:
            count[pathlib.Path(os.path.normpath(page.parent / path))] += 1
    return count


class Page(NamedTuple):
    """What a page gives to the choice of its See Also links."""

    text: str  # the page, with each line ending in LF
    words: dict  # each word of its name, keywords, description and headings, by weight
    links: dict  # the files its body links, by how often
    own: list  # the files a person linked under See Also
    shown: list  # the files the block links
    turn: tuple  # the year, the quarter and the turn they were picked for, or nothing
    written: int  # how many links a person wrote there, to anywhere
    offered: bool  # whether other pages may link it


def read_page(page, text):
    lines, place = text.split("\n"), section(text)
    defined = dict(re.findall(r"^\[([^\]]+)\]:\s*<?([^\s>]+)", text, re.M))
    start, end = place or (len(lines), len(lines))
    inside = lines[start:end]
    hand = "\n".join(without_picks(inside)) if place else ""
    block = inside[inside.index(PICKED) :] if PICKED in inside else [END]
    block = block[: block.index(END)]
    turn = next((tuple(map(int, m.groups())) for m in map(TURNED.fullmatch, block) if m), ())
    shown = list(targets("\n".join(block), {}, page))
    body = "\n".join(lines[:start] + lines[end:])
    weights = collections.Counter()
    headings = " ".join(x[3:] for x, plain in outline(body) if plain and x.startswith("## "))
    for said, weight in (
        (words(page.stem), 4),
        (field(text, "keywords"), 3),
        (field(text, "description"), 2),
        (headings, 1),
    ):
        for word in re.findall(r"[^\W_]{2,}", said.lower()):
            if word not in COMMON:
                weights[word[:-1] if len(word) > 4 and word.endswith("s") else word] += weight
    own = list(targets(hand, defined, page))
    count = sum(bool(plain and re.match(r"[-*+] ", x)) for x, plain in outline(hand))
    offered = field(text, "status").lower() not in UNSETTLED
    return Page(text, weights, targets(body, defined, page), own, shown, turn, count, offered)


def closest(found):
    """For each page of FOUND, the others from the closest, with how close each is.

    Links in either direction count most, less so to a page that most others link, and one a person
    wrote under the other's See Also counts too. After them come the words two pages share, and a
    word few pages hold counts for more."""
    holds = collections.Counter(word for page in found.values() for word in page.words)
    linked = collections.Counter(path for page in found.values() for path in page.links)
    vectors, order = {}, {}
    for path, page in found.items():
        vector = {
            word: (1 + math.log(weight)) * math.log(len(found) / holds[word])
            for word, weight in page.words.items()
        }
        size = math.sqrt(sum(x * x for x in vector.values())) or 1
        vectors[path] = {word: x / size for word, x in vector.items()}
    for path, page in found.items():
        scores = []
        for other, its in found.items():
            # An index is never picked: the line above the picks links the one that matters.
            if other == path or not its.offered or other.name.lower() == "readme.md":
                continue
            back = its.links[path] + (path in its.own)
            links = math.log1p(page.links[other]) + 0.7 * math.log1p(back)
            links /= math.sqrt(1 + 0.15 * linked[other])
            shared = sum(x * vectors[other].get(word, 0) for word, x in vectors[path].items())
            scores.append((round(links + 1.5 * shared, 6), other))
        order[path] = sorted(scores, key=lambda s: (-s[0], s[1].as_posix().lower()))
    return order


def chosen(page, near, day, by_hand):
    """The pages to pick, as many as fit beside the links a person wrote, and the turn they are.

    The close pages are dealt out in turn, so each turn shows some of the nearest and some of the
    farther, and each page has its turn before one comes round again. The next turn starts with a
    quarter of the year, or in a run BY_HAND. Until then the ones shown stay, and others only fill
    an empty place."""
    room = max(0, LINKS - page.written)
    there = [path for _, path in near if path not in page.own]
    near = [path for score, path in near if score >= CLOSE and path in there]
    if not room:
        return [], ()
    turns = math.ceil(len(near) / room) or 1
    quarter = (day.year, (day.month + 2) // 3)
    shown = [path for path in page.shown if path in there]
    kept, turn = [], page.turn or (*quarter, 0)
    if page.turn and page.turn[:2] == quarter and not by_hand:
        kept = shown[:room]
    elif page.turn:
        turn = (*quarter, turn[2] + 1)
    picks = kept or near[turn[2] % turns :: turns]
    # A turn can come out short, so the closest of the rest fill it.
    picks = picks + [path for path in near if path not in picks][: room - len(picks)]
    if page.turn and set(picks) == set(shown):
        return shown, page.turn  # nothing else to show, so the page stays as it is
    return picks if kept else sorted(picks, key=near.index), turn


def short(said, room):
    """SAID as a sentence, or as many of its whole words as fit in ROOM, and three dots."""
    if len(said) < room:
        return f"{said}."
    kept = said[: room - 2].rsplit(" ", 1)[0]
    if kept.count("`") % 2:  # never half of some code
        kept = kept[: kept.rindex("`")]
    return kept.rstrip(" ,;:-(") + "..."


def item(path, said, base):
    """One link of the list, short enough for one line on GitHub. In the file it is wrapped at 100
    columns, where no line can start another list."""
    said = short(said, WIDE - len(f"{words(path.stem)}: ")) if said else ""
    tokens = f"- {link(path, base)}{': ' + said if said else ''}"
    lead_in = f"- {link(path, base)}"
    lines, line = [], lead_in + (":" if said else "")
    for word in tokens[len(line) :].split():
        starts_block = re.match(r"([-+*]|\d+[.)]|#+|>.*)$", word)
        if len(line) + 1 + len(word) > 100 and not starts_block:
            lines.append(line)
            line = f"  {word}"
        else:
            line = f"{line} {word}"
    return "\n".join([*lines, line])


def footer(lines):
    """Where a page's footer starts: the last rule with a centered block under it, or None."""
    rules = (
        n
        for n in range(len(lines) - 1, 0, -1)
        if lines[n] == "---" and "\n".join(lines[n + 1 :]).lstrip().startswith("<div")
    )
    return next(rules, None)


def home(root):
    """The address of the repository in the folder ROOT on GitHub. On a computer it comes from the
    clone's origin, and is empty where that names no repository."""
    server = os.environ.get("SERVER_URL", "https://github.com")
    if os.environ.get("REPOSITORY"):
        return f"{server}/{os.environ['REPOSITORY']}"
    call = ["git", "-C", str(root), "remote", "get-url", "origin"]
    origin = subprocess.run(call, capture_output=True, text=True, check=False).stdout.strip()
    # Only the owner and the name are taken, so a token in the address goes nowhere.
    host = r"(?:https?://(?:[^/@]*@)?[^/]+/|(?:ssh://)?[^/@:]+@[^/:]+[:/])"
    named = re.fullmatch(host + r"([\w.-]+/[\w.-]+?)(?:\.git)?/?", origin)
    return f"{server}/{named[1]}" if named else ""


def ways_up(page, root, at):
    """The line that always links the repository's home, AT, and the nearest index above PAGE. The
    root README is that home, so it gets the index below it alone."""
    if page.parent == root:
        front = root / "docs" / "README.md"
        return [f"[{cell(called(front.parent))} index]({address(front, root)})", ""]
    above = page.parent if page.name != "README.md" else page.parent.parent
    while above != root and not (above / "README.md").is_file():
        above = above.parent
    ways = []
    if at:
        ways.append(f"[Repository home]({at})")
    if above != root:
        ways.append(f"[{cell(called(above))} index]({address(above / 'README.md', page.parent)})")
    return [" · ".join(ways), ""] if ways else []


def with_picks(text, up, picks, turn):
    """TEXT with UP, the line to the pages above, and PICKS, each a line of the list, in its See
    Also section, as the links of TURN."""
    lines, place = text.split("\n"), section(text)
    if place:
        start, end = place
        inside = without_picks(lines[start:end])
        after = lines[end:]
    elif up or picks:
        start = footer(lines)
        inside = ["## 🔗 See Also", ""]
        if start is None:
            lines = [*text.rstrip("\n").split("\n"), "", "---", ""]
            start, after = len(lines), [""]
        else:
            lines[start:start] = ["---", ""]
            start, after = start + 2, lines[start + 2 :]
    else:
        return text
    if not any(x.strip() for x in after):
        # The section ends the page, so one line break does.
        while not inside[-1].strip():
            inside = inside[:-1]
        inside, after = [*inside, ""], []
    if not up and not picks:
        return "\n".join([*lines[:start], *inside, *after])
    # Below the links a person wrote, and above the addresses those links name.
    named = (n for n, x in enumerate(inside) if re.match(r"\[[^\]]+\]:\s", x))
    cut = next(named, len(inside))
    before, below = inside[:cut], inside[cut:]
    while before and not before[-1].strip():
        before = before[:-1]
    below = below if any(x.strip() for x in below) else []
    told, shown = ([TOLD, ""], [*picks, ""]) if picks else ([], [])
    when = [TURN.format(*turn)] if picks else []
    block = ["", PICKED, *when, "", *told, *up, *shown, END, ""]
    return "\n".join([*lines[:start], *before, *block, *below, *after])


def related(root):
    """What the See Also section of each page should be. It writes nothing."""
    front, found, raw = root / "docs" / "README.md", {}, {}
    if not front.is_file() or START not in front.read_text(encoding="utf-8"):
        return Found([], {}, [])
    for page in [root / "README.md", *sorted((root / "docs").rglob("*.md"))]:
        if page.is_symlink() or not page.is_file():
            continue
        raw[page] = page.read_bytes().decode("utf-8")
        text = raw[page].replace("\r\n", "\n")
        # Whoever fills in a template would carry its links along.
        if field(text, "type") != "template":
            try:
                found[page] = read_page(page, text)
            except ValueError as error:
                raise ValueError(f"{page.relative_to(root).as_posix()}: {error}") from None
    at = home(root)
    # The event that started the run, which is none on a computer.
    fresh, by_hand = {}, os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    for page, near in closest(found).items():
        picks, turn = chosen(found[page], near, today(), by_hand)
        picks = [item(p, covers(found[p].text), page.parent) for p in picks]
        try:
            text = with_picks(found[page].text, ways_up(page, root, at), picks, turn)
        except ValueError as error:
            raise ValueError(f"{page.relative_to(root).as_posix()}: {error}") from None
        text = text.replace("\n", "\r\n") if "\r\n" in raw[page] else text
        if text != raw[page]:
            fresh[page.relative_to(root).as_posix()] = text
    return Found([p.relative_to(root).as_posix() for p in found], fresh, [])


class Found(NamedTuple):
    """What a job found."""

    held: list  # each file its part is in
    fresh: dict  # the whole text of each file where that part is out of date, or its broken links
    silent: list  # each page with nothing that says what it covers


def written(root):
    """What the index of the repository in the folder ROOT should be. It writes nothing."""
    held, fresh, silent = [], {}, []
    for readme in sorted((root / "docs").rglob("README.md")):
        if readme.is_symlink():
            continue
        path = readme.relative_to(root).as_posix()
        raw = readme.read_bytes().decode("utf-8")
        text = raw.replace("\r\n", "\n")
        if START not in text:
            continue
        if not BLOCK.search(text):
            raise ValueError(f"{path} has the line that starts the index, but not '{END}' after it")
        held.append(path)
        new, unsaid = block(readme.parent)
        silent += [p.relative_to(root).as_posix() for p in unsaid]
        text = BLOCK.sub(lambda _, new=new: new, text, count=1)
        text = text.replace("\n", "\r\n") if "\r\n" in raw else text
        if text != raw:
            fresh[path] = text
    return Found(held, fresh, sorted(set(silent)))


LICENSED = "<!-- license: written from the license file, so change that file and not this block -->"
# The licenses whose own text holds the owner's copyright line.
SIGNED = {"mit", "isc", "bsd-2-clause", "bsd-3-clause"}
# What each of GitHub's labels for a license means to a reader.
MAY = {
    "modifications": "change it",
    "distribution": "share it",
    "patent-use": "use its contributors' patents",
}
MUST = {
    "include-copyright": "keep the copyright and license notice in every copy",
    "include-copyright--source": "keep the copyright and license notice in every copy of its code",
    "document-changes": "say what you changed",
    "disclose-source": "publish the source of what you share",
    "network-use-disclose": "offer the source to anyone who uses it over a network",
    "same-license": "keep the same license on it",
    "same-license--file": "keep the same license on each file you change",
    "same-license--library": "keep the same license on your changes to it",
}
# Wraps text without breaking an address.
WHOLE = {"break_long_words": False, "break_on_hyphens": False}
SUMMARY = "This is a summary, not legal advice. Where the two differ, the license decides."


def series(items, word="and"):
    """ITEMS as one list in words, with a comma before the last where an item holds an 'and'."""
    if len(items) < 2:
        return "".join(items)
    long = len(items) > 2 and any(" and " in item for item in items)
    return f"{', '.join(items[:-1])}{',' if long else ''} {word} {items[-1]}"


def opened(text):
    return text[:1].upper() + text[1:]


def said_of(labels, known):
    """What LABELS mean, in the order of KNOWN. One GitHub adds later shows in its own words."""
    late = [label.replace("-", " ") for label in labels if label not in known]
    return [known[label] for label in known if label in labels] + late


def allowed(about):
    """The table of what the license ABOUT describes lets a reader do."""
    may, must, no = (about[key] for key in ("permissions", "conditions", "limitations"))
    how = [
        w for k, w in (("commercial-use", "commercially"), ("private-use", "privately")) if k in may
    ]
    use = [f"use it {series(how, 'or')}"] if how else []
    rest = [label for label in may if label not in ("commercial-use", "private-use")]
    known = {
        "warranty": "any warranty",
        "trademark-use": "any right to its trademarks",
        "patent-use": "any right to its patents",
    }
    without = opened(series(said_of([x for x in no if x != "liability"], known), "or"))
    held = "The author is not liable for what happens when you use it"
    rows = [
        ("**You may**", opened(series(use + said_of(rest, MAY)))),
        ("**You must**", opened(series(said_of(must, MUST)))),
        (
            "**Not included**",
            ". ".join(x for x in (without, held if "liability" in no else "") if x),
        ),
    ]
    return table([(name, cell(said)) for name, said in rows if said], ("For you", "In short"))


def unlicensed(repo, server, private):
    """What the section says where no file grants a license."""
    owner = repo.split("/")[0]
    view = "View this repository, and fork it on GitHub, as GitHub's Terms of Service allow"
    no = "Copy, change, share or sell any of it, or use it in other work, without permission"
    rows = [
        # Those terms cover a public repository alone.
        *([] if private else [("**You may**", view)]),
        ("**You may not**", no),
        ("**To ask**", f"Contact [@{owner}]({server}/{owner}) before you use any of it"),
    ]
    said = "No license is granted: all rights reserved."
    return f"{said}\n\n{table(rows, ('For you', 'In short'))}"


def license_at(root, repo, server, sha):
    """What the License section says of the license in ROOT, by the name GitHub gives it at SHA."""
    files = sorted(
        p
        for p in root.iterdir()
        if p.is_file() and re.match(r"(un)?licen[sc]e|copying", p.name, re.I)
    )
    if not files:
        return unlicensed(repo, server, api(f"repos/{repo}")["private"])
    found = api(f"repos/{repo}/license?ref={sha}", missing={}) if len(files) == 1 else {}
    key = (found.get("license") or {}).get("key", "other")
    if key == "other" or found["path"] != files[0].name:
        # Its terms are its own, so only the file can say what they are.
        links = series([f"[{p.name}](/{urllib.parse.quote(p.name)})" for p in files])
        said = f"This repository has its own license. Read {links} before you use any of it."
        return textwrap.fill(said, 100, **WHOLE)
    about = api(f"licenses/{key}")
    name = about["name"].removeprefix("The ")
    name += "" if "licen" in name.lower() else " license"
    said = f"Distributed under the [{name}](/{urllib.parse.quote(files[0].name)})."
    text = files[0].read_text(encoding="utf-8", errors="replace")
    owner = re.search(r"^\s*Copyright (?:\(c\)|©) ([^\[<\n]+?)\.?\s*$", text, re.M | re.I)
    line = f"Copyright © {owner[1]}. " if owner and key in SIGNED else ""
    opening = textwrap.fill(line + said, 100, **WHOLE)
    return f"{opening}\n\n{allowed(about)}\n\n{SUMMARY}"


def with_license(text, said):
    """TEXT, the root README, with SAID in its License section. A section without the block is a
    person's, and stays as it is. With no section, one goes above See Also or the footer."""
    block = f"{LICENSED}\n\n{said}\n\n{END}"
    lines = text.split("\n")
    if LICENSED in lines:
        start = lines.index(LICENSED)
        if END not in lines[start:]:
            raise ValueError(
                f"README.md has the line that starts the license, but no '{END}' after it"
            )
        return "\n".join([*lines[:start], block, *lines[lines.index(END, start) + 1 :]])
    if any(plain and re.match(r"## .*\blicen[sc]e\b", x, re.I) for x, plain in outline(text)):
        return text
    part = ["## 📜 License", "", block, ""]
    also = section(text)
    if also:
        return "\n".join([*lines[: also[0]], *part, "---", "", *lines[also[0] :]])
    foot = footer(lines)
    if foot is None:
        return "\n".join([*text.rstrip("\n").split("\n"), "", "---", "", *part])
    return "\n".join([*lines[:foot], "---", "", *part, *lines[foot:]])


def licensed(root):
    """What the License section of the root README should be. It writes nothing."""
    front, env = root / "README.md", os.environ
    if not front.is_file() or front.is_symlink():
        return Found([], {}, [])
    said = license_at(root, env["REPOSITORY"], env["SERVER_URL"], env["BASE_SHA"])
    raw = front.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    new = with_license(text, said)
    held = ["README.md"] if LICENSED in new else []
    new = new.replace("\n", "\r\n") if "\r\n" in raw else new
    return Found(held, {} if new == raw else {"README.md": new}, [])


NOTICE = (
    "<!-- status notice: written from the metadata above, so change that and not this block -->"
)
STATUS = {
    "draft": ("WARNING", "This page is a draft, and does not apply yet."),
    "deprecated": ("WARNING", "This page is deprecated: do not follow it any more."),
    "archived": ("NOTE", "This page is archived: it is kept as history, and may be out of date."),
    "proposed": ("NOTE", "This decision is proposed, and not in force yet."),
    "rejected": ("NOTE", "This decision was rejected, so it is not in force."),
}


def months_on(day, months):
    """DAY some MONTHS later, or the last day of that month where it is shorter."""
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    last = calendar.monthrange(year, month + 1)[1]
    return datetime.date(year, month + 1, min(day.day, last))


def notice(text, day):
    """What a reader of the page TEXT should know on DAY before the rest, as an alert, or none."""
    status, kind = field(text, "status").lower(), field(text, "type")
    # The author of a decision record writes why it was replaced or retired in the record itself.
    if status in STATUS and not (kind == "record" and status == "deprecated"):
        mark, said = STATUS[status]
        return f"> [!{mark}]\n> {said}"
    try:
        checked = datetime.date.fromisoformat(field(text, "verified"))
    except ValueError:
        return ""
    if kind != "record" or months_on(checked, 3) >= day:
        return ""
    when = f"{checked.day} {checked:%B %Y}"
    return (
        f"> [!WARNING]\n> These claims were last checked on {when}, over three months ago.\n"
        "> Check them again before you rely on one."
    )


def noticed(lines):
    """The line where the notice of a page starts, or None. An example of one in code is not one."""
    read = outline("\n".join("" if line == NOTICE else line for line in lines))
    found = (n for n, (_, plain) in enumerate(read) if plain and lines[n] == NOTICE)
    return next(found, None)


def with_notice(text, said):
    """TEXT with the notice SAID under its title, or with none."""
    lines = text.split("\n")
    start = noticed(lines)
    if start is not None:
        if END not in lines[start:]:
            raise ValueError(f"a status notice starts, but has no '{END}' after it")
        after = lines[lines.index(END, start) + 1 :]
        while after and not after[0].strip():
            after = after[1:]
        lines = [*lines[:start], *after]
    if not said:
        return "\n".join(lines)
    plain = [plain for _, plain in outline("\n".join(lines))]
    title = next((n for n, x in enumerate(lines) if plain[n] and x.startswith("# ")), None)
    if title is None:
        raise ValueError("it has no title for a status notice to go under")
    place = title + 1
    above = next((x for x in reversed(lines[:title]) if x.strip()), "")
    if above.startswith("<div") and "</div>" in lines[title:]:
        # Below the centered header, since GitHub draws no alert inside one.
        place = lines.index("</div>", title) + 1
    after = lines[place:]
    while after and not after[0].strip():
        after = after[1:]
    return "\n".join([*lines[:place], "", NOTICE, "", said, "", END, "", *after])


def statuses(root):
    """The notice each page of docs/ should open with. It writes nothing."""
    held, fresh = [], {}
    for page in sorted((root / "docs").rglob("*.md")):
        if page.is_symlink():
            continue
        path = page.relative_to(root).as_posix()
        raw = page.read_bytes().decode("utf-8")
        text = raw.replace("\r\n", "\n")
        # The metadata of a template is for whoever fills it in.
        if field(text, "type") == "template":
            continue
        said = notice(text, today())
        if not said and noticed(text.split("\n")) is None:
            continue
        held.append(path)
        try:
            new = with_notice(text, said)
        except ValueError as error:
            raise ValueError(f"{path}: {error}") from None
        if new != text:
            fresh[path] = new.replace("\n", "\r\n") if "\r\n" in raw else new
    return Found(held, fresh, [])


def linked(text, server, owner):
    """Each link of TEXT to a repository of OWNER, with its line, as the address stands."""
    start = re.compile(rf"{re.escape(server)}/{re.escape(owner)}/([^\s<>\"'`\]|]+)(<?)", re.I)
    for number, (line, plain) in enumerate(outline(text), 1):
        # Code shows an address, and does not link it.
        for found in start.finditer(re.sub(r"`[^`]*`", "", line) if plain else ""):
            address = found[1]
            while address.count(")") > address.count("("):
                address = address[: address.rindex(")")]
            if not found[2]:  # one that goes on with a placeholder is an example
                yield number, address.rstrip(".,;:!?*_")


def anchors(text):
    """The addresses inside a page: one for each heading, as GitHub makes it, and each name set."""
    count, found = (
        collections.Counter(),
        set(re.findall(r"<[^>]*?\b(?:id|name)=\"([^\"]+)\"", text)),
    )
    for line, plain in outline(text):
        heading = re.match(r" {0,3}#{1,6}\s+(.+?)\s*#*\s*$", line) if plain else None
        if not heading:
            continue
        said = re.sub(r"!?\[([^\]]*)\](?:\([^)]*\)|\[[^\]]*\])", r"\1", heading[1]).lower()
        kinds = ((c, unicodedata.category(c)) for c in said)
        kept = (c for c, kind in kinds if c in "- " or kind[0] in "LM" or kind in ("Nd", "Pc"))
        name = "".join(kept).replace(" ", "-")
        found.add(f"{name}-{count[name]}" if count[name] else name)
        count[name] += 1
    return found


class Repositories:
    """What the owner's repositories hold, asked of GitHub once for each."""

    def __init__(self, repo):
        self.repo, self.owner, self.known = repo, repo.split("/")[0], {}

    def ask(self, path):
        if path not in self.known:
            self.known[path] = api(path, missing={})
        return self.known[path]

    def wrong(self, address):
        """Why ADDRESS, the part after the owner, leads nowhere, or an empty string."""
        why = self.lost(address)
        name, kind, ref, rest = [*address.split("/", 3), "", "", ""][:4]
        repo = f"repos/{self.owner}/{name}"
        # A page can be on the default branch and wait there for the promotion that brings it on.
        if not why or kind not in ("blob", "tree") or not rest or not self.ask(repo):
            return why
        first = self.ask(repo).get("default_branch") or ""
        there = f"{name}/{kind}/{urllib.parse.quote(first, safe='')}/{rest}"
        if not first or there == address or self.lost(there):
            return why
        if not self.ask(f"{repo}/branches/{ref}"):  # a tag or a commit never gets it
            return why
        waits = code(urllib.parse.unquote(ref))
        return f"it is on {code(first)}, and waits for the promotion that brings it to {waits}"

    def lost(self, address):
        """Why ADDRESS leads nowhere where it stands, or an empty string."""
        address, _, anchor = address.partition("#")
        name, kind, ref, path = [*address.partition("?")[0].split("/", 3), "", "", ""][:4]
        repo = f"repos/{self.owner}/{name.removesuffix('.git')}"
        if not name:
            return ""
        if not self.ask(repo):
            # From a private repository, the run's token cannot tell one it may not read from none.
            private = self.ask(f"repos/{self.repo}").get("private")
            return "" if private else "no public repository has that name"
        if kind not in ("blob", "tree") or not ref:
            return ""
        tree = self.ask(f"{repo}/git/trees/{ref}?recursive=1")
        if not tree:
            return f"it has no long-lived branch, tag or commit {urllib.parse.unquote(ref)}"
        path = urllib.parse.unquote(path).strip("/")
        held = {item["path"]: item for item in tree["tree"]}
        if path and path not in held:
            # GitHub cuts a very long list short, and then one path is asked for alone.
            asked = f"{repo}/contents/{urllib.parse.quote(path)}?ref={ref}"
            if tree.get("truncated") and self.ask(asked):
                return ""
            namesakes = [other for other in held if other.split("/")[-1] == path.split("/")[-1]]
            hint = f", but {code(namesakes[0])} has its name" if len(namesakes) == 1 else ""
            return f"nothing is at that path{hint}"
        # One to a line of a file, such as L10-L20, names no heading.
        lines = re.fullmatch(r"L\d+(C\d+)?(-L\d+(C\d+)?)?", anchor)
        if not anchor or lines or not path.lower().endswith(".md") or path not in held:
            return ""
        page = self.ask(f"{repo}/git/blobs/{held[path]['sha']}")
        text = base64.b64decode(page["content"]).decode("utf-8", "replace").replace("\r\n", "\n")
        wanted, there = urllib.parse.unquote(anchor).lower(), {n.lower() for n in anchors(text)}
        if wanted in there:
            return ""
        close = difflib.get_close_matches(wanted, sorted(there), 1)
        hint = f"; the closest is {code('#' + close[0])}" if close else ""
        return f"the page is there, but not that heading{hint}"


def followed(root):
    """The links of each page to the owner's repositories that lead nowhere."""
    env, held, fresh = os.environ, [], {}
    there = Repositories(env["REPOSITORY"])
    for path in tracked(root):
        text = (root / path).read_bytes().decode("utf-8").replace("\r\n", "\n")
        links = list(linked(text, env["SERVER_URL"], there.owner))
        if links:
            held.append(path.as_posix())
        wrong = [(line, link, why) for line, link in links if (why := there.wrong(link))]
        if wrong:
            fresh[path.as_posix()] = wrong
    return Found(held, fresh, [])


def tracked(root):
    """The Markdown files Git tracks."""
    args = ["git", "ls-files", "-z", "--", "*.md"]
    r = subprocess.run(args, cwd=root, capture_output=True, check=False)
    if r.returncode:
        raise ValueError(f"git ls-files: {r.stderr.decode('utf-8', 'replace').strip()}")
    paths = [pathlib.PurePosixPath(p) for p in r.stdout.decode("utf-8").split("\0") if p]
    return [p for p in paths if (root / p).is_file() and not (root / p).is_symlink()]


class Job(NamedTuple):
    """What one job keeps, and the words it offers a change with. With no branch, it reports."""

    name: str  # as its check shows it
    find: Callable  # what reads the pages
    issue: str  # the title of the one issue it keeps
    none: str  # why there is nothing for it here
    fine: str  # what its files match, once they do
    stale: str  # what happened, for the issue, the commit and the pull request
    why: str  # what brings it about, for the issue
    cost: str  # what it does to a reader until it is mended, for the issue
    branch: str = ""
    subject: str = ""  # the commit's title, after its emoji
    emoji: str = ""  # one for each title: the first that no recent commit's title holds
    bullet: str = ""  # what the commit does, before the names of the files
    left: str = ""
    passed: str = ""  # what was checked
    doubt: str = ""  # what was not
    risk: str = ""


JOBS = {
    "documentation-index": Job(
        name="Documentation index",
        find=written,
        branch="docs/documentation-index",
        issue="📚 The index in `docs/` does not match its pages",
        subject="docs(index): {} bring the documentation index up to date",
        emoji="📇📑🔖📚📖📋📜📃📄📒📓",
        none="No README under docs/ holds the lines the index goes between.",
        fine="The index matches the pages",
        stale="Pages under `docs/` changed, and the documentation index does not show it yet.",
        why="A page was added, removed or renamed, or its title or its `description:` changed, "
        "since the index was last written. The index takes each row from its page.",
        cost="A reader who starts from the index misses a page it does not list, follows a row to "
        "a page that is gone, or reads a description that no longer holds.",
        bullet="`docs(index)`: writes the index again in",
        left="the pages themselves. To change a row, change the page it comes from.",
        passed="the index matches the pages",
        doubt="whether each description still says what its page covers.",
        risk="A wrong or empty row is the sign of a problem, and comes from its page.",
    ),
    "related-links": Job(
        name="Related links",
        find=related,
        branch="docs/related-links",
        issue="📚 See Also links are out of date",
        subject="docs(see-also): {} bring the related links up to date",
        emoji="🔗🧷🧲🪢🧵🪡🕸🧩🗺🚏🪃",
        none="docs/README.md does not hold the lines the index goes between, so no page is linked.",
        fine="The See Also links match the pages",
        stale="Some See Also links are due to change, or no longer match the pages.",
        why="Each page shows up to four related pages at a time, and the rest take turns. The next "
        "turn comes with each quarter of the year, or at once in a run a person starts. Between "
        "turns, a link changes when its page is gone, no longer holds or describes itself in other "
        "words, and a page added since fills an empty place.",
        cost="Until then, readers keep seeing the links picked before, so the other related pages "
        "stay harder to find, and a link may lead to a page that is gone.",
        bullet="`docs(see-also)`: picks the related links again in",
        left="every link a person wrote. To choose one, write it above the picked ones.",
        passed="each link picked leads to a page close to its own",
        doubt="whether each link helps the page's reader.",
        risk="A link that does not help is the sign of a problem. One you write takes its place.",
    ),
    "license-section": Job(
        name="License section",
        find=licensed,
        branch="docs/license-section",
        issue="📚 The License section in `README.md` does not match the license",
        subject="docs(license): {} bring the License section up to date",
        emoji="⚖📜🖋🪪🔏📝🧾🗞🏛🪧🗃",
        none="A person keeps the License section of README.md, or there is no README.md.",
        fine="The License section matches the license",
        stale="The license changed, and the License section of `README.md` does not show it yet.",
        why="A license was added, removed or replaced at the root, or the section was edited by "
        "hand between its two marker lines.",
        cost="A reader may take from the README that they may do what the license does not allow, "
        "or may not do what it does.",
        bullet="`docs(license)`: writes the License section again in",
        left="the license itself, and the rest of the README.",
        passed="the section matches the license at the root, as GitHub names it",
        doubt="whether the license at the root is the one the owner wants.",
        risk="A section that names the wrong license is the sign of a problem.",
    ),
    "status-notices": Job(
        name="Status notices",
        find=statuses,
        branch="docs/status-notices",
        issue="📚 Status notices in `docs/` do not match their pages",
        subject="docs(status): {} bring the status notices up to date",
        emoji="🚥🪧📢⏳🕰📅🔔🚩🏁📆🧭",
        none="No page under docs/ needs a notice of where it stands.",
        fine="The status notices match the pages",
        stale="Some pages under `docs/` changed where they stand, and do not show it yet.",
        why="A page's `status:` changed, or a report's `verified:` date passed three months, and "
        "GitHub does not show either.",
        cost="A reader may follow a page that is a draft, retired or long unchecked, and not know "
        "it, or be warned off one that holds again.",
        bullet="`docs(status)`: writes the notice under the title again in",
        left="the rest of each page. To drop a notice, change the metadata it comes from.",
        passed="each notice matches the metadata of its page",
        doubt="whether the claims a notice calls old still hold.",
        risk="A notice on a page that holds is the sign of a problem, and comes from its metadata.",
    ),
    "repository-links": Job(
        name="Repository links",
        find=followed,
        issue="📚 Broken links to other repositories need a new target",
        none="No page links to a repository of this one's owner.",
        fine="Every link to another repository leads somewhere",
        stale="What each link leads to was moved, renamed or removed, or is not on that branch "
        "yet. The table says which.",
        why="Each run follows every link from a page here to a repository of the same owner, down "
        "to the heading. A page there can change without a run here, so a link breaks unseen.",
        cost="A reader who follows one meets a page that is not there, or lands at the top of a "
        "long page with nothing to say which part was meant.",
    ),
}
BOT = "github-actions[bot]"
# The label the Documentation Report form sets, and its fields an issue here answers, by their
# headings. The rest ask what only a person can answer.
# The form's own label, then what triage would add: nobody has to sort out this issue first.
READY = "status: ready"
REPORT_LABELS = ("type: documentation", "priority: low", READY)
REPORT_TYPE = "Documentation"
# The owner's issue fields this issue answers, beside the commit it was found in.
REPORT_FIELDS = {"Priority": "Low", "Effort": "Low"}
FIELDS = """query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    issueFields(first: 25) {
      nodes {
        ... on IssueFieldSingleSelect { fullDatabaseId name options { name } }
        ... on IssueFieldText { fullDatabaseId name }
      }
    }
  }
}"""
WHERE = "📍 Where Is It?"
VERSION = "🔖 Which Version Of The Docs?"
KIND = "🏷️ What's Wrong With It?"
PROBLEM = "📝 What's The Problem?"
COST = "⏳ What Did It Cost You?"
FIX = "✏️ What Should It Say?"
MORE = "💬 Anything Else?"
GUIDE = "https://github.com/tannergolden/.github/blob/HEAD/docs/operations/Documentation-Upkeep.md"
# How much of a change an issue shows. GitHub takes 65,536 characters of text in one.
SHOWN = 20_000
BOT_EMAIL = "41898282+github-actions[bot]@users.noreply.github.com"


class CallFailed(Exception):
    """A call to GitHub that failed, with what it answered."""


def escaped(message):
    """MESSAGE as a workflow command takes it: GitHub reads %, CR and LF in one as escapes."""
    return message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def code(value):
    """Text as inline code: one line, fenced by more backticks than it holds."""
    value = " ".join(str(value).split()) or " "
    fence = "`" * (max((len(r) for r in re.findall(r"`+", value)), default=0) + 1)
    pad = " " if value[0] == "`" or value[-1] == "`" else ""
    return f"{fence}{pad}{value}{pad}{fence}"


def listed(paths):
    """PATHS as a list, the first ten by name."""
    lines = [f"- {code(path)}" for path in paths[:10]]
    if len(paths) > 10:
        lines.append(f"- …and {len(paths) - 10} more")
    return "\n".join(lines)


def report(answers):
    """An issue's text as the Documentation Report form lays it out: ANSWERS by their headings,
    without those left empty."""
    return "\n\n".join(f"### {field}\n\n{said}" for field, said in answers.items() if said) + "\n"


def changes(fresh):
    """How many lines each file of FRESH gains and loses, by its path, and the lines themselves, up
    to SHOWN characters of them."""
    counts, shown, size, more = {}, [], 0, 0
    for path, text in fresh.items():
        file = pathlib.Path(path)
        old = file.read_bytes().decode("utf-8").splitlines() if file.is_file() else []
        lines = list(difflib.unified_diff(old, text.splitlines(), path, path, lineterm="", n=1))
        counts[path] = tuple(sum(line[0] == sign for line in lines[2:]) for sign in "+-")
        size += sum(len(line) + 1 for line in lines)
        if size > SHOWN:
            more += 1
        else:
            shown += lines
    fence = "`" * (max((len(r) for r in re.findall(r"`+", "\n".join(shown))), default=0) + 3)
    said = [f"{fence}diff", *shown, fence] if shown else []
    if more:
        files = "The one file" if more == 1 else f"The {more} files"
        said += ["", f"{files} left out here would make this too long. The branch holds them all."]
    return counts, "\n".join(said)


def folded(title, text):
    """TEXT behind a line that says TITLE, for a reader to open."""
    return f"<details>\n<summary>{title}</summary>\n\n{text}\n\n</details>"


def summary(job, icon, outcome, lead, index=None):
    lines = [f"### {icon} {job.name}: {outcome}", "", lead]
    for heading, paths in (
        ("Written again", list(index.fresh) if index else []),
        ("Pages with no description", index.silent if index else []),
    ):
        if paths:
            lines += ["", f"#### {heading} ({len(paths)})", "", listed(paths)]
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as file:
            file.write("\n".join(lines) + "\n")


def api(path, method="GET", body=None, missing=None, pages=False):
    """GitHub's answer to a call. MISSING, when given, is the answer to a 404 in place of an
    error, and PAGES reads every page of a list."""
    args = ["gh", "api", "-X", method, path]
    if pages:
        args += ["--paginate", "--slurp"]
    if body is not None:
        args += ["--input", "-"]
    sent = json.dumps(body) if body is not None else None
    r = subprocess.run(args, capture_output=True, text=True, input=sent, check=False)
    if r.returncode:
        if missing is not None and "(HTTP 404)" in r.stderr:
            return missing
        said = r.stderr.strip() or f"exit code {r.returncode}"
        raise CallFailed(f"{method} {path}: {said}")
    if not r.stdout.strip():
        return {}
    answer = json.loads(r.stdout)
    return [item for page in answer for item in page] if pages else answer


def description(job, paths, sha, base, number):
    """The pull request's description, in the template's sections."""
    names = ", ".join(code(p) for p in paths[:10])
    names += f" and {len(paths) - 10} more" if len(paths) > 10 else ""
    footers = [f"Closes: #{number}"] if number else []
    linked = f"The open issue #{number} says so too." if number else "None."
    return "\n".join(
        [
            "## 📝 Summary",
            "",
            f"{job.stale} The Documentation Upkeep workflow read every page again. One commit:",
            "",
            f"- {job.bullet} {names}. Everything else stays as it was. Start here.",
            "",
            f"Left out: {job.left}",
            "",
            "The Documentation Upkeep workflow wrote this change and this description.",
            "",
            "## 🔗 Linked Work",
            "",
            linked,
            "",
            "## ✅ Validation",
            "",
            f"- Pass on `{sha}`: {job.name}, {job.passed} at `{base[:12]}`",
            "",
            f"Not verified: {job.doubt}",
            "",
            "## 💥 Risk & Rollback",
            "",
            "- Reaches readers of these pages as soon as it merges.",
            f"- {job.risk}",
            "- No step after it merges.",
            "- A revert undoes it, until the workflow's next run writes it again.",
            "",
            "## 🧾 Footers",
            "",
            *footers,
            f"Signed-off-by: {BOT} <{BOT_EMAIL}>",
        ]
    )


class Offer:
    """The branch and the issue that offer what JOB wrote for review."""

    def __init__(self, job, environ):
        self.job = job
        self.repo = environ["REPOSITORY"]
        self.server = environ["SERVER_URL"]
        self.base = environ["BASE_SHA"]
        self.path = f"repos/{self.repo}"
        about = api(self.path)
        self.default = about["default_branch"]
        self.has_issues = about.get("has_issues") is not False
        owner = about.get("owner") or {}
        # An organization cannot be assigned an issue.
        self.assignees = [owner["login"]] if owner.get("type") == "User" else []

    def numbered(self, kind, number):
        return f"[#{number}]({self.server}/{self.repo}/{kind}/{number})"

    def pull(self):
        """The number of the open pull request from the branch, or None."""
        head = urllib.parse.quote(f"{self.repo.split('/')[0]}:{self.job.branch}", safe="")
        found = api(f"{self.path}/pulls?state=open&head={head}&per_page=100")
        return found[0]["number"] if found else None

    def tip(self):
        """The commit the branch points to, or None when there is no branch."""
        ref = api(f"{self.path}/git/ref/heads/{self.job.branch}", missing={})
        return api(f"{self.path}/git/commits/{ref['object']['sha']}") if ref else None

    def issue(self):
        """The issue this workflow keeps, open or closed: the newest of the bot's with its title."""
        creator = urllib.parse.quote(BOT, safe="")
        found = api(f"{self.path}/issues?state=all&creator={creator}&per_page=100", pages=True)
        mine = (i for i in found if i["title"] == self.job.issue and "pull_request" not in i)
        return max(mine, key=lambda i: i["number"], default=None)

    def title(self):
        recent = api(f"{self.path}/commits?sha={self.base}&per_page=100")
        titles = [c["commit"]["message"].split("\n")[0] for c in recent]
        # With every one in use, the one no title has held for the longest.
        age = {
            e: next((n for n, t in enumerate(titles) if e in t), len(titles))
            for e in self.job.emoji
        }
        emoji = max(self.job.emoji, key=lambda e: age[e])
        return self.job.subject.format(emoji)

    def branch(self, fresh, tip):
        """Puts FRESH on the branch, in one commit on the base, and returns the commit's ID and
        title. A branch that holds the same already stays as it is."""
        files = [
            {"path": path, "mode": "100644", "type": "blob", "content": text}
            for path, text in fresh.items()
        ]
        under = api(f"{self.path}/git/commits/{self.base}")["tree"]["sha"]
        tree = api(f"{self.path}/git/trees", "POST", {"base_tree": under, "tree": files})["sha"]
        if tip and tip["tree"]["sha"] == tree and [p["sha"] for p in tip["parents"]] == [self.base]:
            return tip["sha"], tip["message"].split("\n")[0]
        title = self.title()
        message = (
            f"{title}\n\n{textwrap.fill(self.job.stale.replace('`', ''), 80)}\n\n"
            f"Signed-off-by: {BOT} <{BOT_EMAIL}>"
        )
        # With no author named, GitHub signs the commit as the bot, so it shows as Verified.
        sha = api(
            f"{self.path}/git/commits",
            "POST",
            {"message": message, "tree": tree, "parents": [self.base]},
        )["sha"]
        if tip:
            body = {"sha": sha, "force": True}
            api(f"{self.path}/git/refs/heads/{self.job.branch}", "PATCH", body)
        else:
            api(
                f"{self.path}/git/refs",
                "POST",
                {"ref": f"refs/heads/{self.job.branch}", "sha": sha},
            )
        return sha, title

    def compare(self, fresh, sha, title, number):
        """The address that opens the pull request, filled in."""
        body = description(self.job, list(fresh), sha, self.base, number)
        query = urllib.parse.urlencode(
            {"quick_pull": "1", "title": title, "body": body}, quote_via=urllib.parse.quote
        )
        base = urllib.parse.quote(self.default, safe="/")
        return f"{self.server}/{self.repo}/compare/{base}...{self.job.branch}?{query}"

    def source(self, path, line=None):
        """A link to the file PATH as the run read it, at LINE."""
        at = f"{self.server}/{self.repo}/blob/{self.base}/{urllib.parse.quote(path)}"
        return f"[{code(path)}]({at}{f'?plain=1#L{line}' if line else ''})"

    def read(self):
        """What the run read, on which day, with a link to it."""
        day, run = today(), os.environ.get("GITHUB_RUN_ID", "")
        at = f"[`{self.base[:12]}`]({self.server}/{self.repo}/commit/{self.base})"
        by = f", in [this run]({self.server}/{self.repo}/actions/runs/{run})" if run else ""
        return f"{code(self.default)} at {at}, read on {day.day} {day:%B %Y}{by}."

    def labels(self):
        """The labels of an open issue. GitHub makes a label it is given and lacks, so a label that
        is missing here is left off."""
        path = f"{self.path}/labels/"
        return [n for n in REPORT_LABELS if api(path + urllib.parse.quote(n, safe=""), missing={})]

    def reopened(self, issue):
        """What opens ISSUE again: its state, and its labels with the status it closed with gone."""
        if issue["state"] == "open":
            return {"state": "open"}
        kept = [
            name for label in issue["labels"] if not (name := label["name"]).startswith("status:")
        ]
        return {"state": "open", "labels": list(dict.fromkeys(kept + self.labels()))}

    def opened(self, body):
        """The issue, opened with BODY, its labels and the person who owns the repository."""
        given = {"title": self.job.issue, "body": body, "labels": self.labels()}
        return api(f"{self.path}/issues", "POST", {**given, "assignees": self.assignees})

    def sort(self, issue):
        """Gives ISSUE the form's type, and a value for each field its owner has. A form can set the
        type alone. What the issue holds already may be a person's choice, so it stays, except the
        commit, which moves with the text. The fields are optional, so one left empty is no
        warning. No failed call here fails the job."""
        number = issue["number"]
        path = f"{self.path}/issues/{number}"
        held = {value.get("issue_field_name") for value in issue.get("issue_field_values") or []}
        try:
            types = {t["name"] for t in api(f"{self.path}/issue-types", missing=[])}
            if REPORT_TYPE in types and not issue.get("type"):
                api(path, "PATCH", {"type": REPORT_TYPE})
        except (CallFailed, LookupError, TypeError) as error:
            message = f"#{number} has no type, since GitHub did not take it: {error}"
            print(f"::warning title={self.job.name}::{escaped(message)}")
        try:
            owner, name = self.repo.split("/")
            asked = {"query": FIELDS, "variables": {"owner": owner, "name": name}}
            found = api("graphql", "POST", asked)["data"]["repository"]["issueFields"] or {}
            wanted = {name: value for name, value in REPORT_FIELDS.items() if name not in held}
            wanted["Found"] = f"{self.default} at {self.base[:12]}"
            values = [
                {"field_id": int(field["fullDatabaseId"]), "value": value}
                for field in found.get("nodes") or []
                if field
                and (value := wanted.get(field.get("name")))
                and ("options" not in field or value in {o["name"] for o in field["options"]})
            ]
            # An empty list would clear every value the issue has.
            if values:
                api(f"{path}/issue-field-values", "POST", {"issue_field_values": values})
        except (CallFailed, LookupError, TypeError, ValueError) as error:
            print(
                f"#{number}: its optional fields stay as they are ({' '.join(str(error).split())})."
            )

    def said(self, index, url):
        """The issue's text."""
        counts, lines = changes(index.fresh)
        rows = [
            f"| {self.source(path)} | {gains} | {losses} |"
            for path, (gains, losses) in list(counts.items())[:50]
        ]
        if len(counts) > 50:
            rows.append(f"| …and {len(counts) - 50} more | | |")
        gains, losses = (sum(n) for n in zip(*counts.values(), strict=True))
        files = "1 file" if len(counts) == 1 else f"{len(counts)} files"
        more = [
            f"- **Left alone:** {self.job.left}",
            "- **If nobody opens the pull request:** the next run that does this work writes the "
            "change again from the latest commit, or closes this issue if nothing is out of date.",
            f"- **How it works:** [Documentation Upkeep]({GUIDE}) covers each job and warning.",
        ]
        if index.silent:
            more += [
                "",
                "These pages have no `description:`, so their rows say nothing. Add one to each:",
                "",
                listed(index.silent),
            ]
        return report(
            {
                WHERE: "| File | Lines added | Lines removed |\n| :-- | --: | --: |\n"
                + "\n".join(rows),
                VERSION: self.read(),
                KIND: "It's out of date",
                PROBLEM: f"{self.job.stale} It takes {gains} added and {losses} removed lines in "
                f"{files} to put right.\n\n{self.job.why}",
                COST: self.job.cost,
                FIX: "The Documentation Upkeep workflow has written the change already, on the "
                f"branch `{self.job.branch}`:\n\n"
                f"1. **[Open the pull request]({url})**, then select **Create pull request**. Its "
                "title and description are filled in, and its checks start at once.\n"
                f"2. **Look it over.** The checks cannot tell {self.job.doubt}\n"
                "3. **Merge it** once its checks pass. The merge closes this issue.\n\n"
                + folded("Each line that changes", lines),
                MORE: "\n".join(more),
            }
        )

    def settle(self, index):
        """With the index up to date, closes the issue and removes a branch nobody needs."""
        issue = self.issue() if self.has_issues else None
        if issue and issue["state"] == "open":
            path = f"{self.path}/issues/{issue['number']}"
            kept = [label["name"] for label in issue["labels"] if label["name"] != READY]
            given = {"state": "closed", "state_reason": "completed", "labels": kept}
            api(path, "PATCH", given)
        tip = self.tip() if self.job.branch else None
        if tip and is_ours(tip) and not self.pull():
            api(f"{self.path}/git/refs/heads/{self.job.branch}", "DELETE", missing={})
        count = len(index.held)
        what = f"{count} file{'' if count == 1 else 's'}"
        closed = " Its issue is closed." if issue and issue["state"] == "open" else ""
        print(f"{self.job.fine}.")
        summary(self.job, "✅", "up to date", f"{self.job.fine}, in {what}.{closed}", index)

    def make(self, index):
        number = self.pull()
        if number:
            print(f"#{number} is open already, so this run changes nothing.")
            lead = (
                f"{self.numbered('pull', number)} brings this up to date. It is open, so this "
                "run leaves it as it is. The run after it merges writes any later change."
            )
            summary(self.job, "⏸️", "waiting for its pull request", lead, index)
            return
        tip = self.tip()
        if tip and not is_ours(tip):
            message = (
                f"The branch {self.job.branch} ends in a commit this workflow did not make, so it "
                "stays as it is. Merge or delete it, and the next run goes on."
            )
            print(f"::warning title={self.job.name}::{escaped(message)}")
            summary(
                self.job,
                "⚠️",
                "branch in use",
                message.replace(self.job.branch, code(self.job.branch)),
                index,
            )
            return
        sha, title = self.branch(index.fresh, tip)
        if not self.has_issues:
            url = self.compare(index.fresh, sha, title, None)
            message = (
                "This repository has issues turned off, so only the run summary holds the link "
                "that opens the pull request."
            )
            print(f"::warning title={self.job.name}::{message}")
            summary(
                self.job,
                "⚠️",
                "out of date",
                f"{message}\n\n**[Open the pull request]({url})**",
                index,
            )
            return
        issue = self.issue()
        if not issue:
            # The link names the issue, so the issue comes first and its text right after.
            issue = self.opened("Being written.")
        number = issue["number"]
        body = self.said(index, self.compare(index.fresh, sha, title, number))
        api(f"{self.path}/issues/{number}", "PATCH", {**self.reopened(issue), "body": body})
        self.sort(issue)
        print(f"#{number} holds the link that opens the pull request.")
        lead = f"{self.numbered('issues', number)} holds the link that opens the pull request."
        summary(self.job, "📬", "out of date", lead, index)

    def report(self, found):
        """Keeps the issue that lists what a person has to mend."""
        count = sum(len(links) for links in found.fresh.values())
        start = f"{self.server}/{self.repo.split('/')[0]}"
        rows = [
            (f"{self.source(page, line)}, line {line}", code(f"{start}/{link}"), why)
            for page, links in found.fresh.items()
            for line, link, why in links
        ]
        lines = [
            "| "
            + " | ".join(cell.replace("|", "\\|") for cell in (at, to, why[0].upper() + why[1:]))
            + " |"
            for at, to, why in rows
        ]
        more = [f"| …and {count - 60} more | | |"] if count > 60 else []
        head = ["| Page | The link | What is wrong |", "| :-- | :-- | :-- |"]
        links = "\n".join(head + lines[:60] + more)
        issue = None
        what = f"{count} link{'' if count == 1 else 's'}"
        leads = "leads" if count == 1 else "lead"
        pages = "1 page" if len(found.fresh) == 1 else f"{len(found.fresh)} pages"
        body = report(
            {
                WHERE: links,
                VERSION: self.read(),
                KIND: "A link or example is broken",
                PROBLEM: f"{what} on {pages} {leads} nowhere. {self.job.stale}\n\n{self.job.why}",
                COST: self.job.cost,
                FIX: "Mend each link in the table, in one pull request that says `Closes: #` with "
                "this issue's number:\n\n"
                "- **The path is gone:** find where the page went, and point the link there. "
                "The table names the file where just one other has the same name.\n"
                "- **The heading is gone:** open the page, and link the heading that says it now. "
                "The table names the closest one.\n"
                "- **The branch, tag or repository is gone:** link the one that took its place.\n"
                "- **It waits for a promotion:** leave the link. It leads there once that "
                "promotion merges, and this list drops it.\n"
                "- **Nothing took its place:** take the link out, and any words that lean on it.",
                MORE: "- **This issue closes by itself** at the next run that finds every link "
                "leads somewhere.\n- **Until then, each run writes the table again**, so it holds "
                "what is still to mend.\n"
                f"- **How it works:** [Documentation Upkeep]({GUIDE}) says which links it follows.",
            }
        )
        if self.has_issues:
            issue = self.issue()
            if not issue:
                issue = self.opened(body)
                self.sort(issue)
            elif (issue["state"], issue.get("body")) != ("open", body):
                api(
                    f"{self.path}/issues/{issue['number']}",
                    "PATCH",
                    {**self.reopened(issue), "body": body},
                )
                self.sort(issue)
        where = f"{self.numbered('issues', issue['number'])} lists them.\n\n" if issue else ""
        print(f"::warning title={self.job.name}::{what} to other repositories {leads} nowhere.")
        summary(self.job, "⚠️", f"{what} to mend", f"{where}{self.job.stale}\n\n{links}")


def is_ours(commit):
    """Whether the bot made COMMIT."""
    return commit["author"]["email"] == BOT_EMAIL


def today():
    return datetime.datetime.now(datetime.UTC).date()


def waits(cron, day):
    """Whether a run that CRON started on DAY leaves the work for Monday. Once a week is enough, and
    asks for fewer pull requests. A cron that names its days runs seldom, so each of its runs does
    the work, as does a run no cron started."""
    fields = cron.split()
    return len(fields) == 5 and fields[2] == fields[4] == "*" and day.weekday() != 0


def write_here(root):
    """Does the work of each job that needs no answer from GitHub, in the folder ROOT."""
    for job in JOBS.values():
        if job.find in (licensed, followed):
            print(f"{job.name}: it needs GitHub's answers, so only a run there does it")
            continue
        found = job.find(root)
        for path, text in found.fresh.items():
            (root / path).write_bytes(text.encode("utf-8"))
            print(f"written: {path}")
        print(f"{job.name}: {len(found.held)} looked after, {len(found.fresh)} out of date")


def main():
    root = pathlib.Path(".")
    if not os.environ.get("REPOSITORY"):
        try:
            write_here(root)
        except (OSError, ValueError) as error:
            sys.exit(f"It stopped: {error}")
        return
    job = JOBS[os.environ["JOB"]]
    if waits(os.environ["SCHEDULE"], today()):
        print(f"::notice title={job.name}::On a daily schedule it does its work on Mondays.")
        lead = (
            "On a daily schedule it does its work on Mondays, in UTC, so this run changed nothing."
        )
        summary(job, "➖", "waits for Monday", lead)
        return
    try:
        index = job.find(root)
        for page in index.silent:
            message = f"{page} has no description, so its row says nothing."
            print(f"::warning title={job.name}::{escaped(message)}")
        if not index.held:
            print(f"::notice title={job.name}::{job.none}")
            summary(job, "➖", "none here", re.sub(r"docs/\S*", lambda m: code(m[0]), job.none))
        elif index.fresh and not job.branch:
            Offer(job, os.environ).report(index)
        elif index.fresh:
            Offer(job, os.environ).make(index)
        else:
            Offer(job, os.environ).settle(index)
    except (CallFailed, OSError, ValueError) as error:
        print(f"::error title={job.name}::{escaped(str(error))}")
        summary(job, "❌", "could not finish", f"It stopped: {code(error)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
