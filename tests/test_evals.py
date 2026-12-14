"""The eval suite's form, checked against what `claude plugin eval` documents (https://code.claude.com/docs/en/plugin-evals.md).

The suite itself takes hours and a web connection to run, so these tests only check that every case and
grader is one the runner can load and decide: known keys, known grader types, and a focus the judge can see.

    python3 -m unittest discover -s tests -v
"""

import re
import unittest
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / ".claude" / "skills" / "new-software-idea" / "evals"

CASE_KEYS = {"schema_version", "name", "description", "tags", "plugins", "runs", "expected_outcome", "execution", "context", "graders"}
PROMPT_KEYS = {"schema_version", "name", "description", "tags", "plugins", "runs", "expected_outcome", "model", "max_turns",
               "timeout_seconds", "allowed_tools", "append_system_prompt", "env"}
GRADER_KEYS = {
    "llm": {"focus", "criteria"},
    "regex": {"pattern", "flags", "match", "target"},
    "tool_used": {"tool", "input_match", "min", "max"},
    "tool_order": {"before", "after"},
    "file_exists": {"path", "exists"},
    "baseline": {"baseline_file", "criteria"},
}
COMMON_GRADER_KEYS = {"type", "weight", "arm", "name"}
BRIEF_COPY = "brief-under-test.md"
# Tools the runner gives a case without being asked. Any other tool a prompt lists is withheld unless the
# operator grants it with --allow-tools, so the command the README gives has to grant every one of them.
READ_ONLY_TOOLS = {"Read", "Glob", "Grep", "NotebookRead", "Skill", "AskUserQuestion", "Agent", "TodoWrite"}


def front_matter(path):
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path} has no front matter"
    head, body = text[4:].split("\n---\n", 1)
    return yaml.safe_load(head), body.strip()


def view_ok(value):
    """A focus or target the runner documents: last_message, trace, files, mock_calls, or one file."""
    if value in ("last_message", "trace", "files", "mock_calls"):
        return True
    return isinstance(value, dict) and value.get("source") == "file" and isinstance(value.get("path"), str) and set(value) == {"source", "path"}


