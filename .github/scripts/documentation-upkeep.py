"""Keep the documentation index in step with the pages, and offer each change for review.

The Documentation Upkeep workflow runs this once for each of its jobs, on a checkout of the default
branch:

- Documentation index writes the block that a README.md under docs/ holds between these two lines:

      <!-- documentation index: written from the pages, so change a page and not this block -->
      <!-- end of generated block -->

  It lists the pages beside that README, then each folder below it that holds a page: the folder's
  own README gives the section its name, its emoji and its opening line. A page's row comes from its
  file name and its description. A README without the block is left as it is.

On a daily schedule each does its work on Mondays, in UTC, and in any other run at once.

A job writes nothing to the default branch. When its part is out of date, it puts the fresh one on
a branch of its own, in one commit, and keeps one issue with a link that opens the pull request,
filled in. A person opens it, so its checks run as they do for anyone's.

With no REPOSITORY in the environment, as on a computer, it does the work of every job in the folder
it runs in, and calls no API.
"""

import datetime
import json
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


def cell(text):
    """Text as one table cell: on one line, with nothing that ends the cell or opens a tag."""
    text = " ".join(text.split())
    return re.sub(r"(?<!\\)\|", r"\\|", text).replace("<", "&lt;")


def covers(text):
    """What a page covers: its description up to the first detail, and any status."""
    said = DETAIL.split(field(text, "description"), maxsplit=1)[0] or lead(text).rstrip(".")
    status = field(text, "status").lower()
    if status in ("draft", "deprecated", "archived"):
        said = f"{status.capitalize()}: {said}" if said else status.capitalize()
    return cell(said)


def width(text):
    """How wide Prettier takes a cell to be."""
    return sum(
        0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1
        for c in text
    )


def table(rows):
    """The table of ROWS, laid out as Prettier lays one out."""
    rows = [("Document", "Covers"), *rows]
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


class Found(NamedTuple):
    """What a job found."""

    held: list  # each file its part is in
    fresh: dict  # the whole text of each file where that part is out of date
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


class Job(NamedTuple):
    """What one job keeps, and the words it offers a change with."""

    name: str  # as its check shows it
    find: Callable  # what reads the pages
    branch: str
    issue: str  # the title of the one issue it keeps
    subject: str  # the commit's title, after its emoji
    emoji: str  # one for each title: the first that no recent commit's title holds
    none: str  # why there is nothing for it here
    fine: str  # what its files match, once they do
    stale: str  # what happened, for the issue, the commit and the pull request
    bullet: str  # what the commit does, before the names of the files
    left: str
    passed: str  # what was checked
    doubt: str  # what was not
    risk: str


JOBS = {
    "documentation-index": Job(
        name="Documentation index",
        find=written,
        branch="docs/documentation-index",
        issue="The documentation index is out of date",
        subject="docs(index): {} bring the documentation index up to date",
        emoji="📇📑🔖📚📖📋📜📃📄📒📓",
        none="No README under docs/ holds the lines the index goes between.",
        fine="The index matches the pages",
        stale="Pages under `docs/` changed, and the documentation index does not show it yet.",
        bullet="`docs(index)`: writes the index again in",
        left="the pages themselves. To change a row, change the page it comes from.",
        passed="the index matches the pages",
        doubt="whether each description still says what its page covers.",
        risk="A wrong or empty row is the sign of a problem, and comes from its page.",
    ),
}
BOT = "github-actions[bot]"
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

    def said(self, index, url):
        """The issue's text."""
        parts = [
            f"{self.job.stale} The Documentation Upkeep workflow wrote it again on the branch "
            f"`{self.job.branch}`.",
            f"**[Open the pull request]({url})**, then select **Create pull request**. Its title "
            "and description are filled in, its checks start at once, and its merge closes this "
            "issue.",
            f"It writes these again:\n\n{listed(list(index.fresh))}",
        ]
        if index.silent:
            parts.append(
                "These pages have no `description:`, so their rows say nothing:\n\n"
                + listed(index.silent)
            )
        return "\n\n".join(parts) + "\n"

    def settle(self, index):
        """With the index up to date, closes the issue and removes a branch nobody needs."""
        issue = self.issue() if self.has_issues else None
        if issue and issue["state"] == "open":
            path = f"{self.path}/issues/{issue['number']}"
            api(path, "PATCH", {"state": "closed", "state_reason": "completed"})
        tip = self.tip()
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
            issue = api(
                f"{self.path}/issues", "POST", {"title": self.job.issue, "body": "Being written."}
            )
        number = issue["number"]
        body = self.said(index, self.compare(index.fresh, sha, title, number))
        api(f"{self.path}/issues/{number}", "PATCH", {"state": "open", "body": body})
        print(f"#{number} holds the link that opens the pull request.")
        lead = f"{self.numbered('issues', number)} holds the link that opens the pull request."
        summary(self.job, "📬", "out of date", lead, index)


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
    """Does the work of every job in the folder ROOT, one after the other."""
    for job in JOBS.values():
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
