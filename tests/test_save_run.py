"""scripts/save_run.py: what a workflow run returned is written to ideas/ exactly as returned.

    python3 -m unittest discover -s tests -v
"""

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude" / "skills" / "new-software-idea"
SCRIPT = SKILL / "scripts" / "save_run.py"

spec = importlib.util.spec_from_file_location("save_run", SCRIPT)
save_run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(save_run)

BRIEF = ("# {name}: a pitch\n\n**Open source:** MIT · **Copy rule:** Free for most (default)\n**Verdict:** {verdict}\n**Assumed builder:** defaulted: solo\n\n"
         "## The problem\nText with  two spaces, a trailing space \nand a tab\there.\n")


def idea(name, verdict, slug=None):
    return {"name": name, "slug": slug or name.lower(), "brief": BRIEF.format(name=name, verdict=verdict), "verdict": verdict}


def result(chosen=(), runners_up=(), best=None, rows=(), **more):
    return {"date": "2026-01-02", "chosen": list(chosen), "runnersUp": list(runners_up), "bestRemaining": best,
            "ledgerMarkdown": "\n".join(rows), "ledgerRows": [], "unfinished": [], **more}


def row(name, status, note):
    return f"| 2026-01-02 | {name}: a thing | {status} | plumbers | {note} |"


class SaveRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def run_script(self, data, wrap=True):
        output = self.project / "workflow.output"
        payload = {"summary": "s", "agentCount": 3, "logs": [], "result": data} if wrap else data
        output.write_text(json.dumps(payload), encoding="utf-8")
        return subprocess.run([sys.executable, str(SCRIPT), str(output), "--project", str(self.project)], capture_output=True, text=True)

    def test_briefs_are_written_byte_for_byte_and_rows_appended_to_a_new_ledger(self):
        alpha, beta = idea("Alpha", "Passed with caveats"), idea("Beta", "Passed with caveats, as the runner-up (Alpha ranked higher and was selected)")
        rows = [row("Dead", "killed: exists", "quick screen: Product X"), row("Alpha", "selected", "[brief](2026-01-02-alpha.md)"),
                row("Beta", "runner-up", "passed vetting and the red team; not chosen; [brief](2026-01-02-beta.md)")]
        out = self.run_script(result(chosen=[alpha], runners_up=[beta], rows=rows))
        ideas = self.project / "ideas"
        self.assertEqual((ideas / "2026-01-02-alpha.md").read_text(encoding="utf-8"), alpha["brief"])
        self.assertEqual((ideas / "2026-01-02-beta.md").read_text(encoding="utf-8"), beta["brief"])
        ledger = (ideas / "LEDGER.md").read_text(encoding="utf-8")
        self.assertTrue(ledger.startswith(save_run.LEDGER_HEADER))
        self.assertEqual(ledger[len(save_run.LEDGER_HEADER):], "\n".join(rows) + "\n")
        self.assertIn("appended 3 rows", out.stdout)
        # The check ran on both, against the ledger just written. These briefs lack today's sections, so it reports them.
        self.assertIn("2026-01-02-alpha.md: reads as passed", out.stdout)
        self.assertIn("2026-01-02-beta.md: reads as not passed", out.stdout)
        self.assertEqual(out.returncode, 1)

    def test_the_ledger_header_is_the_template_s(self):
        template = (SKILL / "references" / "brief-template.md").read_text(encoding="utf-8")
        self.assertIn("```markdown\n" + save_run.LEDGER_HEADER + "```", template)

    def test_nothing_passed_writes_the_best_remaining_brief_and_a_second_run_changes_nothing(self):
        best = idea("Alpha", "Killed: no revenue (best remaining candidate; nothing passed). The ceiling misses")
        rows = [row("Alpha", "killed: no revenue", "vetting: the ceiling misses; presented as best remaining, [brief](2026-01-02-alpha.md)")]
        (self.project / "ideas").mkdir()
        ledger = self.project / "ideas" / "LEDGER.md"
        ledger.write_text(save_run.LEDGER_HEADER + row("Old", "killed: exists", "n"), encoding="utf-8")  # no newline at the end
        first = self.run_script(result(best=best, rows=rows))
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertIn("(best remaining: Alpha", first.stdout)
        after = ledger.read_text(encoding="utf-8")
        self.assertTrue(after.endswith(row("Old", "killed: exists", "n") + "\n" + rows[0] + "\n"), after[-300:])
        second = self.run_script(result(best=best, rows=rows))
        self.assertEqual(second.returncode, 0)
        self.assertIn("was already saved", second.stdout)
        self.assertIn("appended 0 rows", second.stdout)
        self.assertEqual(ledger.read_text(encoding="utf-8"), after)
        self.assertEqual(sorted(p.name for p in (self.project / "ideas").glob("2026-*.md")), ["2026-01-02-alpha.md"])
        # A chosen idea means the best remaining one, if the result still carries it, is not written.
        third = self.run_script(result(chosen=[idea("Gamma", "Passed with caveats")], best=idea("Delta", "Killed: x"), rows=[row("Gamma", "selected", "[brief](2026-01-02-gamma.md)")]))
        self.assertFalse((self.project / "ideas" / "2026-01-02-delta.md").exists(), third.stdout)

    def test_a_brief_already_there_is_never_overwritten_and_the_row_links_the_new_name(self):
        ideas = self.project / "ideas"
        ideas.mkdir()
        (ideas / "2026-01-02-alpha-revet.md").write_text("an earlier re-vet\n", encoding="utf-8")
        (ideas / "2026-01-02-alpha-revet-2.md").write_text("and another\n", encoding="utf-8")
        best = idea("Alpha (re-vet 2026-01-02)", "Killed: exists. Product X does it", slug="alpha-revet")
        best["brief"] = best["brief"].replace("# Alpha (re-vet 2026-01-02): a pitch", "# Alpha (re-vet 2026-01-02): a pitch")
        rows = ["| 2026-01-02 | Alpha (re-vet 2026-01-02): a thing | killed: exists | plumbers | vetting: Product X; presented as best remaining, [brief](2026-01-02-alpha-revet.md) |"]
        out = self.run_script(result(best=best, rows=rows))
        self.assertEqual((ideas / "2026-01-02-alpha-revet.md").read_text(encoding="utf-8"), "an earlier re-vet\n")
        self.assertEqual((ideas / "2026-01-02-alpha-revet-2.md").read_text(encoding="utf-8"), "and another\n")
        self.assertEqual((ideas / "2026-01-02-alpha-revet-3.md").read_text(encoding="utf-8"), best["brief"])
        ledger = (ideas / "LEDGER.md").read_text(encoding="utf-8")
        self.assertIn("[brief](2026-01-02-alpha-revet-3.md)", ledger)
        self.assertNotIn("[brief](2026-01-02-alpha-revet.md)", ledger)
        self.assertIn("its ledger row links that name", out.stdout)

    def test_a_second_run_leaves_alone_what_the_first_saved_however_it_was_touched_since(self):
        alpha = idea("Alpha", "Killed: no revenue. The ceiling misses")
        alpha["brief"] = alpha["brief"].rstrip("\n")  # most real outputs end without a newline
        rows = [row("Alpha", "killed: no revenue", "vetting: the ceiling misses; presented as best remaining, [brief](2026-01-02-alpha.md)")]
        data = result(best=alpha, rows=rows)
        ideas = self.project / "ideas"
        ideas.mkdir()
        # Saved by hand, character for character with no final newline, and the row appended as returned.
        (ideas / "2026-01-02-alpha.md").write_text(alpha["brief"], encoding="utf-8")
        (ideas / "LEDGER.md").write_text(save_run.LEDGER_HEADER + rows[0] + "\n", encoding="utf-8")
        again = self.run_script(data)
        self.assertIn("was already saved", again.stdout)
        self.assertIn("appended 0 rows", again.stdout)
        self.assertEqual(sorted(p.name for p in ideas.glob("2026-*.md")), ["2026-01-02-alpha.md"])
        # Fixed by hand since (a section added), or saved with other line endings: still the saved brief, not a second idea.
        (ideas / "2026-01-02-alpha.md").write_text(alpha["brief"].replace("\n", "\r\n") + "\r\n\r\n## Added by hand\r\nText.\r\n", encoding="utf-8")
        fixed = (ideas / "2026-01-02-alpha.md").read_bytes()
        third = self.run_script(data)
        self.assertIn("was already saved", third.stdout)
        self.assertEqual((ideas / "2026-01-02-alpha.md").read_bytes(), fixed)
        self.assertEqual(sorted(p.name for p in ideas.glob("2026-*.md")), ["2026-01-02-alpha.md"])
        self.assertEqual((ideas / "LEDGER.md").read_text(encoding="utf-8").count("| Alpha:"), 1)

    def test_two_briefs_of_one_run_never_end_up_under_each_other_s_names(self):
        # The workflow gave two finalists the slugs "quote-tool" and "quote-tool-2", and an earlier launch that day
        # left quote-tool.md behind.
        ideas = self.project / "ideas"
        ideas.mkdir()
        (ideas / "2026-01-02-quote-tool.md").write_text("an earlier idea\n", encoding="utf-8")
        a, b = idea("Alpha", "Passed with caveats", slug="quote-tool"), idea("Beta", "Passed with caveats", slug="quote-tool-2")
        rows = [row("Alpha", "selected", "[brief](2026-01-02-quote-tool.md)"), row("Beta", "selected", "[brief](2026-01-02-quote-tool-2.md)")]
        self.run_script(result(chosen=[a, b], rows=rows))
        self.assertEqual((ideas / "2026-01-02-quote-tool.md").read_text(encoding="utf-8"), "an earlier idea\n")
        self.assertEqual((ideas / "2026-01-02-quote-tool-2.md").read_text(encoding="utf-8"), b["brief"])
        self.assertEqual((ideas / "2026-01-02-quote-tool-3.md").read_text(encoding="utf-8"), a["brief"])
        ledger = (ideas / "LEDGER.md").read_text(encoding="utf-8")
        self.assertIn("| Alpha: a thing | selected | plumbers | [brief](2026-01-02-quote-tool-3.md) |", ledger)
        self.assertIn("| Beta: a thing | selected | plumbers | [brief](2026-01-02-quote-tool-2.md) |", ledger)

    def test_a_wrong_project_is_refused_and_nothing_is_written(self):
        data = result(best=idea("Alpha", "Killed: x"), rows=[row("Alpha", "killed: exists", "n")])
        output = self.project / "workflow.output"
        output.write_text(json.dumps({"result": data}), encoding="utf-8")
        ideas = self.project / "ideas"
        ideas.mkdir()
        (ideas / "LEDGER.md").write_text(save_run.LEDGER_HEADER, encoding="utf-8")
        run = lambda project: subprocess.run([sys.executable, str(SCRIPT), str(output), "--project", str(project)], capture_output=True, text=True)
        # The ideas directory itself, which is where the ledger path points: a second ledger would start inside it.
        inside = run(ideas)
        self.assertEqual(inside.returncode, 2)
        self.assertIn("holds LEDGER.md itself", inside.stderr)
        self.assertIn(str(self.project.resolve()), inside.stderr)
        self.assertFalse((ideas / "ideas").exists())
        missing = run(self.project / "does" / "not" / "exist")
        self.assertEqual(missing.returncode, 2)
        self.assertFalse((self.project / "does").exists())
        # A slug that tries to leave ideas/ is written inside it.
        escape = idea("Alpha", "Killed: x", slug="../../escape")
        output.write_text(json.dumps(result(best=escape, rows=[])), encoding="utf-8")
        run(self.project)
        self.assertFalse((self.project.parent / "escape.md").exists())
        self.assertEqual(len(list(ideas.glob("2026-*escape*.md"))), 1, "inside ideas/, under a name with no path in it")
        self.assertEqual([p for p in self.project.rglob("*escape*") if p.parent != ideas], [])

    def test_rows_with_no_brief_are_still_checked_against_the_older_briefs(self):
        # Every candidate died at the quick screen, and one kill reuses the name of an idea that passed earlier.
        ideas = self.project / "ideas"
        ideas.mkdir()
        (ideas / "2025-12-01-sample.md").write_text(BRIEF.format(name="Sample", verdict="Passed with caveats"), encoding="utf-8")
        (ideas / "LEDGER.md").write_text(save_run.LEDGER_HEADER + "| 2025-12-01 | Sample: a thing | selected | plumbers | [brief](2025-12-01-sample.md) |\n", encoding="utf-8")
        out = self.run_script(result(rows=[row("Sample", "killed: exists", "quick screen: Product X")]))
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn('the newest ledger row for Sample says "killed: exists"', out.stdout)

    def test_a_failure_part_way_says_what_was_saved(self):
        ideas = self.project / "ideas"
        ideas.mkdir()
        (ideas / "LEDGER.md").write_bytes(b"\xff\xfe not utf-8")
        out = self.run_script(result(best=idea("Alpha", "Killed: x"), rows=[row("Alpha", "killed: exists", "n")]))
        self.assertEqual(out.returncode, 2)
        self.assertNotIn("Traceback", out.stderr)
        self.assertIn("write what is missing with your file-writing tool", out.stderr)

    def test_a_run_with_no_finalist_appends_its_rows_and_writes_no_brief(self):
        rows = [row("Dead", "killed: exists", "quick screen: Product X"), "| 2026-01-02 | (territories scanned, no candidates) | scanned | florists | round 1 |"]
        out = self.run_script(result(rows=rows))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("no brief to write", out.stdout)
        self.assertEqual(list((self.project / "ideas").glob("2026-*.md")), [])
        self.assertTrue((self.project / "ideas" / "LEDGER.md").read_text(encoding="utf-8").endswith(rows[1] + "\n"))
        # An unfinished re-vet records nothing at all.
        nothing = self.run_script(result(unfinished=[{"name": "Alpha", "why": "the vetting agent returned nothing"}]))
        self.assertIn("a re-vet reached no verdict and recorded nothing", nothing.stdout)
        self.assertIn("appended 0 rows", nothing.stdout)

    def test_it_prints_what_the_reply_needs_from_the_result_before_the_check_s_report(self):
        # The reply has to say what was never vetted, what was dropped as a repeat, and what was held. Those are in the
        # output file, which is too long to open for them: a dry run of the skill guessed at a one-liner to dig them out.
        alpha = idea("Alpha", "Passed with caveats")
        out = self.run_script(result(
            chosen=[alpha], rows=[row("Alpha", "selected", "[brief](2026-01-02-alpha.md)")],
            rounds=2, candidatesScreened=41, searchesUsed=143, searchBudget=250, venueLookupsUsed=96,
            counts={"killed: exists": 20, "runner-up": 9, "selected": 1, "killed: no revenue": 9},
            unvetted=[{"name": f"Survivor {i}"} for i in range(14)],
            ledgerRepeats=[{"name": "FrostPass", "repeats": "ThawRoute: A route and axle-weight legality check [runner-up]", "why": "same job", "foundBy": "ledger check"},
                           {"name": "FeeBook", "repeats": "RateScope", "why": "same job", "foundBy": "vetter"}],
            held=[{"name": "Gamma", "reason": "held until a person settles\nwhether the API terms allow resale"}],
            unfinished=[{"name": "Delta", "why": "the vetting agent returned nothing"}],
            territoriesUnused=[{"domain": "florists"}, {"domain": "notaries"}], searchRefused=True))
        told = out.stdout.split("For the reply:\n")[1].split("\n")
        self.assertEqual(told[0], "- the run: 2 round(s), 41 candidates screened, 143 of 250 searches and 96 venue lookups")
        self.assertEqual(told[1], "- ledger rows by outcome: 20 killed: exists, 9 killed: no revenue, 9 runner-up, 1 selected")
        self.assertIn("- searches were refused", told[2])
        self.assertEqual(told[3], "- dropped for repeating a ledger idea (2; the ledger has the idea, so only one carried over from an earlier launch gets a row, which says so, "
                                  "and none when another run's verdict on it is in the ledger already): FrostPass = ThawRoute: A route and axle-weight "
                                  "legality check [runner-up] (found by the ledger check); FeeBook = RateScope (found by the vetter)")
        self.assertIn("never vetted (14 returned in unvetted, for a relaunch to pass as carryOver): Survivor 0, Survivor 1,", told[4])
        self.assertTrue(told[4].endswith("Survivor 11, and 2 more"))
        self.assertEqual(told[5], "- held on a question a person has to settle: Gamma: held until a person settles whether the API terms allow resale")
        self.assertEqual(told[6], "- re-vets that reached no verdict, and recorded nothing: Delta: the vetting agent returned nothing")
        self.assertEqual(told[7], "- territories drawn and never scanned: 2 (in territoriesUnused, for a relaunch to use first)")
        # The check's report still ends the output, which is where the skill tells its reader to look for it.
        self.assertLess(out.stdout.index("For the reply:"), out.stdout.index("2026-01-02-alpha.md: reads as passed"))
        self.assertLess(out.stdout.index("appended 1 row"), out.stdout.index("For the reply:"))
        # A result with none of this to report (an older workflow's, or a re-vet's) says nothing rather than empty lines.
        self.assertNotIn("For the reply:", self.run_script(result(rows=[row("Dead", "killed: exists", "n")])).stdout)
        self.assertEqual(save_run.summary({"ledgerRepeats": "garbled", "unvetted": [None, 3], "counts": [], "held": {"name": "x"}}), [])
        self.assertEqual(save_run.summary({"counts": {"selected": "one", "runner-up": 2}}), ["ledger rows by outcome: 2 runner-up"])
        # Whatever a field holds, the summary says less and the check still runs: the rows are appended by then.
        odd = {"unvetted": 3, "ledgerRepeats": 7, "held": True, "unfinished": 1.5, "territoriesUnused": 4, "counts": 9}
        self.assertEqual(save_run.summary(odd), [])
        checked = self.run_script(result(chosen=[alpha], rows=[row("Alpha", "selected", "[brief](2026-01-02-alpha.md)")], **odd))
        self.assertNotIn("Traceback", checked.stderr)
        self.assertIn("2026-01-02-alpha.md: reads as passed", checked.stdout)

    def test_every_unproven_idea_s_brief_is_saved_since_somebody_tests_from_it(self):
        # When nothing passed, the best remaining brief is written; an unproven idea's brief is written too, whether or
        # not it is the best remaining, and never twice.
        verdict = "Did not pass: unproven, until a test shows what the searches couldn't; re-vet it with the result."
        alpha, beta = idea("Alpha", verdict), idea("Beta", verdict)
        rows = [row("Alpha", "runner-up", "fork risk scored; better than incumbent; unproven, until a test shows it; presented as best remaining, [brief](2026-01-02-alpha.md)"),
                row("Beta", "runner-up", "fork risk scored; better than incumbent; unproven, until a test shows it; [brief](2026-01-02-beta.md)")]
        unproven = [{**alpha, "reason": "nobody shown paying"}, {**beta, "reason": "too few first-hand sources"}]
        out = self.run_script(result(best=alpha, rows=rows, unproven=unproven))
        ideas = self.project / "ideas"
        self.assertEqual(sorted(p.name for p in ideas.iterdir()), ["2026-01-02-alpha.md", "2026-01-02-beta.md", "LEDGER.md"])
        self.assertEqual((ideas / "2026-01-02-beta.md").read_text(encoding="utf-8"), beta["brief"])
        self.assertIn("(best remaining: Alpha", out.stdout)
        self.assertIn("(unproven: Beta", out.stdout)
        self.assertEqual(out.stdout.count("wrote "), 2)
        self.assertIn("- unproven, for a test to settle (its brief has the first experiment): Beta: too few first-hand sources", out.stdout)
        # With an idea chosen, the best remaining is not written, and the unproven ones still are.
        gamma = idea("Gamma", "Passed with caveats")
        saved = save_run.briefs_of(result(chosen=[gamma], best=alpha, unproven=unproven))
        self.assertEqual([(kind, i["name"]) for kind, i in saved], [("chosen", "Gamma"), ("unproven", "Alpha"), ("unproven", "Beta")])
        # A result from before the workflow returned them has none, and one that is malformed is passed over.
        self.assertEqual(save_run.briefs_of(result(best=alpha)), [("best remaining", alpha)])
        self.assertEqual(save_run.briefs_of(result(best=alpha, unproven="none")), [("best remaining", alpha)])

    def test_it_prints_the_funnel_and_says_when_nothing_cleared_vetting(self):
        funnel = {"screened": 61, "survivors": 22, "vetted": 12, "clearedVetting": 0, "redTeamed": 0, "passed": 0, "unproven": 5, "held": 1, "killed": 6,
                  "gateFailures": {"revenue": 9, "evidence": 7, "handsOff": 2}}
        lines = save_run.summary(result(funnel=funnel))
        self.assertIn("the funnel: 61 screened, 22 survived the quick screen, 12 vetted, 0 cleared vetting, 0 red-teamed, 0 passed "
                      "(of the vetted: 5 left unproven, 1 held, 6 killed)", lines)
        self.assertIn("gates the vetted finalists missed: revenue 9, evidence 7, handsOff 2", lines)
        self.assertIn("no finalist cleared vetting: after two such launches in a row, stop and report these gates rather than launch again", lines)
        # With no gate missed (each was killed as existing, say, or held), the advice doesn't point at gates.
        bare = save_run.summary(result(funnel={**funnel, "gateFailures": {}}))
        self.assertIn("no finalist cleared vetting: after two such launches in a row, stop and report what killed or held them rather than launch again", bare)
        self.assertFalse(any(line.startswith("gates the vetted finalists missed") for line in bare))
        # A finalist that cleared its gates and was set aside is counted as cleared, so the advice doesn't fire on it.
        aside = save_run.summary(result(funnel={"screened": 4, "survivors": 2, "vetted": 1, "clearedVetting": 1, "redTeamed": 0, "passed": 0, "gateFailures": {}}))
        self.assertFalse(any(line.startswith("no finalist cleared vetting") for line in aside))
        # Survivors carried over from earlier launches are a step of their own, shown when there were some.
        self.assertFalse(any("carried over" in line for line in save_run.summary(result(funnel={**funnel, "carriedOver": 0}))))
        self.assertIn("the funnel: 61 screened, 22 survived the quick screen, 8 carried over from earlier launches, 12 vetted, 0 cleared vetting, 0 red-teamed, 0 passed "
                      "(of the vetted: 5 left unproven, 1 held, 6 killed)", save_run.summary(result(funnel={**funnel, "carriedOver": 8})))
        passed = save_run.summary(result(funnel={**funnel, "clearedVetting": 2, "redTeamed": 2, "passed": 1}))
        self.assertFalse(any(line.startswith("no finalist cleared vetting") for line in passed))
        # A summary is a convenience: a result with no funnel, or an odd one, prints what it can.
        self.assertEqual([line for line in save_run.summary(result()) if "funnel" in line], [])
        self.assertEqual([line for line in save_run.summary(result(funnel="none")) if "funnel" in line], [])
        self.assertEqual([line for line in save_run.summary(result(funnel={"screened": 3, "gateFailures": ["x"]})) if "funnel" in line], ["the funnel: 3 screened"])

    def test_it_reads_the_result_however_the_output_file_holds_it(self):
        data = result(best=idea("Alpha", "Killed: x"), rows=[row("Alpha", "killed: exists", "n")])
        for payload in (data, {"result": data}, {"result": json.dumps(data)}, json.dumps(data)):
            path = self.project / "o.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(save_run.load_result(path)["date"], "2026-01-02")
        for bad in ({"result": {"chosen": []}}, {"summary": "still running"}, ["a"]):
            path.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(ValueError):
                save_run.load_result(path)
        self.assertEqual(self.run_script({"chosen": []}).returncode, 2)
        missing = subprocess.run([sys.executable, str(SCRIPT), str(self.project / "nope.json")], capture_output=True, text=True)
        self.assertEqual(missing.returncode, 2)

    def test_what_the_workflow_returns_is_what_the_script_expects(self):
        # The fields the script reads are fields the workflow's return statement has.
        pipeline = (SKILL / "workflows" / "idea-pipeline.js").read_text(encoding="utf-8")
        returned = pipeline.split("\nreturn {\n")[-1]
        for field in ("date", "chosen", "runnersUp", "bestRemaining", "ledgerMarkdown", "unfinished", "rounds", "candidatesScreened", "counts", "searchesUsed",
                      "searchBudget", "venueLookupsUsed", "searchRefused", "ledgerRepeats", "unvetted", "held", "unproven", "funnel", "territoriesUnused"):
            self.assertRegex(returned, rf"(?m)^  {field}[,:]")
        for field in ("slug", "brief", "name"):
            self.assertIn(field, pipeline)


