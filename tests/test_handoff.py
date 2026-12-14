"""The hand-off to claude-code-pipeline: its /start-product command reads this skill's briefs and ledger.

These tests read every brief in ideas/ the way /start-product does (its "Check the verdict" section)
and check that the brief and the ledger agree, so a change to the brief template, to the verdict
wording, or to how ledger rows are named can't silently change what the pipeline builds.

    python3 -m unittest discover -s tests -v
"""

import importlib.util
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IDEAS = ROOT / "ideas"
TEMPLATE = ROOT / ".claude" / "skills" / "new-software-idea" / "references" / "brief-template.md"
SCRIPT = ROOT / ".claude" / "skills" / "new-software-idea" / "scripts" / "check_brief.py"


def load_checker():
    spec = importlib.util.spec_from_file_location("check_brief", ROOT / ".claude" / "skills" / "new-software-idea" / "scripts" / "check_brief.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The reading rules live in scripts/check_brief.py, which the skill runs before it publishes a brief.
checker = load_checker()
header, fields, reads_as, working_name, ledger_rows, status_of = (
    checker.header, checker.fields, checker.reads_as, checker.working_name, checker.ledger_rows, checker.status_of)


class ReadingRules(unittest.TestCase):
    """The rules above, on the wordings /start-product's own text lists."""

    def test_verdicts(self):
        for verdict in ("Passed vetting", "Passed with caveats: every gate clears", "passed with caveats, and selected by the person alongside X"):
            self.assertEqual(reads_as(verdict), "passed", verdict)
        for verdict in ("Passed with caveats, as the runner-up: X scored higher (30 to 29) and was selected",
                        "Passed with caveats, as the runner up", "Passed with caveats: it beat the Runner-Up",
                        "Superseded 2026-11-12 by 2026-11-12-x-revet.md: Passed with caveats",
                        "Killed: copyable (best remaining candidate; nothing passed)", "Killed in deep vetting",
                        "Did not pass. Killed on revenue", "Unvetted (no web access)",
                        "Not red-teamed: passed vetting, but the red team didn't finish"):
            self.assertEqual(reads_as(verdict), "not passed", verdict)
        self.assertEqual(reads_as(None), "no verdict")

    def test_working_names(self):
        self.assertEqual(working_name("# AssessCast: a per-unit outlook"), "AssessCast")
        self.assertEqual(working_name("# FeeProof (vet): a fee checker"), "FeeProof")
        self.assertIsNone(working_name("# A title with no name"))

    def test_a_field_ends_at_the_next_field(self):
        head = ["# X: y", "**Verdict:** Passed with caveats: a · b · **Uniqueness confidence:** Medium", "**Assumed builder:** defaulted: solo"]
        self.assertEqual(fields(head), {"Verdict": "Passed with caveats: a · b", "Uniqueness confidence": "Medium", "Assumed builder": "defaulted: solo"})


class Template(unittest.TestCase):
    def setUp(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        self.brief = text[text.index("```markdown") + len("```markdown"):].split("```")[0].strip()

    def test_the_template_header_has_every_field_the_pipeline_reads(self):
        head = header(self.brief)
        self.assertTrue(head[0].startswith("# <Working name>: "), head[0])
        found = fields(head)
        for name in ("Verdict", "Copy rule", "Open source", "Assumed builder"):
            self.assertIn(name, found)

    def test_the_copy_rule_values_the_template_offers_are_the_ones_the_pipeline_is_told_about(self):
        # /start-product ("Check the verdict", step 3) reads how the Copy rule value begins: a value that starts with a
        # rule it doesn't list is taken as passed under the skill's earlier rules, and it warns. So the wordings are
        # fixed, and the README says which of them the pipeline knows today.
        offered = [o.strip() for o in fields(header(self.brief))["Copy rule"].strip("<>").split("|")]
        self.assertEqual(offered, ["Fork risk scored (default)", "Data is the product (asked for)", "Copies help (asked for)", "Private source (asked for)"])
        text = TEMPLATE.read_text(encoding="utf-8")
        self.assertIn('keep the template\'s wording for it exactly: "Fork risk scored (default)", "Data is the product (asked for)", '
                      '"Copies help (asked for)", or "Private source (asked for)"', text)
        # The pipeline knows private source since its pull request 14: the template and the README say so, and where to build.
        self.assertIn('The pipeline lists "Private source"', text)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("**The Copy rule line is read too.**", readme)
        self.assertIn('it lists "Data is the product" and "Copies help"', readme)
        # The pipeline knows today's default value since its pull request 15; the template and the README both say so.
        self.assertIn('it lists "Fork risk scored"', readme)
        self.assertIn("https://github.com/thomas-sodon/claude-code-pipeline/pull/15", readme)
        self.assertIn('it also lists "Private source"', readme)
        self.assertIn("https://github.com/thomas-sodon/claude-code-pipeline/pull/14", readme)
        self.assertIn('The pipeline lists "Fork risk scored" too', text)
        self.assertIn("reports the Copy-safe row of the scorecard", text)
        self.assertIn("https://github.com/thomas-sodon/claude-code-pipeline/pull/13", readme)

    def test_what_the_pipeline_lists_from_the_mvp_section_is_still_there(self):
        # It lists the accounts to open and the personal data collected from the bullets under "## MVP" (and the Model
        # line and the Legal bullet), so the data's sources stay named under "Depends on" as well as under "The data".
        mvp = self.brief.split("## MVP")[1].split("\n## ")[0]
        depends = next(line for line in mvp.splitlines() if line.startswith("- **Depends on:**"))
        self.assertIn("each outside API, data source, approval, and terms page", depends)
        self.assertIn("is still named here", depends)
        for label in ("Stack sketch", "Out of scope for v1", "Depends on"):
            self.assertIn(f"- **{label}:**", mvp)

    def test_every_verdict_the_template_offers_reads_as_intended(self):
        offered = fields(header(self.brief))["Verdict"]
        options = [o.strip() for o in offered.strip("<>").split("|")]
        self.assertGreaterEqual(len(options), 4, "the template should offer a wording for a pass, a runner-up, a kill, and an unvetted brief")
        passing = [o for o in options if reads_as(o) == "passed"]
        self.assertTrue(passing and all(o.lower().startswith("passed") for o in passing))
        self.assertTrue(any(o.lower().startswith("killed") for o in options), options)
        self.assertTrue(any("runner-up" in o.lower() and reads_as(o) == "not passed" for o in options), options)


def filled_template():
    """The brief template filled in as a passing brief, with nothing of the template's own left in it."""
    text = TEMPLATE.read_text(encoding="utf-8")
    brief = text[text.index("```markdown") + len("```markdown"):].split("```")[0].strip()
    lines = brief.splitlines()
    lines[0] = "# Sample: a pitch"
    brief = "\n".join(lines).replace("(<url>)", "(https://example.com/page)")
    brief = re.sub(r"\*\*Verdict:\*\* <[^>]*>", "**Verdict:** Passed with caveats: 1 check open before any code", brief)
    brief = re.sub(r"(- \*\*Red team:\*\*) <[^\n]*", r"\1 an independent agent ran 8 fresh searches and found nothing that kills it.", brief)
    brief = re.sub(r"(- \*\*Stop if:\*\*) <[^\n]*", r"\1 fewer than 5 paid preorders from the first 1,000 visitors, or by day 30.", brief)
    brief = re.sub(r"(- \*\*Before any code:\*\*) <[^\n]*", r"\1 1. Open the API terms page (desk research, free); stop if it bars this use.", brief)
    # Every other placeholder, innermost first: some hold another ("posts in <community>").
    while re.search(r"<[^<>\n]*>", brief):
        brief = re.sub(r"<[^<>\n]*>", "filled in", brief)
    return brief


class Checker(unittest.TestCase):
    """scripts/check_brief.py, which the skill runs on a brief before publishing it."""

    LEDGER = "| Date | Idea | Status | Domain | Note |\n|---|---|---|---|---|\n| 2026-01-02 | Sample: a thing | {status} | plumbers | note |\n"

    def test_a_brief_written_to_the_template_has_no_problems(self):
        reading, problems, _ = checker.check(filled_template(), self.LEDGER.format(status="selected"))
        self.assertEqual(reading, "passed")
        self.assertEqual(problems, [])

    def test_the_unfilled_template_is_not_a_brief(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        raw = text[text.index("```markdown") + len("```markdown"):].split("```")[0].strip()
        raw = re.sub(r"\*\*Verdict:\*\* <[^>]*>", "**Verdict:** Passed with caveats", raw.replace("# <Working name>: <one-line pitch>", "# Sample: a pitch"))
        _, problems, _ = checker.check(raw, None)
        self.assertTrue(any("placeholders are left" in p for p in problems), problems)
        # On a brief that didn't pass, a placeholder is worth a note, not a failure.
        killed = raw.replace("**Verdict:** Passed with caveats", "**Verdict:** Killed: no revenue")
        _, problems, notes = checker.check(killed, None)
        self.assertFalse(any("placeholder" in p for p in problems))
        self.assertTrue(any("placeholder" in n for n in notes))

    def test_the_newest_row_decides_and_an_earlier_brief_is_told_apart_from_the_one_it_links(self):
        two = ("| Date | Idea | Status | Domain | Note |\n|---|---|---|---|---|\n"
               "| 2026-01-02 | Sample: a thing | {first} | plumbers | [brief](2026-01-02-sample.md) |\n"
               "| 2026-01-09 | Sample (re-vet 2026-01-09): a thing | {second} | plumbers | [brief](2026-01-09-sample-revet.md) |\n")
        passed = filled_template()
        killed = passed.replace("Passed with caveats: 1 check open before any code", "Killed: copyable. A host takes the payers")
        # Passed, then killed on a re-vet: the old brief still says it passed, and can travel without its ledger.
        later_kill = two.format(first="selected", second="killed: copyable")
        _, problems, _ = checker.check(passed, later_kill, file_name="2026-01-02-sample.md")
        self.assertTrue(any('says "killed: copyable"' in p and "Superseded <date> by 2026-01-09-sample-revet.md" in p for p in problems), problems)
        marked = passed.replace("**Verdict:** Passed", "**Verdict:** Superseded 2026-01-09 by 2026-01-09-sample-revet.md: Passed")
        self.assertEqual(checker.check(marked, later_kill, file_name="2026-01-02-sample.md")[1], [])
        self.assertEqual(checker.check(killed, later_kill, file_name="2026-01-09-sample-revet.md")[1], [])
        # Killed, then passed on a re-vet: the old brief is an earlier verdict, not a contradiction.
        later_pass = two.format(first="killed: copyable", second="selected")
        _, problems, notes = checker.check(killed, later_pass, file_name="2026-01-02-sample.md")
        self.assertEqual(problems, [])
        self.assertTrue(any("earlier brief of Sample" in n for n in notes), notes)
        self.assertEqual(checker.check(passed, later_pass, file_name="2026-01-09-sample-revet.md")[1], [])
        # The brief the selected row links has to read as passed.
        self.assertTrue(checker.check(killed, later_pass, file_name="2026-01-09-sample-revet.md")[1])
        # Without a file name there is nothing to tell them apart by, so the two must simply agree.
        self.assertTrue(checker.check(killed, later_pass)[1])
        self.assertEqual(checker.check(passed.replace("**Verdict:** Passed", "**Verdict:** Superseded 2026-01-09 by x.md: Killed"), later_pass)[1], [])
        # A status, and the name in a row, are read whatever their case.
        self.assertEqual(checker.check(passed, later_pass.replace("| selected |", "| Selected |"), file_name="2026-01-09-sample-revet.md")[1], [])
        self.assertTrue(checker.check(passed, later_kill.replace("| Sample", "| SAMPLE"), file_name="2026-01-02-sample.md")[1])
        # A runner-up row overrides a passed verdict just as a kill does.
        runner_up = self.LEDGER.format(status="runner-up")
        self.assertTrue(any('says "runner-up"' in p for p in checker.check(passed, runner_up)[1]))

    def test_only_a_brief_that_passed_has_to_be_buildable(self):
        # What a real vetter returned for an idea it killed: the header, why it failed, and none of the build sections.
        kill = ("# DumpFee (re-vet 2026-11-13): a fee map\n\n**Open source:** AGPL-3.0 · **Track:** now · **Copy rule:** Free for most (default)\n"
                "**Verdict:** Killed: exists. FindLandfill already lists the rates\n**Assumed builder:** defaulted: solo\n\n"
                "## The idea\nText.\n\n## Closest existing products\nText.\n")
        reading, problems, notes = checker.check(kill, None)
        self.assertEqual((reading, problems), ("not passed", []))
        self.assertTrue(any("matters only if the idea is vetted again" in n for n in notes), notes)
        # Its header is another matter: every brief keeps the fields under their own names. A real vetter wrote
        # "**Builder:**" on a killed brief and left the licence out.
        renamed = kill.replace("**Assumed builder:**", "**Builder:**").replace("**Open source:** AGPL-3.0 · ", "")
        _, problems, _ = checker.check(renamed, None)
        self.assertEqual(sorted(p.split("**")[1] for p in problems), ["Assumed builder:", "Open source:"])
        # The same omissions in a brief that passed, or in a runner-up that can be promoted, are problems.
        for verdict in ("Passed with caveats: 1 check open before any code", "Passed with caveats, as the runner-up (X ranked higher and was selected)"):
            _, problems, _ = checker.check(kill.replace("Killed: exists. FindLandfill already lists the rates", verdict), None)
            self.assertTrue(any("What the build must keep" in p for p in problems), verdict)
            self.assertTrue(any("Stop if" in p for p in problems), verdict)
        # What the ledger and the pipeline read is checked whatever the outcome.
        self.assertTrue(checker.check(kill.replace("**Verdict:** Killed: exists. FindLandfill already lists the rates\n", ""), None)[1])
        self.assertTrue(checker.check(kill.replace("Killed: exists.", "Dead: exists."), None)[1])
        selected = self.LEDGER.format(status="selected").replace("Sample:", "DumpFee:")
        self.assertTrue(checker.check(kill, selected)[1], "a killed brief under a selected row still disagrees with the ledger")

    def test_a_bullet_may_continue_on_indented_lines(self):
        brief = re.sub(r"^(- \*\*Stop if:\*\*)[^\n]*", r"\1\n  - fewer than 5 paid preorders from the first 1,000 visitors\n  - or fewer than 3 by day 30", filled_template(), count=1, flags=re.M)
        self.assertIn("- **Stop if:**\n  - fewer than 5", brief)
        self.assertEqual(checker.check(brief, None)[1], [])
        # Emptied, with nothing indented under it, the line is missing.
        self.assertTrue(checker.check(re.sub(r"^(- \*\*Stop if:\*\*)[^\n]*", r"\1", filled_template(), count=1, flags=re.M), None)[1])

    def test_only_the_template_s_own_placeholders_count_as_left_in(self):
        brief = filled_template()
        prose = brief.replace("## The idea\n", "## The idea\nPages live at /facilities/<slug>; search for \"<building name> special assessment\"; "
                              "the API is `GET /v1/fees/<facility-id>`, mail goes to billing+<shop>@example.com, and setup takes <5 minutes.\n", 1)
        self.assertNotEqual(prose, brief)
        self.assertEqual(checker.check(prose, None)[1], [])
        # The template's shortest placeholder, left in a scorecard cell.
        self.assertIn("<...>", checker.template_placeholders())
        left = brief.replace("## The idea\n", "## The idea\n<...>\n", 1)
        self.assertTrue(any("1 template placeholder is left" in p for p in checker.check(left, None)[1]))

    def test_every_required_part_is_checked(self):
        brief = filled_template()
        self.assertEqual(checker.check(brief, None)[1], [])
        for section in checker.SECTIONS + ("What a fork would take",):
            with self.subTest(section=section):
                gone = brief.replace(f"## {section}", f"## Not {section}")
                self.assertNotEqual(gone, brief)
                self.assertTrue(checker.check(gone, None)[1])
        for label in checker.MUST_KEEP + ("Depends on", "Before any code", "Stop if", "Red team", "Legal", "First experiment", "Revenue ceiling", "Hands-off path"):
            with self.subTest(label=label):
                missing = re.sub(r"^- \*\*" + re.escape(label) + r":\*\*[^\n]*\n", "", brief, count=1, flags=re.M)
                empty = re.sub(r"^(- \*\*" + re.escape(label) + r":\*\*)[^\n]*", r"\1", brief, count=1, flags=re.M)
                self.assertNotEqual(missing, brief)
                for text in (missing, empty):
                    self.assertTrue(any(label in p for p in checker.check(text, None)[1]), label)
        for field in ("Copy rule", "Open source"):
            with self.subTest(field=field):
                self.assertTrue(any(field in p for p in checker.check(brief.replace(f"**{field}:**", "**Other:**", 1), None)[1]))
        # The sentences that tell the design stages what binds the build.
        self.assertTrue(any("Requirements, not descriptions" in p for p in checker.check(brief.replace("the verdict holds only while every line here holds", "these matter"), None)[1]))
        self.assertTrue(any("Vetting record" in p for p in checker.check(brief.replace("Nothing from here on is a requirement", "Notes"), None)[1]))
        # A heading may carry a note after its name.
        self.assertEqual(checker.check(brief.replace("## What a fork would take", "## What a fork would take (the risk is high)"), None)[1], [])
        # Under an opt-in copy rule the section carries that rule's heading.
        for heading in checker.FORK_SECTIONS[1:]:
            self.assertEqual(checker.check(brief.replace("## What a fork would take", f"## {heading}"), None)[1], [])

    def test_the_command_exits_0_1_or_2_and_skips_what_is_not_a_brief(self):
        def run(*args):
            return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)
        with tempfile.TemporaryDirectory() as tmp:
            ideas = Path(tmp) / "ideas"
            ideas.mkdir()
            good = ideas / "2026-01-02-sample.md"
            good.write_text(filled_template(), encoding="utf-8")
            ledger = ideas / "LEDGER.md"
            ledger.write_text(self.LEDGER.format(status="selected").replace("| note |", "| [brief](2026-01-02-sample.md) |"), encoding="utf-8")
            (ideas / "ledger-index.md").write_text("# Ledger index\n", encoding="utf-8")
            old = ideas / "2025-12-01-old.md"
            old.write_text("# Old: an audit\n\n**Open source:** MIT · **Copy rule:** Free for most (default)\n**Verdict:** Killed: no revenue\n**Assumed builder:** defaulted: solo\n\n## The problem\nText.\n", encoding="utf-8")
            self.assertEqual(run(good, "--ledger", ledger).returncode, 0)
            everything = run(*sorted(ideas.glob("*.md")), "--ledger", ledger, "--header-only")
            self.assertEqual(everything.returncode, 0, everything.stdout)
            self.assertNotIn("LEDGER.md", everything.stdout)
            self.assertNotIn("ledger-index.md", everything.stdout)
            # The full check asks a brief that passed for today's sections; --header-only doesn't. A brief that
            # didn't pass is never built from, so what it lacks is a note.
            passed_old = ideas / "2025-12-02-older.md"
            passed_old.write_text(old.read_text(encoding="utf-8").replace("# Old:", "# Older:").replace("Killed: no revenue", "Passed with caveats"), encoding="utf-8")
            self.assertEqual(run(passed_old).returncode, 1)
            self.assertEqual(run(passed_old, "--header-only").returncode, 0)
            killed = run(old)
            self.assertEqual(killed.returncode, 0, killed.stdout)
            self.assertIn("note: ", killed.stdout)
            passed_old.unlink()
            self.assertEqual(run(good, "--ledger", ideas / "missing.md").returncode, 2)
            self.assertEqual(run(ideas / "nope.md").returncode, 1)
            # A row appended for another idea that reuses this one's working name overrides this brief's verdict.
            # --others finds it, though the brief named on the command line is fine.
            newer = ideas / "2026-01-09-other.md"
            newer.write_text(filled_template().replace("# Sample: a pitch", "# Other: a pitch"), encoding="utf-8")
            with ledger.open("a", encoding="utf-8") as f:
                f.write("| 2026-01-09 | Other: a thing | selected | plumbers | [brief](2026-01-09-other.md) |\n")
                f.write("| 2026-01-09 | Sample: a different idea that took the name | killed: exists | florists | quick screen: Product X |\n")
            self.assertEqual(run(newer, "--ledger", ledger).returncode, 0)
            others = run(newer, "--ledger", ledger, "--others")
            self.assertEqual(others.returncode, 1, others.stdout)
            self.assertIn("2026-01-02-sample.md: reads as passed", others.stdout)
            self.assertIn('the newest ledger row for Sample says "killed: exists"', others.stdout)
            self.assertIn("2 other briefs beside the ledger: 1 with no problems", others.stdout)

    def test_the_command_tells_an_earlier_brief_from_the_one_the_newest_row_links(self):
        def run(*args):
            return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)
        with tempfile.TemporaryDirectory() as tmp:
            ideas = Path(tmp) / "ideas"
            ideas.mkdir()
            old = ideas / "2026-01-02-sample.md"
            old.write_text(filled_template().replace("Passed with caveats: 1 check open before any code", "Killed: copyable. A host takes the payers"), encoding="utf-8")
            new = ideas / "2026-01-09-sample-revet.md"
            new.write_text(filled_template().replace("# Sample: a pitch", "# Sample (re-vet 2026-01-09): a pitch"), encoding="utf-8")
            ledger = ideas / "LEDGER.md"
            ledger.write_text("| Date | Idea | Status | Domain | Note |\n|---|---|---|---|---|\n"
                              "| 2026-01-02 | Sample: a thing | killed: copyable | plumbers | vetting: a host; [brief](2026-01-02-sample.md) |\n"
                              "| 2026-01-09 | Sample (re-vet 2026-01-09): a thing | selected | plumbers | [brief](2026-01-09-sample-revet.md) |\n", encoding="utf-8")
            # Killed, then passed on a re-vet: the old brief is an earlier verdict, named or found by --others, and
            # either way the command says which mark it still needs.
            named = run(old, "--ledger", ledger)
            self.assertEqual(named.returncode, 0, named.stdout)
            self.assertIn("this is an earlier brief of Sample", named.stdout)
            others = run(new, "--ledger", ledger, "--others")
            self.assertEqual(others.returncode, 0, others.stdout)
            self.assertIn("2026-01-02-sample.md: reads as not passed", others.stdout)
            self.assertIn('put "Superseded <date> by 2026-01-09-sample-revet.md: " in front of its Verdict value', others.stdout)
            # Marked, it is no longer mentioned.
            old.write_text(old.read_text(encoding="utf-8").replace("**Verdict:** Killed", "**Verdict:** Superseded 2026-01-09 by 2026-01-09-sample-revet.md: Killed"), encoding="utf-8")
            self.assertNotIn("2026-01-02-sample.md", run(new, "--ledger", ledger, "--others").stdout)

    def test_it_catches_a_verdict_the_ledger_contradicts(self):
        _, problems, _ = checker.check(filled_template(), self.LEDGER.format(status="killed: copyable"))
        self.assertTrue(any("newest ledger row for Sample" in p for p in problems), problems)
        killed = filled_template().replace("Passed with caveats: 1 check open before any code", "Killed: copyable. A host takes the payers")
        self.assertEqual(checker.check(killed, self.LEDGER.format(status="killed: copyable"))[1], [])
        self.assertTrue(checker.check(killed, self.LEDGER.format(status="selected"))[1])

    def test_a_pipe_inside_the_idea_cell_does_not_change_the_status_it_reads(self):
        # The status was the fourth piece of the row split on "|", so a pipe in the Idea made the tail of the
        # idea the "status": a selected row then contradicted its own passed brief.
        rows = "| Date | Idea | Status | Domain | Note |\n|---|---|---|---|---|\n| 2026-01-02 | Sample: logs | alerts for plumbers | {status} | plumbers | note |\n"
        self.assertEqual(checker.check(filled_template(), rows.format(status="selected"))[1], [])
        problems = checker.check(filled_template(), rows.format(status="killed: copyable"))[1]
        self.assertTrue(any('newest ledger row for Sample says "killed: copyable"' in p for p in problems), problems)
        escaped = rows.replace("logs | alerts", "logs \\| alerts")
        self.assertEqual(checker.check(filled_template(), escaped.format(status="selected"))[1], [])
        self.assertEqual(checker.status_of("| 2026-01-02 | Sample: a thing | Selected | plumbers | note |"), "selected")
        self.assertEqual(checker.status_of("| 2026-01-02 | Sample: a thing | selected |"), "selected")

    def test_a_row_the_pipeline_would_not_find_is_read_and_reported(self):
        # The checker found an idea's rows with the pipeline's own pattern, so a kill typed with the date 2026-1-9,
        # an indent, or tabs was invisible to it too: a passed brief with a newer kill read as "no problems".
        head = "| Date | Idea | Status | Domain | Note |\n|---|---|---|---|---|\n| 2026-01-02 | Sample: a thing | selected | plumbers | note |\n"
        for kill in ("| 2026-1-9 | Sample (re-vet 2026-1-9): a thing | killed: copyable | plumbers | note |",
                     "  | 2026-01-09 | Sample (re-vet 2026-01-09): a thing | killed: copyable | plumbers | note |",
                     "|\t2026-01-09\t|\tSample (re-vet 2026-01-09): a thing\t|\tkilled: copyable\t|\tplumbers\t|\tnote\t|",
                     "| | Sample (re-vet): a thing | killed: copyable | plumbers | note |"):
            with self.subTest(kill=kill):
                problems = checker.check(filled_template(), head + kill + "\n")[1]
                self.assertTrue(any('newest ledger row for Sample says "killed: copyable"' in p for p in problems), problems)
                self.assertTrue(any("1 of the ledger's rows for Sample would not be found by the pipeline" in p
                                    and 'it would go by the row that says "selected", not by the newest, which says "killed: copyable"' in p for p in problems), problems)
        # The other way round: a promotion the pipeline can't see leaves it deciding from the runner-up row.
        promoted = head.replace("| selected |", "| runner-up |") + "  | 2026-01-09 | Sample (promoted 2026-01-09): a thing | selected | plumbers | note |\n"
        problems = checker.check(filled_template(), promoted)[1]
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("would not be found by the pipeline", problems[0])
        self.assertIn('it would go by the row that says "runner-up", not by the newest, which says "selected"', problems[0])
        # The only row is one it can't find: it would decide with no ledger row at all.
        alone = head.split("| 2026-01-02 |")[0] + "| 2026-1-2 | Sample: a thing | killed: copyable | plumbers | note |\n"
        self.assertTrue(any("it would go by no row at all" in p for p in checker.check(filled_template(), alone)[1]))
        # An older row it can't find, already overridden by a newer one it can, changes nothing: a note, not a problem
        # that no later row could ever clear.
        overridden = head.replace("| 2026-01-02 | Sample: a thing | selected |", "| 2026-1-2 | Sample: a thing | runner-up |") \
            + "| 2026-01-09 | Sample (promoted 2026-01-09): a thing | selected | plumbers | note |\n"
        _, problems, notes = checker.check(filled_template(), overridden)
        self.assertEqual(problems, [])
        self.assertTrue(any("would not be found by the pipeline" in n and "its decision is the same" in n for n in notes), notes)
        # Rows typed as the skill writes them are found by both, and nothing is said.
        self.assertEqual(checker.check(filled_template(), head)[1], [])
        self.assertEqual(checker.ledger_rows(head + "| 2026-01-03 | Sampler: another idea | killed: exists | plumbers | n |\n| 2026-01-03 | Foo | Sample: not its name | killed: exists | plumbers | n |\n", "Sample"),
                         ["| 2026-01-02 | Sample: a thing | selected | plumbers | note |"])
        for brief in sorted(IDEAS.glob("2026-*.md")):
            name = checker.working_name(brief.read_text(encoding="utf-8").splitlines()[0])
            if name:
                rows = checker.ledger_rows((IDEAS / "LEDGER.md").read_text(encoding="utf-8"), name)
                self.assertTrue(all(checker.pipeline_finds(row, name) for row in rows), brief.name)

    def test_it_catches_what_would_mislead_the_pipeline(self):
        brief = filled_template()
        cases = {
            "runner-up": brief.replace("Passed with caveats: 1 check", "Passed with caveats: beat the runner-up, 1 check"),
            "begins": brief.replace("**Verdict:** Passed with caveats", "**Verdict:** Survives with caveats"),
            "bold": brief.replace("Passed with caveats: 1 check", "Passed with caveats: **strong**, 1 check"),
            "Red team line": re.sub(r"(- \*\*Red team:\*\*) [^\n]*", r"\1 pending", brief),
            "no number": re.sub(r"(- \*\*Stop if:\*\*) [^\n]*", r"\1 nobody preorders.", brief),
            "relative": brief + "\nSee [the other brief](2026-01-01-other.md).\n",
            'What the build must keep" section is missing': brief.replace("## What the build must keep", "## Constraints"),
            "**Before any code:**": re.sub(r"- \*\*Before any code:\*\*[^\n]*\n", "", brief),
            "no working name": brief.replace("# Sample: a pitch", "# A pitch with no name"),
        }
        for expected, text in cases.items():
            with self.subTest(expected=expected):
                _, problems, _ = checker.check(text, None)
                self.assertTrue(any(expected in p for p in problems), problems)

    def test_a_brief_that_passed_before_the_terms_were_read_is_pointed_at_a_re_vet(self):
        # The pipeline still accepts it, so this is a note. What it warns about is what wasn't checked: until 2026-11-23
        # an idea could pass with its dependencies' terms unread. The copy rule a brief passed under is no reason on its
        # own: free for most cleared a fork test that today's default only scores.
        old = ("# Old: an audit\n\n**Open source:** MIT · **Copy rule:** Free for most (default)\n**Verdict:** Passed with caveats\n"
               "**Generated:** 2026-11-10 · **Territory:** user-directed\n**Assumed builder:** defaulted: solo\n\n## The problem\nText.\n")
        reading, problems, notes = checker.check(old, None, header_only=True)
        self.assertEqual((reading, problems), ("passed", []))
        self.assertTrue(any("passed before 2026-11-23" in n and "vet the idea again before building it" in n for n in notes), notes)
        self.assertTrue(any("--header-only" in n for n in checker.check(old, None)[2]))
        later = old.replace("2026-11-10", "2026-11-24")
        self.assertEqual(checker.check(later, None, header_only=True)[2], [], "a pass under free for most, with the terms read, stands")
        full = checker.check(later, None)[2]
        self.assertTrue(any('passed under "free for most"' in n and "no reason to vet it again" in n and "--header-only" in n for n in full), full)
        killed = old.replace("Passed with caveats", "Killed: no revenue")
        self.assertEqual([n for n in checker.check(killed, None, header_only=True)[2] if "2026-11-23" in n or "free for most" in n], [])
        self.assertFalse(any("free for most" in n or "2026-11-23" in n for n in checker.check(filled_template(), None)[2]))
        # A brief with no date in its header is judged on what it does say.
        undated = old.replace("**Generated:** 2026-11-10 · ", "")
        self.assertFalse(any("2026-11-23" in n for n in checker.check(undated, None, header_only=True)[2]))

    def test_header_only_reads_an_older_brief_without_asking_for_new_sections(self):
        old = "# BoxAudit: an audit\n\n**For:** offices · **Form:** web app\n**Verdict:** Passed with caveats\n**Assumed builder:** defaulted: solo\n\n## The problem\nText.\n"
        reading, problems, notes = checker.check(old, None, header_only=True)
        self.assertEqual((reading, problems), ("passed", []))
        self.assertTrue(any("Copy rule" in n for n in notes))
        self.assertTrue(checker.check(old, None)[1], "the full check asks for today's sections")


@unittest.skipUnless((IDEAS / "LEDGER.md").exists(), "no project ledger")
class ProjectBriefs(unittest.TestCase):
    """Every brief in ideas/ and its ledger rows tell the pipeline the same thing."""

    @classmethod
    def setUpClass(cls):
        cls.ledger = (IDEAS / "LEDGER.md").read_text(encoding="utf-8")
        # A brief is ideas/<date>-<slug>.md. The ledger, and an index someone wrote beside it, are not briefs.
        cls.briefs = sorted(p for p in IDEAS.glob("*.md") if checker.BRIEF_NAME.match(p.name))

    def test_there_are_briefs(self):
        self.assertTrue(self.briefs)

    def test_each_brief_has_a_title_with_a_working_name_a_verdict_and_a_builder(self):
        for path in self.briefs:
            head = header(path.read_text(encoding="utf-8"))
            with self.subTest(brief=path.name):
                self.assertTrue(head and head[0].startswith("# "), "the first line is the title")
                self.assertTrue(working_name(head[0]), "the title has a working name before a ':' or ' ('")
                found = fields(head)
                self.assertIn("Verdict", found)
                self.assertIn("Assumed builder", found)

    def test_a_brief_that_reads_as_passed_has_selected_as_its_newest_ledger_row(self):
        # The other direction has one exception: an earlier brief of an idea that a re-vet later passed, which the
        # newest row doesn't link. The checker (next test) tells the two apart.
        for path in self.briefs:
            head = header(path.read_text(encoding="utf-8"))
            rows = ledger_rows(self.ledger, working_name(head[0]))
            with self.subTest(brief=path.name):
                self.assertTrue(rows, "the ledger has a row whose idea starts with the brief's working name")
                newest = status_of(rows[-1])
                verdict = fields(head).get("Verdict")
                if reads_as(verdict) == "passed":
                    self.assertEqual(newest, "selected", f"verdict {verdict!r} against newest row {newest!r}")
                elif newest == "selected" and checker.brief_linked(rows[-1]) == path.name:
                    self.fail(f"the newest row is selected and links this brief, whose verdict reads {verdict!r}")

    def test_the_checker_finds_no_problem_in_what_the_pipeline_reads(self):
        for path in self.briefs:
            with self.subTest(brief=path.name):
                _, problems, _ = checker.check(path.read_text(encoding="utf-8"), self.ledger, header_only=True, file_name=path.name)
                self.assertEqual(problems, [])

    def test_every_brief_the_ledger_links_exists(self):
        for name in sorted(set(re.findall(r"\[brief\]\(([^)]+)\)", self.ledger))):
            with self.subTest(link=name):
                self.assertTrue((IDEAS / name).exists())

    def test_every_brief_is_linked_from_the_ledger(self):
        for path in self.briefs:
            with self.subTest(brief=path.name):
                self.assertIn(f"]({path.name})", self.ledger)


if __name__ == "__main__":
    unittest.main()
