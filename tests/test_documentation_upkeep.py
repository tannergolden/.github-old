"""Documentation Index: the block the script writes from the pages, and how it offers the result,
against a fake GitHub that keeps real git objects, so every tree and commit is one git accepts."""

import base64
import contextlib
import datetime
import importlib.util
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

import fake_gh
from fake_api import needs_yq
from test_forms import misfiled

SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "documentation-upkeep.py"
REPO = "owner/repo"
SERVER = "https://github.com"
HOME = f"{SERVER}/{REPO}"


def load():
    spec = importlib.util.spec_from_file_location("documentation_upkeep", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


index = load()
JOB = index.JOBS["documentation-index"]
EMPTY = f"# Documentation\n\nBefore.\n\n{index.START}\n{index.END}\n\nAfter.\n"


def page(description="", title="", bold="", **fields):
    lines = [f"title: '{title}'"] if title else []
    lines += [f"description: '{description}'"] if description else []
    lines += [f"{name}: {value}" for name, value in fields.items()]
    return "<!--\n" + "\n".join(lines or ["type: guide"]) + f"\n-->\n\n# Page\n\n{bold}\n"


class Docs(unittest.TestCase):
    """A folder with pages, and what the script writes for it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, files):
        for path, text in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_bytes(text.encode("utf-8"))

    def block(self, files, path="docs/README.md"):
        self.write({"docs/README.md": EMPTY, **files})
        text = index.written(self.root).fresh[path]
        return text.split(index.START)[1].split(index.END)[0]


class Block(Docs):
    def test_a_row_comes_from_the_file_name_and_the_start_of_the_description(self):
        for description, covers in {
            "How to call it: the job, its inputs.": "How to call it",
            "How to call it. Read it first.": "How to call it",
            "How to call it.": "How to call it",
            "What v1.2 at 12:41 holds": "What v1.2 at 12:41 holds",
            "Each of this repository''s callers: more": "Each of this repository's callers",
            "Each of this repository's callers: more": "Each of this repository's callers",
            "One | two <b>": r"One \| two &lt;b>",
        }.items():
            with self.subTest(description):
                block = self.block({"docs/Calling-The-Thing.md": page(description)})
                row = f"| [Calling The Thing](Calling-The-Thing.md) | {covers} |"
                self.assertIn(row, re.sub(r" +\|", " |", block))

    def test_a_description_in_double_quotes_or_none_reads_as_yaml_does(self):
        for line, covers in (
            (r'"A \"quoted\" word: more"', 'A "quoted" word'),
            ("Plain words", "Plain words"),
        ):
            with self.subTest(line):
                block = self.block({"docs/A.md": f"<!--\ndescription: {line}\n-->\n"})
                self.assertIn(covers, block)

    def test_a_page_with_no_description_falls_back_to_its_bold_line_then_warns(self):
        self.write(
            {
                "docs/README.md": EMPTY,
                "docs/A.md": page(bold="**What it says, with [a link](B.md).**"),
                "docs/B.md": page(),
            }
        )
        found = index.written(self.root)
        self.assertIn("What it says, with a link ", found.fresh["docs/README.md"])
        self.assertEqual(found.silent, ["docs/B.md"])

    def test_each_decision_shows_where_it_stands(self):
        for status in ("Proposed", "Accepted", "Rejected", "Superseded", "Deprecated"):
            with self.subTest(status):
                block = self.block({"docs/ADR-0001-X.md": page("Use X", status=status)})
                self.assertIn(f"{status}: Use X", block)

    def test_a_status_shows_before_what_a_page_covers(self):
        block = self.block({"docs/A.md": page("How it works", status="deprecated")})
        self.assertIn("Deprecated: How it works", block)
        self.assertNotIn("Current", self.block({"docs/A.md": page("How", status="current")}))

    def test_a_folder_s_readme_gives_its_section_the_emoji_and_the_opening_line(self):
        block = self.block(
            {
                "docs/operations/README.md": page(title="⚙️ OPERATIONS", bold="**What runs here.**"),
                "docs/operations/Clean-Up.md": page("How it cleans up"),
                "docs/plain/Note.md": page("A note"),
                "docs/plain/deep-down/Other.md": page("Another"),
                "docs/images/logo.svg": "<svg/>",
            }
        )
        self.assertIn(
            "## ⚙️ Operations\n\nWhat runs here. [Operations index](operations/README.md)\n\n|",
            block,
        )
        self.assertIn("## 📁 Plain\n\n|", block)
        self.assertIn("## 📁 Plain / Deep Down\n\n|", block)
        self.assertIn("[Other](plain/deep-down/Other.md)", block)
        self.assertNotIn("Images", block)
        self.assertEqual(block.count("\n---\n"), 2)

    def test_a_section_is_called_what_its_folder_s_readme_is_titled(self):
        block = self.block(
            {
                "docs/adrs/README.md": page(title="⚖️ DECISION RECORDS"),
                "docs/adrs/old-ones/README.md": page(title="📦 Past API choices"),
                "docs/guides/README.md": page(title="GUIDES FOR ALL"),
            }
        )
        self.assertIn("## ⚖️ Decision Records\n", block)
        self.assertIn("## 📦 Decision Records / Past API Choices\n", block)
        self.assertIn("## 📁 Guides\n", block)

    def test_pages_sort_by_name_whatever_their_case_and_no_readme_is_a_row(self):
        block = self.block({f"docs/{n}.md": page(n) for n in ("b", "A", "C-d")})
        self.assertEqual(re.findall(r"\]\((.+?)\)", block), ["A.md", "b.md", "C-d.md"])

    def test_a_name_that_markdown_would_read_as_markup_stays_a_link(self):
        block = self.block({"docs/Q&A (old) [x] | 100%.md": page("Answers")})
        self.assertIn(
            r"[Q&A (old) \[x\] \| 100%](Q&A%20%28old%29%20%5Bx%5D%20%7C%20100%25.md)", block
        )

    def test_everything_outside_the_block_stays_and_a_second_pass_changes_nothing(self):
        self.write({"docs/README.md": EMPTY, "docs/A.md": page("One")})
        text = index.written(self.root).fresh["docs/README.md"]
        self.assertTrue(text.startswith("# Documentation\n\nBefore.\n\n"))
        self.assertTrue(text.endswith("\n\nAfter.\n"))
        self.write({"docs/README.md": text})
        self.assertEqual(index.written(self.root).fresh, {})

    def test_a_readme_keeps_its_line_endings(self):
        self.write({"docs/README.md": EMPTY.replace("\n", "\r\n"), "docs/A.md": page("One")})
        text = index.written(self.root).fresh["docs/README.md"]
        self.assertEqual(text.count("\n"), text.count("\r\n"))
        self.write({"docs/README.md": text})
        self.assertEqual(index.written(self.root).fresh, {})

    def test_a_folder_s_readme_can_hold_an_index_of_its_own(self):
        files = {"docs/research/README.md": EMPTY, "docs/research/A.md": page("One")}
        self.assertIn("[A](A.md)", self.block(files, "docs/research/README.md"))

    def test_a_readme_without_the_block_is_left_alone(self):
        self.write({"docs/README.md": "# Mine\n", "docs/A.md": page("One"), "README.md": EMPTY})
        self.assertEqual(index.written(self.root), ([], {}, []))

    def test_no_docs_folder_holds_no_index(self):
        self.assertEqual(index.written(self.root).held, [])

    def test_a_block_with_no_pages_says_so(self):
        self.assertIn("None yet.", self.block({}))

    def test_a_start_line_without_its_end_stops_the_run(self):
        self.write({"docs/README.md": f"{index.START}\nAll the rest.\n"})
        with self.assertRaisesRegex(ValueError, "docs/README.md has the line that starts"):
            index.written(self.root)

    def test_a_link_to_a_file_elsewhere_is_not_read(self):
        (self.root / "docs").mkdir()
        (self.root / "secret").write_text(page("Secret"), "utf-8")
        (self.root / "docs" / "A.md").symlink_to(self.root / "secret")
        self.assertNotIn("Secret", self.block({}))


class LicenseSection(Docs):
    """What the root README says of the license."""

    MIT = "MIT License\n\nCopyright (c) 2026 Ada\n"
    # As GitHub's API describes each: its labels for what a license allows, asks and leaves out.
    KNOWN = {
        "mit": (
            "MIT License",
            ["commercial-use", "modifications", "distribution", "private-use"],
            ["include-copyright"],
            ["liability", "warranty"],
        ),
        "gpl-3.0": (
            "GNU General Public License v3.0",
            ["commercial-use", "modifications", "distribution", "patent-use", "private-use"],
            ["include-copyright", "document-changes", "disclose-source", "same-license"],
            ["liability", "warranty"],
        ),
        "cc-by-4.0": (
            "Creative Commons Attribution 4.0 International",
            ["commercial-use", "modifications", "distribution", "private-use"],
            ["include-copyright", "document-changes"],
            ["liability", "trademark-use", "patent-use", "warranty"],
        ),
        "unlicense": (
            "The Unlicense",
            ["private-use", "commercial-use", "modifications", "distribution"],
            [],
            ["liability", "warranty"],
        ),
    }

    def setUp(self):
        super().setUp()
        self.found, self.private, self.calls = None, False, []
        env = {"REPOSITORY": REPO, "SERVER_URL": SERVER, "BASE_SHA": "a" * 64}
        for patch in (mock.patch.dict(os.environ, env), mock.patch.object(index, "api", self.api)):
            patch.start()
            self.addCleanup(patch.stop)

    def api(self, path, missing=None):
        """GitHub's answer: FOUND is the name of the license file and the key GitHub gives it."""
        self.calls.append(path)
        if path == f"repos/{REPO}":
            return {"private": self.private}
        if path == f"repos/{REPO}/license?ref={'a' * 64}":
            if not self.found:
                return missing
            return {"path": self.found[0], "license": {"key": self.found[1]}}
        name, may, must, no = self.KNOWN[path.removeprefix("licenses/")]
        return {"name": name, "permissions": may, "conditions": must, "limitations": no}

    def readme(self, text):
        """The README TEXT after a pass, which a second pass must leave as it is."""
        self.write({"README.md": text})
        self.write(index.licensed(self.root).fresh)
        self.assertEqual(index.licensed(self.root).fresh, {}, "a second pass changes nothing")
        return (self.root / "README.md").read_bytes().decode("utf-8")

    def says(self, name=None, key=None, text="Ask first.\n"):
        """What the section says with a license file NAME that GitHub calls KEY."""
        for old in self.root.glob("*"):
            old.unlink()
        if name:
            self.write({name: text})
        self.found = (name, key) if key else None
        return index.license_at(self.root, REPO, SERVER, "a" * 64)

    def rows(self, said):
        """The rows of the table in the License section, by the bold words that open each."""
        return dict(re.findall(r"^\| \*\*(.+?)\*\* +\| (.+?) +\|$", said, re.M))

    def test_the_section_opens_with_the_license_by_the_name_github_gives_it(self):
        for name, key, opening in (
            ("LICENSE", "mit", "Distributed under the [MIT License](/LICENSE)."),
            ("LICENCE.md", "mit", "Distributed under the [MIT License](/LICENCE.md)."),
            (
                "COPYING",
                "gpl-3.0",
                "Distributed under the [GNU General Public License v3.0](/COPYING).",
            ),
            ("UNLICENSE", "unlicense", "Distributed under the [Unlicense](/UNLICENSE)."),
            (
                "LICENSE",
                "cc-by-4.0",
                "Distributed under the "
                "[Creative Commons Attribution 4.0 International license](/LICENSE).",
            ),
            ("LICENSE", "other", "This repository has its own license. Read [LICENSE](/LICENSE)"),
            ("LICENSE", None, "This repository has its own license. Read [LICENSE](/LICENSE)"),
            ("Licensing.md", None, "No license is granted: all rights reserved."),
            (None, None, "No license is granted: all rights reserved."),
        ):
            with self.subTest(name=name, key=key):
                self.assertTrue(self.says(name, key).startswith(opening))

    def test_a_standard_license_is_put_in_words(self):
        said = self.says("LICENSE", "mit", self.MIT)
        self.assertTrue(
            said.startswith(
                "Copyright © 2026 Ada. Distributed under the [MIT License](/LICENSE).\n\n| For you"
            )
        )
        self.assertTrue(said.endswith(f"|\n\n{index.SUMMARY}"))
        without = "Any warranty. The author is not liable for what happens when you use it"
        self.assertEqual(
            self.rows(said),
            {
                "You may": "Use it commercially or privately, change it and share it",
                "You must": "Keep the copyright and license notice in every copy",
                "Not included": without,
            },
        )
        rows = self.rows(self.says("LICENSE", "gpl-3.0"))
        self.assertEqual(
            rows["You may"],
            "Use it commercially or privately, change it, share it and use its contributors' "
            "patents",
        )
        self.assertEqual(
            rows["You must"],
            "Keep the copyright and license notice in every copy, say what you changed, publish "
            "the source of what you share, and keep the same license on it",
        )
        rows = self.rows(self.says("LICENSE", "cc-by-4.0"))
        self.assertEqual(
            rows["Not included"],
            "Any warranty, any right to its trademarks or any right to its patents. The author is "
            "not liable for what happens when you use it",
        )
        self.assertNotIn("You must", self.rows(self.says("UNLICENSE", "unlicense")))

    def test_a_label_github_adds_later_shows_in_its_own_words(self):
        known = {
            "new": ("New License", ["private-use", "resale-use"], ["pay-first"], ["liability"])
        }
        with mock.patch.dict(self.KNOWN, known):
            rows = self.rows(self.says("LICENSE", "new"))
        self.assertEqual(rows["You may"], "Use it privately and resale use")
        self.assertEqual(rows["You must"], "Pay first")
        self.assertEqual(
            rows["Not included"], "The author is not liable for what happens when you use it"
        )

    def test_the_copyright_line_is_the_owner_s_or_none(self):
        for key, text, line in (
            ("mit", self.MIT, "Copyright © 2026 Ada. "),
            ("mit", "MIT License\n\nCopyright (c) [year] [fullname]\n", ""),
            ("mit", "MIT License\n", ""),
            ("gpl-3.0", " Copyright (C) 2007 Free Software Foundation, Inc. <x>\n", ""),
        ):
            with self.subTest(text):
                said = self.says("LICENSE", key, text)
                self.assertTrue(said.startswith(f"{line}Distributed under the "))

    def test_a_license_of_the_repository_s_own_is_only_linked(self):
        for key in ("other", None):
            said = self.says("LICENSE", key, self.MIT + "\nExcept the games.\n")
            self.assertEqual(
                said,
                "This repository has its own license. Read [LICENSE](/LICENSE) before you use any "
                "of it.",
            )

    def test_two_license_files_are_both_linked(self):
        self.write({"LICENSE": self.MIT, "LICENSE-GAMES": "Ask first.\n"})
        self.found = ("LICENSE", "mit")
        said = index.license_at(self.root, REPO, SERVER, "a" * 64)
        links = "[LICENSE](/LICENSE) and [LICENSE-GAMES](/LICENSE-GAMES)"
        self.assertIn(f"Read {links} before", " ".join(said.split()))

    def test_without_a_license_only_a_public_repository_can_be_viewed_and_forked(self):
        for self.private in (False, True):
            with self.subTest(private=self.private):
                said = self.says()
                self.assertTrue(said.startswith("No license is granted: all rights reserved.\n\n|"))
                self.assertEqual("You may" in self.rows(said), not self.private)
                self.assertIn("[@owner](https://github.com/owner)", self.rows(said)["To ask"])

    def test_the_readme_gets_the_section_above_see_also_or_its_footer(self):
        foot = '<div align="center">\n\n**The end.**\n\n</div>\n'
        part = f"---\n\n## 📜 License\n\n{index.LICENSED}\n\nNo license is granted"
        for text, before, after in (
            (f"# A\n\n---\n\n{foot}", "# A\n\n", '---\n\n<div align="center">'),
            (
                f"# A\n\n---\n\n## 🔗 See Also\n\n- [X](x.md)\n\n---\n\n{foot}",
                "# A\n\n",
                "---\n\n## 🔗 See Also\n\n- [X](x.md)\n\n---\n\n<div",
            ),
            ("# A\n\nText.\n", "# A\n\nText.\n\n", None),
        ):
            with self.subTest(text):
                got = self.readme(text)
                self.assertTrue(got.startswith(before + part), got)
                rest = got.split(index.END)[1]
                self.assertTrue(rest.startswith("\n\n" + after) if after else rest == "\n", got)

    def test_a_license_section_a_person_wrote_stays_and_the_block_follows_the_license(self):
        own = "# A\n\n## ⚖️ Licence\n\nAsk me.\n"
        self.assertEqual(self.readme(own), own)
        self.assertEqual(index.licensed(self.root).held, [])
        text = f"# A\n\n## 📜 License\n\n{index.LICENSED}\n{index.END}\n\nMore.\n"
        for name, key, said in (
            (None, None, "No license is granted"),
            ("LICENSE", "mit", "Copyright © 2026 Ada."),
            ("LICENSE", "other", "This repository has its own license."),
            (None, None, "No license is granted"),
        ):
            with self.subTest(said):
                (self.root / "LICENSE").unlink(missing_ok=True)
                if name:
                    self.write({name: self.MIT})
                self.found = (name, key) if key else None
                text = self.readme(text)
                self.assertIn(f"## 📜 License\n\n{index.LICENSED}\n\n{said}", text)
                self.assertTrue(text.endswith(f"\n\n{index.END}\n\nMore.\n"))
                self.assertEqual(text.count(index.LICENSED), 1)

    def test_a_block_with_no_end_stops_the_job(self):
        with self.assertRaisesRegex(ValueError, "the line that starts the license"):
            self.readme(f"# A\n\n{index.LICENSED}\n\nMore.\n")

    def test_line_endings_stay_and_without_a_readme_nothing_is_asked(self):
        self.assertEqual(index.licensed(self.root), index.Found([], {}, []))
        self.assertEqual(self.calls, [])
        text = self.readme("# A\r\n\r\nText.\r\n")
        self.assertIn(index.LICENSED, text)
        self.assertEqual(text.count("\n"), text.count("\r\n"))


class Statuses(Docs):
    """The notice under a page's title that says where it stands."""

    HEAD = '<div align="center">\n\n# Page\n\n<a name="top"></a>\n\n**A page.**\n\n</div>\n'
    BODY = "\n---\n\n## One\n\nText.\n"

    def page(self, **fields):
        lines = "\n".join(f"{name}: {value}" for name, value in fields.items())
        return f"<!--\ntitle: Page\n{lines}\n-->\n\n{self.HEAD}{self.BODY}"

    def after(self, text, day=datetime.date(2026, 12, 28)):
        """The page TEXT after a pass on DAY, which a second pass must leave as it is."""
        with mock.patch.object(index, "today", lambda: day):
            self.write({"docs/A.md": text})
            self.write(index.statuses(self.root).fresh)
            self.assertEqual(index.statuses(self.root).fresh, {}, "a second pass changes nothing")
        return (self.root / "docs/A.md").read_bytes().decode("utf-8")

    def test_a_page_that_does_not_hold_says_so_below_its_header(self):
        for fields, mark, said in (
            ({"status": "draft"}, "WARNING", "is a draft"),
            ({"status": "deprecated"}, "WARNING", "do not follow it"),
            ({"status": "archived"}, "NOTE", "kept as history"),
            ({"status": "'Proposed'", "type": "record"}, "NOTE", "not in force yet"),
            ({"status": "'Rejected'", "type": "record"}, "NOTE", "was rejected"),
        ):
            with self.subTest(fields):
                text = self.after(self.page(**fields))
                before, notice = text.split(index.NOTICE)
                notice, after = notice.split(index.END)
                self.assertTrue(before.endswith(self.HEAD + "\n"))
                self.assertTrue(notice.startswith(f"\n\n> [!{mark}]\n> This "), notice)
                self.assertIn(said, notice)
                self.assertEqual(after, "\n" + self.BODY)

    def test_an_example_of_a_notice_in_code_stays(self):
        example = f"\n```markdown\n{index.NOTICE}\n{index.END}\n```\n"
        for fields, notices in (({}, 0), ({"status": "draft"}, 1)):
            with self.subTest(fields):
                text = self.after(self.page(**fields) + example)
                self.assertTrue(text.endswith(example))
                self.assertEqual(text.count(index.NOTICE), 1 + notices)
        self.assertEqual(self.after(text.replace("status: draft", "")), self.page() + example)

    def test_a_page_that_holds_and_a_decision_whose_record_says_why_get_none(self):
        for fields in (
            {},
            {"status": "current"},
            {"status": "'Accepted'", "type": "record"},
            {"status": "'Superseded'", "type": "record"},
            {"status": "'Deprecated'", "type": "record"},
            {"status": "draft", "type": "template"},
            {"verified": "2020-01-01", "type": "guide"},
            {"verified": "2020-01-01", "type": "template"},
            {"verified": "soon", "type": "record"},
        ):
            with self.subTest(fields):
                text = self.page(**fields)
                self.assertEqual(self.after(text), text)

    def test_a_report_says_so_once_its_claims_are_over_three_months_old(self):
        for checked, day, old in (
            ("2026-09-28", datetime.date(2026, 12, 28), False),
            ("2026-09-28", datetime.date(2026, 12, 29), True),
            ("2026-11-30", datetime.date(2027, 2, 28), False),
            ("2026-11-30", datetime.date(2027, 3, 1), True),
            ("2027-01-31", datetime.date(2027, 4, 30), False),
            ("2027-01-31", datetime.date(2027, 5, 1), True),
        ):
            with self.subTest(checked=checked, day=day):
                text = self.after(self.page(type="record", verified=checked), day)
                self.assertEqual("over three months ago" in text, old)
        self.assertIn("last checked on 31 January 2027, over", text)

    def test_the_notice_changes_and_goes_with_its_cause(self):
        plain = self.page(status="current")
        for ends in ("\n", "\r\n"):
            page = plain.replace("\n", ends)
            text = self.after(page.replace("current", "draft"))
            text = self.after(text.replace("status: draft", "status: archived"))
            self.assertNotIn("is a draft", text)
            self.assertEqual(text.count(index.NOTICE), 1)
            self.assertEqual(self.after(text.replace("status: archived", "status: current")), page)

    def test_a_title_with_no_centered_header_takes_it_right_below(self):
        text = "<!--\nstatus: draft\n-->\n\n# Page\n\nText.\n\n<div>\n\nEnd.\n\n</div>\n"
        self.assertIn(f"# Page\n\n{index.NOTICE}\n", self.after(text + "\n## One\n"))
        self.assertIn(f"# Page\n\n{index.NOTICE}\n", self.after(text))

    def test_a_block_with_no_end_or_a_page_with_no_title_stops_the_job(self):
        for text, said in (
            (f"<!--\nstatus: draft\n-->\n\n# Page\n\n{index.NOTICE}\n", "docs/A.md: a status"),
            ("<!--\nstatus: draft\n-->\n\nText.\n", "docs/A.md: it has no title"),
        ):
            with self.subTest(said), self.assertRaisesRegex(ValueError, said):
                self.after(text)


class SeeAlso(Docs):
    """The links the script picks for each page, and where it puts them."""

    FOOT = '\n---\n\n<div align="center">\n\n**The end.**\n\n</div>\n'

    def about(self, topic, also="", body="", **fields):
        # Pages on one topic share a few words no other page holds, as real ones do.
        shared = ", ".join(f"{topic}{end}" for end in ("", "ing", "ed", "ly", "ful", "less"))
        return page(f"About {topic}", keywords=f"[{shared}]", **fields) + body + also + self.FOOT

    def pages(self, files):
        """The text of each page after a pass, which a second pass must leave as it is."""
        self.write({"docs/README.md": EMPTY, **files})
        self.write(index.related(self.root).fresh)
        self.assertEqual(index.related(self.root).fresh, {}, "a second pass changes nothing")
        return {path: (self.root / path).read_bytes().decode("utf-8") for path in files}

    UP = f"[Repository home]({HOME}) · [Docs index](README.md)"
    FIRST = "<!-- picked for 2026, quarter 4: turn 0 -->"

    def setUp(self):
        super().setUp()
        day = mock.patch.object(index, "today", lambda: datetime.date(2026, 12, 28))
        run = {"GITHUB_EVENT_NAME": "schedule", "REPOSITORY": REPO, "SERVER_URL": SERVER}
        event = mock.patch.dict(os.environ, run)
        for each in (day, event):
            each.start()
            self.addCleanup(each.stop)

    def picks(self, text):
        block = text.split(index.PICKED)[1].split(index.END)[0] if index.PICKED in text else ""
        return re.findall(r"^- \[(.+?)\]", block, re.M)

    def crowd(self, many=0):
        """Pages that share nothing with the rest: six, and MANY more."""
        topics = ["apples", "bridges", "clouds", "dragons", "engines", "forests"]
        topics += [f"{a}{a}{b}" for a in "abcdefghij" for b in "klmnopqrst"][:many]
        return {f"docs/{t.title()}.md": self.about(t) for t in topics}

    def test_a_page_without_the_section_gets_one_above_its_footer(self):
        text = self.pages(
            {
                "docs/Ships.md": self.about("harbour"),
                "docs/deep/Boats.md": self.about("harbour"),
                **self.crowd(),
            }
        )["docs/Ships.md"]
        self.assertIn(
            f"\n---\n\n## 🔗 See Also\n\n{index.PICKED}\n{self.FIRST}\n\n{index.TOLD}\n\n"
            f"{self.UP}\n\n"
            f"- [Boats](deep/Boats.md): About harbour.\n\n{index.END}\n" + self.FOOT,
            text,
        )

    def test_a_page_near_nothing_gets_only_the_way_up(self):
        for path, text in self.pages(self.crowd()).items():
            with self.subTest(path):
                self.assertEqual(self.picks(text), [])
                self.assertIn(f"See Also\n\n{index.PICKED}\n\n{self.UP}\n\n{index.END}\n", text)
                self.assertNotIn(index.TOLD, text)

    def test_each_page_links_the_nearest_index_above_it_and_the_repository(self):
        guides = "<!--\ntitle: '🧭 USER GUIDES'\n-->\n\n# X\n"
        files = {
            "README.md": "# Mine\n",
            "docs/README.md": f"<!--\ntitle: '📚 DOCUMENTATION'\n-->\n\n{EMPTY}",
            "docs/guides/README.md": guides,
            "docs/guides/Start.md": self.about("a"),
            "docs/guides/deep/Far.md": self.about("b"),
            "docs/Top.md": self.about("c"),
        }
        self.write(files)
        self.write(index.related(self.root).fresh)
        self.assertEqual(index.related(self.root).fresh, {})
        docs, home = "[Documentation index]({}README.md)", f"[Repository home]({HOME})"
        for path, ways in (
            ("docs/README.md", home),
            ("docs/Top.md", f"{home} · {docs.format('')}"),
            ("docs/guides/README.md", f"{home} · {docs.format('../')}"),
            (
                "docs/guides/Start.md",
                f"{home} · [User Guides index](README.md)",
            ),
            (
                "docs/guides/deep/Far.md",
                f"{home} · [User Guides index](../README.md)",
            ),
        ):
            with self.subTest(path):
                text = (self.root / path).read_text("utf-8")
                self.assertEqual(re.findall(r"^(.*\[Repository home\].*)$", text, re.M), [ways])
        root = (self.root / "README.md").read_text("utf-8")
        self.assertIn("\n\n[Documentation index](docs/README.md)\n", root)
        self.assertNotIn("Repository home", root)

    def test_the_root_readme_gets_picks_and_is_never_picked(self):
        files = {"README.md": self.about("harbour"), "docs/Ships.md": self.about("harbour")}
        texts = self.pages({**files, **self.crowd()})
        self.assertIn("- [Ships](docs/Ships.md): About harbour.\n", texts["README.md"])
        self.assertEqual(self.picks(texts["docs/Ships.md"]), [])

    def test_the_home_comes_from_the_run_or_the_clone_and_holds_no_token(self):
        self.assertEqual(index.home(self.root), HOME)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        add = ["git", "-C", str(self.root), "config", "remote.origin.url"]
        with mock.patch.dict(os.environ):
            del os.environ["REPOSITORY"], os.environ["SERVER_URL"]
            self.assertEqual(index.home(self.root), "", "no origin")
            for origin, wanted in (
                ("https://github.com/me/.github", "me/.github"),
                ("https://github.com/me/x.y.git", "me/x.y"),
                ("https://me:secret@github.com/me/mine.git/", "me/mine"),
                ("git@github.com:me/mine.git", "me/mine"),
                ("ssh://git@github.com/me/mine", "me/mine"),
                ("/home/me/mine", None),
                ("https://example.com/a/b/c", None),
            ):
                with self.subTest(origin):
                    subprocess.run([*add, origin], check=True)
                    at = f"https://github.com/{wanted}" if wanted else ""
                    self.assertEqual(index.home(self.root), at)

    def test_an_index_gets_picks_beside_its_own_links_and_is_never_picked(self):
        also = "\n---\n\n## 🔗 See Also\n\n- [X](https://example.com): why.\n"
        text = self.pages(
            {
                "docs/deep/README.md": self.about("harbour", also),
                "docs/deep/Ships.md": self.about("harbour"),
                "docs/Boats.md": self.about("harbour"),
                **self.crowd(),
            }
        )
        found = text["docs/deep/README.md"]
        self.assertEqual(sorted(self.picks(found)), ["Boats", "Ships"])
        up = self.UP.replace("(README", "(../README")
        self.assertIn(
            f": why.\n\n{index.PICKED}\n{self.FIRST}\n\n{index.TOLD}\n\n{up}\n\n- [", found
        )
        self.assertEqual(self.picks(text["docs/Boats.md"]), ["Ships"])

    def test_a_page_with_no_footer_gets_the_section_at_its_end(self):
        files = {"docs/A.md": "# A\n\nSee [B](B.md).\n", "docs/B.md": self.about("bees")}
        text = self.pages(files)["docs/A.md"]
        self.assertTrue(text.startswith("# A\n\nSee [B](B.md).\n\n---\n\n## 🔗 See Also\n"))
        self.assertTrue(text.endswith(f"\n{index.END}\n"))

    def test_links_a_person_wrote_stay_first_and_count_toward_four(self):
        near = {f"docs/Boat-{n}.md": self.about("harbour") for n in range(9)}
        for own in (0, 1, 3, 4, 8):
            with self.subTest(own=own):
                hand = "".join(f"- [Site {n}](https://example.com/{n}): why.\n" for n in range(own))
                also = f"\n---\n\n## 🔗 See Also\n\n{hand}" if own else ""
                files = {"docs/Ships.md": self.about("harbour", also), **near, **self.crowd(60)}
                text = self.pages(files)["docs/Ships.md"]
                self.assertEqual(len(self.picks(text)), max(0, 4 - own))
                self.assertIn(hand, text)
                if own and index.PICKED in text:
                    self.assertLess(text.index(hand), text.index(index.PICKED))

    def test_a_long_description_is_cut_at_a_whole_word_to_fit_one_line(self):
        for said, shown in (
            ("Up to " + "word " * 16 + "end", "Up to " + "word " * 16 + "end."),
            ("Up to " + "word " * 17 + "end", "Up to " + "word " * 17 + "end."),
            ("Up to " + "word " * 17 + "ends", "Up to " + "word " * 17 + "ends."),
            ("Up to " + "word " * 17 + "endsx", "Up to " + "word " * 16 + "word..."),
            ("Up to " + "word " * 18 + "end", "Up to " + "word " * 16 + "word..."),
            ("Runs " + "word " * 16 + "`a b c d e` too", "Runs " + "word " * 15 + "word..."),
            ("Runs " + "word " * 16 + "word, and more words", "Runs " + "word " * 16 + "word..."),
        ):
            with self.subTest(said):
                line = " ".join(index.item(Path("docs/Ab.md"), said, Path("docs")).split())
                self.assertEqual(line, f"- [Ab](Ab.md): {shown}")
                self.assertLessEqual(len(line.replace("- [Ab](Ab.md)", "Ab")), index.WIDE)

    def test_a_line_above_the_links_says_what_they_are_and_goes_with_them(self):
        boats = {"docs/Boats.md": self.about("harbour")}
        before = self.pages({"docs/Ships.md": self.about("harbour"), **boats, **self.crowd()})
        text = before["docs/Ships.md"]
        self.assertIn(
            f"{index.PICKED}\n{self.FIRST}\n\n{index.TOLD}\n\n{self.UP}\n\n- [Boats]", text
        )
        self.write({"docs/Boats.md": self.about("stripes")})
        self.assertEqual(self.on("2027-01-04"), [])
        self.assertNotIn(index.TOLD, self.text("docs/Ships.md"))

    def test_a_page_a_person_linked_is_not_picked_as_well(self):
        also = "\n---\n\n## 🔗 See Also\n\n- [Boats][b]: why.\n\n[b]: Boats.md#there\n"
        files = {
            "docs/Ships.md": self.about("harbour", also),
            "docs/Boats.md": self.about("harbour"),
            "docs/Docks.md": self.about("harbour"),
            **self.crowd(),
        }
        text = self.pages(files)["docs/Ships.md"]
        self.assertEqual(self.picks(text), ["Docks"])
        self.assertLess(text.index(index.END), text.index("[b]: Boats.md"))

    def test_the_closest_page_comes_first(self):
        files = {
            "docs/Ships.md": self.about(
                "harbour", body="\n[a](Zebra.md) [b](Zebra.md#x) [c](Zebra.md)\n"
            ),
            "docs/Boats.md": page("", keywords="[harbour, harbouring, harboured, sails]"),
            "docs/Zebra.md": self.about("stripes"),
            **self.crowd(),
        }
        text = self.pages(files)
        self.assertEqual(self.picks(text["docs/Ships.md"]), ["Boats", "Zebra"][::-1])
        self.assertEqual(self.picks(text["docs/Zebra.md"]), ["Ships"], "a link counts both ways")

    def on(self, day, event="schedule"):
        """What the page Ships links after a run that EVENT started on DAY."""
        with (
            mock.patch.object(index, "today", lambda: datetime.date.fromisoformat(day)),
            mock.patch.dict(os.environ, {"GITHUB_EVENT_NAME": event}),
        ):
            self.write(index.related(self.root).fresh)
        return self.picks((self.root / "docs/Ships.md").read_text("utf-8"))

    def fleet(self, near, also=""):
        """Ships, NEAR pages close to it, and a crowd that is not."""
        self.setUp()
        self.write({"docs/README.md": EMPTY, "docs/Ships.md": self.about("harbour", also)})
        self.write(self.crowd(60))
        self.write({f"docs/M{n:02}.md": self.about("harbour") for n in range(near)})

    def test_every_close_page_takes_its_turn_three_months_at_a_time(self):
        quarters = [
            (f"{year}-{month:02}-01", f"{year}-{month + 2:02}-{last}")
            for year in (2027, 2028)
            for month, last in ((1, 31), (4, 30), (7, 30), (10, 31))
        ]
        for near, own in ((18, 0), (12, 1), (7, 0), (5, 0), (4, 0), (3, 0)):
            with self.subTest(near=near, own=own):
                hand = "- [Site](https://example.com): why.\n" * own
                self.fleet(near, f"\n---\n\n## 🔗 See Also\n\n{hand}" if own else "")
                room, seen, turns = 4 - own, [], -(-near // (4 - own))
                for first, last in quarters[: turns + 1]:
                    seen.append(self.on(first))
                    self.assertEqual(self.on(last), seen[-1], "a quarter keeps its links")
                    self.assertEqual(seen[-1], sorted(seen[-1]), "the closest first")
                    self.assertEqual(len(seen[-1]), min(near, room))
                self.assertEqual({p for s in seen[:turns] for p in s}, set(self.close(near)))
                self.assertEqual(seen[turns], seen[0], "then the first ones come round")

    def close(self, near):
        return [f"M{n:02}" for n in range(near)]

    def test_a_run_by_hand_moves_the_links_on_at_once(self):
        self.fleet(12)
        first = self.on("2027-01-04")
        second = self.on("2027-01-05", "workflow_dispatch")
        self.assertFalse(set(first) & set(second))
        self.assertEqual(self.on("2027-03-29"), second, "a scheduled run leaves them")
        third = self.on("2027-04-05")
        self.assertEqual({*first, *second, *third}, set(self.close(12)))

    def test_a_run_by_hand_with_no_more_to_show_changes_nothing(self):
        self.fleet(4)
        self.on("2027-01-04")
        before = {p: p.read_bytes() for p in self.root.rglob("*.md")}
        self.on("2027-01-05", "workflow_dispatch")
        self.on("2027-04-05")
        self.assertEqual({p: p.read_bytes() for p in self.root.rglob("*.md")}, before)

    def test_between_turns_only_a_link_that_no_longer_holds_is_replaced(self):
        self.fleet(9)
        shown = self.on("2027-01-04")
        self.write({f"docs/A{n}.md": self.about("harbour") for n in range(5)})
        self.assertEqual(self.on("2027-01-11"), shown, "a page added since waits its turn")
        (self.root / f"docs/{shown[0]}.md").unlink()
        self.write({f"docs/{shown[1]}.md": self.about("harbour", status="draft")})
        after = self.on("2027-01-18")
        self.assertEqual(after[:2], shown[2:])
        self.assertEqual(len(after), 4)
        self.write({f"docs/{shown[2]}.md": self.about("harbour").replace("About", "On")})
        self.assertEqual(self.on("2027-01-25"), after)
        self.assertIn(f"- [{shown[2]}]({shown[2]}.md): On harbour.", self.text("docs/Ships.md"))

    def text(self, path):
        return (self.root / path).read_text("utf-8")

    def test_between_turns_a_page_added_fills_an_empty_place(self):
        self.fleet(2)
        self.assertEqual(self.on("2027-01-04"), ["M00", "M01"])
        self.write({"docs/A.md": self.about("harbour")})
        self.assertEqual(self.on("2027-01-11"), ["M00", "M01", "A"])

    def test_a_page_no_longer_close_goes_with_the_next_turn(self):
        self.fleet(2)
        self.on("2027-01-04")
        self.write({"docs/M00.md": self.about("stripes")})
        self.assertEqual(self.on("2027-01-11"), ["M00", "M01"])
        self.assertEqual(self.on("2027-04-05"), ["M01"])

    def test_what_is_in_code_or_a_comment_is_not_read(self):
        body = "\n```markdown\n## 🔗 See Also\n\n[x](Engines.md)\n```\n"
        body += "\n<!-- [y](Clouds.md)\n## See Also\n-->\n\nA `<!--` opens one.\n"
        files = {
            "docs/Ships.md": self.about("harbour", body=body),
            "docs/Boats.md": self.about("harbour"),
            **self.crowd(),
        }
        text = self.pages(files)["docs/Ships.md"]
        self.assertEqual(self.picks(text), ["Boats"])
        self.assertIn(f"{body}\n---\n\n## 🔗 See Also\n\n{index.PICKED}\n", text)

    def test_drafts_old_pages_templates_and_readmes_are_not_linked(self):
        files = {
            "docs/Ships.md": self.about("harbour"),
            "docs/Draft.md": self.about("harbour", status="draft"),
            "docs/Old.md": self.about("harbour", status="deprecated"),
            "docs/Form.md": self.about("harbour", type="template"),
            "docs/deep/README.md": self.about("harbour"),
            **self.crowd(),
        }
        text = self.pages(files)
        self.assertEqual(text["docs/Form.md"], files["docs/Form.md"])
        self.assertEqual(self.picks(text["docs/Ships.md"]), [])
        self.assertEqual(self.picks(text["docs/deep/README.md"]), ["Ships"])
        self.assertEqual(self.picks(text["docs/Draft.md"]), ["Ships"])

    def test_only_a_decision_in_force_is_linked(self):
        for status in ("Proposed", "Accepted", "Rejected", "Superseded", "Deprecated"):
            with self.subTest(status):
                files = {
                    "docs/Ships.md": self.about("harbour"),
                    "docs/Choice.md": self.about("harbour", status=status),
                    **self.crowd(),
                }
                picked = self.picks(self.pages(files)["docs/Ships.md"])
                self.assertEqual(picked, ["Choice"] if status == "Accepted" else [])

    def test_the_block_goes_once_nothing_is_picked(self):
        also = f"\n---\n\n## 🔗 See Also\n\n- [X](https://example.com): why.\n\n{index.PICKED}\n\n"
        also += f"- [Boats](Boats.md): Gone.\n\n{index.END}\n"
        text = self.pages({"docs/Ships.md": self.about("harbour", also), **self.crowd()})
        block = f"\n{index.PICKED}\n\n{self.UP}\n\n{index.END}\n"
        self.assertIn(f": why.\n{block}{self.FOOT}", text["docs/Ships.md"])

    def test_no_wrapped_line_starts_a_list_of_its_own(self):
        for mark in ("-", "+", "*", "12.", "#", ">"):
            said = f"{'word ' * 9}and x {mark} y more"
            for shift in range(24):
                with self.subTest(mark=mark, shift=shift):
                    path = Path("docs") / f"{'folder' * 5}{'x' * shift}" / "P.md"
                    lines = index.item(path, said, Path("docs")).split("\n")
                    self.assertTrue(all(len(x) <= 101 + len(mark) for x in lines))
                    self.assertFalse([x for x in lines[1:] if x.split()[0] == mark])
                    self.assertEqual(
                        " ".join(x.strip() for x in lines).split(": ", 1)[1], said + "."
                    )

    def test_line_endings_stay(self):
        files = {f"docs/{n}.md": self.about("harbour") for n in ("Ships", "Boats")}
        files = {
            path: text.replace("\n", "\r\n") for path, text in {**files, **self.crowd()}.items()
        }
        text = self.pages(files)["docs/Ships.md"]
        self.assertIn("See Also", text)
        self.assertEqual(text.count("\n"), text.count("\r\n"))

    def test_without_the_index_no_page_changes(self):
        near = {f"docs/{n}.md": self.about("harbour") for n in ("Ships", "Boats")}
        self.write({**near, **self.crowd()})
        self.assertEqual(index.related(self.root).fresh, {})

    def test_a_block_with_no_end_stops_the_run_and_names_the_page(self):
        also = f"\n## 🔗 See Also\n\n{index.PICKED}\n\n- [Boats](Boats.md)\n"
        self.write({"docs/README.md": EMPTY, "docs/Ships.md": self.about("harbour", also)})
        with self.assertRaisesRegex(ValueError, "docs/Ships.md: a See Also block starts"):
            index.related(self.root)


class GitHub:
    """A repository on GitHub, as the calls the script makes see it, with its git data real."""

    def __init__(self, folder, files, **about):
        self.git_dir = Path(folder)
        self.about = {"default_branch": "Development", "has_issues": True, **about}
        self.issues, self.pulls, self.calls, self.fails = [], [], [], {}
        self.labels = set(index.REPORT_LABELS)
        self.types, self.fields = ["Bug", index.REPORT_TYPE], []
        self.git("init", "-q", "--bare", f"--object-format={self.about.pop('ids', 'sha256')}")
        self.base = self.commit(self.tree(files), "docs(x): 📇 start", [], "ada@example.com")
        self.git("update-ref", "refs/heads/Development", self.base)

    def git(self, *args, data=None):
        who = {f"GIT_{r}_{k}": v for r in ("AUTHOR", "COMMITTER") for k, v in self.who.items()}
        env = {"PATH": os.environ["PATH"], "GIT_CONFIG_GLOBAL": os.devnull, **who}
        r = subprocess.run(
            ["git", *args], cwd=self.git_dir, env=env, input=data, capture_output=True, check=True
        )
        return r.stdout.decode("utf-8").strip()

    who = {"NAME": "x", "EMAIL": "x@example.com"}

    def tree(self, files, under=None):
        """The tree that holds FILES, over those of the tree UNDER."""
        have = {}
        if under:
            for line in self.git("ls-tree", "-r", "-z", under).split("\0"):
                if line:
                    meta, path = line.split("\t")
                    have[path] = meta.split()[2]
        for path, text in files.items():
            have[path] = self.git("hash-object", "-w", "--stdin", data=text.encode("utf-8"))
        return self.nested(have)

    def nested(self, have):
        here, below = [], {}
        for path, sha in have.items():
            first, _, rest = path.partition("/")
            if rest:
                below.setdefault(first, {})[rest] = sha
            else:
                here.append(f"100644 blob {sha}\t{first}\0")
        here += [f"040000 tree {self.nested(sub)}\t{name}\0" for name, sub in below.items()]
        return self.git("mktree", "-z", data="".join(here).encode("utf-8"))

    def commit(self, tree, message, parents, email):
        self.who = {"NAME": email.split("@")[0], "EMAIL": email}
        above = [arg for parent in parents for arg in ("-p", parent)]
        return self.git("commit-tree", tree, *above, data=message.encode("utf-8"))

    def head(self, branch=JOB.branch):
        found = self.git("for-each-ref", "--format=%(objectname)", f"refs/heads/{branch}")
        return found or None

    def show(self, sha, path):
        return self.git("show", f"{sha}:{path}")

    def shown(self, issue):
        """ISSUE as GitHub gives it: a label is more than its name."""
        return {**issue, "labels": [{"name": name} for name in issue["labels"]]}

    def answer(self, method, path, body):
        """The answer to one call, or None for a 404."""
        if path == "graphql":
            assert body["variables"] == dict(zip(("owner", "name"), REPO.split("/"), strict=True))
            return {"data": {"repository": {"issueFields": {"nodes": self.fields}}}}
        path, _, query = path.removeprefix(f"repos/{REPO}").partition("?")
        query = dict(urllib.parse.parse_qsl(query))
        if (method, path) == ("GET", ""):
            return {"private": False, **self.about}
        if (method, path) == ("GET", "/pulls"):
            return [p for p in self.pulls if query["head"] == f"owner:{p['branch']}"]
        if (method, path) == ("GET", "/issues"):
            return [self.shown(i) for i in self.issues if i["user"]["login"] == query["creator"]]
        if path == "/issue-types":
            return [{"name": name} for name in self.types]
        if path.startswith("/labels/"):
            name = urllib.parse.unquote(path.removeprefix("/labels/"))
            return {"name": name} if name in self.labels else None
        if (method, path) == ("GET", "/commits"):
            titles = self.git("log", "--format=%s", query["sha"]).split("\n")
            return [{"commit": {"message": title}} for title in titles]
        if (method, path) == ("POST", "/issues"):
            number = len(self.issues) + len(self.pulls) + 1
            assert set(body["labels"]) <= self.labels, "GitHub makes a label it lacks"
            user = {"login": index.BOT}
            self.issues.append({"number": number, "state": "open", "user": user, **body})
            return self.shown(self.issues[-1])
        if method == "POST" and path.endswith("/issue-field-values"):
            assert body["issue_field_values"], "an empty list clears every value"
            issue = next(i for i in self.issues if i["number"] == int(path.split("/")[-2]))
            named = {int(field["fullDatabaseId"]): field["name"] for field in self.fields if field}
            held = {v["issue_field_name"]: v for v in issue.get("issue_field_values", [])}
            for given in body["issue_field_values"]:
                name = named[given["field_id"]]
                held[name] = {"issue_field_name": name, "value": given["value"]}
            issue["issue_field_values"] = [*held.values()]
            return issue["issue_field_values"]
        if method == "PATCH" and path.startswith("/issues/"):
            issue = next(i for i in self.issues if i["number"] == int(path.split("/")[-1]))
            issue.update(body)
            return issue
        if (method, path) == ("POST", "/git/trees"):
            files = {f["path"]: f["content"] for f in body["tree"]}
            return {"sha": self.tree(files, body["base_tree"])}
        if (method, path) == ("POST", "/git/commits"):
            args = body["tree"], body["message"], body["parents"], index.BOT_EMAIL
            return {"sha": self.commit(*args)}
        if (method, path) == ("POST", "/git/refs"):
            self.git("update-ref", body["ref"], body["sha"], "")
            return {}
        if found := re.fullmatch(r"/git/commits/([0-9a-f]+)", path):
            sha = found[1]
            shown = self.git("show", "-s", "--format=%T%n%P%n%ae%n%B", sha).split("\n", 3)
            parents = [{"sha": p} for p in shown[1].split()]
            author = {"email": shown[2]}
            tree = {"sha": shown[0]}
            message = shown[3]
            return dict(sha=sha, tree=tree, parents=parents, author=author, message=message)
        branch = path.removeprefix("/git/refs/heads/").removeprefix("/git/ref/heads/")
        tip = self.head(branch)
        if not tip:
            return None
        if method == "GET":
            return {"object": {"sha": tip}}
        if method == "PATCH":
            assert body["force"] is True
            self.git("update-ref", f"refs/heads/{branch}", body["sha"])
            return {}
        assert method == "DELETE", (method, path)
        self.git("update-ref", "-d", f"refs/heads/{branch}")
        return {}

    def run(self, args, **given):
        """Stands in for subprocess.run on a gh call."""
        assert args[:3] == ["gh", "api", "-X"], args
        method, path = args[3], args[4]
        self.calls.append((method, path.partition("?")[0]))
        for (verb, part), status in self.fails.items():
            if verb == method and part in path:
                return subprocess.CompletedProcess(args, 1, "", f"gh: No (HTTP {status})")
        body = json.loads(given["input"]) if "--input" in args else None
        found = self.answer(method, path, body)
        if found is None:
            return subprocess.CompletedProcess(args, 1, "", "gh: Not Found (HTTP 404)")
        found = [found] if "--slurp" in args else found
        said = "" if method == "DELETE" else json.dumps(found)
        return subprocess.CompletedProcess(args, 0, said, "")

    def writes(self):
        return [call for call in self.calls if call[0] != "GET" and call[1] != "graphql"]


STALE = {"docs/README.md": EMPTY, "docs/A.md": page("One: more"), "docs/B.md": page("Two")}


class Runs(Docs):
    """Runs of the script on a checkout, against a pretend GitHub."""

    def github(self, files=STALE, **about):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.write(files)
        subprocess.run(["git", "init", "-q", "."], cwd=self.root, check=True)
        return GitHub(folder.name, files, **about)

    def go(self, github, code=0, job="documentation-index", cron="", event="schedule"):
        """One run of the script on the checkout, against GITHUB. Gives its log and summary."""
        github.calls.clear()
        summary = self.root / "summary.md"
        summary.write_text("", "utf-8")
        env = {
            "JOB": job,
            "SCHEDULE": cron,
            "GITHUB_EVENT_NAME": event,
            "REPOSITORY": REPO,
            "SERVER_URL": SERVER,
            "BASE_SHA": github.base,
            "GITHUB_STEP_SUMMARY": str(summary),
        }
        log, status, before = io.StringIO(), 0, os.getcwd()
        real = subprocess.run
        fake = mock.patch.object(
            index.subprocess,
            "run",
            lambda args, **k: (github.run if args[0] == "gh" else real)(args, **k),
        )
        os.chdir(self.root)
        try:
            with mock.patch.dict(os.environ, env), fake, contextlib.redirect_stdout(log):
                index.main()
        except SystemExit as stopped:
            status = stopped.code
        finally:
            os.chdir(before)
        self.assertEqual(status, code, log.getvalue())
        text = summary.read_text("utf-8")
        self.assertEqual(text.count("### "), 1 + text.count("#### "), "one heading for the job")
        return log.getvalue(), text

    def merge(self, github):
        """The person opens the pull request and merges it: GitHub closes the issue it names and
        deletes the branch."""
        sha = github.head()
        tree = github.git("rev-parse", f"{sha}^{{tree}}")
        title = github.git("show", "-s", "--format=%s", sha)
        github.base = github.commit(tree, title, [github.base], "ada@example.com")
        github.git("update-ref", "refs/heads/Development", github.base)
        github.git("update-ref", "-d", f"refs/heads/{JOB.branch}")
        for issue in github.issues:
            issue["state"] = "closed"
        self.write({"docs/README.md": github.show(github.base, "docs/README.md") + "\n"})

    def link(self, issue):
        address = re.search(
            r"\[Open the pull request\]\((https://github.com/\S+)\)", issue["body"]
        )[1]
        where, _, query = address.partition("?")
        return address, where, dict(urllib.parse.parse_qsl(query))


class Offers(Runs):
    def test_a_stale_index_waits_on_a_branch_with_one_issue_that_links_its_pull_request(self):
        for ids in ("sha256", "sha1"):
            with self.subTest(ids):
                github = self.github(ids=ids)
                before = (self.root / "docs/README.md").read_bytes()
                _, summary = self.go(github)
                sha = github.head()
                self.assertEqual(github.git("rev-parse", f"{sha}^"), github.base)
                changed = github.git("diff", "--name-only", github.base, sha)
                self.assertEqual(changed, "docs/README.md")
                self.assertIn("| [A](A.md)", github.show(sha, "docs/README.md"))
                self.assertEqual(before, (self.root / "docs/README.md").read_bytes())
                [issue] = github.issues
                self.assertEqual((issue["title"], issue["state"]), (JOB.issue, "open"))
                _, where, query = self.link(issue)
                self.assertEqual(
                    where, f"{SERVER}/{REPO}/compare/Development...docs/documentation-index"
                )
                self.assertEqual(query["title"], github.git("show", "-s", "--format=%s", sha))
                self.assertIn(f"Pass on `{sha}`", query["body"])
                self.assertIn(f"Closes: #{issue['number']}", query["body"])
                self.assertIn("out of date", summary)
                self.assertEqual(github.git("fsck", "--strict"), "")

    def test_the_commit_is_the_bot_s_and_signed_off_by_it(self):
        github = self.github()
        self.go(github)
        body = github.git("show", "-s", "--format=%B", github.head()).strip()
        self.assertEqual(body.split("\n")[-1], f"Signed-off-by: {index.BOT} <{index.BOT_EMAIL}>")

    @needs_yq
    def test_the_issue_reads_as_the_documentation_report_form_and_takes_its_label(self):
        found = index.Found(["docs/A.md"], {"docs/A.md": "x"}, ["docs/B.md"])
        for job in index.JOBS.values():
            with self.subTest(job.name):
                offer = index.Offer.__new__(index.Offer)
                offer.job, offer.default, offer.base = job, "Development", "a" * 40
                offer.server, offer.repo = SERVER, REPO
                body = offer.said(found, "https://github.com/x")
                self.assertEqual(misfiled("Documentation-Report.yml", body), [])
                for words in (job.stale, job.why, job.cost, job.left, job.doubt):
                    self.assertIn(words, body)
        for labels in ([*index.REPORT_LABELS], ["priority: low"], []):
            with self.subTest(labels=labels):
                github = self.github()
                github.labels = set(labels)
                self.go(github)
                self.assertEqual(github.issues[0]["labels"], labels)

    def test_the_issue_takes_the_form_s_type_and_the_fields_its_owner_has(self):
        def one(name, *options):
            """A field with OPTIONS to pick from, as GitHub's GraphQL gives it."""
            return {"fullDatabaseId": str(len(name)), "name": name, "options": [*options]}

        low, high = {"name": "Low"}, {"name": "High"}
        text = {"fullDatabaseId": "30", "name": "Found"}
        for case, types, fields, given in (
            ("all", [index.REPORT_TYPE], [one("Priority", high, low), one("Effort", low), text], 3),
            ("a date, which it leaves", [index.REPORT_TYPE], [{}, None, one("Priority", low)], 1),
            ("an option renamed", [index.REPORT_TYPE], [one("Priority", high)], 0),
            ("no such type", ["Bug"], [one("Priority", low)], 1),
            ("neither", [], [], 0),
        ):
            with self.subTest(case):
                github = self.github()
                github.types, github.fields = types, fields
                _, summary = self.go(github)
                [issue] = github.issues
                form = index.REPORT_TYPE if index.REPORT_TYPE in types else None
                self.assertEqual(issue.get("type"), form)
                values = self.values(issue)
                self.assertEqual(len(values), given)
                if given:
                    self.assertEqual(values["Priority"], "Low")
                if case == "all":
                    self.assertEqual(values["Found"], f"Development at {github.base[:12]}")
                self.assertIn("out of date", summary)

    @staticmethod
    def values(issue):
        return {v["issue_field_name"]: v["value"] for v in issue.get("issue_field_values", [])}

    def test_a_later_run_keeps_what_a_person_chose_and_moves_the_commit(self):
        github = self.github()
        low, high = {"name": "Low"}, {"name": "High"}
        github.fields = [
            {"fullDatabaseId": "1", "name": "Priority", "options": [high, low]},
            {"fullDatabaseId": "2", "name": "Effort", "options": [high, low]},
            {"fullDatabaseId": "3", "name": "Found"},
        ]
        self.go(github)
        [issue] = github.issues
        priority = {"issue_field_name": "Priority", "value": "High"}
        issue.update(type={"name": "Task"}, assignees=[], issue_field_values=[priority])
        github.base = "f" * 40
        offer = index.Offer.__new__(index.Offer)
        offer.job, offer.path, offer.repo = JOB, f"repos/{REPO}", REPO
        offer.default, offer.base = "Development", github.base
        with mock.patch.object(index.subprocess, "run", github.run):
            offer.sort(github.shown(issue))
        self.assertEqual(
            self.values(issue),
            {"Priority": "High", "Effort": "Low", "Found": "Development at ffffffffffff"},
        )
        self.assertEqual((issue["type"], issue["assignees"]), ({"name": "Task"}, []))

    def test_the_issue_is_assigned_to_the_owner_unless_that_is_an_organization(self):
        for owner, given in (
            ({"login": "ada", "type": "User"}, ["ada"]),
            ({"login": "acme", "type": "Organization"}, []),
            (None, []),
        ):
            with self.subTest(owner):
                github = self.github(owner=owner)
                self.go(github)
                self.assertEqual(github.issues[0]["assignees"], given)

    def test_a_type_github_refuses_warns_and_an_optional_field_it_refuses_does_not(self):
        for call, warns in ((("GET", "/issue-types"), True), (("POST", "graphql"), False)):
            with self.subTest(call):
                github = self.github()
                github.fails = {call: 403}
                log, _ = self.go(github)
                self.assertEqual("#1 has no type, since GitHub did not take it:" in log, warns)
                self.assertEqual("#1: its optional fields stay as they are (" in log, not warns)
                self.assertEqual("::warning" in log, warns)
                self.assertIn("Open the pull request", github.issues[0]["body"])

    def test_the_issue_shows_each_file_with_its_link_and_the_lines_that_change(self):
        github = self.github()
        with mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "77"}):
            self.go(github)
        body = github.issues[0]["body"]
        self.assertIn(
            f"| [`docs/README.md`]({SERVER}/{REPO}/blob/{github.base}/docs/README.md) | ", body
        )
        self.assertIn("\n```diff\n--- docs/README.md\n+++ docs/README.md\n@@", body)
        self.assertIn("\n+| [A](A.md)", body)
        self.assertIn(f"in [this run]({SERVER}/{REPO}/actions/runs/77).", body)

    def test_the_lines_shown_stay_short_enough_for_an_issue_and_inside_their_fence(self):
        fresh = {"docs/A.md": "````\nx\n````\n"}
        fresh |= {f"docs/{n}.md": "word " * 1000 for n in range(300)}
        with mock.patch.object(index, "SHOWN", 12_000):
            counts, shown = index.changes(fresh)
        self.assertEqual(len(counts), 301)
        self.assertEqual(counts["docs/A.md"], (3, 0))
        self.assertTrue(shown.startswith("```````diff\n--- docs/A.md\n"))
        self.assertIn("The 298 files left out here", shown)
        offer = index.Offer.__new__(index.Offer)
        offer.job, offer.default = index.JOBS["related-links"], "Development"
        offer.base, offer.server, offer.repo = "a" * 64, SERVER, REPO
        body = offer.said(index.Found([], fresh, []), "https://github.com/" + "x" * 8000)
        self.assertIn("…and 251 more", body)
        self.assertLess(len(body), 65_536)

    def test_a_second_run_with_nothing_changed_since_leaves_the_branch(self):
        github = self.github()
        self.go(github)
        sha, body = github.head(), github.issues[0]["body"]
        self.go(github)
        self.assertEqual((github.head(), github.issues[0]["body"]), (sha, body))
        self.assertNotIn(("POST", f"repos/{REPO}/git/commits"), github.calls)
        self.assertEqual(len(github.issues), 1)

    def test_a_page_changed_since_writes_the_branch_again_on_the_present_base(self):
        github = self.github()
        self.go(github)
        first = github.head()
        files = {**STALE, "docs/C.md": page("Three")}
        self.write(files)
        github.base = github.commit(github.tree(files), "x", [github.base], "ada@example.com")
        self.go(github)
        self.assertNotEqual(github.head(), first)
        self.assertEqual(github.git("rev-parse", f"{github.head()}^"), github.base)
        self.assertIn("| [C](C.md)", github.show(github.head(), "docs/README.md"))
        self.assertIn(github.head(), self.link(github.issues[0])[2]["body"])

    def test_a_commit_that_leaves_every_file_as_it_was_still_moves_the_branch_onto_it(self):
        github = self.github()
        self.go(github)
        tree = github.git("rev-parse", f"{github.base}^{{tree}}")
        github.base = github.commit(tree, "empty", [github.base], "ada@example.com")
        self.go(github)
        self.assertEqual(github.git("rev-parse", f"{github.head()}^"), github.base)

    def test_once_merged_it_is_up_to_date_and_the_next_change_reopens_the_same_issue(self):
        github = self.github()
        self.go(github)
        title = github.git("show", "-s", "--format=%s", github.head())
        self.merge(github)
        _, summary = self.go(github)
        self.assertIn("✅ Documentation index: up to date", summary)
        self.assertEqual(github.writes(), [])
        files = {"docs/README.md": (self.root / "docs/README.md").read_text("utf-8")}
        files.update({**STALE, "docs/C.md": page("Three"), **files})
        self.write(files)
        tree = github.tree(files)
        github.base = github.commit(tree, "docs(c): 🧭 x", [github.base], "ada@example.com")
        self.go(github)
        [issue] = github.issues
        self.assertEqual(issue["state"], "open")
        self.assertNotEqual(github.git("show", "-s", "--format=%s", github.head()), title)

    def test_an_index_brought_up_to_date_by_hand_closes_the_issue_and_removes_the_branch(self):
        github = self.github()
        self.go(github)
        text = github.show(github.head(), "docs/README.md") + "\n"
        self.write({"docs/README.md": text})
        _, summary = self.go(github)
        self.assertEqual(github.issues[0]["state"], "closed")
        self.assertIsNone(github.head())
        self.assertIn("Its issue is closed.", summary)

    def test_an_open_pull_request_is_left_alone(self):
        github = self.github()
        self.go(github)
        github.pulls.append({"number": 7, "branch": JOB.branch})
        self.write({"docs/C.md": page("Three")})
        _, summary = self.go(github)
        self.assertEqual(github.writes(), [])
        self.assertIn("[#7](https://github.com/owner/repo/pull/7)", summary)

    def test_a_person_s_commit_on_the_branch_is_never_overwritten_or_deleted(self):
        github = self.github()
        self.go(github)
        tip = github.head()
        theirs = github.commit(github.tree({"x": "y"}), "mine", [tip], "ada@example.com")
        github.git("update-ref", f"refs/heads/{JOB.branch}", theirs)
        self.write({"docs/C.md": page("Three")})
        log, _ = self.go(github)
        self.assertIn("::warning title=Documentation index::The branch", log)
        self.assertEqual((github.head(), github.writes()), (theirs, []))
        self.write({"docs/README.md": index.written(self.root).fresh["docs/README.md"]})
        self.go(github)
        self.assertEqual(github.head(), theirs)

    def test_each_issue_has_a_title_of_its_own_that_starts_with_the_form_s_emoji(self):
        titles = [job.issue for job in index.JOBS.values()]
        self.assertEqual(len(set(titles)), len(titles))
        self.assertEqual([t for t in titles if not t.startswith("📚 ")], [])

    def test_another_s_issue_or_a_pull_request_with_the_title_is_not_taken_for_its_own(self):
        github = self.github()
        given = {"state": "open", "labels": []}
        github.issues += [
            {"number": 1, "title": JOB.issue, "user": {"login": "ada"}, **given},
            {
                "number": 2,
                **given,
                "title": JOB.issue,
                "user": {"login": index.BOT},
                "pull_request": {},
            },
        ]
        self.go(github)
        self.assertEqual([i["number"] for i in github.issues], [1, 2, 3])

    def test_with_issues_off_the_summary_holds_the_link(self):
        github = self.github(has_issues=False)
        log, summary = self.go(github)
        self.assertIn("::warning", log)
        self.assertIn("/compare/Development...docs/documentation-index?quick_pull=1", summary)
        self.assertNotIn("Closes", urllib.parse.unquote(summary))
        self.write({"docs/README.md": index.written(self.root).fresh["docs/README.md"]})
        self.go(github)
        self.assertNotIn("issues", str(github.calls))

    def test_each_title_takes_an_emoji_no_recent_title_holds_then_the_one_unused_longest(self):
        github = self.github()
        offer = mock.Mock(path=f"repos/{REPO}", base="x", job=JOB)
        for used, chosen in (
            ("", JOB.emoji[0]),
            (JOB.emoji[0], JOB.emoji[1]),
            (JOB.emoji, JOB.emoji[-1]),
            (JOB.emoji[1:] + JOB.emoji[0], JOB.emoji[0]),
        ):
            with self.subTest(used):
                commits = [{"commit": {"message": f"docs(x): {e} y\n\n📇"}} for e in used]
                with mock.patch.object(index, "api", return_value=commits):
                    title = index.Offer.title(offer)
                self.assertEqual(title.split()[1], chosen)
                self.assertLessEqual(len(title), 65)
        self.go(github)
        self.assertNotIn("📇", github.git("show", "-s", "--format=%s", github.head()))

    def test_the_link_stays_short_enough_to_open_however_much_changed(self):
        long = "a" * 80
        files = {f"docs/{long}{n}/README.md": EMPTY for n in range(40)}
        files.update({f"docs/{long}{n}/é.md": page() for n in range(40)})
        github = self.github(files)
        self.go(github)
        address, _, _ = self.link(github.issues[0])
        self.assertLess(len(address), 8000)
        for part in github.issues[0]["body"].split("say nothing:"):
            self.assertIn("- …and 30 more", part)
            self.assertEqual(part.count("\n- `docs/"), 10)

    def test_a_repository_without_the_block_passes_and_calls_nothing(self):
        github = self.github({"docs/README.md": "# Mine\n"})
        for job in index.JOBS:
            with self.subTest(job):
                log, summary = self.go(github, job=job)
                self.assertIn(f"::notice title={index.JOBS[job].name}::", log)
                self.assertIn(f"{index.JOBS[job].name}: none here", summary)
                self.assertEqual(github.calls, [])

    def test_a_daily_schedule_waits_for_monday_and_calls_nothing(self):
        github = self.github()
        for day, waits in ((28, False), (29, True)):
            date = datetime.date(2026, 12, day)
            with self.subTest(date=date), mock.patch.object(index, "today", return_value=date):
                _, summary = self.go(github, cron="41 12 * * *")
                self.assertEqual("Documentation index: waits for Monday" in summary, waits)
                self.assertEqual(github.calls == [], waits)

    def test_only_a_daily_schedule_waits(self):
        sunday = datetime.date(2026, 12, 27)
        week = [sunday + datetime.timedelta(n) for n in range(7)]
        for cron, worked in (
            ("41 12 * * *", 1),
            ("0 */6 * * *", 1),
            ("41 12 * * 3", 7),
            ("41 12 * * 1-5", 7),
            ("41 12 1 * *", 7),
            ("", 7),
        ):
            with self.subTest(cron=cron):
                self.assertEqual(sum(not index.waits(cron, day) for day in week), worked)

    def test_each_job_offers_its_own_part_on_a_branch_and_issue_of_its_own(self):
        files = {
            "README.md": "# Mine\n",
            "docs/README.md": EMPTY,
            "docs/A.md": page("One", keywords="[harbour]") + "\nSee [B](B.md).\n",
            "docs/B.md": page("Two", keywords="[harbour]"),
            "docs/C.md": page("Three", status="draft"),
        }
        github = self.github(files)
        offers = {name: job for name, job in index.JOBS.items() if job.branch}
        for job in offers:
            self.go(github, job=job)
        self.assertEqual(
            sorted(i["title"] for i in github.issues), sorted(j.issue for j in offers.values())
        )
        for job, paths in (
            ("documentation-index", "docs/README.md"),
            ("related-links", "README.md\ndocs/A.md\ndocs/B.md\ndocs/C.md\ndocs/README.md"),
            ("license-section", "README.md"),
            ("status-notices", "docs/C.md"),
        ):
            with self.subTest(job):
                about = index.JOBS[job]
                sha = github.head(about.branch)
                self.assertEqual(github.git("diff", "--name-only", github.base, sha), paths)
                issue = next(i for i in github.issues if i["title"] == about.issue)
                _, where, query = self.link(issue)
                self.assertTrue(where.endswith(f"Development...{about.branch}"))
                self.assertIn(f"Pass on `{sha}`: {about.name}, ", query["body"])
                self.assertIn(about.bullet, query["body"])
                for emoji in about.emoji:
                    self.assertLessEqual(len(about.subject.format(emoji)), 65)
                self.go(github, job=job)
                self.assertEqual(github.head(about.branch), sha)

    def test_links_moved_on_by_hand_wait_for_a_person_until_a_scheduled_run(self):
        near = page("One", keywords="[harbour, tides, anchors, sails, ropes]")
        files = {"docs/README.md": EMPTY, **{f"docs/M{n}.md": near for n in range(9)}}
        others = [f"{a}{b}{a}{b}" for a in "abcdef" for b in "klmnop"]
        files |= {f"docs/{w}.md": page(w, keywords=f"[{w}]") for w in others}
        self.write(files)
        with mock.patch.dict(os.environ, {"REPOSITORY": REPO, "SERVER_URL": SERVER}):
            self.write(index.related(self.root).fresh)
        files = {path: (self.root / path).read_text("utf-8") for path in files}
        github, job = self.github(files), index.JOBS["related-links"]
        self.go(github, job="related-links")
        self.assertIsNone(github.head(job.branch), "nothing is due")
        for _ in range(2):
            self.go(github, job="related-links", event="workflow_dispatch")
            sha = github.head(job.branch)
            self.assertIn(": turn 1 -->", github.show(sha, "docs/M0.md"))
        self.assertEqual([i["state"] for i in github.issues], ["open"])
        self.go(github, job="related-links")
        self.assertIsNone(github.head(job.branch))
        self.assertEqual([i["state"] for i in github.issues], ["closed"])

    def test_a_refused_call_fails_the_run_and_names_the_call(self):
        for call in (("POST", "/git/refs"), ("POST", "/issues"), ("GET", "/git/ref/heads")):
            with self.subTest(call):
                github = self.github()
                github.fails = {call: 403}
                log, summary = self.go(github, code=1)
                self.assertIn(f"::error title=Documentation index::{call[0]} repos/{REPO}", log)
                self.assertIn("❌ Documentation index: could not finish", summary)

    def test_a_run_that_stopped_halfway_is_finished_by_the_next(self):
        github = self.github()
        github.fails = {("PATCH", "/issues/"): 502}
        self.go(github, code=1)
        github.fails = {}
        self.go(github)
        self.assertEqual(len(github.issues), 1)
        self.assertIn("quick_pull=1", github.issues[0]["body"])

    def test_on_a_computer_it_writes_the_files_and_calls_nothing(self):
        github = self.github()
        with mock.patch.dict(os.environ, {"PATH": os.environ["PATH"]}, clear=True):
            r = subprocess.run(
                ["python3", "-I", str(SCRIPT)], cwd=self.root, capture_output=True, text=True
            )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("written: docs/README.md", r.stdout)
        for name in ("License section", "Repository links"):
            self.assertIn(f"{name}: it needs GitHub's answers", r.stdout)
        self.assertEqual(index.written(self.root).fresh, {})
        self.assertEqual(github.calls, [])