TAGS = "fork risk scored; better than incumbent;"
SURVIVED = f"{TAGS} survived the quick screen; not deep-vetted (promise 8). Good. Ceiling: 50,000 against 11,000"


def line(date, idea_cell, status, domain, note):
    return f"| {date} | {idea_cell} | {status} | {domain} | {note} |"


class TwoRunsVetOneIdea(unittest.TestCase):
    """On 2026-12-10 several runs started from one ledger, vetted the same carried-over survivors, and each appended its
    verdict; whichever was merged last became the newest row. A run that saves after another run's verdict is in the
    ledger writes its row as a re-vet, and says so."""

    DATE = "2026-12-10"
    LEDGER = "\n".join([save_run.LEDGER_HEADER.rstrip("\n"),
                        line("2026-12-08", "DocRunway: an expiry calendar for drivers", "runner-up", "gig workers", SURVIVED),
                        line("2026-12-08", "StartStagger: a demand-charge finder", "runner-up", "car washes", SURVIVED),
                        line("2026-12-08", "Keeper: a yarn tracker", "runner-up", "knitters", SURVIVED),
                        # What another run appended on the same day.
                        line("2026-12-10", "DocRunway: a mobile calendar", "killed: exists", "gig workers", f"{TAGS} vetting: free trackers do it"),
                        line("2026-12-10", "StartStagger: for car wash owners", "runner-up", "car washes", f"{TAGS} unproven, until a test shows what the searches couldn't")]) + "\n"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name)
        (self.project / "ideas").mkdir()
        self.ledger = self.project / "ideas" / "LEDGER.md"

    def run_script(self, rows, ledger=None, also=(), best=None):
        if ledger is not None:
            self.ledger.write_text(ledger, encoding="utf-8")
        data = {"date": self.DATE, "chosen": [], "runnersUp": [], "bestRemaining": best, "ledgerMarkdown": "\n".join(rows), "ledgerRows": [], "unfinished": []}
        output = self.project / "workflow.output"
        output.write_text(json.dumps({"result": data}), encoding="utf-8")
        extra = [arg for path in also for arg in ("--also-ledger", str(path))]
        return subprocess.run([sys.executable, str(SCRIPT), str(output), "--project", str(self.project), *extra], capture_output=True, text=True)

    def appended(self, before):
        return self.ledger.read_text(encoding="utf-8")[len(before):].strip("\n").split("\n")

    def test_a_second_verdict_of_the_same_day_is_written_as_a_re_vet_and_warned_about(self):
        rows = [line(self.DATE, "DocRunway: a paid calendar app", "killed: no revenue", "gig workers", f"{TAGS} vetting: the ceiling misses"),
                line(self.DATE, "StartStagger: a staggered start-up plan", "runner-up", "car washes", f"{TAGS} unproven, until a test shows it"),
                line(self.DATE, "Keeper: a yarn tracker", "killed: exists", "knitters", f"{TAGS} vetting: Product X"),
                line(self.DATE, "Fresh: a new idea", "runner-up", "plumbers", SURVIVED)]
        out = self.run_script(rows, self.LEDGER)
        self.assertEqual(out.returncode, 0, out.stderr)
        new = self.appended(self.LEDGER)
        self.assertEqual(new[0], rows[0].replace("| DocRunway:", "| DocRunway (re-vet 2026-12-10):"))
        self.assertEqual(new[1], rows[1].replace("| StartStagger:", "| StartStagger (re-vet 2026-12-10):"))
        # Nobody else vetted Keeper or Fresh, so their rows are as returned.
        self.assertEqual(new[2:], rows[2:])
        # Earlier rows are never touched.
        self.assertTrue(self.ledger.read_text(encoding="utf-8").startswith(self.LEDGER))
        # Loud: on stderr, and first among what the reply has to say.
        self.assertIn('WARNING: DocRunway was vetted by another run as well (2026-12-10 "killed: exists"); this run\'s verdict is "killed: no revenue", which differs. '
                      'Its row is written as "DocRunway (re-vet 2026-12-10): ...", so the newest row, the one that counts, says it judged again. '
                      "The runs started from the same ledger: say so in the reply; and since the verdicts differ, ask the person which stands, "
                      "and mark the brief of the other one superseded.", out.stderr)
        self.assertIn('WARNING: StartStagger was vetted by another run as well (2026-12-10 "runner-up"); this run\'s verdict is "runner-up", the same.', out.stderr)
        told = out.stdout.split("For the reply:\n")[1].split("\n")
        self.assertTrue(told[0].startswith("- vetted by two runs: DocRunway was vetted by another run as well"), told[0])
        self.assertTrue(told[1].startswith("- vetted by two runs: StartStagger"), told[1])
        self.assertNotIn("Keeper was vetted", out.stdout + out.stderr)
        # The ledger index reads the re-vet as the newest verdict on the same idea, as it always read the newest row.
        index = subprocess.run([sys.executable, str(SKILL / "scripts" / "ledger_index.py"), str(self.ledger)], capture_output=True, text=True).stdout
        self.assertIn("- DocRunway (re-vet 2026-12-10): a paid calendar app [no revenue, judged 3 times, newest shown]", index)

        # Saving the same output again appends nothing: its own rows, already there, are not another run's verdict.
        before = self.ledger.read_text(encoding="utf-8")
        again = self.run_script(rows)
        self.assertIn("appended 0 rows", again.stdout)
        self.assertEqual(self.ledger.read_text(encoding="utf-8"), before)

    def test_only_a_verdict_given_since_the_idea_was_screened_counts(self):
        ledger = "\n".join([save_run.LEDGER_HEADER.rstrip("\n"),
                            # An older verdict, then the screening that put the idea back in the backlog: the old kill is history.
                            line("2026-11-01", "Keeper: a yarn tracker", "killed: no demand", "knitters", f"data product; {TAGS} vetting: nobody asks"),
                            line("2026-12-08", "Keeper: a yarn tracker", "runner-up", "knitters", SURVIVED),
                            # Another idea of the same name, in another domain, vetted today.
                            line("2026-12-10", "Gauge: a plumbing log", "killed: exists", "plumbers", f"{TAGS} vetting: Product Y"),
                            # Another run's row that left the idea unvetted.
                            line("2026-12-10", "Loom: a loom planner", "runner-up", "weavers", SURVIVED),
                            # A verdict given the day after the screening, by a run this one never saw: it counts.
                            line("2026-12-08", "Spindle: a spindle shop", "runner-up", "spinners", SURVIVED),
                            line("2026-12-09", "Spindle: a spindle shop", "killed: exists", "spinners", f"{TAGS} vetting: Product Z")]) + "\n"
        rows = [line(self.DATE, "Keeper: a yarn tracker", "killed: exists", "knitters", f"{TAGS} vetting: Product X"),
                line(self.DATE, "Gauge: a knitting gauge", "killed: exists", "knitters", f"{TAGS} vetting: Product W"),
                line(self.DATE, "Loom: a loom planner", "killed: exists", "weavers", f"{TAGS} vetting: Product V"),
                line(self.DATE, "Spindle: a spindle shop", "selected", "spinners", f"{TAGS} [brief](2026-12-10-spindle.md)")]
        out = self.run_script(rows, ledger)
        self.assertEqual(self.appended(ledger), rows[:3] + [rows[3].replace("| Spindle:", "| Spindle (re-vet 2026-12-10):")])
        self.assertEqual(out.stderr.count("WARNING:"), 1, out.stderr)
        self.assertIn('Spindle was vetted by another run as well (2026-12-09 "killed: exists"); this run\'s verdict is "selected", which differs', out.stderr)

    def test_a_row_saved_before_the_other_verdict_was_seen_is_not_saved_again(self):
        # Saved once with only this checkout's ledger, then again with the default branch's, where the other run's verdict is.
        base = "\n".join(self.LEDGER.split("\n")[:5]) + "\n"
        other = self.project / "main-ledger.md"
        other.write_text(self.LEDGER, encoding="utf-8")
        rows = [line(self.DATE, "DocRunway: a paid calendar app", "killed: no revenue", "gig workers", f"{TAGS} vetting: the ceiling misses")]
        self.run_script(rows, base)
        saved = self.ledger.read_text(encoding="utf-8")
        again = self.run_script(rows, also=[other])
        self.assertIn("appended 0 rows", again.stdout)
        self.assertEqual(self.ledger.read_text(encoding="utf-8"), saved)
        self.assertIn("WARNING: DocRunway was vetted by another run as well (2026-12-10 \"killed: exists\"); this run's verdict is \"killed: no revenue\", which differs. "
                      "Its row was saved before the other verdict could be seen, and stays as it was saved.", again.stderr)

    def test_a_row_saved_in_the_re_vet_form_keeps_it_when_the_other_verdict_is_no_longer_seen(self):
        # Saved with the default branch's ledger, where the other run's verdict is, then again without it.
        base = "\n".join(self.LEDGER.split("\n")[:5]) + "\n"
        other = self.project / "main-ledger.md"
        other.write_text(self.LEDGER, encoding="utf-8")
        rows = [line(self.DATE, "DocRunway: a paid calendar app", "killed: no revenue", "gig workers", f"{TAGS} vetting: the ceiling misses")]
        self.run_script(rows, base, also=[other])
        self.assertEqual(self.appended(base), [rows[0].replace("| DocRunway:", "| DocRunway (re-vet 2026-12-10):")])
        saved = self.ledger.read_text(encoding="utf-8")
        again = self.run_script(rows)
        self.assertIn("appended 0 rows", again.stdout)
        self.assertEqual(self.ledger.read_text(encoding="utf-8"), saved)

    def test_a_re_vet_the_person_asked_for_is_left_alone_and_a_renamed_brief_is_only_warned_about(self):
        rows = [line(self.DATE, "DocRunway (re-vet 2026-12-10): a paid calendar app", "killed: no revenue", "user-directed", f"{TAGS} vetting: the ceiling misses"),
                line(self.DATE, "ShiftPlan (screened as StartStagger): a staggered start-up plan", "killed: exists", "car washes", f"{TAGS} vetting: Product X"),
                # A carried survivor this run dropped as a repeat judged nothing of its own.
                line(self.DATE, "Keeper: a yarn tracker", "runner-up", "knitters", f"{TAGS} repeats a ledger idea, so it was dropped without vetting: Other: x (same job)")]
        ledger = self.LEDGER + line("2026-12-10", "Keeper: a yarn tracker", "killed: exists", "knitters", f"{TAGS} vetting: Product X") + "\n"
        out = self.run_script(rows, ledger)
        self.assertEqual(self.appended(ledger), rows)
        self.assertEqual(out.stderr.count("WARNING:"), 1, out.stderr)
        self.assertIn("WARNING: ShiftPlan was vetted by another run as well (2026-12-10 \"runner-up\"); this run's verdict is \"killed: exists\", which differs. "
                      "Its row already names the idea it judges, and is written as returned.", out.stderr)

    def test_rows_on_another_branch_count_and_are_never_written_to(self):
        # The other run hasn't been merged: its rows are only in the default branch's copy, or its own branch's.
        base = "\n".join(self.LEDGER.split("\n")[:5]) + "\n"
        other = self.project / "main-ledger.md"
        other.write_text(self.LEDGER, encoding="utf-8")
        rows = [line(self.DATE, "DocRunway: a paid calendar app", "killed: no revenue", "gig workers", f"{TAGS} vetting: the ceiling misses")]
        alone = self.run_script(rows, base)
        self.assertEqual(self.appended(base), rows, "without the other copy, nothing shows another run")
        self.assertNotIn("WARNING", alone.stderr)
        self.ledger.write_text(base, encoding="utf-8")
        out = self.run_script(rows, also=[other])
        self.assertEqual(self.appended(base), [rows[0].replace("| DocRunway:", "| DocRunway (re-vet 2026-12-10):")])
        self.assertIn("WARNING: DocRunway was vetted by another run as well", out.stderr)
        self.assertEqual(other.read_text(encoding="utf-8"), self.LEDGER)
        missing = self.run_script(rows, also=[self.project / "nope.md"])
        self.assertEqual(missing.returncode, 2)
        self.assertIn("nothing was saved: --also-ledger", missing.stderr)
        # A copy PowerShell's ">" wrote as UTF-16 is not a ledger this script can read: nothing is saved, and it says so.
        utf16 = self.project / "utf16-ledger.md"
        utf16.write_text(self.LEDGER, encoding="utf-16")
        before = self.ledger.read_text(encoding="utf-8")
        odd = self.run_script(rows, also=[utf16])
        self.assertEqual(odd.returncode, 2, odd.stderr)
        self.assertIn("nothing was saved: --also-ledger", odd.stderr)
        self.assertEqual(self.ledger.read_text(encoding="utf-8"), before)

    def test_a_row_in_both_the_local_ledger_and_another_copy_is_cited_once(self):
        # The session's branch was cut from the default branch, so most rows are in both copies.
        other = self.project / "main-ledger.md"
        other.write_text(self.LEDGER, encoding="utf-8")
        rows = [line(self.DATE, "DocRunway: a paid calendar app", "killed: no revenue", "gig workers", f"{TAGS} vetting: the ceiling misses")]
        alone = self.run_script(rows, self.LEDGER)
        both = self.run_script(rows, self.LEDGER, also=[other])
        warning = [text for text in alone.stderr.split("\n") if text.startswith("WARNING: DocRunway")]
        self.assertEqual(len(warning), 1, alone.stderr)
        self.assertIn(warning[0], both.stderr.split("\n"), "the same verdict, read from two copies, is cited once")

    def test_the_brief_link_and_the_saved_check_still_work_on_a_re_vet_row(self):
        best = {"name": "DocRunway", "slug": "docrunway", "verdict": "Killed: no revenue", "brief": BRIEF.format(name="DocRunway", verdict="Killed: no revenue: the ceiling misses")}
        rows = [line(self.DATE, "DocRunway: a paid calendar app", "killed: no revenue", "gig workers",
                     f"{TAGS} vetting: the ceiling misses; presented as best remaining, [brief](2026-12-10-docrunway.md)")]
        self.run_script(rows, self.LEDGER, best=best)
        self.assertEqual(self.appended(self.LEDGER), [rows[0].replace("| DocRunway:", "| DocRunway (re-vet 2026-12-10):")])
        self.assertTrue((self.project / "ideas" / "2026-12-10-docrunway.md").exists())
        # The second save finds the brief saved under its row and writes no second copy.
        again = self.run_script(rows, best=best)
        self.assertIn("was already saved", again.stdout)
        self.assertFalse((self.project / "ideas" / "2026-12-10-docrunway-2.md").exists())

    def test_the_workflow_and_the_scripts_read_a_vetted_outcome_by_one_rule(self):
        spec = importlib.util.spec_from_file_location("ledger_index", SKILL / "scripts" / "ledger_index.py")
        ledger_index = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ledger_index)
        pipeline = (SKILL / "workflows" / "idea-pipeline.js").read_text(encoding="utf-8")
        js_list = lambda name: re.findall(r"'((?:[^'\\]|\\.)*)'", re.search(rf"const {name} = \[(.*)\]", pipeline).group(1))
        self.assertEqual([x.replace("\\'", "'") for x in js_list("NOT_VETTED")], list(ledger_index.NOT_VETTED))
        self.assertEqual(js_list("LEDGER_RULE_TAGS"), list(ledger_index.RULE_TAGS))
        self.assertIn(f"const REPEAT_NOTE = '{ledger_index.REPEAT_NOTE}'", pipeline)
        vetted = ledger_index.vetted_outcome
        self.assertTrue(vetted("selected", "x") and vetted("killed: exists", "quick screen: X") and vetted("Killed: red team", ""))
        self.assertTrue(vetted("runner-up", f"long game; {TAGS} held until a person settles it"))
        self.assertTrue(vetted("runner-up", f"{TAGS} repeats a ledger idea, so it was dropped without vetting: X"))
        for note in (SURVIVED, f"{TAGS} unvetted (no web access); x", f"{TAGS} quick screen cut short when searches were refused",
                     f"{TAGS} unproven on the quick screen, which found nothing", f"{TAGS} vetting didn't finish (x)"):
            self.assertFalse(vetted("runner-up", note), note)
        self.assertFalse(vetted("scanned", "round 1"))


if __name__ == "__main__":
    unittest.main()