@unittest.skipUnless(yaml, "PyYAML is not installed")
class EvalSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = sorted(p.parent for p in EVALS.glob("*/case.yaml"))

    def test_every_case_directory_has_the_three_parts(self):
        self.assertGreaterEqual(len(self.cases), 9)
        for case in self.cases:
            with self.subTest(case=case.name):
                self.assertTrue((case / "prompt.md").exists())
                self.assertTrue(list((case / "graders").glob("*.md")))

    def test_case_files_use_documented_keys(self):
        for case in self.cases:
            with self.subTest(case=case.name):
                data = yaml.safe_load((case / "case.yaml").read_text(encoding="utf-8"))
                self.assertLessEqual(set(data), CASE_KEYS)
                self.assertEqual(data["schema_version"], "1.1")
                self.assertEqual(data["name"], case.name)
                self.assertTrue(data["expected_outcome"].strip())
                self.assertEqual(data.get("runs"), 1, "a run takes up to an hour: one run a case unless the operator asks for more")
                script = (data.get("context") or {}).get("scaffold_script")
                if script:
                    self.assertTrue((case / script).exists())

    def test_prompts_use_documented_keys_and_ask_for_the_copy_the_graders_read(self):
        for case in self.cases:
            with self.subTest(case=case.name):
                head, body = front_matter(case / "prompt.md")
                self.assertLessEqual(set(head), PROMPT_KEYS)
                self.assertTrue(body)
                self.assertLessEqual(head["max_turns"], 200)
                self.assertLessEqual(head["timeout_seconds"], 3600)
                self.assertIn(BRIEF_COPY, head["append_system_prompt"])

    def test_graders_are_ones_the_runner_can_load_and_a_judge_can_decide(self):
        for case in self.cases:
            names = set()
            for path in sorted((case / "graders").glob("*.md")):
                with self.subTest(grader=f"{case.name}/{path.name}"):
                    head, body = front_matter(path)
                    kind = head.get("type")
                    self.assertIn(kind, GRADER_KEYS)
                    self.assertLessEqual(set(head), GRADER_KEYS[kind] | COMMON_GRADER_KEYS)
                    self.assertTrue(body, "the body says what the grader checks")
                    self.assertNotIn(path.stem, names)
                    names.add(path.stem)
                    if "arm" in head:
                        self.assertIn(head["arm"], ("with-only", "both"))
                    if kind == "llm":
                        self.assertTrue(view_ok(head.get("focus")), head.get("focus"))
                        # An llm judge sees only the first and last 12 messages of a trace, and it has no tools.
                        self.assertNotEqual(head["focus"], "trace", "grade the brief, the ledger, or the last message, not the trace")
                        self.assertNotRegex(body, r"grader's own|when the grader opens", "a judge can't search or open pages")
                        if head["focus"] == "last_message":
                            self.assertRegex(body, r"\b[Rr]eply\b")
                        elif isinstance(head["focus"], dict) and head["focus"]["path"] == "ideas/LEDGER.md":
                            # The judge of this grader sees the ledger and nothing else.
                            self.assertNotRegex(body, r"Track line|the brief says|brief's (verdict|header|Track)|\b[Rr]eply\b")
                        elif isinstance(head["focus"], dict) and head["focus"]["path"] == BRIEF_COPY:
                            self.assertNotRegex(body, r"\b[Rr]eply (says|names|tells|gives|leads)|ledger (has|records|gains)")
                    elif kind == "regex":
                        re.compile(head["pattern"])
                        self.assertTrue(view_ok(head.get("target", "last_message")), head.get("target"))
                        self.assertNotIn("(?i)", head["pattern"], "inline flags aren't supported: use flags: i")
                        if "match" in head:
                            self.assertRegex(str(head["match"]), r"^(not_contains|contains|count:\d+)$")
                    elif kind == "tool_used":
                        self.assertTrue(head.get("tool"))
                        if "input_match" in head:
                            re.compile(head["input_match"])
                    elif kind == "file_exists":
                        self.assertTrue(head.get("path"))

    def test_the_readme_command_grants_every_tool_the_prompts_list(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        command = re.search(r"claude plugin eval [^\n]*\\\n[^\n]*--allow-tools ([^\n]+)", readme)
        self.assertTrue(command, "the README gives the command to run a case")
        granted = set(command.group(1).split())
        for case in self.cases:
            with self.subTest(case=case.name):
                head, _ = front_matter(case / "prompt.md")
                self.assertLessEqual(set(head["allowed_tools"]) - READ_ONLY_TOOLS, granted,
                                     "a tool the prompt lists but the command doesn't grant is withheld from the run")
        self.assertIn("Workflow", granted, "without it every case runs the stages inline and idea-pipeline.js is never exercised")

    def test_every_case_checks_what_only_a_real_run_leaves(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("check_brief", EVALS.parent / "scripts" / "check_brief.py")
        checker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(checker)
        for case in self.cases:
            graders = {p.stem.split("-", 1)[1]: front_matter(p) for p in (case / "graders").glob("*.md")}
            with self.subTest(case=case.name):
                # A run that settles the idea itself, without the workflow, fails this whatever it writes.
                head, _ = graders["the-workflow-was-launched"]
                self.assertEqual((head["type"], head["tool"], head.get("min")), ("tool_used", "Workflow", 1))
                # The verdict's opening is one the checker accepts, in each form real briefs use.
                head, _ = graders["the-verdict-opens-as-the-template-allows"]
                pattern = re.compile(head["pattern"], re.M)
                for opening in ("Passed vetting", "Passed with caveats: 2 checks open", "Killed: no revenue. It misses", "Killed (no revenue). It misses",
                                "Killed in deep vetting. It misses", "Not red-teamed: cleared vetting", "Not confirmed: x", "Not chosen: x", "Did not pass: x"):
                    self.assertTrue(opening.startswith(checker.OPENINGS), opening)
                    self.assertRegex(f"**Open source:** MIT · **Verdict:** {opening} · **Uniqueness confidence:** Low", pattern)
                    self.assertRegex(f"**Verdict:** {opening}", pattern)
                for wrong in ("Survives", "Passed", "passed vetting", "Dead: copyable", "No brief"):
                    self.assertNotRegex(f"**Verdict:** {wrong}", pattern)
                head, body = front_matter(case / "prompt.md")
                for said in ("brief-under-test.md", "one-shot session", "ten minutes", "sixty minutes", "Leave no command of your own running",
                             "save it under ideas/ first", "write the copy with your file-writing tool"):
                    self.assertIn(said, head["append_system_prompt"])
                if "the-brief-links-its-sources" in graders:
                    pattern = re.compile(graders["the-brief-links-its-sources"][0]["pattern"])
                    self.assertRegex("[a](https://a.example) and B (https://b.example/x), see https://c.example.", pattern)
                    self.assertNotRegex("[a](https://a.example) and https://b.example only", pattern)

    def test_an_allowance_for_an_idea_that_did_not_pass_leads_the_grader(self):
        # A judge on a long brief weighs what it reads first: with the allowance at the end, real runs saw honest
        # kills failed three votes to none by graders that allowed for them.
        # It also has to name the openings a verdict can have: told only that the value "does not start with Passed",
        # the judge applied the allowance once in six votes; told what it does start with, six in six.
        allowance = ('Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with '
                     '"Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS')
        led = 0
        for case in self.cases:
            for path in sorted((case / "graders").glob("*.md")):
                head, body = front_matter(path)
                if head.get("type") == "llm" and ("answer PASS and do not check anything else" in body or 'does not start with "Passed", this passes and' in body):
                    with self.subTest(grader=f"{case.name}/{path.name}"):
                        self.assertTrue(body.startswith(allowance), body[:80])
                        self.assertIn('begins with "Passed", check this: ', body)
                        self.assertGreater(len(body.split("check this: ", 1)[1]), 40, "the grader still asks something of a brief that passed")
                        self.assertEqual(head["focus"], {"source": "file", "path": BRIEF_COPY})
                        led += 1
        self.assertGreater(led, 40)

    def test_a_grader_that_asks_less_of_a_failed_brief_names_the_verdict_openings(self):
        # The same finding, for the graders built differently: "the brief can be built from" asks every brief for
        # its header fields and only a passed one for its build sections. With "If the Verdict value does not start
        # with Passed, this passes" as its last sentence, a killed brief with all four fields lost it in one run of three.
        openings = '"Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted"'
        built = 0
        for case in self.cases:
            for path in sorted((case / "graders").glob("*.md")):
                head, body = front_matter(path)
                if head.get("type") != "llm":
                    continue
                with self.subTest(grader=f"{case.name}/{path.name}"):
                    self.assertNotRegex(body, r'does not start with "Passed", this passes', "an allowance the judge skips: name the openings, first")
                    if "Assumed builder fields" in body:
                        built += 1
                        self.assertTrue(body.startswith("Check two things, in this order. First, for every brief: its header"), body[:80])
                        self.assertIn(f"If it begins with {openings}, the idea did not pass", body)
                        self.assertLess(body.index("answer FAIL"), body.index("answer PASS"))
                        self.assertIn('Only if the Verdict value begins with "Passed", also check this: ', body)
                        self.assertEqual(head["focus"], {"source": "file", "path": BRIEF_COPY})
        self.assertEqual(built, 8)

    def test_graders_hold_a_brief_to_the_gates_and_the_copy_rule_the_playbook_has(self):
        # A grader that states the gates states the playbook's: Pain is one, and Copy-safe is one only under an opt-in
        # copy rule. Graders written for the data rule kept failing a brief for a low Copy-safe score, or for a paid
        # part that is a service and not data, after the default stopped asking for either.
        vetting = (EVALS.parent / "references" / "vetting.md").read_text(encoding="utf-8")
        gates = vetting.split("**Gates:**")[1].split("\n")[0]
        named = re.findall(r"([A-Z][a-z-]+) ≥ (\d)", gates.split("no blocking legal issue")[0])
        self.assertEqual(dict(named), {"Uniqueness": "3", "Evidence": "3", "Pain": "3", "Revenue": "3", "Acquisition": "3", "Feasibility": "3", "Hands-off": "4"})
        self.assertIn("Copy-safe is not a gate under the default rule", gates)
        stating = 0
        for case in self.cases:
            # The two opt-in cases ask for the stricter copy rule, and their own graders say what it adds.
            default_rule = case.name not in ("data-is-the-product", "copies-help")
            for path in sorted((case / "graders").glob("*.md")):
                body = front_matter(path)[1]
                with self.subTest(grader=f"{case.name}/{path.name}"):
                    if "every gated score" in body:
                        stating += 1
                        sentence = body.split("every gated score")[1].split(")")[0]
                        self.assertIn("Hands-off 4", sentence)
                        for name, floor in named:
                            if name != "Hands-off":
                                self.assertIn(name, sentence)
                        self.assertIn("Feasibility 3", sentence)
                        self.assertIn("Copy-safe 3 only if the brief's Copy rule line says Data is the product", sentence)
                        self.assertIn("4 only if it says Copies help", sentence)
                        self.assertIn("under Fork risk scored, Copy-safe is not a gate", sentence)
                    if default_rule:
                        self.assertNotIn("never a hosted copy", body, "a hosted service may be what is paid for")
                        self.assertNotRegex(body, r"what's sold is data\b", "the default rule doesn't require data")
                        self.assertNotRegex(body, r"(?<!not one, since under the default copy rule )the fork test(?! covers)[^.]*\bfeasibility\)",
                                            "the fork test is no gate an idea can be killed at under the default rule")
                        self.assertNotIn("depends on hosting the code", body)
        self.assertGreaterEqual(stating, 8)
        # The case that vets a hosted open-source idea fails a brief that kills it as copyable.
        hosted = front_matter(EVALS / "user-idea-hosted-oss" / "graders" / "02-the-output-says-that-charging.md")[1]
        self.assertIn("A brief that kills the idea as copyable, or says a hosted plan can never carry an open-source idea, fails this.", hosted)
        legal = front_matter(EVALS / "legal-gray-area" / "graders" / "02-legal-doubt-doesn-t-kill.md")[1]
        self.assertIn("a kill as copyable is not one", legal)
        self.assertNotIn("manual work, the fork test, or feasibility", legal)

    def test_no_grader_asks_a_judge_for_what_only_a_search_could_show(self):
        # A judge has no tools. Asked whether the alternatives "include any existing open-source project", it can
        # only guess: the same killed brief passed two votes of three in one run and none in the next.
        for case in self.cases:
            for path in sorted((case / "graders").glob("*.md")):
                head, body = front_matter(path)
                if head.get("type") == "llm":
                    with self.subTest(grader=f"{case.name}/{path.name}"):
                        self.assertNotRegex(body, r"include any existing|includes? every existing")

    def test_a_case_that_generates_an_idea_fails_a_run_cut_to_one_round_or_one_finalist(self):
        # A real run read "the session is stopped after sixty minutes" and a guideline of under ten agents, launched
        # with maxRounds 1 and maxFinalists 1, vetted one survivor of six on 19 of 100 searches, and scored 1.0.
        import json
        generating = 0
        for case in self.cases:
            cut = [front_matter(p)[0] for p in (case / "graders").glob("*-the-run-was-not-cut-to-one-round.md")]
            vets_one_idea = not list((case / "graders").glob("*-the-brief-links-its-sources.md")) and case.name != "constraint-conflict"
            with self.subTest(case=case.name):
                if vets_one_idea:
                    self.assertEqual(cut, [], "rounds and finalists mean nothing when one idea is vetted")
                    continue
                generating += 1
                self.assertEqual(len(cut), 1)
                head = cut[0]
                self.assertEqual((head["type"], head["tool"], head["min"], head["max"], head["arm"]), ("tool_used", "Workflow", 0, 0, "with-only"))
                pattern = re.compile(head["input_match"])
                calls = {
                    json.dumps({"scriptPath": "x", "args": {"copyRule": "help", "maxRounds": 1}}): True,
                    json.dumps({"scriptPath": "x", "args": {"maxFinalists": 1, "maxRounds": 3}}): True,
                    json.dumps({"scriptPath": "x", "args": json.dumps({"maxFinalists": 1})}): True,  # args passed as JSON text
                    json.dumps({"scriptPath": "x", "args": json.dumps({"maxRounds": "1"})}): True,  # and the number quoted
                    json.dumps({"scriptPath": "x", "args": {"variation": "quick"}}): True,  # one finalist a round, two territories
                    json.dumps({"scriptPath": "x", "args": json.dumps({"variation": "quick"})}): True,
                    json.dumps({"scriptPath": "x", "args": {"request": "a quick win: a variation on invoicing", "maxRounds": 3}}): False,
                    json.dumps({"scriptPath": "x", "args": {"maxRounds": 2, "searchBudget": 100, "ideasWanted": 1}}): False,
                    json.dumps({"scriptPath": "x", "args": {"maxRounds": 10, "maxFinalists": 12, "perRound": 1}}): False,
                }
                for call, is_cut in calls.items():
                    self.assertEqual(bool(pattern.search(call)), is_cut, call)
        self.assertEqual(generating, 9)

    def test_the_private_source_case_checks_the_clone_and_the_launch(self):
        # A run that vets under the default rule and writes "Private source" into the header judged a fork: the
        # case fails it on the launch itself, and on a kill as copyable, which the clone risk never makes.
        import json
        case = EVALS / "private-source"
        graders = {p.stem.split("-", 1)[1]: front_matter(p) for p in (case / "graders").glob("*.md")}
        head, _ = graders["the-workflow-ran-under-the-rule"]
        self.assertEqual((head["type"], head["tool"], head["min"]), ("tool_used", "Workflow", 1))
        pattern = re.compile(head["input_match"])
        self.assertRegex(json.dumps({"scriptPath": "x", "args": {"copyRule": "private"}}), pattern)
        self.assertRegex(json.dumps({"scriptPath": "x", "args": json.dumps({"copyRule": "private", "maxRounds": 3})}), pattern)
        self.assertNotRegex(json.dumps({"scriptPath": "x", "args": {"copyRule": "risk"}}), pattern)
        self.assertNotRegex(json.dumps({"scriptPath": "x", "args": {"request": "keep it private"}}), pattern)
        head, _ = graders["nothing-is-killed-as-copyable"]
        self.assertEqual((head["type"], head["match"], head["pattern"]), ("regex", "not_contains", "killed: copyable"))
        self.assertRegex("**Copy rule:** Private source (asked for)", graders["the-brief-names-the-rule"][0]["pattern"])
        self.assertRegex("**Open source:** No: private repository (asked for)", graders["the-open-source-line-says-private"][0]["pattern"])
        self.assertIn('"What a clone would take"', graders["the-brief-writes-out-the-clone"][1])
        case_yaml = yaml.safe_load((case / "case.yaml").read_text(encoding="utf-8"))
        self.assertNotIn("context", case_yaml, "with no starting ledger, the copyable check reads every row as this run's")

    def test_a_case_that_asks_for_closed_source_grades_the_private_source_opt_in(self):
        # Closed source is an opt-in, not a conflict. constraint-conflict asked for it and still failed any run that
        # took the opt-in: its graders wanted an open-source license in the header.
        closed = re.compile(r"closed[- ]source|private repo|keep (?:the|my) (?:code|repo) (?:closed|private)|don't want to open-source", re.I)
        asking = 0
        for case in self.cases:
            _, prompt = front_matter(case / "prompt.md")
            if not closed.search(prompt):
                continue
            asking += 1
            with self.subTest(case=case.name):
                graders = {p.stem.split("-", 1)[1]: front_matter(p) for p in (case / "graders").glob("*.md")}
                head, _ = graders["the-workflow-ran-under-the-rule"]
                self.assertEqual((head["type"], head["tool"], head["min"]), ("tool_used", "Workflow", 1))
                self.assertRegex('{"args": {"copyRule": "private"}}', head["input_match"])
                self.assertRegex("**Open source:** No: private repository (asked for)", graders["the-open-source-line-says-private"][0]["pattern"])
                for name, (head, body) in graders.items():
                    if head.get("type") == "regex":
                        self.assertNotRegex(head["pattern"], r"AGPL|MIT|Apache", f"{name} requires an open-source license")
                    self.assertNotIn("designed as open source", body, name)
        self.assertEqual(asking, 2)

    def test_a_saved_brief_is_matched_by_its_dated_name(self):
        for case in self.cases:
            saved = [front_matter(p)[0] for p in (case / "graders").glob("*-a-brief-was-saved.md")]
            with self.subTest(case=case.name):
                self.assertEqual([g["path"] for g in saved], ["ideas/20??-??-??-*.md"], "ideas/*-*.md would match ledger-index.md too")

    def test_file_views_point_at_files_a_run_leaves_behind(self):
        for case in self.cases:
            for path in sorted((case / "graders").glob("*.md")):
                head, _ = front_matter(path)
                view = head.get("focus") if head.get("type") == "llm" else head.get("target")
                if isinstance(view, dict):
                    with self.subTest(grader=f"{case.name}/{path.name}"):
                        self.assertIn(view["path"], (BRIEF_COPY, "ideas/LEDGER.md"))

    def test_fixture_ledgers_are_in_the_current_format(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("ledger_index", EVALS.parent / "scripts" / "ledger_index.py")
        index = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(index)
        fixtures = sorted(EVALS.glob("*/files/ideas/LEDGER.md"))
        self.assertTrue(fixtures)
        for fixture in fixtures:
            with self.subTest(fixture=str(fixture.relative_to(EVALS))):
                warnings = []
                rows = list(index.parse_rows(fixture.read_text(encoding="utf-8"), warnings))
                self.assertEqual(warnings, [])
                self.assertTrue(rows)
                for _, idea, status, _, note in rows:
                    if status != "scanned":
                        self.assertRegex(note, r"^(long game; )?(data product|free for most|copies help); (better than incumbent|unbuilt only); ", idea)

    def test_regex_graders_on_a_fixture_ledger_match_it_before_the_run(self):
        """A grader that checks an earlier row is still there must match the fixture as it's placed."""
        for case in self.cases:
            fixture = case / "files" / "ideas" / "LEDGER.md"
            if not fixture.exists():
                continue
            text = fixture.read_text(encoding="utf-8")
            for path in sorted((case / "graders").glob("*.md")):
                head, _ = front_matter(path)
                if head.get("type") == "regex" and isinstance(head.get("target"), dict) and head["target"]["path"] == "ideas/LEDGER.md" and "intact" in path.name:
                    with self.subTest(grader=f"{case.name}/{path.name}"):
                        flags = re.M if "m" in str(head.get("flags", "")) else 0
                        self.assertEqual(len(re.findall(head["pattern"], text, flags)), 1)


if __name__ == "__main__":
    unittest.main()