class RepositoryLinks(Runs):
    """The links to the owner's repositories, followed on a GitHub that holds one other, `rules`."""

    HERE = f"{SERVER}/{REPO.split('/')[0]}"
    GUIDE = "# 📏 Guide\n\n## 🧪 Tests & Checks\n\n## `Two` words\n\n## Same\n\n## Same\n"

    def follow(self, text, code=0, private=False, **more):
        """One run over a page that holds TEXT. Gives the GitHub, the log and the summary."""
        github = self.github({"docs/A.md": text}, private=private)
        other = self.github({"docs/A-&-B.md": self.GUIDE, "LICENSE": "x"})
        self.write({"docs/A.md": text})
        subprocess.run(["git", "add", "docs"], cwd=self.root, check=True)
        real, start = github.answer, f"repos/{REPO.split('/')[0]}/rules"

        def answer(method, path, body):
            if path == start:
                return {"private": False, "default_branch": "Development"}
            if path.startswith(f"{start}/branches/"):
                return {"name": "Release"} if path.endswith("/Release") else None
            if not path.startswith(f"{start}/"):
                return (
                    None
                    if path.startswith("repos/") and REPO not in path
                    else real(method, path, body)
                )
            what, _, name = path.removeprefix(f"{start}/git/").partition("/")
            if what == "blobs":
                text = other.git("cat-file", "blob", name).encode("utf-8")
                return {"content": base64.b64encode(text).decode("ascii")}
            self.assertEqual(what, "trees")
            ref = name.partition("?")[0]
            if ref in ("Release", "v0.9.0"):
                return {"tree": [{"path": "docs", "sha": ""}], "truncated": False}
            if ref not in ("HEAD", "v1.0.0", "Development"):
                return None
            names = ("-r", "-t", "--format=%(path)%x00%(objectname)", other.base)
            rows = [line.split("\0") for line in other.git("ls-tree", *names).split("\n")]
            return {"tree": [{"path": p, "sha": s} for p, s in rows], "truncated": False}

        github.answer = answer
        return github, *self.go(github, code, "repository-links", **more)

    def test_a_link_that_leads_somewhere_is_passed(self):
        for link in (
            "rules",
            "rules.git",
            "rules#readme",
            "rules/issues/7",
            "rules/tree/HEAD",
            "rules/tree/HEAD/docs",
            "rules/tree/HEAD/docs/",
            "rules/blob/v1.0.0/LICENSE",
            "rules/blob/HEAD/docs/A-&-B.md",
            "rules/blob/HEAD/docs/A-%26-B.md",
            "rules/blob/HEAD/docs/A-&-B.md#-guide",
            "rules/blob/HEAD/docs/A-&-B.md#-tests--checks",
            "rules/blob/HEAD/docs/A-&-B.md#two-words",
            "rules/blob/HEAD/docs/A-&-B.md#same-1",
            "rules/blob/HEAD/docs/A-&-B.md?plain=1#L10-L20",
        ):
            with self.subTest(link):
                github, _, summary = self.follow(
                    f"[a]({self.HERE}/{link}) and <{self.HERE}/{link}>"
                )
                self.assertIn("✅ Repository links: up to date", summary)
                self.assertEqual(github.writes(), [])

    def test_a_link_that_leads_nowhere_is_listed_with_its_line_and_why(self):
        for link, why in (
            ("gone", "No public repository has that name"),
            ("rules/blob/v9/LICENSE", "It has no long-lived branch, tag or commit v9"),
            ("rules/blob/HEAD/docs/B.md", "Nothing is at that path"),
            ("rules/blob/HEAD/docs/a-&-b.md", "Nothing is at that path"),
            (
                "rules/blob/HEAD/guides/A-&-B.md",
                "Nothing is at that path, but `docs/A-&-B.md` has its name",
            ),
            ("rules/tree/HEAD/tests", "Nothing is at that path"),
            (
                "rules/blob/HEAD/docs/A-&-B.md#same-2",
                "The page is there, but not that heading; the closest is `#same-1`",
            ),
            ("rules/blob/HEAD/docs/A-&-B.md#zzz", "The page is there, but not that heading"),
            (
                "rules/blob/Release/docs/A-&-B.md#same",
                "It is on `Development`, and waits for the promotion that brings it to `Release`",
            ),
            ("rules/blob/Release/docs/A-&-B.md#zzz", "Nothing is at that path"),
            ("rules/blob/v0.9.0/docs/A-&-B.md", "Nothing is at that path"),
        ):
            with self.subTest(link):
                github, log, summary = self.follow(f"One.\n\n[a]: {self.HERE}/{link}\n")
                [issue] = github.issues
                self.assertEqual(issue["title"], index.JOBS["repository-links"].issue)
                at = f"{SERVER}/{REPO}/blob/{github.base}/docs/A.md?plain=1#L3"
                row = f"| [`docs/A.md`]({at}), line 3 | `{self.HERE}/{link}` | {why} |"
                self.assertIn(row, issue["body"])
                self.assertIn(row, summary)
                self.assertIn("1 link to other repositories leads nowhere.", log)
                issues = f"repos/{REPO}/issues"
                self.assertEqual({call[1] for call in github.writes()}, {issues, f"{issues}/1"})

    def test_an_address_that_is_no_link_is_not_followed(self):
        gone = f"{self.HERE}/gone"
        for text in (
            f"`{gone}`",
            f"```\n{gone}\n```",
            f"<!-- {gone} -->",
            f"{self.HERE}/<name>",
            f"{self.HERE}/gone/blob/<ref>/a.md",
            f"{SERVER}/another/gone",
            "https://example.com/gone",
        ):
            with self.subTest(text):
                github, _, summary = self.follow(text)
                self.assertNotIn("to mend", summary)
                self.assertEqual(github.issues, [])

    def test_punctuation_after_an_address_is_not_part_of_it(self):
        text = (
            f"See {self.HERE}/rules. ({self.HERE}/rules) **{self.HERE}/rules**, {self.HERE}/rules/."
        )
        self.assertIn("up to date", self.follow(text)[2])

    def test_a_private_repository_passes_over_one_it_may_not_read(self):
        text = f"[a]({self.HERE}/gone) [b]({self.HERE}/gone/blob/HEAD/a.md)"
        self.assertIn("up to date", self.follow(text, private=True)[2])
        self.assertIn("2 links to mend", self.follow(text)[2])

    @needs_yq
    def test_one_issue_is_kept_and_closed_once_each_link_is_mended(self):
        github, _, _ = self.follow(f"[a]({self.HERE}/gone)")
        self.go(github, job="repository-links")
        self.assertEqual(github.writes(), [], "the same list is not written twice")
        self.write({"docs/A.md": f"[a]({self.HERE}/gone) [b]({self.HERE}/lost)"})
        self.go(github, job="repository-links")
        [issue] = github.issues
        self.assertIn("/lost`", issue["body"])
        self.assertEqual(misfiled("Documentation-Report.yml", issue["body"]), [])
        self.assertEqual(issue["labels"], [*index.REPORT_LABELS])
        self.write({"docs/A.md": f"[a]({self.HERE}/rules)"})
        self.go(github, job="repository-links")
        self.assertEqual([i["state"] for i in github.issues], ["closed"])
        self.assertNotIn(index.READY, issue["labels"])
        issue["labels"] += ["pinned", "status: awaiting release"]
        self.write({"docs/A.md": f"[a]({self.HERE}/gone)"})
        self.go(github, job="repository-links")
        self.assertEqual([i["state"] for i in github.issues], ["open"])
        self.assertEqual(set(issue["labels"]), {*index.REPORT_LABELS, "pinned"})

    def test_without_issues_the_summary_alone_lists_them(self):
        github = self.github({"docs/A.md": "x"}, has_issues=False)
        with (
            mock.patch.object(index, "followed", None),
            mock.patch.dict(
                index.JOBS,
                {
                    "repository-links": index.JOBS["repository-links"]._replace(
                        find=lambda root: index.Found(["A.md"], {"A.md": [(1, "gone", "no")]}, [])
                    )
                },
            ),
        ):
            _, summary = self.go(github, job="repository-links")
        self.assertIn("/gone` | No |", summary)
        self.assertEqual(github.writes(), [])

    def test_each_repository_and_page_is_asked_for_once(self):
        link = f"[a]({self.HERE}/rules/blob/HEAD/docs/A-&-B.md#same) "
        github, _, _ = self.follow(link * 9)
        asked = [path for _, path in github.calls if "/rules" in path]
        self.assertEqual(len(asked), 3, asked)

    def test_a_long_list_is_cut_to_what_an_issue_takes(self):
        text = "".join(f"[a]({self.HERE}/gone/blob/HEAD/{n}{'x' * 200}.md)\n" for n in range(90))
        body = self.follow(text)[0].issues[0]["body"]
        self.assertIn("| …and 30 more | | |", body)
        self.assertIn("90 links on 1 page lead nowhere.", body)
        self.assertLess(len(body), 65_536)

    def test_a_page_with_no_such_link_needs_nothing(self):
        github, _, summary = self.follow("One.")
        self.assertIn("➖ Repository links: none here", summary)
        self.assertEqual(github.writes(), [])


@needs_yq
class Workflow(unittest.TestCase):
    STEPS = {
        "documentation-index": "Write the index",
        "related-links": "Pick the related links",
        "license-section": "Write the License section",
        "status-notices": "Write the status notices",
        "repository-links": "Follow the links to other repositories",
    }

    def test_the_step_hands_the_script_what_it_reads(self):
        read = set(re.findall(r'environ\["(\w+)"\]', SCRIPT.read_text("utf-8")))
        self.assertEqual(set(self.STEPS), set(index.JOBS))
        for job, name in self.STEPS.items():
            with self.subTest(job):
                _, env = fake_gh.step("documentation-upkeep.yml", job, name)
                self.assertEqual(set(env), (read - {"GITHUB_STEP_SUMMARY"}) | {"GH_TOKEN"})
                self.assertEqual(env["JOB"], job)

    def test_a_failed_checkout_gives_the_job_its_one_heading(self):
        for job, about in index.JOBS.items():
            with self.subTest(job):
                name = "Say why the script did not run"
                script, _ = fake_gh.step("documentation-upkeep.yml", job, name)
                result = fake_gh.run(script, {})
                self.assertEqual(result.code, 0, result.log)
                self.assertTrue(
                    result.summary.startswith(f"### ❌ {about.name}: could not finish\n")
                )


if __name__ == "__main__":
    unittest.main()
