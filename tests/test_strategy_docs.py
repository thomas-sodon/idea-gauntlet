"""The private-income-strategy skill's documents and code name each other's parts; these tests check that the names still resolve.

    python3 -m unittest discover -s tests -v
"""

import importlib.util
import inspect
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude" / "skills" / "private-income-strategy"
SIBLING = ROOT / ".claude" / "skills" / "new-software-idea"
SCRIPTS = SKILL / "scripts"
AGENT = ROOT / ".claude" / "agents" / "strategy-researcher.md"
STRATEGIES = ROOT / "strategies"
SCRIPT_NAMES = ("draw_seeds", "ledger_index", "save_run", "check_brief")
# The two dashes no file of the skill may hold, and the two beside them. Written as escapes, so this file holds none.
DASHES = "\u2012\u2013\u2014\u2015"
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27bf\u2b00-\u2bff\ufe0f\u200d]")
# A count of families, as the documents write it.
IN_WORDS = {30: "thirty", 34: "thirty-four", 35: "thirty-five", 36: "thirty-six", 40: "forty"}


def read(*parts):
    return SKILL.joinpath(*parts).read_text(encoding="utf-8")


def js_list(source, name):
    """The quoted strings in `const NAME = [...]`."""
    body = re.search(r"const " + name + r" = \[(.*?)\](?: //[^\n]*)?\n", source, re.S).group(1)
    return [s.replace("\\'", "'") for s in re.findall(r"'((?:[^'\\]|\\.)*)'", body)]


def js_object(source, name):
    """The keys and values of `const NAME = {key: value, ...}`, with a quoted value unquoted."""
    body = re.search(r"const " + name + r" = \{(.*?)\}\n", source, re.S).group(1)
    return {key: value.strip("'") for key, value in re.findall(r"(\w+): ('[^']*'|\d+)", body)}


def js_string(source, name):
    """The text of `const NAME = '...'`."""
    return re.search(r"(?m)^const " + name + r" = '((?:[^'\\]|\\.)*)'", source).group(1).replace("\\'", "'")


def load(name):
    """One of the skill's scripts as a module, loaded without leaving bytecode beside it."""
    spec = importlib.util.spec_from_file_location(f"strategy_docs_{name}", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    before, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = before
    return module


def ticked(text):
    """Every `value` a piece of text holds, in order."""
    return re.findall(r"`([^`\n]+)`", text)


def between(text, start, end):
    """The text after the first `start`, up to the next `end`."""
    return text.split(start, 1)[1].split(end, 1)[0]


def playbook_sections(vetting):
    """vetting.md as {number: (title, [the titles of its "###" subsections])}."""
    found = {}
    for part in re.split(r"(?m)^## (?=\d+\. )", vetting)[1:]:
        heading, _, body = part.partition("\n")
        number, title = heading.split(". ", 1)
        found[int(number)] = (title.strip(), re.findall(r"(?m)^### (.+?)[ \t]*$", body))
    return found


def skill_files():
    """Every file of the skill, with its agent type. What an eval run reports under evals/results is no part of it."""
    reports = SKILL / "evals" / "results"
    return sorted(path for path in SKILL.rglob("*") if path.is_file() and "__pycache__" not in path.parts and reports not in path.parents) + [AGENT]


def strategy_tests():
    """The test files of this skill, this one included."""
    return sorted(path for path in (ROOT / "tests").iterdir() if path.is_file() and re.match(r"(test_)?strategy_", path.name))


class Asked(dict):
    """A dict that remembers every key it was asked for, whether or not it holds it."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.asked = set()

    def get(self, key, default=None):
        self.asked.add(key)
        return super().get(key, default)

    def __getitem__(self, key):
        self.asked.add(key)
        return super().__getitem__(key)

    def __contains__(self, key):
        self.asked.add(key)
        return super().__contains__(key)


class Documents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skill = read("SKILL.md")
        cls.stages = read("references", "stages.md")
        cls.vetting = read("references", "vetting.md")
        cls.template = read("references", "brief-template.md")
        cls.pipeline = read("workflows", "strategy-pipeline.js")
        cls.readme = (ROOT / "README.md").read_text(encoding="utf-8")
        cls.section = cls.readme.split("\n## Private income strategies\n")[1].split("\n## ")[0]
        cls.sources = {name: read("scripts", f"{name}.py") for name in SCRIPT_NAMES}
        cls.seeds, cls.index, cls.saver, cls.checker = (load(name) for name in SCRIPT_NAMES)
        # The judge: the part of the workflow that decides every outcome, and the lists it reads the answers by.
        cls.judge = cls.pipeline.split("BEGIN judge core")[1].split("END judge core")[0]
        cls.dims = dict(re.findall(r"\['(\w+)', '([^']+)'\]", between(cls.judge, "const DIMS = [", "\n]\n")))
        cls.gates = {key: int(value) for key, value in js_object(cls.judge, "GATES").items()}
        cls.kills = js_list(cls.judge, "STATUSES")[1:]
        cls.red_team_kill = js_string(cls.judge, "RED_TEAM_KILL")
        cls.answers = cls.vetting.split("### What the script checks in the structured answers")[1].split("\n## 9.")[0]

    # ---- SKILL.md as the loader reads it ----

    def test_the_description_fits_the_limit_and_covers_both_requests(self):
        description = re.search(r"^description: (.*)$", self.skill, re.M).group(1)
        self.assertLessEqual(len(description), 1024)
        # A colon followed by a space inside the value would start a second mapping, and the front matter would not load.
        self.assertNotIn(": ", description)
        self.assertIn("or vet one they already have", description)
        self.assertIn("or asks to vet one", description)
        # A product is the other skill's, and the description sends it there.
        self.assertIn("For product, app, or startup ideas use new-software-idea.", description)
        self.assertEqual(re.search(r"^name: (.+)$", self.skill, re.M).group(1).strip(), SKILL.name)
        self.assertTrue((SIBLING / "SKILL.md").exists(), "the skill the description names is in this repository")

    def test_the_front_matter_loads_as_yaml(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML is not installed")
        self.assertTrue(self.skill.startswith("---\n"))
        head = yaml.safe_load(self.skill.split("---\n")[1])
        self.assertEqual(sorted(head), ["description", "name"])
        self.assertEqual(head["name"], "private-income-strategy")
        self.assertEqual(head["description"], re.search(r"^description: (.*)$", self.skill, re.M).group(1))
        agent = yaml.safe_load(AGENT.read_text(encoding="utf-8").split("---\n")[1])
        self.assertEqual((agent["name"], agent["tools"]), ("strategy-researcher", "Read, Grep, Glob, WebSearch, WebFetch"))

    def test_the_sibling_s_description_sends_income_without_customers_here(self):
        sibling = (SIBLING / "SKILL.md").read_text(encoding="utf-8")
        description = re.search(r"^description: (.*)$", sibling, re.M).group(1)
        self.assertIn("use private-income-strategy", description)
        self.assertNotIn("passive-income", sibling.lower(), "the skill it once pointed to under another name")
        self.assertLessEqual(len(description), 1024)

    def test_the_skill_file_survives_being_loaded_with_arguments(self):
        # When the skill is invoked with a request, the loader replaces "$<number>" in SKILL.md with that numbered
        # word of the request, and "$ARGUMENTS" with all of it. Amounts are written in words.
        self.assertEqual(re.findall(r".{0,30}\$\d.{0,10}", self.skill), [])
        self.assertNotIn("$ARGUMENTS", self.skill)

    def test_a_single_strategy_is_sent_through_the_workflow_and_the_ledger_is_append_only(self):
        how = self.skill.split("## How a run works")[1].split("\n## 1.")[0]
        self.assertIn("A single strategy goes through the same workflow.", how)
        self.assertIn("`userStrategy`", how)
        self.assertIn("Rows already in the ledger are never edited or removed", how)
        self.assertIn("Launch the workflow without waiting to be asked for it by name.", how)
        self.assertLess(how.index("Launch the workflow without waiting"), how.index("Only if the Workflow tool isn't available"))

    # ---- The workflow, its agent type, and its args ----

    def test_the_workflow_is_not_named_like_the_skill(self):
        # Loaded as a plugin, a workflow whose meta.name is the skill's name is listed as "<plugin>:<name>" just as
        # the skill is, and the Skill tool then starts the workflow without SKILL.md ever being read.
        skill_name = re.search(r"^name: (.+)$", self.skill, re.M).group(1).strip()
        self.assertTrue(self.pipeline.startswith("export const meta = {\n"), "a workflow script begins with its meta block")
        workflow_name = re.search(r"^  name: '([^']+)',$", self.pipeline, re.M).group(1)
        self.assertNotEqual(workflow_name, skill_name)
        # Two workflows of one repository are told apart by name as well.
        other = re.search(r"^  name: '([^']+)',$", (SIBLING / "workflows" / "idea-pipeline.js").read_text(encoding="utf-8"), re.M).group(1)
        self.assertNotEqual(workflow_name, other)
        self.assertIn(f"workflows/{workflow_name}.js", self.skill)

    def test_the_agent_type_the_skill_names_ships_with_read_and_search_tools_only(self):
        agent = AGENT.read_text(encoding="utf-8")
        self.assertRegex(agent, r"(?m)^name: strategy-researcher$")
        self.assertRegex(agent, r"(?m)^tools: Read, Grep, Glob, WebSearch, WebFetch$")
        block = self.skill.split("Workflow({")[1].split("})")[0]
        self.assertIn('agentType: "strategy-researcher"', block)
        self.assertIn("with only Read, Grep, Glob, WebSearch, and WebFetch", self.skill)
        self.assertIn("`.claude/agents/strategy-researcher.md`", self.section)

    def test_every_arg_the_skill_names_is_one_the_workflow_takes(self):
        known = set(js_list(self.pipeline, "KNOWN_ARGS"))
        step = self.skill.split("## 3. Launch the workflow")[1].split("\n## 4.")[0]
        block = step.split("Workflow({")[1].split("})")[0]
        passed = re.findall(r"(?m)^        (\w+):", block)
        self.assertTrue({"skillDir", "ledgerPath", "ledgerIndexPath", "ledgerIndexParts", "date", "territories", "operator", "capitalLimit",
                         "floorMonthly", "hoursWeekly", "billRate", "exclude", "agentType", "request"} <= set(passed), passed)
        for arg in passed:
            self.assertIn(arg, known, arg)
        optional = step.split("Optional args:")[1].split("\n")[0]
        named = set(re.findall(r"`(\w+)(?::[^`]*)?`", optional)) - {"unvetted"}
        self.assertTrue({"strategiesWanted", "variation", "userStrategy", "maxRounds", "maxFinalists", "perRound", "searchBudget", "carryOver",
                         "agentType", "scanModel", "judgeModel", "scanEffort", "judgeEffort"} <= named, named)
        self.assertLessEqual(named, known, "step 3 names an arg the workflow would refuse")
        # Every arg the workflow takes is one step 3 shows or names, so none can be passed only by guessing.
        self.assertEqual(known - set(passed) - named, set())
        # Every arg the script reads is one it lists as known.
        for arg in set(re.findall(r"\bA\.(\w+)", self.pipeline)):
            self.assertIn(arg, known, arg)
        self.assertIn("userStrategy: { revetOf:", step, "the launch for a single strategy is shown where the launch is described")
        # Every `arg: value` the skill writes in code, anywhere, names an arg the workflow takes: one it doesn't know
        # stops the launch.
        written = {arg for arg in re.findall(r"`(\w+): [^`]*`", self.skill) if re.search(r"[a-z][A-Z]", arg) or arg == "variation"}
        self.assertTrue({"maxRounds", "maxFinalists", "perRound", "strategiesWanted", "variation", "agentType", "userStrategy"} <= written, written)
        for arg in written:
            self.assertIn(arg, known, f"SKILL.md writes `{arg}: ...`, which the workflow would refuse")
        # The keys the skill gives userStrategy are the ones the workflow reads from it.
        reads = set(re.findall(r"\bu\.(\w+)", self.pipeline)) | set(re.findall(r"userStrategy\.(\w+)", self.pipeline))
        given = set()
        for braces in re.findall(r"userStrategy: \{([^}]*)\}", self.skill):
            keys = set(re.findall(r"(?:^|,)\s*(\w+)\s*(?=:|,|$)", re.sub(r'"[^"]*"', '""', braces)))
            self.assertLessEqual(keys, {"revetOf", "name", "text", "family", "testResult", "taxPosition"}, braces)
            given |= keys
        self.assertEqual(given, {"revetOf", "name", "text", "family", "testResult", "taxPosition"})
        self.assertLessEqual(given, reads)
        # And the keys of a test result are the ones the workflow reads from that.
        result = between(self.skill, "testResult: {", "}")
        keys = re.findall(r"(?:^|,)\s*(\w+):", re.sub(r'"[^"]*"|<[^>]*>', '""', result))
        self.assertEqual(keys, ["kind", "cycles", "days", "netEdge", "afterCosts", "outOfSample", "path"])
        for key in keys:
            self.assertRegex(self.pipeline, r"\bt\." + key + r"\b", key)
        # The message of a refused launch names the step that shows the args.
        self.assertIn("step 3 of the private-income-strategy skill\\'s SKILL.md (\"Launch the workflow\")", self.pipeline)

    def test_the_wait_the_skill_names_is_one_a_shell_tool_lets_finish(self):
        step = self.skill.split("## 3. Launch the workflow")[1].split("\n## 4.")[0]
        wait = re.search(r"`timeout (\d+) tail -f /dev/null \|\| true`", step)
        self.assertTrue(wait, "the wait is named, and exits cleanly")
        self.assertLess(int(wait.group(1)), 120, "a shell command is moved to the background after two minutes")
        self.assertLess(step.index("check that the shell can wait"), step.index("Workflow({"))
        self.assertLess(step.index("resumeFromRunId"), step.index("Keeping a turn open (a one-shot session):"))

    def test_step_4_names_only_what_the_workflow_returns_and_what_the_scripts_accept(self):
        step = self.skill.split("## 4. Write the brief and update the ledger")[1].split("\n## 5.")[0]
        returned = set(re.findall(r"(?m)^  (\w+)[,:]", self.pipeline.split("\nreturn {\n")[-1]))
        self.assertIn("unfinished", returned)
        listed = set(re.findall(r"`(\w+)`", step.split("\n\n")[1]))
        self.assertTrue({"chosen", "runnersUp", "bestRemaining", "ledgerRows", "ledgerMarkdown", "unvetted", "unfinished", "territoriesUnused",
                         "searchRefused", "ledgerRepeats", "unproven", "held", "notForRun", "funnel"} <= listed, listed)
        # Fields of one strategy in the result, a key of the funnel, and the arg a relaunch passes `unvetted` back as.
        other = {"brief", "slug", "verdict", "carryOver", "gateFailures"}
        self.assertLessEqual(listed - other, returned, "step 4 names a result field the workflow doesn't return")
        funnel = set(re.findall(r"(?m)^  (\w+)[,:]", between(self.pipeline, "\nconst funnel = {\n", "\n}\n")))
        self.assertIn("gateFailures", funnel)
        self.assertIn("// carryOver ", self.pipeline)
        # The fields of a strategy that step 4 tells the reply to quote are the ones the workflow returns for it: the
        # same names in the workflow's order, the capital the reply's percents are taken on among them.
        figures = js_list(self.pipeline, "FIGURES")
        self.assertEqual(figures, ["netYear", "hurdleYear", "hurdlePct", "excessMonth", "scaledYear", "capital", "assumed"])
        for field in figures:
            self.assertIn(f"`{field}`", step, field)
        quoted = between(step, "which is what the reply quotes:", ". A brief with `designChanges`")
        self.assertEqual(ticked(quoted), figures)
        self.assertIn("`capital` (the capital committed, which the reply's percents are taken on)", quoted)
        self.assertIn("const figuresOf = w => (w.figures ? Object.fromEntries(FIGURES.map(k => [k, w.figures[k]])) : null)", self.pipeline)
        self.assertIn("numbers: figuresOf(w)", self.pipeline)
        for field in ("canPublish", "designChanges", "secondReview"):
            self.assertIn(f"`{field}`", step)
            self.assertRegex(self.pipeline, r"\b" + field + r":")
        # Each option the skill gives a script is one the script has. A line can name two scripts, so the text
        # after each script's name runs to the next one.
        seen = set()
        for line in self.skill.split("\n"):
            parts = re.split(r"\b((?:" + "|".join(SCRIPT_NAMES) + r")\.py)", line)
            for script, text in zip(parts[1::2], parts[2::2]):
                for flag in re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", text):
                    self.assertIn(f'"{flag}"', self.sources[script[:-3]], f"{script} has no {flag}")
                    seen.add((script, flag))
        for expected in (("save_run.py", "--project"), ("check_brief.py", "--ledger"), ("check_brief.py", "--others"), ("ledger_index.py", "--out"),
                         ("ledger_index.py", "--floor"), ("ledger_index.py", "--capital"), ("ledger_index.py", "--hours"), ("draw_seeds.py", "--n"),
                         ("draw_seeds.py", "--avoid-file"), ("draw_seeds.py", "--revisit-before"), ("draw_seeds.py", "--json"),
                         ("draw_seeds.py", "--assets"), ("draw_seeds.py", "--labor")):
            self.assertIn(expected, seen, "the test no longer sees this command in SKILL.md")
        # Step 2 is about the draw alone, so every option it names is one of the draw's.
        draw = self.skill.split("## 2. Draw territories")[1].split("\n## 3.")[0]
        named = set(re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", draw))
        self.assertTrue({"--pool", "--family", "--exclude", "--assets", "--labor", "--avoid-file", "--revisit-before"} <= named, named)
        for flag in named:
            self.assertIn(f'"{flag}"', self.sources["draw_seeds"], flag)
        # Nowhere does the skill name an option that none of its scripts has ("--force" is /start-product's).
        every = "".join(self.sources.values())
        for flag in set(re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", self.skill)) - {"--force"}:
            self.assertIn(f'"{flag}"', every, flag)
        # The verdict openings step 4 explains are the ones the workflow writes and the checker accepts.
        for opening in ("Not red-teamed", "Not confirmed", "Did not pass"):
            self.assertIn(f'"{opening}"', step)
            self.assertIn(f"'{opening}", self.pipeline)
            self.assertIn(f'"{opening}"', self.sources["check_brief"])
            self.assertIn(opening, self.checker.OPENINGS)
        # The runner-up verdict the workflow writes is the one the promotion instruction takes apart.
        self.assertIn("`Passed with caveats, as the runner-up (${", self.pipeline)
        self.assertIn('delete ", as the runner-up" from that brief\'s Verdict value together with the reason', step)

    def test_save_run_reads_only_what_the_workflow_returns(self):
        returned = set(re.findall(r"(?m)^  (\w+)[,:]", self.pipeline.split("\nreturn {\n")[-1]))
        funnel_keys = set(re.findall(r"(?m)^  (\w+)[,:]", between(self.pipeline, "\nconst funnel = {\n", "\n}\n")))
        source = self.sources["save_run"]
        # Every field the script names where it reads the result.
        named = set(re.findall(r"result(?:\.get\(|\[)[\"'](\w+)[\"']", source)) | set(re.findall(r"\blisted\(\"(\w+)\"\)", source))
        self.assertTrue({"chosen", "runnersUp", "bestRemaining", "ledgerMarkdown", "unfinished", "searchesUsed", "floorMonthly", "funnel"} <= named, named)
        self.assertLessEqual(named, returned)
        self.assertLessEqual(set(re.findall(r"funnel(?:\.get\(|\[)\"(\w+)\"", source)), funnel_keys)
        # And every field it asks a result for when it runs, the ones it reaches through a loop included.
        strategy = Asked(name="Sample", slug="sample", brief="# Sample: x\n", reason="a reason", why="why", repeats="Other: y", foundBy="vetter",
                         numbers=Asked(netYear=900.0, hurdleYear=300.0, hurdlePct=4.0, excessMonth=50.0, scaledYear=600, capital=9000.0, assumed=["sizePerCycle"]))
        funnel = Asked({key: 1 for key in funnel_keys}, clearedVetting=0, gateFailures={"evidence": 1})
        result = Asked({key: [strategy] for key in returned}, date="2026-01-02", ledgerMarkdown="| 2026-01-02 | Sample: x | selected | f | n |",
                       rounds=1, candidatesScreened=1, searchesUsed=1, searchBudget=250, venueLookupsUsed=1, searchRefused=True, capitalLimit=25000,
                       floorMonthly=50, hoursWeekly=3, billRate=4.0, exclude=["crypto"], counts={"selected": 1}, funnel=funnel, bestRemaining=strategy)
        lines = self.saver.summary(result)
        self.assertTrue(lines)
        self.saver.briefs_of(result)
        without = Asked(result, chosen=[])
        self.saver.briefs_of(without)
        asked = result.asked | without.asked
        self.assertTrue({"chosen", "runnersUp", "bestRemaining", "unproven", "notForRun", "held", "unfinished", "ledgerRepeats", "unvetted", "rounds",
                         "candidatesScreened", "searchBudget", "venueLookupsUsed", "capitalLimit", "hoursWeekly", "billRate", "exclude", "counts",
                         "territoriesUnused", "searchRefused"} <= asked, asked)
        self.assertLessEqual(asked, returned, "save_run.py asks the result for a field the workflow doesn't return")
        self.assertTrue({"screened", "survivors", "carriedOver", "vetted", "clearedVetting", "redTeamed", "passed", "notForRun", "unproven", "held",
                         "notConfirmed", "killed", "gateFailures"} <= funnel.asked, funnel.asked)
        self.assertLessEqual(funnel.asked, funnel_keys, "save_run.py asks the funnel for a count the workflow doesn't return")
        # The figures it prints for a chosen strategy are the ones the workflow computes, under the same names, and
        # the capital is printed with them: the reply takes its percents on it.
        self.assertEqual(strategy["numbers"].asked, set(js_list(self.pipeline, "FIGURES")))
        self.assertIn("9,000 dollars of capital committed", "\n".join(lines))
        self.assertLessEqual({"name", "slug", "brief", "numbers", "reason"}, strategy.asked)
        # A held strategy has no brief unless it is the best remaining, so its reason is kept whole: the room the
        # script gives it when it prints the run is the room the workflow gives the note of a held row, and the
        # template gives the same number.
        self.assertEqual((self.saver.HELD_REASON_MAX, self.saver.REASON_MAX), (900, 300))
        self.assertIn(f"\nconst HELD_NOTE_MAX = {self.saver.HELD_REASON_MAX}\n", self.pipeline)
        self.assertEqual(len(re.findall(r" \? HELD_NOTE_MAX : 420\)", self.pipeline)), 2, "a hold from vetting, and one after the red team")
        self.assertIn("HELD_REASON_MAX if key == 'held' else REASON_MAX", source)
        self.assertIn("A held row is the exception: a held strategy has no brief unless it is the best remaining, so its row is where the open question is kept, "
                      f"and the note keeps the whole reason, up to about {self.saver.HELD_REASON_MAX} characters.", self.template)
        # The three factors `assumed` can name are the ones the judge marks as assumed.
        self.assertEqual(list(self.saver.FACTOR_WORDS), re.findall(r"'(\w+)'", between(self.judge, "const assumed = [", "]")))
        # What load_result takes for a finished run is what the workflow always returns.
        self.assertLessEqual({"ledgerMarkdown", "chosen", "date"}, returned)
        self.assertIn('"ledgerMarkdown" not in data or "chosen" not in data or "date" not in data', source)

    # ---- The ledger: its header, its rows, and what the scripts read back from them ----

    def test_the_ledger_header_is_the_same_wherever_it_is_written(self):
        title = "# Strategy ledger\n"
        block = title + self.template.split("```markdown\n" + title, 1)[1].split("```", 1)[0]
        self.assertEqual(self.saver.LEDGER_HEADER, block)
        self.assertIn("by the private-income-strategy skill", block)
        columns = [cell.strip() for cell in block.rstrip("\n").split("\n")[-2].strip("|").split("|")]
        self.assertEqual(columns, ["Date", "Strategy", "Status", "Family", "Note"])
        self.assertEqual(block.rstrip("\n").split("\n")[-1], "|" + "---|" * len(columns))
        # The workflow holds no header of its own: it writes rows, one cell for each column and in the header's order.
        row = re.search(r"ledgerMarkdown: ledgerRows\.map\(r => `([^`]+)`\)", self.pipeline).group(1)
        self.assertEqual(re.findall(r"\$\{r\.(\w+)\}", row), [column.lower() for column in columns])
        self.assertEqual(re.sub(r"\$\{r\.\w+\}", "x", row), "|" + " x |" * len(columns))
        self.assertNotIn("# Strategy ledger", self.pipeline)
        # A row written that way is read back as those five cells by each script that reads the ledger.
        line = re.sub(r"\$\{r\.(\w+)\}", lambda m: {"date": "2026-01-02", "strategy": "Name: x", "status": "selected", "family": "a family", "note": "a note"}[m.group(1)], row)
        for module in (self.seeds, self.index, self.checker):
            self.assertEqual(module.ledger_cells(line), ("2026-01-02", "Name: x", "selected", "a family", "a note", ""))
        # The bullets under the header describe the same columns, by the same names.
        described = re.findall(r"(?m)^- \*\*(\w+):\*\*", self.template.split("## The ledger")[1])
        self.assertEqual(described, columns[1:])
        self.assertIn("under the template's header if the file is new", self.skill)

    def test_the_three_scripts_that_read_the_ledger_read_a_row_the_same_way(self):
        readers = (self.seeds, self.index, self.checker)
        copies = {inspect.getsource(module.ledger_cells) for module in readers}
        self.assertEqual(len(copies), 1, "ledger_cells differs between draw_seeds.py, ledger_index.py, and check_brief.py")
        lines = set()
        for name in ("draw_seeds", "ledger_index", "check_brief"):
            found = re.findall(r"(?m)^STATUS_CELL = .*$", self.sources[name])
            self.assertEqual(len(found), 1, name)
            lines.add(found[0])
        self.assertEqual(len(lines), 1, "STATUS_CELL differs between the three scripts")
        self.assertEqual({(module.STATUS_CELL.pattern, module.STATUS_CELL.flags) for module in readers},
                         {(self.seeds.STATUS_CELL.pattern, self.seeds.STATUS_CELL.flags)})
        # save_run.py appends rows and reads none.
        self.assertNotIn("def ledger_cells", self.sources["save_run"])
        # Every status the workflow writes is one the pattern takes for a Status cell.
        for status in ["selected", "runner-up", "scanned", *self.kills, self.red_team_kill]:
            self.assertTrue(self.seeds.STATUS_CELL.match(status), status)

    def test_every_status_the_workflow_writes_is_documented_and_indexed(self):
        statuses = ["selected", "runner-up", "scanned", *self.kills, self.red_team_kill]
        self.assertEqual(list(self.index.STATUSES), statuses)
        listed = self.template.split("- **Status:**")[1].split("\n")[0]
        self.assertEqual(set(re.findall(r"`(selected|runner-up|scanned|killed: [a-z ]+)`", listed)), set(statuses))
        # SKILL.md names each kill beside its gate, in the judge's order, and the playbook's table has a row for each.
        sentence = between(self.skill, "The kill statuses are", "\n")
        self.assertEqual([value for value in ticked(sentence) if value.startswith("killed: ")], self.kills + [self.red_team_kill])
        self.assertEqual(re.findall(r"(?m)^\| `(killed: [^`]+)` \|", self.vetting), self.kills + [self.red_team_kill])
        for gate, status in js_object(self.judge, "GATE_KILLS").items():
            self.assertIn(f"`{status}` ({self.dims[gate]})", sentence)
            self.assertIn(f"| `{status}` | {self.dims[gate]} |", self.vetting)
        # The quick screen says what each of its kills rests on, and it has no kill the judge doesn't know.
        screen = self.stages.split("## Quick screen")[1].split("\n## ")[0]
        self.assertEqual(re.findall(r"(?m)^- `(killed: [^`]+)`:", screen), self.kills)
        # A kill the red team's finding names is the finalizer's alone.
        self.assertIn(f"`{self.red_team_kill}`", self.vetting.split("### Killed, unproven, held, or not for this run")[1].split("\n")[2])
        # The statuses an agent may return that are not kills.
        for name, word in (("HELD", "held"), ("UNPROVEN", "unproven"), ("NOT_FOR_RUN", "not for this run"), ("REPEAT", "repeat")):
            self.assertEqual(js_string(self.judge, name), word)
            self.assertIn(f"`{word}`", self.vetting.split("### Killed, unproven, held, or not for this run")[1].split("\n")[2])

    def test_what_the_index_reads_from_a_note_is_what_the_workflow_writes(self):
        # A carried-over survivor dropped as a repeat: the workflow's note, the index's, and the template's.
        repeat = js_string(self.pipeline, "REPEAT_NOTE")
        self.assertEqual(repeat, self.index.REPEAT_NOTE)
        self.assertIn(f"| `{repeat}` |", self.template)
        self.assertIn("`${REPEAT_NOTE}: ${clip(of, 170)}", self.pipeline)
        # The names the workflow gives a strategy that came without one are the ones the index never lists a row under.
        no_name = js_string(self.pipeline, "NO_NAME")
        fallback = re.search(r"fallbackName === NO_NAME \? '(\w+)' : fallbackName\)[^\n]*\|\| '(\w+)'\n", self.pipeline)
        self.assertTrue(fallback, "the title's fallback name")
        self.assertEqual(self.index.STAND_INS, (no_name.lower(), fallback.group(1).lower()))
        self.assertEqual(fallback.group(1), fallback.group(2))
        # A survivor nobody vetted: the note the workflow writes is the one the backlog is read from.
        self.assertIn("`survived the quick screen; not deep-vetted (promise ${Number(c.promise) || 0}). ${reason}`", self.pipeline)
        self.assertIn("` Return check: ${clip(c.returnCheck, 160) || 'not worked out'}`", self.pipeline)
        self.assertEqual(self.index.RETURN_CHECK, " Return check: ")
        note = "survived the quick screen; not deep-vetted (promise 7). It pays on a published term. Return check: 6 x 4,000 x 0.02"
        ledger = self.saver.LEDGER_HEADER + f"| 2026-01-02 | Sample: one odd lot per offer | runner-up | issuer tender and exchange offers | {note} |\n"
        backlog = self.index.build_backlog(list(self.index.parse_rows(ledger)))
        self.assertEqual(len(backlog), 1)
        self.assertEqual(list(backlog[0]), ["name", "summary", "candidateLine", "family", "promise", "reason", "returnCheck", "screened"])
        self.assertEqual((backlog[0]["name"], backlog[0]["promise"], backlog[0]["reason"], backlog[0]["returnCheck"]),
                         ("Sample", 7.0, "It pays on a published term.", "6 x 4,000 x 0.02"))
        # The other source of carryOver, a result's `unvetted` list, carries the same fields under the same names.
        unvetted = dict(re.findall(r"(\w+): c\.(\w+)", between(self.pipeline, "const unvetted = pool", "\n\n")))
        for key in backlog[0]:
            if key != "screened":
                self.assertEqual(unvetted.get(key), key, key)
        self.assertIn("if (!key || !c.candidateLine || seen.has(key)) continue", self.pipeline)
        bare = self.saver.LEDGER_HEADER + "| 2026-01-02 | Bare: a strategy | runner-up | forecasting tournaments | survived the quick screen; not deep-vetted (promise 3). A reason. |\n"
        self.assertEqual(self.index.build_backlog(list(self.index.parse_rows(bare)))[0]["returnCheck"], "not worked out")
        # A strategy the brief renamed: the row says which survivor it was, in the words the backlog looks for.
        self.assertIn("` (screened as ${cleanName(c.name)})`", self.pipeline)
        self.assertEqual(self.index.SCREENED_AS, "screened as ")
        # A strategy that passed and wasn't chosen: the tag the ledger check reads is the note's opening.
        self.assertIn("`" + self.index.PASSED_NOTE + " (${w.redTeam}); not chosen; [brief](", self.pipeline)
        self.assertIn(f"note.startsWith('{self.index.PASSED_NOTE}')", self.pipeline)
        self.assertIn(f'"{self.index.PASSED_NOTE} (<its verdict>); not chosen"', self.template)
        self.assertIn(f'Only a runner-up whose note starts "{self.index.PASSED_NOTE}" can be promoted', self.skill)
        self.assertEqual(self.index.settled_tag("runner-up", f"{self.index.PASSED_NOTE} (survives); not chosen"), self.index.PASSED_NOTE)

    def test_a_row_is_open_only_by_how_its_note_starts(self):
        # The workflow and the index each decide from a ledger row whether its strategy is still open, and they agree.
        opens = re.search(r"/\^\(((?:[^)\\]|\\.)*)\)/\.test\(note\)", self.pipeline)
        self.assertTrue(opens, "the workflow reads the phrases that leave a row open at the start of its note, and nowhere else")
        phrases = [phrase.replace("\\(", "(").replace("\\)", ")") for phrase in opens.group(1).split("|")]
        self.assertEqual(phrases, ["unvetted (no web access)", "unproven", "survived the quick screen", "quick screen cut short", "vetting didn't finish"])
        marks = {"unvetted (no web access)": "unvetted", "unproven": "unproven", "survived the quick screen": "never vetted", "quick screen cut short": "never vetted",
                 "vetting didn't finish": "never vetted"}
        table = self.template.split("| The note starts | Mark |")[1].split("\n\n")[0]
        for phrase in phrases:
            self.assertEqual(self.index.open_mark("runner-up", f"{phrase}; and the rest"), marks[phrase])
            self.assertEqual(self.index.open_mark("selected", f"{phrase}; and the rest"), "", "only a runner-up row is open")
            # Anywhere but the start, the same words are part of another verdict.
            for settled in (f"held until a person settles an open terms or liability question; re-vet it then. {phrase}", f"quick screen: {phrase}"):
                self.assertEqual(self.index.open_mark("runner-up", settled), "", settled)
            row = next(line for line in table.split("\n") if line.startswith(f"| `{phrase}"))
            self.assertIn(f"| `{marks[phrase]}`", row)
        # The last of them is the row of a person's own strategy whose vetter returned no verdict. Nobody vetted that
        # strategy either, so the workflow, the index, and the template's table all leave it open under the same mark.
        self.assertIn("else if (c.userStrategy) row(`${c.name}: ${c.summary}`, 'runner-up', c.family, `vetting didn't finish (${r.lost})`)", self.pipeline)
        self.assertEqual(self.index.open_mark("runner-up", "Vetting didn't finish (the vetting agent returned nothing)"), "never vetted")
        self.assertIn("| `vetting didn't finish (<why>)`, the row of a person's own strategy whose vetter returned no verdict | `never vetted` |", table)
        self.assertIn('own strategy whose vetter returned no verdict ("vetting didn\'t finish", which nobody vetted', self.index.open_mark.__doc__)
        self.assertIn("the phrases below stand at the very start of the note, which is the only place the index reads them", self.template)
        for doc in (self.skill.split("## 1. Frame the run")[1], self.skill.split("**No web access:**")[1]):
            line = next(line for line in doc.split("\n") if "unvetted (no web access)" in line)
            self.assertIn('note starts "unvetted (no web access);"', line)
        # Each mark the index writes is one the workflow explains to its agents, and the index explains to its reader.
        for mark in ("unvetted", "never vetted", "unproven", "not for this run"):
            self.assertIn(f'"{mark}"', self.pipeline.split("const OPEN_MARKS = ")[1].split("\n")[0])
            self.assertIn(f'"{mark}"', self.index.OPEN_IDEAS.replace('\\"', '"'))
            self.assertIn(f"`{mark}`", table)
        # The two explain the first three marks in the same words, so an agent that reads its prompt and one that reads
        # the index learn the same thing. (The fourth depends on the run the index was built for, which only the index
        # can say.) "never vetted" is the mark of two kinds of row, and its explanation covers both: a survivor of a
        # quick screen, and the person's own strategy whose vetting did not finish.
        told = self.pipeline.split("const OPEN_MARKS = ")[1].split("\n")[0].replace("\\'", "'")
        for mark in ("unvetted", "never vetted", "unproven"):
            explained = re.search(r'"%s" \([^)]*\)' % mark, told).group(0)
            self.assertIn(explained, self.index.OPEN_IDEAS, mark)
        never = '"never vetted" (it survived a quick screen, or it is the person\'s own and its vetting did not finish, and no run vetted it)'
        self.assertIn(never, told)
        self.assertIn(never, self.index.OPEN_IDEAS)
        # The documents say the same of the mark wherever they explain it.
        self.assertIn("a strategy that survived a quick screen, or the person's own whose vetting did not finish, and that no run vetted (`never vetted`)",
                      self.skill.split("## 1. Frame the run")[1].split("\n## 2.")[0])
        status = next(line for line in self.template.split("\n") if line.startswith("- **Status:**"))
        self.assertIn("(not done and not killed: it survived the quick screen and wasn't vetted, was the person's own strategy and its vetting did not finish, passed vetting when",
                      status)
        self.assertIn("Some `runner-up` rows don't put a strategy off-limits: one that survived the quick screen and was never vetted, the person's own strategy whose vetting "
                      "did not finish, one left unproven,", status)
        self.assertIn("**never vetted** (it survived the quick screen and no vetting slot reached it, or it is the person's own strategy and its vetting did not finish)",
                      self.section.split("**Outcomes.**")[1].split("\n")[0])
        self.assertEqual(js_list(self.pipeline, "OPEN_TAGS"), ["unvetted", "never vetted", "unproven", "not for this run"])
        # The notes the judge and the scan write open as the index expects.
        unproven = re.search(r"const unprovenText = \(\) => `([^$`]*)", self.judge).group(1)
        self.assertEqual(self.index.open_mark("runner-up", unproven + "the edge itself is assumed"), "unproven")
        self.assertTrue(self.index.JUDGED_AT.pattern.startswith(re.escape(self.index.NOT_FOR_RUN).replace("\\ ", " ")))
        for template in (re.search(r"let reason = `(not for this run \([^`]*)`", self.judge).group(1),
                         re.search(r"`(\$\{NOT_FOR_RUN\} \(floor\): [^`]*?: )quick screen: ", self.pipeline).group(1)):
            note = template
            for name, value in (("${NOT_FOR_RUN}", js_string(self.judge, "NOT_FOR_RUN")), ("${list.join(', ')}", "floor"), ("${cfg.floorMonthly}", "50"), ("${FLOOR}", "50"),
                                ("${cfg.capitalLimit}", "25000"), ("${CAPITAL}", "25000"), ("${cfg.hoursWeekly}", "3"), ("${HOURS}", "3")):
                note = note.replace(name, value)
            self.assertNotIn("${", note)
            self.assertEqual(note, "not for this run (floor): at floor 50, capital limit 25000, 3 hours a week: ")
            judged = self.index.JUDGED_AT.match(note + "the numbers")
            self.assertTrue(judged, f"the index does not read the run's inputs from: {note}")
            self.assertEqual(judged.groups(), ("floor", "50", "25000", "3"))
            # Open to a run with a lower floor or more capital, and settled under the same inputs.
            self.assertEqual(self.index.open_mark("runner-up", note, floor=50, capital=25000, hours=3), "")
            self.assertEqual(self.index.open_mark("runner-up", note, floor=40, capital=25000, hours=3), "not for this run")
            self.assertEqual(self.index.open_mark("runner-up", note, floor=50, capital=50000, hours=3), "not for this run")
            self.assertEqual(self.index.open_mark("runner-up", note, floor=50, capital=25000, hours=9), "")
        self.assertIn("| `not for this run (<list>): at floor <F>, capital limit <K>, <H> hours a week: \u2026` |", table)
        # The two rows a quick screen writes for a kill it does not record.
        for opening in ('unproven on the quick screen, which found nothing either way, so "', 'quick screen cut short when searches were refused, so "'):
            self.assertIn("`" + opening + "${c.status}\" isn't recorded: ${c.reason}`", self.pipeline)
            self.assertIn("| `" + opening + "<status>\" isn't recorded: \u2026`", table)
        self.assertIn('"unproven on the quick screen, which found nothing either way"', self.stages)
        # A held row is settled, and the index tags it by how its note starts: each of the three forms the judge writes.
        held = self.template.split("| `held` (")[1].split("\n")[0]
        for form in ("held until a person settles an open terms or liability question; re-vet it then. ", "held until a tax professional answers: ",
                     "held: waiting on "):
            self.assertIn(form.rstrip(), self.judge.replace("/^held: waiting on/i", "held: waiting on"))
            self.assertIn("`" + form, held)
            self.assertIn(form.rstrip(), self.vetting)
            self.assertEqual(self.index.settled_tag("runner-up", form + "x"), "held")
            self.assertEqual(self.index.open_mark("runner-up", form + "x"), "")

    # ---- The judge's lists, and where the documents repeat them ----

    def test_the_judge_is_marked_off_once_and_holds_every_list_the_documents_repeat(self):
        for mark in ("BEGIN judge core", "END judge core"):
            self.assertEqual(self.pipeline.count(mark), 1, mark)
            self.assertRegex(self.pipeline, r"(?m)^// -+ " + mark + r" -+$")
        self.assertLess(self.pipeline.index("BEGIN judge core"), self.pipeline.index("END judge core"))
        for name in ("DIMS", "GATES", "SOFT_GATES", "GATE_KILLS", "NEEDS_SEARCH", "STATUSES", "RED_KILLS", "RED_VERDICTS", "HARD_LINES", "VENUE_KINDS", "TERMS",
                     "EXPOSURES", "LOSS_BOUNDS", "NAME_SHOWS", "NAME_READABLE", "NAME_WHEN", "EVIDENCE_KINDS", "PERSIST", "HURDLE_KINDS", "TAX_TREATMENTS",
                     "PUBLISHING_COSTS", "DISPROOF_KINDS", "RUN_WORDS"):
            self.assertEqual(len(re.findall(r"(?m)^const " + name + r" = ", self.pipeline)), 1, f"{name} is defined once")
            self.assertEqual(len(re.findall(r"(?m)^const " + name + r" = ", self.judge)), 1, f"{name} is the judge's")
        for name in ("linker", "testAccepted", "numbers", "clean", "canPublish", "judge"):
            self.assertEqual(len(re.findall(r"(?m)^function " + name + r"\(", self.judge)), 1, name)
        # The workflow gives the judge the run's numbers after the defaults, and nothing else decides an outcome.
        self.assertIn("const cfg = { floorMonthly: FLOOR, capitalLimit: CAPITAL, hoursWeekly: HOURS, billRate: BILL, userStrategy: A.userStrategy || null }", self.pipeline)
        self.assertLess(self.pipeline.index("const cfg = {"), self.pipeline.index("BEGIN judge core"))

    def test_every_list_the_judge_reads_an_answer_by_is_the_playbook_s(self):
        answers = self.answers
        field = lambda name: next(line for line in answers.split("\n") if line.lstrip().startswith(f"- **`{name}`"))
        lists = {
            "HARD_LINES": between(field("hardLine"), "One of", ", and a sentence"),
            "VENUE_KINDS": re.sub(r"\([^)]*\)", "", between(answers, "`kind` is one of four:", ". Every venue")),
            "TERMS": between(answers, "`terms` is one of", ". `clause`"),
            "EXPOSURES": between(field("acts"), "`exposure` is one of", ", and `rule`"),
            "LOSS_BOUNDS": between(field("loss"), "`boundedBy` is one of", ". `source`"),
            "NAME_SHOWS": between(field("nameAppears"), "`shows` is", ";"),
            "NAME_READABLE": between(field("nameAppears"), "`readableBy` is", ";"),
            "NAME_WHEN": between(field("nameAppears"), "`when` is", ";"),
            "EVIDENCE_KINDS": between(field("evidence"), "`kind` is one of", ". The script counts"),
            "PERSIST": between(field("persistence"), "`reason` is one of", ". `otherSide`"),
            "HURDLE_KINDS": between(answers, "`kind` either", ", and `source`"),
            "TAX_TREATMENTS": between(field("tax"), "`treatment` is", "; anything else"),
            "PUBLISHING_COSTS": between(field("publishingCosts"), "**`publishingCosts`.**", ": what publishing"),
            "DISPROOF_KINDS": between(field("disproof"), "`kind` is one of", ". An entry grounds"),
        }
        for name, text in lists.items():
            self.assertEqual(ticked(text), js_list(self.judge, name), name)
        # The answers themselves: the playbook has a bullet for each field of the schema the agents answer by, in the
        # schema's order, and gives each field the keys the schema gives it.
        schema = between(self.pipeline, "\nconst ANSWERS = {\n", "\n}\nconst ANSWER_KEYS = Object.keys(ANSWERS)\n")
        fields = re.findall(r"(?m)^  (\w+): \{", schema)
        self.assertEqual(fields, ["hardLine", "hardLineWhy", "venues", "acts", "loss", "nameAppears", "evidence", "persistence", "arithmetic", "tax",
                                  "publishingCosts", "disproof"])
        bullets = [name for line in re.findall(r"(?m)^- (\*\*`.+?\.\*\*)", answers.split("\n- **`scores`")[0]) for name in ticked(line)]
        self.assertEqual(bullets, fields)
        documented = {}
        for name in fields:
            if name in ("hardLine", "hardLineWhy", "publishingCosts"):
                continue
            block = between(schema + "\n", f"\n  {name}: {{\n", "\n  },\n")
            indent = 8 if "    items: {\n" in block else 6
            keys = re.findall(r"(?m)^ {" + str(indent) + r"}(\w+): ", block)
            required = re.findall(r"'(\w+)'", re.findall(r"(?m)^ {" + str(indent - 2) + r"}required: \[([^\]]*)\]", block)[-1])
            documented[name] = ticked(field(name).split(".** ", 1)[1])[0]
            self.assertEqual(documented[name], "{" + ", ".join(keys) + "}", name)
            self.assertLessEqual(set(required), set(keys), name)
            # A key an agent may leave out is one the playbook says so of.
            for key in set(keys) - set(required):
                self.assertIn(f"`{key}` is optional", field(name), f"{name}.{key}")
            self.assertEqual(field(name).count(" is optional"), len(set(keys) - set(required)), name)
        self.assertEqual(len(documented), 9)
        hurdle = between(schema, "      hurdleRate: {\n", "\n      },\n")
        self.assertIn("`hurdleRate` is `{" + ", ".join(re.findall(r"(?m)^ {10}(\w+): ", hurdle)) + "}`", answers)
        # And the judge reads each number of the arithmetic, and each key an outcome turns on, by the same name.
        for key in documented["arithmetic"].strip("{}").split(", "):
            self.assertRegex(self.judge, r"(?:val\('|a\.)" + key + r"\b", key)
        for key in ("worstNetYear", "question", "treatment", "termsUrl", "clause", "signsIn", "exposure", "rule", "boundedBy", "maxLoss", "readableBy"):
            self.assertRegex(self.judge, r"\." + key + r"\b", key)
        # The scores go under the judge's keys, in the scorecard's order.
        self.assertEqual(ticked(between(field("scores"), "under the keys", ". A pass")), list(self.dims))
        # The three misses on a run input that an agent names, since the script has no number for them.
        words = js_list(self.judge, "RUN_WORDS")
        self.assertIn("a reason that opens " + ", ".join(f"`{word}:`" for word in words[:-1]) + f", or `{words[-1]}:`", self.vetting)
        self.assertIn(f"opens `{words[0]}:` (", self.skill)
        self.assertIn(f"`{words[1]}:`, or `{words[2]}:` (", self.skill)
        self.assertIn("or one of " + ", ".join(f"`{word}`" for word in words[:-1]) + f", and `{words[-1]}`", self.template)
        # What counts as a quotation, and as a link.
        self.assertIn("{20,}", self.judge.split("const QUOTED = ")[1].split("\n")[0])
        self.assertIn("a quotation is at least 20 characters inside double quotes", answers)
        # The pattern takes no double quote inside a quotation, so the playbook, the schema, and the prompt say how to
        # write a clause that holds quotation marks of its own.
        self.assertEqual(self.judge.split("const QUOTED = ")[1].split("\n")[0], '/["“][^"“”]{20,}["”]/')
        self.assertIn("with no double quote among those characters. So where the clause itself puts a term in quotation marks, write those inner marks as single quotes: "
                      "a clause that its own double quotes cut into runs of under 20 characters is read as no quotation.", answers)
        self.assertIn("`clause` is the deciding clause in double quotation marks, with any quotation marks inside the clause written as single quotes.", self.answers)
        self.assertNotIn("`clause` is the deciding clause in quotation marks.", self.vetting)
        self.assertIn("word for word inside double quotes (at least 20 characters in a row with no double quote among them, so write any quotation marks inside the clause "
                      "as single quotes)", between(self.pipeline, "\nconst ANSWERS = {\n", "\n}\nconst ANSWER_KEYS = Object.keys(ANSWERS)\n"))
        self.assertIn("with any quotation marks among those words written as single quotes: the script reads a quotation as 20 characters or more in a row between two "
                      "double quotes", between(self.pipeline, "\nconst ANSWER_GUIDE = `", "`\n"))
        # A link is found whatever the letter case of its scheme, by the one pattern the judge finds links with and by
        # the one that takes an address out of a source before the word "assumed" is looked for.
        self.assertIn("a value outside its list is read as the cautious one and never produces a kill; a link is text that starts `http://` or `https://`, in any letter "
                      "case; and a quotation is at least 20 characters", answers)
        self.assertIn("\nconst LINK_ALL = /https?:\\/\\/[^\\s<>\"'`\\])]+/gi\n", self.judge)
        self.assertEqual(re.findall(r"/https\?:[^\n]*?/([a-z]*)[,)\n]", self.judge), ["gi", "gi"], "every pattern of the judge that finds a link, with its flags")

    def test_the_lists_the_skill_repeats_are_the_judge_s(self):
        top = self.skill.split("\nPaths below are relative")[0]
        # The hard lines: one bullet each, in the judge's order, and the two values that are not lines.
        lines = js_list(self.judge, "HARD_LINES")
        self.assertEqual((lines[0], lines[-1]), ("none", "not checked"))
        self.assertEqual(re.findall(r"(?m)^- `([^`]+)`: ", top), lines[1:-1])
        self.assertIn("`hardLine` is `none` only when the design was walked past every line and crosses none, and `not checked` when nobody looked", top)
        # The loss bounds, the terms, the kinds of use, and the exposures, each in the sentence that lists it.
        self.assertEqual(ticked(between(top, "agents name the bound as one of", "are the two answers that fail")), js_list(self.judge, "LOSS_BOUNDS"))
        self.assertEqual(ticked(between(top, "whether the terms allow the use this design makes:", ". Opening an account")), js_list(self.judge, "TERMS"))
        self.assertEqual(ticked(between(top, "under four kinds:", ".\n")), js_list(self.judge, "VENUE_KINDS"))
        self.assertEqual(ticked(between(top, "is classified with a link:", ". Responsibility")), js_list(self.judge, "EXPOSURES"))
        # The stages repeat two of them for the vetter.
        vet = self.stages.split("## Deep-vet the finalists")[1].split("\n## ")[0]
        self.assertEqual(ticked(between(vet, "all under the same name (", ")")), js_list(self.judge, "VENUE_KINDS"))
        self.assertEqual(ticked(between(vet, "and classify each with a link:", ". An act with no link")), js_list(self.judge, "EXPOSURES"))
        # The README lists the hard lines in the same order, one sentence each, without their names.
        said = self.section.split("**Hard lines.**")[1].split("\n")[0]
        sentences = re.split(r"(?<=\.) (?=[A-Z])", said.split("by naming the line. ")[1])
        bullets = re.findall(r"(?m)^- `[^`]+`: (.+)$", top)
        about = ("identity", "location", "self-matching", "outcome", "technical barrier", "false statement", "unreported", "other people's", "license",
                 "reselling to the public", "pending order")
        self.assertEqual((len(sentences), len(bullets), len(about)), (len(lines) - 2,) * 3)
        for line, sentence, bullet, matter in zip(lines[1:-1], sentences, bullets, about):
            self.assertIn(matter, sentence.lower(), f"the README's sentence for `{line}`")
            self.assertIn(matter, bullet.lower(), f"SKILL.md's bullet for `{line}`")

    def test_the_gates_and_the_scorecard_s_rows_are_the_same_everywhere(self):
        labels = list(self.dims.values())
        self.assertEqual(len(labels), 10)
        gated = [self.dims[key] for key in self.gates]
        soft = [self.dims[key] for key in js_list(self.judge, "SOFT_GATES")]
        hard = [label for label in gated if label not in soft]
        ranked = [label for label in labels if label not in gated]
        self.assertEqual(ranked, ["Copy-safe", "Why now"])
        gates = self.vetting.split("**Gates:**")[1].split("\n")[0]
        self.assertEqual(re.findall(r"([A-Z][a-z-]+(?: [a-z]+)?) \u2265 (\d)", gates), [(self.dims[key], str(floor)) for key, floor in self.gates.items()])
        self.assertIn("Copy-safe is not a gate", gates)
        self.assertIn("Why now is not a gate either", gates)
        # Which gate names the outcome when several are missed, as the judge picks it.
        self.assertIn("const scoreGate = (pass || oddStatus) ? (hardBelow[0] || below[0])", self.judge)
        self.assertIn(f"the first of {', '.join(hard[:-1])}, and {hard[-1]} names the outcome, and otherwise the first of {', '.join(soft[:-1])}, and {soft[-1]}", gates)
        # The rows of the scorecard: the playbook's anchors, the template's table, the checker, and the script that saves a run.
        table = between(self.vetting, "| Dimension | 1 | 3 | 5 |\n|---|---|---|---|\n", "\n\n")
        self.assertEqual([row.split(" | ")[0].lstrip("| ") for row in table.split("\n")], labels)
        self.assertEqual(re.findall(r"(?m)^\| ([A-Z][A-Za-z -]+) \| x/5 \|", self.template), labels)
        self.assertEqual(list(self.checker.DIMENSIONS), labels)
        self.assertEqual(self.saver.GATE_LABELS, {key: self.dims[key] for key in self.gates})
        # SKILL.md and the stages name the same rows and the same gates.
        self.assertIn(f"{', '.join(labels[:-1])}, and {labels[-1]}, each scored 1 to 5. Eight of them gate at 3. {ranked[0]} and {ranked[1]} only rank", self.skill)
        self.assertEqual(len(gated), 8)
        self.assertEqual(set(self.gates.values()), {3})
        self.assertIn(f"{', '.join(gated[:-1])}, and {gated[-1]} each gate at 3; {ranked[0]} and {ranked[1]} only rank.", self.stages)
        # The three gates a test can still settle are named the same way wherever a miss on them is called unproven.
        for doc in (self.skill, self.stages, self.vetting, self.template):
            self.assertRegex(doc, f"miss(?:es|ed) {soft[0]}, {soft[1]}, or {soft[2]} (?:only )?because nothing settles it either way")
        self.assertEqual(js_list(self.judge, "NEEDS_SEARCH"), [js_object(self.judge, "GATE_KILLS")[key] for key in js_list(self.judge, "SOFT_GATES")])

    def test_every_red_team_verdict_is_in_the_brief_the_red_team_reads(self):
        verdicts = js_list(self.judge, "RED_KILLS") + js_list(self.judge, "RED_VERDICTS")
        self.assertEqual(verdicts[-2:], ["survives with caveats", "survives"])
        section = self.vetting.split("## 9. Red-team brief for an independent agent")[1]
        self.assertEqual(re.findall(r'(?m)^    "([^"]+)": ', section), verdicts)
        self.assertEqual(ticked(between(section, "The verdict is one of", ", and the report")), verdicts)
        # The stages give the same verdicts, a kill verdict as a bullet each.
        red = self.stages.split("## Red-team the winner")[1].split("\n## ")[0]
        self.assertEqual(re.findall(r'(?m)^- "([^"]+)": ', red.split("Then give one verdict.")[1]), verdicts[:-2])
        self.assertIn('Otherwise the verdict is "survives with caveats" or "survives".', red)
        # What a source check may say about a source, wherever it is listed.
        checks = js_list(self.pipeline, "SOURCE_CHECKS")
        self.assertEqual(checks, ["holds", "partly", "does not hold", "could not open"])
        self.assertEqual(re.findall(r'"([^"]+)"', between(red, "one of four things:", ". These are fetches")), checks)
        self.assertEqual(re.findall(r'"([^"]+)"', between(section, "For each, give one of", ". Say who wrote")), checks)
        # The verdict on manual work is for a judgment a person has to make each cycle. A fixed act that a venue
        # requires a person for is listed and counted in the hours, as the fourth constraint says, and kills nothing.
        self.assertIn('- "needs manual work": a person has to make a judgment each cycle, and a page shows it (the venue\'s rule that leaves the decision to a person each '
                      "time). A fixed act the venue requires a person for (a signature, an instruction a broker takes only from a person, a report a person must submit) is "
                      "not this: it counts in the hours.", red)
        self.assertNotIn("or the interface that offers no other way", self.stages)
        self.assertIn('    "needs manual work": a person has to make a judgment each cycle, and no written rule could make it for them.', section)
        self.assertIn("Acts a venue requires a person for (opening an account, an identity check, a signature, an instruction a broker takes only from a person, a report a "
                      "program requires a person to write and submit) are listed;", between(self.pipeline, "\nconst PRIVATE_RULE = `", "`\n"))

    # ---- What the judge does, as the documents say it ----

    def test_terms_nobody_read_hold_a_strategy_and_the_hold_says_how_they_went_unread(self):
        texts = [text.replace("${v.kind}", "<kind>").replace("${v.name}", "<venue>") for text in re.findall(r"hold\.push\(`([^`]*the terms on[^`]*)`\)", self.judge)]
        self.assertEqual(texts, ["a source check could not open the page given for the terms on <kind> at <venue>; open it and confirm the clause",
                                 "a source check found the page given for the terms on <kind> at <venue> does not hold",
                                 "the terms on <kind> at <venue> were not opened"])
        held = self.vetting.split("\n**Held.**")[1].split("\n")[0]
        after = self.vetting.split("\n**After the red team.**")[1].split("\n")[0]
        for text in texts:
            self.assertIn(f'"{text}"', held)
        for text in texts[:2]:
            self.assertIn(f'"{text}"', after)
        # Each document that lists what holds a strategy names the two a source check adds.
        for doc in (self.skill.split("\n- **Held:**")[1].split("\n")[0], self.vetting.split("\n### Held\n\n")[1].split("\n\n")[0],
                    self.section.split("It is **held**")[1].split("\n")[0]):
            self.assertRegex(doc, r"the red team's source check could not open,? or found does not say what the brief quotes")
        self.assertIn("when the red team could not open the page a clause is quoted from, or opened it and found it does not hold, the script reads that entry as `not opened`",
                      self.vetting.split("## 9.")[1])
        self.assertIn("when the red team could not open the page it is quoted from, it reads as not opened too", self.stages)
        # The source checks reach the judge under the two names it reads them by.
        self.assertIn("return { gone: of('does not hold'), unopened: of('could not open') }", self.pipeline)
        self.assertIn("v.unread === 'unopened'", self.judge)
        self.assertIn("v.unread === 'gone'", self.judge)

    def test_capital_that_is_tied_up_is_charged_a_rate_above_zero(self):
        missing = "a rate above zero to charge on the capital tied up"
        unlinked = "the link for the rate charged on the capital tied up"
        self.assertIn(f"missing.push(noRate ? '{missing}' : noRateLink ? '{unlinked}' : 'finite arithmetic')", self.judge)
        self.assertIn("if (capital > 0 || (rate === null && bill === null)) return null", self.judge)
        self.assertEqual(self.vetting.count(f'"{missing}"'), 2)
        self.assertIn(f'"{missing}"', self.vetting.split("### The hurdle")[1].split("\n### ")[0])
        self.assertIn(f'is then listed as "{missing}", where any other gap in the arithmetic is listed as "finite arithmetic"', self.answers)
        # With no bill rate from the launch, the answer's own rate is the only one there is, and it stands only with
        # the link to the page that states it: a rate with no link, or one its source calls assumed, is no rate.
        self.assertIn("if (capital > 0 && bill === null && !asGiven && (saysAssumed(rateSource) || !L.live(rateSource))) return null", self.judge)
        self.assertIn("const noRateLink = tiedUp && rated && (saysAssumed(a.hurdleRate.source) || !L.live(a.hurdleRate.source))", self.judge)
        self.assertEqual(self.vetting.count(f'"{unlinked}"'), 2)
        self.assertIn("With no bill rate from the launch, a value above zero counts only when `hurdleRate.source` holds a link that stands and does not call the rate assumed: "
                      f'otherwise the script has no arithmetic either, and what the answer lacks is "{unlinked}".', self.vetting.split("### The hurdle")[1].split("\n### ")[0])
        self.assertIn("When the launch gave no bill rate, a rate whose `source` holds no link that stands, or says the rate is assumed, is no rate either (outside the same "
                      f'exception), and the missing answer reads "{unlinked}".', self.answers)
        for doc in (self.skill.split("**The hurdle and the floor.**")[1].split("\n")[0], self.section.split("**The hurdle and the floor.**")[1].split("\n")[0]):
            self.assertRegex(doc, r"(?:When the launch gave no bill rate|With no bill rate from the launch), an agent's rate counts only with the link to the page that states it\.")
        self.assertIn("Without `billRate` the script can check only that the agent's rate carries a link, not that the number is the rate on that page; say in the reply that "
                      "the run was launched without one.", self.skill)
        self.assertIn("the same holds when that line states no rate and the source of your own rate holds no link (a source that says it is assumed is none)", self.pipeline)
        # The agent is told what to give, where the answers are defined.
        field = next(line for line in self.answers.split("\n") if line.lstrip().startswith("- `hurdleRate` is"))
        self.assertIn("When `capital` is above zero, `value` has to be above zero, with its link in `source`", field)
        self.assertIn("a `passive holding` whose loss is bounded by `the stake is the whole exposure`, where the idle holding may pay nothing and `value` may be 0", field)
        self.assertIn("kind === 'passive holding' && bound === 'the stake is the whole exposure' && rate === 0", self.judge)
        self.assertIn("a rate above zero to charge on capital that is tied up", self.vetting.split("**What a pass must carry.**")[1].split("\n")[0])
        # And every document that explains the hurdle says the same of it.
        for doc in (self.skill.split("**The hurdle and the floor.**")[1].split("\n")[0], self.section.split("**The hurdle and the floor.**")[1].split("\n")[0],
                    self.vetting.split("### The hurdle")[1].split("\n### ")[0]):
            self.assertIn("Capital that is tied up is always charged a rate above zero", doc)
        for doc in (self.skill.split("**The hurdle and the floor.**")[1].split("\n")[0], self.vetting.split("### The hurdle")[1].split("\n### ")[0]):
            self.assertIn("The hurdle is zero in two cases only: no capital is tied up, ", doc)
        self.assertIn("Whenever capital is tied up, give the hurdle's rate as a number above zero with its link", self.stages)
        self.assertIn("leave `billRate` out: each agent then looks the rate up and links it, and a pass whose answers tie up capital and give no rate above zero is recorded as not confirmed",
                      self.skill)
        # The launch takes a bill rate only as a number above zero, so a rate of nothing can't arrive that way either.
        self.assertIn("const BILL = A.billRate == null ? null : A.billRate", self.pipeline)
        self.assertRegex(self.pipeline, r"typeof A\[k\] === 'number' && Number\.isFinite\(A\[k\]\) && A\[k\] > 0")
        # A rate that only lacks its link ends a pass and grounds no kill of the script's own. It turns no miss on the
        # run's inputs into a kill either: where the link is all the arithmetic lacks, the floor, the capital, the
        # hours, and the tax hold are read from the same sums with the answer's own rate, and nothing else is.
        self.assertIn("  const own = x.arithmetic && x.arithmetic.hurdleRate && typeof x.arithmetic.hurdleRate === 'object' ? num(x.arithmetic.hurdleRate.value) : null\n"
                      "  const m = n || (num(cfg.billRate) === null && own !== null && own > 0 ? numbers(x, {...cfg, billRate: own}, bad) : null)\n", self.judge)
        inputs = between(self.judge, "  // 2. What this run's inputs rule out.", "\n  // 3. A named hard line outranks everything.")
        self.assertIn("  const floorMiss = !!m && !m.assumed.includes('netEdge') && m.assumed.length <= 1\n    && m.scaledYear > 0 && m.excessMonth < cfg.floorMonthly\n", inputs)
        self.assertIn("  if (m && m.capital > cfg.capitalLimit) R.push('capital')\n  if (m && m.hours > cfg.hoursWeekly) R.push('hours')\n", inputs)
        self.assertIn("  const taxOpen = !!m && c.treatment !== 'settled'\n", self.judge)
        self.assertIn("    && m.excessMonth >= cfg.floorMonthly\n", self.judge)
        self.assertIn("    if (!m) return 'no finite arithmetic'\n", between(self.judge, "\n  function figures() {\n", "\n  }\n"))
        # A pass, a kill of the script's own, and what an answer lacks are still read from the numbers as computed.
        self.assertIn("  const noReturn = !!n && n.assumed.length === 0 && n.scaledYear <= 0 && ", self.judge)
        self.assertIn(f"  if (!n) missing.push(noRate ? '{missing}' : noRateLink ? '{unlinked}' : 'finite arithmetic')\n", self.judge)
        self.assertIn(f'and the missing answer reads "{unlinked}". A pass without arithmetic is not confirmed, and so is an `unproven`. Where that link is all the arithmetic '
                      "lacks, the script still reads what this run's inputs rule out, and the tax hold, from the same sums with the rate as given, so a miss on the floor, "
                      "the capital, or the hours that an answer calls a kill is still recorded as not for this run; the rate grounds no `killed: no return` of the script's "
                      "own until it is linked.", next(line for line in self.answers.split("\n") if line.startswith("  - What follows: ")))

    def test_an_average_nobody_gave_is_charged_as_the_whole_year_and_no_kill_rests_on_it(self):
        # The hurdle is charged on the capital tied up on average over the year. An average that is missing, zero, or
        # above the capital is read as the capital itself, the whole year, which errs against the strategy. That
        # reading is the script's and not an answer, and a kill is permanent: where the whole-year charge alone leaves
        # nothing over the hurdle, the average is a missing answer and the script's own "no return" does not apply.
        self.assertIn("  const baseGiven = capital === 0 || (average !== null && average > 0 && average <= capital)\n"
                      "  const hurdleBase = average !== null && average > 0 ? Math.min(average, capital) : capital\n", self.judge)
        self.assertIn("    cycles, size, edge, costs, fixed, capital, hours, hurdlePct, hurdleBase, baseGiven, hurdleYear, netYear,\n", self.judge)
        missing = "the capital tied up on average over the year"
        self.assertIn(f"  if (n && !n.baseGiven && n.scaledYear <= 0 && n.netYear + n.fixed > 0) missing.push('{missing}')\n", self.judge)
        self.assertIn("  const noReturn = !!n && n.assumed.length === 0 && n.scaledYear <= 0 && (n.baseGiven || n.netYear + n.fixed <= 0)\n", self.judge)
        self.assertNotIn("const noReturn = !!n && n.assumed.length === 0 && n.scaledYear <= 0\n", self.pipeline)
        # The playbook says it where the vetter gives the capital, where the script's reading of the field is defined,
        # and where the outcomes of the arithmetic are listed.
        capital = next(line for line in self.vetting.split("\n## 3. Return arithmetic\n")[1].split("\n## ")[0].split("\n") if line.startswith("- **Capital,** given twice."))
        self.assertTrue(capital.endswith(" Leave the average out and the script charges the whole year, which errs against the strategy. It never kills on that charge "
                                         "alone: when the whole-year charge is what leaves nothing over the hurdle, the answer is not confirmed for want of the average. So "
                                         "give the average every time; for capital tied up all year it is the capital itself."), capital[-300:])
        field = next(line for line in self.answers.split("\n") if line.startswith("  - `capital`: "))
        self.assertTrue(field.endswith(" `capitalAverage`: the dollars tied up, averaged over the year. Missing, zero, or more than `capital`, it reads as `capital`. That "
                                       "reading is the script's and not an answer, so no kill rests on it: when it alone leaves nothing over the hurdle, and the edge adds "
                                       f'something before any hurdle, the missing answer is "{missing}".'), field[-300:])
        follows = next(line for line in self.answers.split("\n") if line.startswith("  - What follows: "))
        self.assertTrue(follows.startswith("  - What follows: with no factor assumed and nothing added over the hurdle before those fixed costs, `killed: no return`, except "
                                           "where the hurdle was charged on the whole capital only because `capitalAverage` was not given and the edge adds something before "
                                           "any hurdle: that answer is not confirmed. With two or more factors assumed, the edge assumed, or one factor assumed and nothing "
                                           "left when it is halved, unproven."), follows[:400])
        # The agents are told the same where they give the number: in the schema's description of the field and in the
        # guide to the answers. Neither still says that a missing average simply reads as the capital.
        schema = between(self.pipeline, "\nconst ANSWERS = {\n", "\n}\nconst ANSWER_KEYS = Object.keys(ANSWERS)\n")
        self.assertIn("      capitalAverage: { ...NUMBER, description: 'dollars tied up averaged over the year (capital times the share of the year it is tied up); the hurdle "
                      "is charged on it, so give it even when the capital is tied up all year (it is then the capital itself). Null, zero, or more than the capital is "
                      "charged as the capital for the whole year, and where that charge alone leaves nothing over the hurdle the answer is recorded as not confirmed' },\n",
                      schema)
        self.assertIn("capitalAverage (the average tied up over the year, which is the capital itself when it is tied up all year: left out, the whole year is charged, and "
                      "an answer that the charge alone sinks is recorded as not confirmed);", between(self.pipeline, "\nconst ANSWER_GUIDE = `", "`\n"))
        self.assertNotIn("null reads as capital", self.pipeline)

    def test_the_tax_hold_does_not_wait_for_every_factor_to_be_linked(self):
        rule = ("The hold does not wait for every factor of the arithmetic to be linked: a strategy with one assumed factor that is not the edge and survives "
                "being halved is held the same way, and a strategy that anything leaves unproven is recorded as unproven first.")
        self.assertIn(rule, self.pipeline.split("const LEGAL_RULE = ")[1].split("\n\n")[0])
        self.assertIn(rule, self.skill.split("\n- *Tax.*")[1].split("\n")[0])
        self.assertIn("if ((judged || taxRead) && taxOpen && !unproven.length) {", self.judge)
        hold = self.vetting.split("\n**The tax hold.**")[1].split("\n")[0]
        self.assertIn("the treatment is not settled, the operator has stated no tax position, nothing leaves the strategy unproven, the excess clears the floor under the "
                      "likely treatment, and `worstNetYear` is at or below the hurdle", hold)
        self.assertIn("The hold does not wait for every factor of the arithmetic to be linked.", hold)
        self.assertIn("The hold does not need every factor of the arithmetic linked", self.stages)
        self.assertIn("One assumed factor of the arithmetic that is not the edge does not lift that hold.", self.section)
        # The worst case is held against the hurdle, never against the floor: the hold is for a worst case that leaves
        # nothing over the hurdle. A worst case that leaves something over it, under the floor or not, holds nothing.
        # Every sentence that gives the rule says "nothing over the hurdle", and none says the strategy "fails" there,
        # which an agent could read as missing the floor.
        self.assertIn("    && num(x.tax && x.tax.worstNetYear) !== null && x.tax.worstNetYear <= m.hurdleYear\n", self.judge)
        self.assertTrue(hold.endswith(" If the worst treatment still leaves something over the hurdle, the open question is a risk in the brief and holds nothing, whether "
                                      "what is left clears the floor or falls short of it: the brief's Tax drag line shows the worst case beside the likely one."), hold[-300:])
        self.assertIn("Under an open treatment, the worst plausible one beside the likely one.", next(line for line in self.template.split("\n") if line.startswith("- **Tax drag:**")))
        held = "clear the floor under the likely treatment and leave nothing over the hurdle under the worst is held, with the question for a tax professional"
        self.assertIn(f"a strategy whose numbers {held}, and is vetted again with the position the operator will file under;", self.pipeline.split("const LEGAL_RULE = ")[1].split("\n\n")[0])
        self.assertIn(f"a strategy whose numbers {held}, and is re-vetted with the position the operator will file under (`userStrategy.taxPosition`);",
                      self.skill.split("\n- *Tax.*")[1].split("\n")[0])
        self.assertIn("a strategy held with \"held until a tax professional answers: \u2026\" clears the floor under the likely tax treatment and leaves nothing over the hurdle "
                      "under the worst, and the treatment is open.", self.skill.split("- **Re-vet with a stated tax position:**")[1].split("\n")[0])
        self.assertIn("a strategy that clears the floor under the likely treatment and leaves nothing over the hurdle under the worst is held with that question.",
                      next(line for line in self.stages.split("## Deep-vet the finalists")[1].split("\n## ")[0].split("\n") if line.startswith("- **Tax:**")))
        self.assertIn("\n- **The numbers clear the floor under the likely tax treatment and leave nothing over the hurdle under the worst, and the treatment is open:** held, "
                      "with the question for a tax professional (section 5, \"Tax\").\n", self.vetting)
        self.assertIn("or the return clears the floor under the likely tax treatment and leaves nothing over the hurdle under the worst (section 5, \"Tax\").",
                      self.vetting.split("\n**Held.**")[1].split("\n")[0])
        self.assertIn("Where the treatment is open, the return clears the floor under the likely treatment and leaves nothing over the hurdle under the worst plausible one, "
                      "and nothing else leaves the strategy unproven, it is held until the operator states the position they will file under.",
                      next(line for line in self.section.split("\n") if line.startswith("- **Tax.**")))
        self.assertIn("a strategy that clears the floor under the likely treatment and leaves nothing over the hurdle under the worst is held, with the question.",
                      between(self.pipeline, "\nconst ANSWER_GUIDE = `", "`\n"))
        for name, doc in (("SKILL.md", self.skill), ("stages.md", self.stages), ("vetting.md", self.vetting), ("brief-template.md", self.template),
                          ("the README", self.readme), ("the workflow", self.pipeline)):
            self.assertNotRegex(doc, r"fails? under the worst", name)
            self.assertNotIn("clears the floor under the worst treatment too", doc, name)
        # The reason the judge writes for it, and no document still asks for linked numbers first.
        reason = re.search(r"return `(held until a tax professional answers: )\$\{tax\.slice\(4\)\}(; re-vet it[^`]*)`", self.judge)
        self.assertTrue(reason, "the reason the judge writes for a tax hold")
        self.assertIn(f'"{reason.group(1)}<the question>{reason.group(2)}"', hold)
        for doc in (self.skill, self.stages, self.vetting, self.template, self.section, self.pipeline):
            self.assertNotIn("whose linked numbers clear the floor", doc)
            self.assertNotIn("every factor of the arithmetic is linked and nothing else", doc)

    def test_an_answer_with_something_missing_is_not_confirmed_and_the_reason_says_who_said_what(self):
        self.assertIn("const judged = pass || status === UNPROVEN", self.judge)
        self.assertIn("if (judged) for (const m of c.missing) notConfirmed.push(m)", self.judge)
        self.assertIn("`${pass ? `${said}, but its` : 'its'} answers lack ${notConfirmed.join('; ')}; re-vet it`", self.judge)
        said = re.findall(r"judge\(\w+, '\w+', '\w+', '([^']+)', cfg", self.pipeline)
        self.assertEqual(said, ["the vet said it passes", "the finalizer said it survives"])
        text = self.vetting.split("\n**Not confirmed, and no gate named.**")[1].split("\n")[0]
        for words in said:
            self.assertIn(f'"{words}, but its answers lack ..."', text)
        self.assertIn('for an `unproven` answer it opens "its answers lack ..."', text)
        self.assertIn("On a pass, and on `unproven`, anything missing makes the result \"Not confirmed\".", self.answers)
        for doc in (self.skill.split("\n- **Not confirmed, not red-teamed, never vetted:**")[1].split("\n")[0], self.section.split("**not confirmed**")[1].split("\n")[0]):
            self.assertIn("an answer said it passes, or left the strategy unproven, and something a pass must have is missing or was cut short", doc)
        # The order the judge decides in is the order every document gives.
        order = re.findall(r"return out\('([a-z ]+)'", self.judge.split("// 6. Precedence")[1])
        self.assertEqual(list(dict.fromkeys(order)), ["kill", "not for this run", "held", "not confirmed", "unproven", "no gate named", "pass"])
        self.assertIn("the order is: kill, not for this run, held, not confirmed, unproven, no gate named, pass", self.vetting)
        for doc in (self.skill.split("\nPaths below are relative")[0], self.skill.split("**Inline run without the Workflow tool:**")[1], self.stages, self.section):
            self.assertRegex(doc, r"a kill, then not for this run, then held, then not confirmed, then unproven")

    def test_a_reason_an_agent_wrote_is_cut_at_the_length_the_playbook_gives(self):
        lengths = set(re.findall(r"cutKeep\(x\.reason, (\d+)\)", self.judge))
        self.assertEqual(lengths, {"400"})
        self.assertEqual(len(re.findall(r"cutKeep\(x\.reason, \d+\)", self.judge)), 4, "a kill, a hold, a grant, and unproven")
        text = next(line for line in self.answers.split("\n") if line.startswith("- **`scores`, `status`, `reason`, and the pass flag.**"))
        self.assertIn("For a kill of your own that is grounded, and for `held` and `unproven`, the script keeps the first 400 characters of it", text)
        self.assertIn("when that cut would drop the first link the reason holds, the text is cut shorter and the link is put at the end", text)
        self.assertIn("// A reason cut to n characters that still carries the first link it had.", self.judge)

    def test_the_quick_screen_s_floor_row_is_written_only_for_a_miss_on_the_floor(self):
        self.assertIn("c.status === 'killed: no return' && num(c.netMonth) !== null && c.netMonth > 0 && c.netMonth < FLOOR && c.factorsLinked === true", self.pipeline)
        screen = self.stages.split("## Quick screen")[1].split("\n## ")[0]
        self.assertIn("on a candidate whose `netMonth` is above zero and under the run's floor, with `factorsLinked` true, the miss is the floor, a run input, "
                      "so its ledger row is a `runner-up` whose note opens \"not for this run (floor)\"", screen)
        self.assertIn("Any other `killed: no return` is treated like every other kill of the screen: recorded when its reason holds a link, or when its `returnCheck` "
                      "holds one and its `netMonth` is at or below zero with `factorsLinked` true and no factor called assumed, and written as \"unproven on the quick "
                      "screen\" when it doesn't.", screen)
        self.assertNotIn("recorded when its reason or its `returnCheck` holds a link", self.stages)
        self.assertNotIn("whose `netMonth` is above zero is not recorded as a kill either", self.stages)
        # The return check grounds a kill only as linked arithmetic that leaves nothing: a link in it beside a net
        # at or above the floor, or beside any factor it calls assumed, shows no such thing. `factorsLinked` is true
        # with one factor assumed, which is the line a pass draws; a kill is permanent, and takes no guessed factor.
        grounded = between(self.pipeline, "\nconst screenGrounded = c => {\n", "\n}\n")
        self.assertIn("  if (c.status === 'killed: no return') return c.factorsLinked === true && num(c.netMonth) !== null && c.netMonth <= 0 "
                      "&& linksIn(String(c.returnCheck || '')).length > 0 && !saysAssumed(c.returnCheck)\n", grounded)
        self.assertNotIn("if (c.status === 'killed: no return') return linksIn(String(c.returnCheck || '')).length > 0", self.pipeline)
        self.assertIn("(for `killed: not permitted` a link in `termsUrl` counts, and for `killed: no return` one in `returnCheck`, when `netMonth` is at or below zero, "
                      "`factorsLinked` is true, and `returnCheck` calls no factor assumed)", screen)
        # Of the things that ground no kill, two are no miss on the floor either: a net at or above the floor, and one
        # with `factorsLinked` false. A net above zero and under the floor that was worked from the one assumed factor
        # `factorsLinked` true allows is the floor row above, as the condition for that row says.
        self.assertIn("The return check grounds this kill only as linked arithmetic that leaves nothing. A `netMonth` at or above the floor, and one worked from any "
                      "assumed factor (the one that `factorsLinked` true allows, an assumed edge, or two assumed factors), ground nothing by themselves, so such a kill "
                      "is recorded only with a link in its reason; and a `netMonth` at or above the floor, or one with `factorsLinked` false, is no miss on the floor "
                      "either.", screen)
        self.assertNotIn("none of those is a miss on the floor either", self.stages)
        self.assertNotIn("&& !saysAssumed(", between(self.pipeline, "\n          } else if (c.status === 'killed: no return' && num(c.netMonth) !== null && c.netMonth > 0", "\n"))
        # The scan is told the same, where it is told what a kill of its own rests on.
        self.assertIn("for \"killed: no return\" a link in returnCheck, which counts only as linked arithmetic that leaves nothing: netMonth at or under zero, with "
                      "factorsLinked true and no factor in returnCheck called assumed. A kill rests on what a page shows, never on what you couldn't find:",
                      between(self.pipeline, "\nconst scanPrompt = ", "\nconst "))
        # A kill recorded on a link that stands outside its reason carries that link, so the row holds a page to open.
        ground = between(self.pipeline, "\nconst screenGround = c => {\n", "\n}\n")
        self.assertIn("if (linksIn(String(c.reason || '')).length) return ''", ground)
        self.assertIn("if (c.status === 'killed: not permitted') return isLink(c.termsUrl) ? String(c.termsUrl).trim() : ''", ground)
        self.assertIn("if (c.status === 'killed: no return') return (String(c.returnCheck || '').match(LINK_ALL) || [''])[0]", ground)
        self.assertIn("} else row(strategy, c.status, family, `quick screen: ${c.reason}${screenGround(c) ? ` (${screenGround(c)})` : ''}`)", self.pipeline)
        self.assertIn("A kill recorded on a link outside its reason carries that link: when the reason holds none, the row ends with the link that grounded it, from "
                      "`termsUrl` or from `returnCheck`.", screen)
        # One meaning for factorsLinked, in the schema, in the scan's prompt, and in the stage the scan reads.
        self.assertIn("true if cycles, size, and edge in returnCheck each link a first-hand source, or all but one do and that one is not the edge; "
                      "false if the edge is assumed or two factors are", self.pipeline)
        self.assertIn("Set factorsLinked to false when the edge is assumed or two factors are.", self.pipeline)
        self.assertIn("Set `factorsLinked` to true when cycles, size, and net edge each come from a page you linked, or when all but one of them do and that one is not "
                      "the edge; set it to false when the edge is assumed or two of the factors are.", screen)
        self.assertNotIn("to false when any one of them is a guess", self.stages)
        # The caps on a survivor's promise, as the stage's table gives them and as the workflow applies them.
        caps = dict(re.findall(r"(?m)^\| [^|]*\(`([^`]+)`\) \| (\d+) \|$", between(screen, "| Condition | Promise at most |", "\n\n")))
        self.assertEqual(caps, {"signal.url": "4", "factorsLinked === false": "5", "firstHand": "5", "payout.url": "5", "headroom < 1": "5", "termsUrl": "6"})
        applied = between(self.pipeline, "const cappedPromise = c => {", "\n}\n")
        self.assertEqual(re.findall(r"p = Math\.min\(p, (\d+)\)", applied), list(caps.values()))
        self.assertIn("if (c.factorsLinked === false) p = Math.min(p, 5)", applied)

    def test_a_factor_its_source_calls_assumed_is_assumed_link_or_no_link(self):
        # The word is read in what the source says, with the address of every page it links taken out first: an address
        # is not the source's words, and the agent cannot reword it.
        # A word written straight after a link is still the source's word: it is read wherever it follows a character
        # an address does not go on with.
        self.assertIn("const saysAssumed = s => typeof s === 'string' && (/\\bassum/i.test(s.replace(/https?:\\/\\/[^\\s<>\"'`\\]),;]+/gi, ' ')) "
                      "|| /(?:^|[^A-Za-z0-9\\/\\-._~?#&=%+@])assum/i.test(s))", self.judge)
        self.assertNotIn("/\\bassum/i.test(s)", self.pipeline)
        self.assertIn("const assumed = ['cyclesYear', 'sizePerCycle', 'netEdge'].filter(k => !(k === 'netEdge' && tested) && (saysAssumed(src(k)) || !L.live(src(k))))", self.judge)
        rules = self.vetting.split("### Rules for every factor")[1].split("\n### ")[0]
        self.assertIn('The script treats cycles, size, or edge as assumed whenever its source says so (the word "assumed", "assumption", or "assuming" anywhere in it, '
                      "with or without a link) or holds no link that still stands. The word is read in the source's own words: the address of a page it links is not "
                      "read for it, and a word written straight after a link, with no space between them, is. So a source you mean as linked holds the link and what the page shows, and none of those words.", rules)
        self.assertIn("The script counts `cyclesYear`, `sizePerCycle`, or `netEdge` as assumed when its source says assumed in any form, link or no link, or holds no link "
                      "that stands.", self.answers)
        self.assertIn('Each factor links a first-hand source or is marked "assumed", and a source that calls its factor assumed in any form is read as assumed, link or no '
                      "link:", self.stages.split("## Deep-vet the finalists")[1].split("\n## ")[0])
        self.assertIn('a factor with no link, or one its source calls assumed, is "assumed"', self.section)
        guide = between(self.pipeline, "\nconst ANSWER_GUIDE = `", "`\n")
        self.assertIn('A source is a first-hand link or the word "assumed", and a source that says it is assumed, in any wording, is read as assumed, whatever link stands '
                      "beside it.", guide)
        self.assertIn("`assumed` (the factors no linked source backs, or whose source calls them assumed)", self.skill.split("## 4. Write the brief and update the ledger")[1])

    def test_a_link_is_compared_as_a_page_and_printed_as_it_was_given(self):
        # One page is one link whatever anchor follows a # in it, with http or https, and with or without www. The
        # judge compares links that way, so a page cited twice is one source, and a link that a source check voided
        # is voided under every spelling of it.
        self.assertIn("const normOnce = s => s.trim().toLowerCase().replace(/#(?![!/]).*$/, '').replace(/[.,;:!?]+$/, '').replace(/\\/+$/, '')"
                      ".replace(/^https?:\\/\\/(www\\.)?/, 'https://')", self.judge)
        # The steps are applied until the link stops changing, so a link normalized twice reads as it does normalized
        # once: the pipeline normalizes a source check's link before the judge does.
        self.assertIn("const normUrl = u => { let s = String(u || ''); for (let t = normOnce(s); t !== s; t = normOnce(s)) s = t; return s }", self.judge)
        self.assertNotIn("const normUrl = u => String(u || '').trim()", self.pipeline)
        self.assertIn("const linksIn = s => (typeof s === 'string' ? s.match(LINK_ALL) || [] : []).map(normUrl)", self.judge)
        self.assertIn("The same page cited twice is one source: the script counts sources by their links, with anything after a # dropped and http, https, and www read alike.",
                      self.vetting.split("\n## 1. Edge evidence\n")[1].split("\n## ")[0])
        self.assertIn("two entries with the same link count once, and a link is the same link whatever follows a # in it, with http or https, and with or without www;", self.answers)
        self.assertIn('A link it marked "does not hold" counts as no link wherever the final answers use it, under any anchor and with or without www:',
                      self.vetting.split("\n**After the red team.**")[1].split("\n")[0])
        self.assertIn('Links are compared as pages: two that differ only in letter case, in http or https, in a leading "www.", in a trailing slash, or in an anchor after "#" '
                      "are one page and count once.", between(self.pipeline, "\nconst ANSWER_GUIDE = `", "`\n"))
        # A row is permanent and a person opens what it prints, so a link goes into a reason as it was given, never as
        # it was compared: in a kill whose page the judge cites, and in the kill a second review grounds.
        self.assertIn("const citing = (L, text, ...sources) => {\n  if (L.given(text)) return text\n  const u = sources.map(s => L.given(s)).find(Boolean)\n"
                      "  return u ? `${text} (${u})` : text\n}\n", self.judge)
        self.assertIn("const link = (rows(confirm.findings).flatMap(f => `${f.url || ''} ${f.note || ''}`.match(LINK_ALL) || [])[0] || '').replace(/[.,;:!?]+$/, '')", self.pipeline)
        self.assertIn("reason: `${found}${linksIn(found).includes(normUrl(link)) ? '' : ` (${link})`}` }", self.pipeline)

    def test_whether_the_software_signs_in_is_one_fact_about_a_venue(self):
        # One entry of a venue that says the software signs in there says it for every entry of that venue, so no
        # use of the venue can be answered as if the software never touched it.
        self.assertIn("const signed = new Set(rows(x.venues).filter(v => v.signsIn === true).map(venueKey))", self.judge)
        self.assertIn("const signsIn = signed.has(venueKey(v)) ? true : v.signsIn", self.judge)
        self.assertIn("else if (kind === 'automated access' && signsIn !== false) terms = 'needs a grant'", self.judge)
        self.assertIn("if ((kind !== 'automated access' && kind !== 'publishing') || signsIn === true) terms = 'not opened'", self.judge)
        for said in ("It is a fact about the venue, so give the same value in every entry of that venue: one entry with `signsIn` true says it for all of that venue's entries.",
                     "on an `automated access` entry it stands only when `signsIn` is false and no entry of that venue has `signsIn` true, and with `signsIn` true or missing "
                     "it reads as `needs a grant`.",
                     "`not used` is valid only on `automated access` and `publishing` entries of a venue none of whose entries has `signsIn` true; anywhere else it reads as "
                     "`not opened`."):
            self.assertIn(said, self.answers)
        self.assertIn("It is an answer for automated access and for publishing only, at a venue the software never signs in to: where the software signs in for any use, "
                      "its automated access and its publishing terms are read.", self.vetting.split("\n### Terms\n")[1].split("\n### ")[0])
        self.assertIn("its `automated access` entry is `not used`, and every entry of that venue gives `signsIn` as false.", self.vetting.split("\n### Access\n")[1].split("\n### ")[0])
        self.assertIn("Whether it signs in is one fact about the venue, so every entry of a venue says the same, and one entry that says it signs in says it for them all.",
                      self.stages.split("## Deep-vet the finalists")[1].split("\n## ")[0])
        self.assertIn("Whether the software signs in is a fact about the venue, the same for every use of it: where it signs in, `not used` does not stand for that venue, "
                      "and neither does `silent` on its automated access.", self.skill.split("\n- *Terms.*")[1].split("\n")[0])
        # The schema and the prompt tell the agent the same, where it writes the answer.
        schema = between(self.pipeline, "\nconst ANSWERS = {\n", "\n}\nconst ANSWER_KEYS = Object.keys(ANSWERS)\n")
        self.assertIn("It is a fact about the venue, so give the same value in every entry for it: true in one entry is read as true in all of that venue\\'s entries", schema)
        self.assertIn("(on automated access it stands only when signsIn is false and no entry of this venue has signsIn true)", schema)
        self.assertIn("a fact about the venue, the same in every entry for it, and true in one entry is read as true in all of them", between(self.pipeline, "\nconst ANSWER_GUIDE = `", "`\n"))

    def test_each_venue_answers_for_its_own_terms_on_publishing(self):
        # The code could be published only when every venue the design acts at, and every venue whose interface the
        # software uses, has a publishing entry of its own that allows it. One venue's entry says nothing of another.
        publish = between(self.judge, "\nfunction canPublish(x, c, red) {\n", "\n}\n")
        self.assertIn("const touched = name => c.venues.some(v => v.kind === 'automated access' && low(v.name) === name && v.terms !== 'not used')", publish)
        self.assertIn("const needed = [...new Set(c.venues.filter(v => v.kind === 'the act' || (v.kind === 'automated access' && v.terms !== 'not used')).map(v => low(v.name)))]", publish)
        self.assertIn("return own.length > 0 && own.every(v => v.terms === 'allows' || v.terms === 'silent' || (v.terms === 'not used' && !touched(name)))", publish)
        self.assertIn("const allowed = needed.length > 0 && needed.every(read)\n    && !pub.some(v => ['forbids', 'needs a grant', 'not opened'].includes(v.terms))", publish)
        publishing = self.vetting.split("\n### Publishing\n")[1].split("\n## ")[0]
        self.assertIn("so give one for every venue the design acts at and for every venue whose interface the software uses, each under that venue's own name: an entry for "
                      "one venue says nothing of another, and with a venue left out the script can't say the code could be published. `not used` stands only where that "
                      "venue's `automated access` entry is `not used` too.", publishing)
        self.assertIn("the red team's own `publishingCosts`, where a red team ran, is `nothing` as well, and every venue the design acts at or whose interface the software "
                      "uses has a `publishing` entry of its own that is `allows`, `silent`, or `not used` (`not used` stands only where that venue's `automated access` "
                      "entry is `not used` too), with no entry that is `forbids`, `needs a grant`, or `not opened`.", publishing)
        self.assertIn("Give that venue a `publishing` entry under the same name too, and one to every other venue whose interface the software uses: the script says the "
                      "code could be published only when each of them has its own (section 6, \"Publishing\").", self.answers)
        self.assertIn("(a `publishing` entry of its own for every venue the design acts at or whose interface the software uses)", self.stages.split("## Deep-vet the finalists")[1].split("\n## ")[0])
        self.assertIn("the red team, where one ran, judged the same, and every venue the design acts at or whose interface the code uses has its own answer on publishing: its "
                      "terms on publishing code that uses its interface were opened and don't forbid it or make it wait on a grant, or the code uses no interface of that "
                      "venue.", self.section.split("**The repository line.**")[1].split("\n")[0])
        guide = between(self.pipeline, "\nconst ANSWER_GUIDE = `", "`\n")
        self.assertIn('every venue the design acts at, and every venue whose interface the software uses, has a "publishing" entry of its own under that name', guide)
        self.assertIn('and on a publishing entry it stands only where that venue\'s automated access is "not used" too', guide)
        self.assertIn('on a publishing entry it stands only where the same venue\\\'s automated access entry is "not used" too', self.pipeline)
        self.assertIn("publishing was judged to cost the edge nothing, and each venue\\'s terms on it were read or the code uses no interface of that venue", self.pipeline)
        # The brief of a killed strategy reads private whatever its answers say: nothing is built from it.
        private = js_string(self.pipeline, "PRIVATE_FORM")
        self.assertIn("const pub = pub0.ok && String((finished ? fin : v).status || '').startsWith('killed') ? { ok: false, why: 'the strategy was killed, so nothing is built "
                      "or published from this brief' } : pub0", self.pipeline)
        self.assertIn(f'A brief whose strategy was killed always reads "{private}:", since nothing is built from it.', publishing)
        self.assertIn("the brief's Repository line already says the same, with the reason, and for a killed strategy the answer is always no, since nothing is built from its "
                      "brief.", self.skill.split("## 4. Write the brief and update the ledger")[1])
        self.assertIn("The brief of a killed strategy never says its code can be published.", self.section.split("**The repository line.**")[1].split("\n")[0])
        self.assertIn("the brief of a killed strategy reads private whatever these say, since nothing is built from it.", guide)

    def test_capital_is_zero_only_when_nothing_is_staked_and_a_pass_states_the_most_it_can_lose(self):
        # A principal that terms protect is still capital tied up, and it is charged the hurdle: an answer can't make
        # the hurdle vanish by calling the capital nothing. And a pass says how much can be lost, as a number.
        self.assertIn("if (n && n.capital === 0 && (boundedBy !== 'nothing is staked' || (loss.maxLoss !== null && loss.maxLoss > 0))) "
                      "missing.push('the capital committed (zero is given, but money is at stake)')", self.judge)
        self.assertIn("if (boundedBy && boundedBy !== 'nothing is staked' && loss.maxLoss === null) missing.push('the most that can be lost, in dollars')", self.judge)
        # The reverse contradicts itself as well: capital that is committed is staked, so "nothing is staked" beside a
        # capital above zero is a missing answer of its own, and every document that states the first rule states this one.
        reverse = 'the loss bound ("nothing is staked" is given, but capital is committed)'
        self.assertIn("if (a && num(a.capital) !== null && a.capital > 0 && boundedBy === 'nothing is staked') missing.push('" + reverse + "')", self.judge)
        self.assertIn("`nothing is staked` is a bound only where `capital` is zero: capital that is committed is staked, so a `capital` above zero beside it contradicts "
                      f'itself, and the answer lacks "{reverse}".', next(line for line in self.answers.split("\n") if line.startswith("- **`loss`.**")))
        self.assertIn("The reverse is a missing answer too: a `capital` above zero is never given beside `nothing is staked` (`loss`, above).",
                      next(line for line in self.answers.split("\n") if line.startswith("  - `capital`:")))
        self.assertIn("`nothing is staked` is the bound of a design that commits no capital, and of no other: beside a `capital` above zero it contradicts itself, and a pass "
                      "that gives both is not confirmed.", self.vetting.split("\n### Loss\n")[1].split("\n### ")[0])
        self.assertIn('The reverse holds too: where capital is committed, "nothing is staked" is no bound, and a pass that gives both is recorded as not confirmed.',
                      next(line for line in self.stages.split("## Deep-vet the finalists")[1].split("\n## ")[0].split("\n") if line.startswith("- **Loss:**")))
        self.assertIn('"nothing is staked" is a bound only where no capital is committed: beside capital above zero it contradicts itself, and a pass is recorded as not '
                      "confirmed.", next(line for line in between(self.pipeline, "\nconst ANSWER_GUIDE = `", "`\n").split("\n") if line.startswith("- loss:")))
        self.assertIn("It may be zero only when the loss is bounded by `nothing is staked`: a deposit whose principal is protected is still capital tied up, and it is charged "
                      "the hurdle. A zero beside any other bound, or beside a `maxLoss` above zero, is a missing answer, \"the capital committed (zero is given, but money is "
                      "at stake)\".", self.answers)
        self.assertIn('A pass states it unless the bound is `nothing is staked`: without it the answer lacks "the most that can be lost, in dollars".', self.answers)
        self.assertIn("Give it as a number of dollars on every bound but `nothing is staked`, a zero included where the terms protect the whole principal: a pass without it "
                      "is not confirmed.", self.vetting.split("\n### Loss\n")[1].split("\n### ")[0])
        self.assertNotIn("`nothing is staked` or `principal protected by terms`", self.vetting)
        self.assertIn("A pass states the most that can be lost as a number of dollars unless nothing is staked, and its capital is zero only when nothing is staked: a deposit "
                      "whose principal the terms protect is still capital tied up.", self.stages.split("## Deep-vet the finalists")[1].split("\n## ")[0])
        judges = self.section.split("**The workflow judges; the agents report.**")[1].split("\n")[0]
        self.assertIn('capital is zero only when nothing is staked, and "nothing is staked" is no loss bound beside capital that is committed)', judges)
        self.assertIn("A pass states the most that can be lost, unless nothing is staked.", judges)
        self.assertIn("(a structured answer, such as the most that can be lost; a rate above zero to charge on capital that is tied up, with its link when the launch gave "
                      "no bill rate; a red-team report somebody checked; searches that weren't refused)", self.skill.split("\nPaths below are relative")[0])
        # The schema and the prompt say the same where the agent writes the two numbers.
        schema = between(self.pipeline, "\nconst ANSWERS = {\n", "\n}\nconst ANSWER_KEYS = Object.keys(ANSWERS)\n")
        self.assertIn("capital: { ...NUMBER, description: 'the most dollars committed at any one time; 0 only when nothing is staked (loss.boundedBy is \"nothing is staked\", "
                      "with no maximum loss above zero): a principal that terms protect is still capital committed' },", schema)
        self.assertIn('A pass states it on every bound but "nothing is staked": left null, the pass is recorded as not confirmed\' },', schema)
        self.assertNotIn("or the principal is protected by terms", self.pipeline)
        guide = between(self.pipeline, "\nconst ANSWER_GUIDE = `", "`\n")
        self.assertIn("capital (the most committed at one time; 0 only when nothing is staked, since a principal that terms protect is still capital committed)", guide)
        self.assertIn('a pass states it on every bound but "nothing is staked", and one that leaves it out is recorded as not confirmed', guide)

    def test_a_settled_tax_treatment_stands_only_with_the_page_that_states_it(self):
        # "Settled" is a reading of a page. Without that page linked the judge reads the treatment as not found, so
        # the worst case is asked for and the tax hold can still apply.
        self.assertIn("const said = tax && TAX_TREATMENTS.includes(tax.treatment) ? tax.treatment : 'not found'\n  const unlinked = said === 'settled' && !L.live(tax.likely)\n"
                      "  const treatment = unlinked ? 'not found' : said\n", self.judge)
        missing = 'a linked page for the "settled" tax treatment, or the worst-case tax figure'
        self.assertIn(f"missing.push(unlinked ? '{missing}' : 'the worst-case tax figure')", self.judge)
        self.assertIn("`likely` holds the treatment the arithmetic assumes, with the link to the page that states it: `settled` stands only with that link, and without it "
                      "the script reads the treatment as `not found`.", self.vetting.split("\n**The `tax` answer.**")[1].split("\n")[0])
        self.assertIn("`likely` is optional, and it is where the page behind `settled` is linked: `settled` with no link there that still holds reads as `not found`, and a "
                      f'pass that then gives no `worstNetYear` is not confirmed for want of "{missing}".', self.answers)
        self.assertNotIn("`likely` may hold the likely treatment in words", self.vetting)
        self.assertIn("A treatment given as settled carries the link to the page that states it, in `likely`: without that link the script reads the treatment as not found.",
                      self.stages.split("## Deep-vet the finalists")[1].split("\n## ")[0])
        self.assertIn('a tax treatment called settled with no page linked is "not found"', self.section.split("**The workflow judges; the agents report.**")[1].split("\n")[0])
        schema = between(self.pipeline, "\nconst ANSWERS = {\n", "\n}\nconst ANSWER_KEYS = Object.keys(ANSWERS)\n")
        self.assertIn("likely: { type: 'string', description: 'the treatment the arithmetic assumes, with the link to the page that states it; \"settled\" with no link here is "
                      "read as \"not found\"' },", schema)
        self.assertIn('likely (the treatment the arithmetic assumes, with its link; "settled" with no link there is read as "not found")', between(self.pipeline, "\nconst ANSWER_GUIDE = `", "`\n"))

    def test_a_kill_s_reason_carries_the_page_it_rests_on_and_a_hold_s_says_what_else_is_open(self):
        # A killed row is permanent, so the page a kill rests on goes into its reason where the agent's own words
        # hold none: the disproof page, the terms page of a forbidding clause, the rule an act breaks.
        self.assertIn("const cite = (t, d = disproof[0]) => citing(L, t, d && d.url)", self.judge)
        self.assertIn("if (grounded) kills.push({status: agentKill, reason: cite(why, agentKill === 'killed: illegal' ? rule : disproof[0])})", self.judge)
        self.assertIn("if (linked) kills.push({status: GATE_KILLS[scoreGate], reason: cite(text)})", self.judge)
        self.assertIn("reason: citing(L, `operator liability: ${cut(illegal.act, 80)}: ${cut(illegal.rule, 200)}`, illegal.rule)}", self.judge)
        self.assertIn("forbidden.termsUrl, forbidden.clause)}", self.judge)
        text = next(line for line in self.answers.split("\n") if line.startswith("- **`scores`, `status`, `reason`, and the pass flag.**"))
        self.assertIn("so a kill that rests on a page carries the page: when a kill rests on a `disproof` entry and the reason holds no link that stands, the script puts that "
                      "entry's link at the end in parentheses, and it does the same with the terms page of a `killed: not permitted` and the rule's link of a `killed: "
                      "illegal`.", text)
        self.assertIn("The script ends a kill's reason with the page that grounds it when the reason links none, so a killed row always carries a page a person can open.",
                      between(self.pipeline, "\nconst ANSWER_GUIDE = `", "`\n"))
        # A hold comes before the rest, and its reason still says what the person will find open once it is settled.
        self.assertIn("    let reason = heldText()\n    if (unproven.length) reason += `; a test is still owed: ${cut(unproven.join('; '), 300)}`\n"
                      "    if (notConfirmed.length) reason += `; its answers also lack ${cut(notConfirmed.join('; '), 300)}`\n"
                      "    // A named line was the kill in step 3, so the status here named none: the hold stands, and its reason says so.\n"
                      "    if (agentKill === 'killed: hard line') reason += '; the agent also gave \"killed: hard line\" but named no line in hardLine'\n"
                      "    return out('held', HELD, reason, 'Did not pass')\n",
                      self.judge)
        held = self.vetting.split("\n**Held.**")[1].split("\n")[0]
        self.assertIn('A hold on an answer that is also unproven or lacks something a pass must carry ends with "; a test is still owed: ..." or "; its answers also lack ...".',
                      held)
        # A hold beside the status "killed: hard line" with no line named stays a hold, and its reason says what the
        # agent gave, after the two endings above, in the judge's own words.
        ending = re.search(r"if \(agentKill === 'killed: hard line'\) reason \+= '([^']*)'\n", self.judge).group(1)
        self.assertEqual(ending, '; the agent also gave "killed: hard line" but named no line in hardLine')
        self.assertIn("A hold on an answer whose status is `killed: hard line` with no line named in `hardLine` stays a hold, and its reason ends, after those, with "
                      f"`{ending}`.", held)

    def test_what_the_judge_can_call_missing_is_what_the_playbook_says_a_pass_must_carry(self):
        # The judge lists what a passed or an unproven answer lacks, in words of its own. Each of them answers to
        # something the playbook says a pass must carry, in the judge's order, so no pass is sent back for a thing
        # the vetter was never told to give.
        carry = self.vetting.split("\n**What a pass must carry.**")[1].split("\n")[0]
        lacks = {
            "a venue entry with an unlisted kind": "no venue entry with a kind off the list",
            'a venue entry of kind "the act"': "A `the act` entry",
            "the ${kind} terms at ${name}": "for each venue acted at its `eligibility` and `automated access` entries",
            "the terms on the act at ${name}": "a `the act` entry at every venue that has an `eligibility` entry",
            "the list of acts and who is liable for each": "a list of acts",
            "the loss bound": "a loss bound",
            "the list of places the operator's name appears": "a list of where the name appears",
            "a name entry with an unlisted value": "with no value off its lists",
            "the hard-line check": "a `hardLine` other than `not checked`",
            "a rate above zero to charge on the capital tied up": "a rate above zero to charge on capital that is tied up",
            "the link for the rate charged on the capital tied up": "with its link when the launch gave no bill rate",
            "finite arithmetic": "arithmetic the script can compute",
            "the kind of hurdle": "with the kind of hurdle named",
            "the capital tied up on average over the year": "the average tied up over the year wherever the whole-year charge would leave nothing over the hurdle",
            "the capital committed (zero is given, but money is at stake)": "a capital above zero whenever money is at stake (zero only when nothing is staked)",
            'the loss bound ("nothing is staked" is given, but capital is committed)': "and never `nothing is staked` beside capital that is committed",
            "the most that can be lost, in dollars": "with the most that can be lost unless nothing is staked",
            "the tax treatment": "a tax answer",
            'a linked page for the "settled" tax treatment, or the worst-case tax figure': "with the page behind `settled` linked in `likely` when it is",
            "the worst-case tax figure": "with the worst-case figure when the treatment is not settled",
        }
        reads = between(self.judge, "\nfunction clean(x, cfg, bad) {\n", "\n}\n")
        pushed = []
        for call in re.findall(r"(?m)\bmissing\.push\((.*)\)$", reads):
            pushed += [(plain or template).replace("\\'", "'") for plain, template in re.findall(r"'((?:[^'\\]|\\.)*)'|`([^`]*)`", call)]
        # The ones a vetter could not guess from the name of the field are quoted, word for word, where the field is
        # defined, so a reason that reads "its answers lack ..." can be found in the playbook.
        for text in ("a rate above zero to charge on the capital tied up", "the link for the rate charged on the capital tied up", "finite arithmetic",
                     "the capital tied up on average over the year",
                     "the capital committed (zero is given, but money is at stake)", 'the loss bound ("nothing is staked" is given, but capital is committed)',
                     "the most that can be lost, in dollars",
                     'a linked page for the "settled" tax treatment, or the worst-case tax figure'):
            self.assertIn(text, pushed)
            self.assertIn(f'"{text}"', self.answers, text)
        self.assertEqual(pushed, list(lacks))
        for text, words in lacks.items():
            self.assertIn(words, carry, text)
        # A venue's entries come as a set, both ways round. An act entry asks for the venue's eligibility and automated
        # access entries, and an eligibility entry asks for the venue's act entry, since an account the operator
        # holds is an account the design uses. The second is listed only when the answer has an act entry at all.
        self.assertIn("  for (const name of [...new Set(venues.filter(v => v.kind === 'eligibility').map(v => low(v.name)))]) {\n"
                      "    if (acted.length && !acted.includes(name)) missing.push(`the terms on the act at ${name}`)\n  }\n", reads)
        self.assertIn("A `the act` entry, and for each venue acted at its `eligibility` and `automated access` entries, and a `the act` entry at every venue that has an "
                      "`eligibility` entry;", carry)
        self.assertIn("It works the other way too: every venue with an `eligibility` entry needs a `the act` entry under the same name, since an account the operator holds "
                      'is an account the design uses, and without it the answer lacks "the terms on the act at <venue>". A source the software only reads, with no account '
                      "there, has `automated access` and `publishing` entries alone.", next(line for line in self.answers.split("\n") if line.startswith("  - `kind` is one of four:")))
        self.assertIn('every venue with an "eligibility" entry has a "the act" entry under that name too (leave out no venue the design acts at, and no entry of one),',
                      next(line for line in between(self.pipeline, "\nconst ANSWER_GUIDE = `", "`\n").split("\n") if line.startswith("- venues:")))
        # A gated score that is no number clears no gate, so it is one more thing an answer can lack.
        self.assertIn("if (judged) for (const k of Object.keys(GATES)) if (num(s[k]) === null) notConfirmed.push(`the score for ${DIMS.find(d => d[0] === k)[1]}`)", self.judge)
        self.assertIn("a number for each gated score", carry)
        self.assertIn('A gated score that is no number clears no gate: on a pass, and on `unproven`, it is a missing answer, "the score for <row>".', self.answers)
        self.assertIn('A pass that lacks any of these is "Not confirmed", with the missing things listed', carry)

    def test_a_hard_line_is_recorded_by_its_name_at_every_stage_and_needs_no_page(self):
        # A hard line is the skill's own constraint, so a kill on one rests on the line's name and never on a page.
        # That holds wherever an agent can report one: on the quick screen, in vetting, at the end, and in the second
        # review. The status with no line named is the reverse case, and it records no kill anywhere.
        row = next(line for line in self.vetting.split("\n") if line.startswith("| `killed: hard line` |"))
        self.assertIn("`hardLine` names the line, with `hardLineWhy`. No link is needed. The status alone, with `hardLine` at `none` or `not checked`, is not a verdict: "
                      "the strategy is set aside to be vetted again, and the reason says the answer gave the status and named no line in `hardLine` |", row)
        # In vetting and at the end, where the judge decides.
        self.assertIn("return out('kill', 'killed: hard line', `${c.hardLine}: ${cut(x.hardLineWhy, 300) || 'no reason given'}`, 'Did not pass')", self.judge)
        unnamed = 'gave "killed: hard line" but named no line in hardLine; re-vet it'
        self.assertIn(f"else if (agentKill === 'killed: hard line') noGate.push('{unnamed}')", self.judge)
        self.assertIn(f'a `killed: hard line` with no line named in `hardLine`, where the reason reads "{unnamed}";',
                      self.vetting.split("\n**Not confirmed, and no gate named.**")[1].split("\n")[0])
        self.assertIn('The status "killed: hard line" beside no named line records no kill: a hard line needs no page, and it does need its name, so the strategy is set aside '
                      "to be vetted again.", between(self.pipeline, "\nconst ANSWER_GUIDE = `", "`\n"))
        # On the quick screen, whose row says what the kill lacked.
        self.assertIn("? `unproven on the quick screen, which named no line in hardLine, so \"killed: hard line\" isn't recorded: ${c.reason}`", self.pipeline)
        screen = self.stages.split("## Quick screen")[1].split("\n## ")[0]
        self.assertIn('(for a hard-line kill with no line named, "unproven on the quick screen, which named no line in hardLine")', screen)
        table = self.template.split("| The note starts | Mark |")[1].split("\n\n")[0]
        note = 'unproven on the quick screen, which named no line in hardLine, so "killed: hard line" isn\'t recorded: '
        self.assertIn(f"the same row for a hard-line kill with no line named (`{note}\u2026`)", table)
        self.assertEqual(self.index.open_mark("runner-up", note + "the candidate's reason"), "unproven")
        # In the second review, which answers by a schema of its own: it names the line as every other stage does.
        schema = between(self.pipeline, "\nconst CONFIRM_SCHEMA = {\n", "\n}\n")
        keys = re.findall(r"(?m)^    (\w+): \{", schema)
        self.assertEqual(keys, ["holds", "status", "reason", "hardLine", "hardLineWhy", "findings"])
        self.assertEqual(re.findall(r"'(\w+)'", re.search(r"(?m)^  required: \[([^\]]*)\]", schema).group(1)), keys)
        self.assertIn("    hardLine: { type: 'string', enum: HARD_LINES, description: ", schema)
        self.assertIn('A named line ends the pass as "killed: hard line" and needs no page\' },', schema)
        self.assertIn("    hardLineWhy: { type: 'string', description: 'the act that crosses the line, in a sentence, and never how to do it; ", schema)
        self.assertIn("a kill with no page here is not recorded, except a hard line named in hardLine' },", schema)
        self.assertIn("schema: CONFIRM_SCHEMA, ", self.pipeline)
        self.assertIn('A hard line is the exception: name it in hardLine, with the act that crosses it in hardLineWhy, and it is recorded as "killed: hard line" with no page; '
                      'the status "killed: hard line" with no line named there is not recorded.', between(self.pipeline, "\nconst confirmPrompt = ", "\nconst "))
        self.assertIn("const lineNamed = x => (HARD_LINES.includes(x) && x !== 'none' && x !== 'not checked' ? x : '')", self.pipeline)
        self.assertIn("confirm && (confirm.holds !== true || confirm.status !== 'holds' || lineNamed(confirm.hardLine))) {", self.pipeline)
        self.assertIn("status: 'killed: hard line', reason: `${line}: ${cut(confirm.hardLineWhy, 300) || 'no reason given'}. ${found}` }", self.pipeline)
        self.assertIn("} else if (confirm.status === 'killed: hard line') {", self.pipeline)
        self.assertIn("status: 'runner-up', lead: 'Not confirmed', reason: `${found}, and named no line in hardLine` }", self.pipeline)
        ends = "as a kill when a linked page shows the break or the reviewer names the hard line it crosses in `hardLine`, and otherwise as held or not confirmed"
        self.assertIn(ends, self.vetting.split("\n## 9.")[1])
        self.assertIn(ends, self.stages.split("## Red-team the winner")[1].split("\n## ")[0])
        self.assertIn("A second reviewer who names the hard line a reshaped design crosses ends the strategy as `killed: hard line`, with no page needed.",
                      self.skill.split("## 4. Write the brief and update the ledger")[1].split("\n## 5.")[0])

    def test_the_hard_lines_and_their_two_exceptions_read_the_same_to_the_person_and_to_every_agent(self):
        # The bullets at the top of SKILL.md and the rule text the prompts carry say the same of each line, word for
        # word. A prompt gives a line's value in double quotes where the document writes it as code.
        top = self.skill.split("\nPaths below are relative")[0]
        rule = between(self.pipeline, "\nconst PRIVATE_RULE = `", "`\n")
        listed = re.findall(r"(?m)^- `([^`]+)`: (.+)$", top)
        told = re.findall(r'(?m)^- "([^"]+)": (.+)$', rule)
        self.assertEqual([name for name, _ in told], js_list(self.judge, "HARD_LINES")[1:-1])
        self.assertEqual([(name, text.replace("`", '"')) for name, text in listed], told)
        self.assertEqual(len(re.findall(r"(?m)^\$\{PRIVATE_RULE\}$|^  PRIVATE_RULE,$", self.pipeline)), 2, "the rule goes into the stage prompts and into the second review's")
        # Two lines carry an exception, so that a sound family is not killed by a careless reading: a claim the
        # operator is personally entitled to is not a suit against anyone, and buying a listed security or a bank
        # deposit, or lending out one's own shares through one's own broker, is not a loan to a person. Each reads
        # the same in the bullet, in the prompt, in the playbook's list of what is not a crossing, and in the README.
        exceptions = {
            "seller": ("Filing a claim the operator is personally entitled to, in a settlement others brought or for property held in the operator's own name",
                       "that line is on demands the operator sends, suits the operator brings, and claims bought from others. A claim the operator is not entitled to is "
                       "`misstatement`."),
            "others money": ("Buying a listed security or a bank deposit, or enrolling shares the operator already holds in their own broker's lending program",
                             "that line is on loans the operator makes to a person or a business."),
        }
        crossing = between(self.vetting, "\nWhat is not a crossing, so that sound strategies aren't killed by a careless reading:\n", "\n\n").split("\n")
        said = self.section.split("**Hard lines.**")[1].split("\n")[0]
        for line, (act, why) in exceptions.items():
            for name, bullets in (("SKILL.md", dict(listed)), ("the prompt", dict(told))):
                self.assertTrue(bullets[line].endswith(f". {act}, is not this."), f"{name}, {line}")
                self.assertEqual(bullets[line].count(" is not this."), 1, f"{name}, {line}")
            self.assertIn(f"- {act}, is not `{line}`: {why}", crossing)
            self.assertIn(f"; {act[0].lower()}{act[1:]}, is not that.", said)
        # What stays a crossing beside the first: a claim the operator has no right to, or files for someone else.
        self.assertIn("a claim the operator is not personally entitled to, or files for others.", dict(listed)["misstatement"])
        # Every other line of that list names its line too, or says what a second operator is.
        self.assertEqual(len(crossing), 7)
        for bullet in crossing:
            self.assertTrue(set(ticked(bullet)) & set(js_list(self.judge, "HARD_LINES")[1:-1]) or "is a second operator, not a nominee" in bullet, bullet)

    def test_nobody_operates_another_person_s_account_in_any_file_of_the_skill(self):
        # A household is people who each act for themselves, and no authorization a venue offers makes one of them the
        # operator of another's account: that is the `identity` line. The sentence that says so stands where the
        # operator is defined, where acting on one's own account is tested, in the list of what is not a crossing, in
        # the brief's template, and in the README's list of the lines.
        rule = ("obody operates another person's account, whatever authorization the venue offers: each person places their own orders and claims, "
                "by hand or with software they run themselves under their own sign-in")
        self.assertIn(f"per-person caps count per person; n{rule}, and one person running another's account is the `identity` hard line.",
                      self.skill.split("**Who the operator is.**")[1].split("\n")[0])
        self.assertIn(f"and per-person caps count per person. N{rule}. One person running another's account is the `identity` hard line, and handling their money is "
                      "`others money`.", self.vetting.split("### Own account only")[1].split("\n### ")[0])
        self.assertIn("is a second operator, not a nominee; neither runs the other's account.", between(self.vetting, "\nWhat is not a crossing", "\n\n"))
        self.assertIn('<for a household, each person acting for themselves in their own name with their own money, and nobody running another person\'s account, or '
                      '"one person">.', self.template)
        self.assertIn("More than one account or identity at a venue, or someone else's, which includes operating another person's account whatever authorization the venue "
                      "offers.", self.section.split("**Hard lines.**")[1].split("\n")[0])
        # No file of the skill, no prompt, and no line of the README's section says otherwise. None of them makes a
        # venue's own authorization form a way in, and wherever one person operating or running another's account is
        # spoken of, the same words refuse it or name the line.
        texts = {str(path.relative_to(ROOT)): path.read_text(encoding="utf-8") for path in skill_files()}
        texts["the README's section"] = self.section
        self.assertTrue({name.rsplit("/", 1)[-1] for name in texts} >= {"SKILL.md", "vetting.md", "stages.md", "brief-template.md", "strategy-pipeline.js",
                                                                       "strategy-researcher.md", "case.yaml", *(f"{name}.py" for name in SCRIPT_NAMES)})
        allowance = re.compile(r"(?i)authori[sz]ation form|is in the design only where")
        spoken = re.compile(r"(?i)\b(nobody |neither )?(?:operat\w+|runs?|running) (?:another(?: person)?|the other|someone else)'s account( is the `identity` hard line| whatever authorization the venue offers)?")
        where = {}
        for name, text in texts.items():
            flat = " ".join(text.split())
            self.assertNotRegex(flat, allowance, name)
            for found in spoken.finditer(flat):
                self.assertTrue(found.group(1) or found.group(2), f"{name}: {flat[max(0, found.start() - 80):found.end() + 80]}")
                where[name.rsplit("/", 1)[-1]] = where.get(name.rsplit("/", 1)[-1], 0) + 1
        self.assertEqual(where, {"SKILL.md": 2, "vetting.md": 3, "brief-template.md": 1, "the README's section": 1})
        # Each pattern finds what it is for: a sentence that allows it, in the forms such a sentence takes.
        for sample in ("only where the venue's own authorization form is quoted", "the venue's Authorisation Form", "is in the design only where the venue agrees"):
            self.assertRegex(sample, allowance)
        for sample in ("one person operating another's account is allowed there", "the software runs another person's account", "running someone else's account for a share"):
            found = spoken.search(sample)
            self.assertTrue(found and not (found.group(1) or found.group(2)), sample)
        # The prompts hold the line itself and no word about a household arrangement beside it.
        rule_text = between(self.pipeline, "\nconst PRIVATE_RULE = `", "`\n")
        self.assertIn("an account in someone else's name or run on their credentials;", rule_text)
        self.assertEqual(self.pipeline.count("household"), 1)
        self.assertIn("A second adult of the household who acts for themselves, in their own name, with their own money, is a second operator, not a nominee.", rule_text)

    def test_a_design_the_red_team_never_saw_is_reviewed_again_whoever_lists_the_change(self):
        # Whether the design was changed to answer the red team is not left to the agent that changed it. The workflow
        # compares the final answers with the vetted ones every time, whatever the finalizer lists. It reads a pass once
        # more without the pages that neither the vetter nor the red team gave, and once more without the evidence
        # whose page was read for another claim. What it finds it lists itself, so the second review runs and the
        # verdict says the design was reshaped.
        opens = js_string(self.pipeline, "UNLISTED")
        self.assertEqual(opens, "not listed by the finalizer: ")
        # Beside a list the finalizer gave, the script's entry opens in words of its own, and whatever asks whether the
        # script wrote an entry asks for both openings.
        compared = js_string(self.pipeline, "COMPARED")
        self.assertEqual(compared, "compared by the script: ")
        self.assertIn("const scripted = x => x.startsWith(UNLISTED) || x.startsWith(COMPARED)", self.pipeline)
        self.assertEqual(re.findall(r"x\.startsWith\((UNLISTED|COMPARED)\)", between(self.pipeline, "\nconst confirmPrompt = ", "\nSet holds to true only if ")),
                         ["UNLISTED", "COMPARED"], "the two paragraphs that explain an entry of each opening, and nothing else, ask for one opening alone")
        # The comparison stands under no condition on the finalizer's list, and it covers ten things: seven numbers of
        # the arithmetic, the two answers on the loss, and the venues acted at.
        compare = between(self.pipeline, "// Whether the design was changed is not left to the agent that changed it.", "// Nor may a pass rest on pages no independent agent opened")
        self.assertNotIn("if (!changes.length)", compare)
        things = re.findall(r"\['(\w+)', '([^']+)'\]", compare)
        self.assertEqual(things, [("cycles", "the cycles a year"), ("size", "the size per cycle"), ("edge", "the net edge"), ("capital", "the capital committed"),
                                  ("costs", "the running costs"), ("fixed", "the fixed costs"), ("hours", "the person-hours a week"),
                                  ("boundedBy", "what bounds the loss"), ("maxLoss", "the most that can be lost")])
        self.assertIn("for (const [k, what] of [['boundedBy', 'what bounds the loss'], ['maxLoss', 'the most that can be lost']]) {", compare)
        self.assertIn("if (actedAt(r.v) !== actedAt(fin)) moved.push(`the venues acted at (", compare)
        self.assertIn("changes.push(changes.length ? `${COMPARED}the final answers differ from the vetted design in ${moved.join(', ')}` "
                      ": `${UNLISTED}its answers differ from the vetted design in ${moved.join(', ')}`)", compare)
        self.assertEqual(len(things) + 1, 10, "the documents call them ten things")
        self.assertIn("const seen = new Set([...linksGiven(answersOf(r.v)), ...linksGiven(r.red)].map(normUrl))", self.pipeline)
        # A page the finalizer's own list names is a change it reported, so the script does not list it as unreported.
        self.assertIn("const told = new Set(changes.filter(x => !scripted(x)).flatMap(linksIn))", self.pipeline)
        self.assertIn("filter(u => !seen.has(normUrl(u)) && !told.has(normUrl(u)))", self.pipeline)
        self.assertIn("if (unseen.length && judgedWith({ gone: [...bad.gone, ...unseen], unopened: bad.unopened }).outcome !== 'pass') {\n"
                      "          changes.push(`${UNLISTED}the pass rests on pages the red team never saw (${unseen.slice(0, 5).join(', ')})`)", self.pipeline)
        # A page read for one claim has not been read for another: an evidence entry on a seen page that the vetted
        # answers did not give as evidence of that kind is listed where the pass does not stand without it.
        self.assertIn("const gave = new Set(rows(r.v.evidence).flatMap(e => linksIn(String(e.url || '')).map(u => `${u} ${e.kind}`)))", self.pipeline)
        self.assertIn("changes.push(`${UNLISTED}the pass rests on evidence the vetted answers did not give (", self.pipeline)
        ten = ("in the cycles, the size, the edge, the capital, the running and the fixed costs, the person-hours, what bounds the loss, the most that can be lost, and "
               "the venues acted at")
        self.assertIn(f"The finalizer's list is not taken on trust: the script compares the final answers with the vetted ones every time, {ten}. An entry of "
                      f'`designChanges` that begins "{opens.strip()}" is one the script wrote itself: the finalizer listed no change and its answers differ from the vetted '
                      "ones in any of those ten things, or the pass rests on pages the red team never saw, or on an evidence entry whose page the vetted answers did not give "
                      f'as evidence of that kind. An entry that begins "{compared.strip()}" is the script\'s too: the finalizer listed changes, its answers differ in any of '
                      "those ten things, and the script's own comparison stands beside its list, for the second reviewer to hold the list against. Only the script's "
                      "entries open so: where an entry of the finalizer's own opens with either, the script takes the opening off before it adds its own.",
                      self.skill.split("## 4. Write the brief and update the ledger")[1])
        # Only the script's entries open in either way, since the second reviewer is told that an entry with one of the
        # openings is the script's: an opening the finalizer wrote is taken off its entry before the script adds its own.
        self.assertIn("const OPENINGS = new RegExp(`^(?:[^A-Za-z0-9]*(?:${[UNLISTED, COMPARED].map(o => o.trim().replace(/:$/, '').replace(/ /g, '\\\\s+')).join('|')})"
                      "\\\\s*:\\\\s*)+`, 'i')\nconst ownWords = x => x.replace(OPENINGS, '').trim()\n", self.pipeline)
        self.assertIn("const changes = (Array.isArray(fin.designChanges) ? fin.designChanges : []).map(x => ownWords(String(x || '').trim()))\n", self.pipeline)
        self.assertLess(self.pipeline.index(".map(x => ownWords(String(x || '').trim()))"), self.pipeline.index("changes.push(changes.length ? `${COMPARED}"))
        self.assertIn(f"The workflow does not rest on your list alone. It compares your answers with the vetted ones every time, whatever you list: {ten}. Where you list no "
                      f'change and they differ, it lists the difference itself, in an entry that begins "{opens.strip()}". Where you list changes and they differ, it sets '
                      f'its own comparison beside your list, in an entry that begins "{compared.strip()}", and the second reviewer holds your list against it and attacks any '
                      "difference the list does not account for as a change you did not report. It also lists, as not listed, a pass that stands only on links that neither "
                      "the vetted answers nor the red team's report held and that no entry of your list names, which are pages the red team never saw. It lists in the same "
                      "way a pass that stands only on an evidence entry whose page the vetted answers did not give as evidence of that kind (a page you gave before for a "
                      "clause or for the persistence, or one from the red team's report, now given as the paid-out record), since a page read for one claim has not been "
                      "read for another. Those two openings are the workflow's alone: where an entry of your own list opens with either, the workflow takes the opening off "
                      "before it adds its own entries, so write yours without them. The workflow has a second independent reviewer attack just those changes, with no "
                      "searches.", self.vetting.split("\n## 9.")[1])
        self.assertIn(f"So the finalizer lists each such change, and the workflow compares its answers with the vetted ones every time, whatever it lists: {ten}. Where the "
                      "finalizer lists none and they differ, the workflow lists the difference itself. Where it lists some and they differ, the workflow sets its own "
                      f'comparison beside the list, in an entry that begins "{compared.strip()}", and the second reviewer holds the list against it and attacks any '
                      "difference the list does not account for as an unreported change. The workflow also lists a pass that stands only on links that neither the vetted "
                      "answers nor the red team's report held and that the finalizer's list does not name, since those are pages the red team never saw. It lists in the "
                      "same way a pass that stands only on an evidence entry whose page the vetted answers did not give as evidence of that kind (a page given before for a "
                      "clause or for the persistence, or one from the red team's report, now given as the paid-out record): a page read for one claim has not been read for "
                      f'another. Each entry the workflow adds for a change the finalizer did not list begins "{opens.strip()}". The workflow has a second independent '
                      "reviewer attack just those changes (no searches);", self.stages.split("## Red-team the winner")[1].split("\n## ")[0])
        for doc in (self.vetting, self.stages, self.skill, self.section):
            self.assertNotIn("links the vetted answers did not hold", doc)
            # No document still says that the comparison waits for an empty list, or stops at five things.
            self.assertNotIn("the capital, or the venues acted at", doc)
        self.assertIn("When a finalizer changes the design to answer the red team, a second independent reviewer checks the change. The finalizer's list of changes is not "
                      "taken on trust: the workflow compares the final answers with the vetted ones every time, and where they differ it lists the difference itself when "
                      "the finalizer listed none, and sets its own comparison beside the list when the finalizer gave one. It also lists a pass that rests on pages the red "
                      "team never saw, or on evidence from a page that was read for another claim.",
                      self.section.split("**The workflow judges; the agents report.**")[1].split("\n")[0])
        # The second reviewer, the finalizer, and the schema are told the same.
        self.assertIn('An entry that begins "${UNLISTED.trim()}" was written by the script', self.pipeline)
        self.assertIn('An entry that opens "${COMPARED.trim()}" is the script\'s own comparison of the author\'s answers with the ones the red team\'s draft was vetted on, '
                      "and it gives both values of each thing that differs. Hold the author's list against it, and attack any difference the list does not account for as an "
                      "unreported change.", self.pipeline)
        asked = ("in the cycles a year, the size per cycle, the net edge, the capital committed, the running costs, the fixed costs, the person-hours a week, what bounds "
                 "the loss, the most that can be lost, and the venues acted at")
        self.assertEqual([what for _, what in things] + ["the venues acted at"], asked[3:].replace("and the venues", "the venues").split(", "),
                         "the prompt and the schema name the ten things as the script's entries do")
        self.assertIn(f"The script compares your answers with the vetter's every time, whatever you list: {asked}.", between(self.pipeline, "\nconst finalPrompt = ", "\nconst confirmPrompt = "))
        self.assertIn(f"The script compares these answers with the vetted ones every time, whatever is listed here: {asked}.",
                      next(line for line in self.pipeline.split("\n") if line.startswith("    designChanges: {")))
        # The same second review runs when the red team did not conclude that the strategy survives and the
        # finalizer says it does: any verdict but the two that say so is a dispute, a kill verdict or not.
        surviving = js_list(self.judge, "RED_VERDICTS")
        self.assertEqual(surviving, ["survives with caveats", "survives"], "the two verdicts of the red team that are no kill")
        self.assertIn("const disputed = ![" + ", ".join(f"'{verdict}'" for verdict in reversed(surviving)) + "].includes(r.red.verdict)", self.pipeline)
        self.assertIn("The same second review runs when the red team's verdict is anything but `survives` or `survives with caveats` and you conclude the strategy survives, "
                      "even with no design change:", self.vetting.split("\n## 9.")[1])
        self.assertIn('The same second review runs when the red team\'s verdict is anything but "survives" or "survives with caveats" and the finalizer says the strategy '
                      "survives, even with no design change:", self.stages.split("## Red-team the winner")[1].split("\n## ")[0])

    def test_a_second_review_that_names_no_kill_records_nothing_permanent(self):
        # A kill rests on what a page shows. A page that only fails to say what the brief claims, or that the second
        # reviewer could not open, shows nothing to the contrary: the reviewer sets holds to false and leaves its status
        # at "holds", and the script records such a review as not confirmed, whatever page its findings link.
        prompt = between(self.pipeline, "\nconst confirmPrompt = ", "\nSet holds to true only if ")
        told = ("A page that does not say it leaves that claim unsupported, and no more than that: set holds to false, leave status at \"holds\", name the page and the "
                "claim in the reason, and link no page for it. Give a kill, with the page linked in findings, only when the page itself shows the contrary of what the "
                "brief claims. A page you cannot open settles nothing either way: set holds to false, leave status at \"holds\", name the page in the reason, and link "
                "no page for it. A review that does not hold and leaves status at \"holds\" names no kill, so nothing permanent is recorded on it, whatever findings "
                "links.\n")
        self.assertEqual(prompt.count(told), 1)
        # The paragraph closes the one on the entries the script wrote, after both kinds of entry that name pages: the
        # pages the red team never saw, and the evidence the vetted answers did not give.
        entries = next(line for line in prompt.split("\n") if line.startswith('An entry that begins "${UNLISTED.trim()}" was written by the script'))
        self.assertTrue(entries.endswith(told.rstrip("\n")))
        self.assertLess(entries.index("Where the entry says the pass rests on pages the red team never saw"), entries.index("Where the entry says the pass rests on evidence"))
        self.assertLess(entries.index("Where the entry says the pass rests on evidence the vetted answers did not give"), entries.index(told.rstrip("\n")))
        self.assertNotIn("the change breaks the gate the claim carried: link the page in findings", self.pipeline)
        # The handler: no page, or no kill named, is not confirmed, and the reason says which it was.
        self.assertIn("      } else if (!link || confirm.status === 'holds') {\n", self.pipeline)
        self.assertIn("status: 'runner-up', lead: 'Not confirmed', reason: `${found}, and ${link ? 'named no kill' : 'linked no page that shows it'}` }", self.pipeline)
        self.assertNotIn("      } else if (!link) {\n", self.pipeline)
        self.assertIn("as a hold when a grant or an unlinked legal objection is what it found, as not confirmed when it\n    // linked no page or left its status at \"holds\", "
                      "and as a kill otherwise.", self.pipeline)
        # The schema the reviewer answers by says what "holds" means beside holds false.
        schema = between(self.pipeline, "\nconst CONFIRM_SCHEMA = {\n", "\n}\n")
        self.assertIn("description: '\"holds\" when everything stands; \"needs a grant\" when the design leans on permission nobody has; otherwise the kill. Beside holds "
                      "false, \"holds\" says no kill is named (a claim is unsupported, or a page could not be opened), and nothing permanent is recorded' },", schema)
        # Both documents that describe the second review say how such a review ends.
        said = ("A page that only fails to say what the brief claims for it, or that the reviewer could not open, shows no break: the reviewer names no kill (its status "
                "stays \"holds\" beside holds false), and the pass ends as not confirmed, with nothing permanent recorded.")
        self.assertIn("and otherwise as held or not confirmed, and the verdict line says the design was reshaped and whether that review happened. " + said + " The same "
                      "second review runs when", self.stages.split("## Red-team the winner")[1].split("\n## ")[0])
        self.assertIn("and otherwise as held or not confirmed, and the verdict line says the design was reshaped and whether that second review happened. " + said + " The "
                      "same second review runs when", self.vetting.split("\n## 9.")[1])

    def test_a_launch_s_sizes_are_whole_numbers_and_a_re_vet_that_settles_nothing_records_nothing(self):
        # A fraction, a zero, or text for a size would scan nothing, vet nothing, or run at a default nobody chose,
        # so the script stops before an agent runs. The sizes the skill names are the ones the script checks.
        sizes = re.search(r"\nfor \(const k of \[([^\]]+)\]\) \{\n  if \(A\[k\] !== undefined && A\[k\] !== null && !\(Number\.isInteger\(A\[k\]\) && A\[k\] >= 1\)\) \{\n", self.pipeline)
        self.assertTrue(sizes, "the check on the sizes of a launch")
        names = re.findall(r"'(\w+)'", sizes.group(1))
        self.assertEqual(names, ["strategiesWanted", "perRound", "maxRounds", "maxFinalists", "searchBudget"])
        self.assertIn("throw new Error(`args.${k} must be a whole number of at least 1, passed as a number and not as text; leave it out for the default. ${HOW}`)", self.pipeline)
        step = self.skill.split("## 3. Launch the workflow")[1].split("\n## 4.")[0]
        refused = between(step, "with a run number that isn't a number above zero, or with a size (", ") that isn't a whole number of at least 1, the script stops before an agent runs")
        self.assertEqual(ticked(refused), names)
        self.assertIn("The first round's scans and the vetting of the person's own strategy run whatever the budget.", next(line for line in step.split("\n") if line.startswith("Optional args:")))
        # A re-vet whose answers settle nothing writes no row: the verdict the ledger already holds stands, and the
        # result lists the re-vet as unfinished, with why.
        self.assertIn("if (c.revet && !v.passesGates && v.status === 'runner-up' && !v.held && !v.unproven && !(v.notForRun || []).length) {\n"
                      "      unfinished.push({ name: c.name, why: v.reason })\n", self.pipeline)
        self.assertIn("A re-vet listed in `unfinished` recorded nothing, on purpose: an agent died, a search was refused, or the answers settled nothing (a kill with no page "
                      "behind it, a miss with no gate named), so the strategy's earlier row still says what was last decided about it.",
                      self.skill.split("## 4. Write the brief and update the ledger")[1].split("\n## 5.")[0])
        self.assertIn("A re-vet that reaches no verdict (an agent died, a search was refused, the answers settled nothing) records nothing and comes back in `unfinished`.",
                      self.skill.split("- **The person's own strategy:**")[1].split("\n")[0])

    def test_a_payout_that_can_be_taken_back_is_kept_out_of_the_arithmetic_and_the_tax_source_says_when_it_is_income(self):
        # The playbook says when a payout counts toward the return, which is arithmetic. It does not say when a
        # payout is income: that is a tax statement, and the linked tax source makes it.
        owes = next(line for line in self.vetting.split("\n### Loss\n")[1].split("\n### ")[0].split("\n") if line.startswith("- **What the operator owes.**"))
        self.assertIn("In the return arithmetic, count a payout toward the return only after the window in which it can be taken back has closed. That is about the "
                      "arithmetic only: when it is income for tax is what the linked tax source says.", owes)
        self.assertNotIn("Count a payout as income only after", self.vetting)

    # ---- What the scripts print, and what the skill says to do about it ----

    def test_the_skill_says_what_to_do_with_each_line_the_scripts_print(self):
        # The index warns about hand-typed rows it could not place. The person hears of them, and no row is changed.
        self.assertIn('print(f"warning: {warning}", file=sys.stderr)', self.sources["ledger_index"])
        frame = self.skill.split("## 1. Frame the run")[1].split("\n## 2.")[0]
        index = next(line for line in frame.split("\n") if line.startswith("Build a compact index of the ledger:"))
        self.assertIn('Lines it prints that start "warning:" name hand-typed rows it could not place; pass them on to the person in the reply and change no row yourself.', index)
        # The check's report ends the output of save_run.py, and step 4 says what each thing in it calls for.
        step = self.skill.split("## 4. Write the brief and update the ledger")[1].split("\n## 5.")[0]
        report = next(line for line in step.split("\n") if line.startswith("- Read the check's report"))
        # Two repairs touch a row, and both change how it is found, never what it says about the strategy.
        self.assertIn("retype that row's date or indent and nothing else in it. If it reports a new brief's verdict or ledger row, two strategies share a working name: "
                      "rename the newer one in the row just appended and in its brief's title, with a number after the name. Both repairs change how a row is found, never "
                      "what it says about the strategy, and the rename is only for a row this launch appended.", report)
        self.assertNotIn("the one repair a ledger row ever gets", self.skill)
        # A row of the quick screen that takes a name the ledger already holds is said by the script that appended it.
        self.assertIn('say(f"note: the quick screen\'s row for ', self.sources["save_run"])
        self.assertIn("reuses a working name the ledger already holds ", self.sources["save_run"])
        self.assertIn('The script says the same in a line that starts "note: the quick screen\'s row" when a candidate its quick screen killed or set aside took a name the '
                      "ledger already holds: read both rows, and for a different strategy rename the newer one the same way.", report)
        # A brief that passed and scores a gated row under its gate, or says no red team ran, contradicts its own
        # verdict. The checker reports both, and neither is cleared by editing the brief toward the verdict: the
        # result carries the scores and the red-team verdict the script judged, and those are what is copied.
        self.assertEqual((self.checker.GATE, list(self.checker.RANK_ONLY)), (3, [label for key, label in self.dims.items() if key not in self.gates]))
        self.assertEqual(set(self.gates.values()), {self.checker.GATE})
        self.assertIn('problems.append(f"the verdict {says}, but the scorecard has {label} at {low.group(1)}/5, under its gate of {GATE}")', self.sources["check_brief"])
        self.assertIn("problems.append(f'the verdict reads as passed, but the Red team line says \"{red[:40]}\"')", self.sources["check_brief"])
        self.assertIn("in a brief that passed, a missing or empty section, a missing fixed sentence, a placeholder left in, a relative link, a gated scorecard row under "
                      f"{self.checker.GATE}, or a Red team line that says no red team ran (for a strategy that didn't pass, those are notes or go unreported: nobody builds "
                      "from it).", report)
        self.assertIn(f"A gated row under {self.checker.GATE}, or a Red team line that says none ran, contradicts the verdict, and is never cleared by raising a score or "
                      "rewording the line. The script judged the strategy on the `scores` and the `redTeam` verdict the result carries for it: where the brief differs from "
                      "those, copy them into the brief; where it agrees with them, or the run was inline and there is no result, the strategy did not pass, and the reply "
                      "says so.", report)
        self.assertIn("const pick = w => ({ name: w.name, summary: w.summary, family: w.family, slug: w.slug, scores: w.scores, redTeam: w.redTeam, canPublish: w.canPublish })",
                      self.pipeline)
        self.assertIn("winners.push({ ...e, scores: fin.scores, redTeam: red.verdict, ", self.pipeline)
        # An inline run that red-teams its own brief says so, in words the checker does not read as "none ran".
        inline = self.skill.split("**Inline run without the Workflow tool:**")[1].split("\n")[0]
        self.assertIn("otherwise red-team it yourself in fresh words and say so in the brief's Red team line, which then opens with what was done (\"Red-teamed by the "
                      "author in fresh words, with no independent agent: ...\"): `check_brief.py` reads a line that opens \"not run\", \"did not run\", \"was not run\", "
                      "\"not red-teamed\", or \"none\" as saying that no red team ran.", inline)
        self.assertIsNone(self.checker.NO_RED_TEAM.match("Red-teamed by the author in fresh words, with no independent agent: 8 fresh searches."))
        openings = re.findall(r'"([^"]+)"', between(inline, "`check_brief.py` reads a line that opens ", " as saying that no red team ran."))
        self.assertEqual(openings, ["not run", "did not run", "was not run", "not red-teamed", "none"])
        for opening in openings:
            self.assertTrue(self.checker.NO_RED_TEAM.match(opening), opening)
        # The line an inline run would write the wrong way round, opening with what was not done, is read that way.
        for line in ("Not run by an independent agent, since no subagent could be started; red-teamed by the author in fresh words.",
                     "Was not run by an independent agent; red-teamed by the author in fresh words.",
                     "The red team did not run, since no subagent could be started; red-teamed by the author in fresh words."):
            self.assertTrue(self.checker.NO_RED_TEAM.match(line), line)
        for said in ("No red team ran.", "None ran."):  # the two ways this step itself says it
            self.assertTrue(self.checker.NO_RED_TEAM.match(said), said)
        # A file under a brief's name that the check can't read at all gets one line, and the step quotes the words
        # each of the two lines carries, so the reader of the report finds them here.
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp) / "2026-01-02-sample.md"
            other.write_bytes(b"# Sample: caf\xe9\n")
            reasons = [self.checker.read_brief(other)[1], self.checker.read_brief(Path(tmp))[1]]
        quoted = re.findall(r'"([^"]+)"', between(report, "A line that says a file is ", " names a file under a brief's name"))
        self.assertEqual(quoted, ["not UTF-8 text", "can't be read as a brief"])
        for words, reason in zip(quoted, reasons):
            self.assertTrue(reason.startswith(words), (words, reason))
        self.assertIn("names a file under a brief's name that the check could not read at all (text saved in another encoding, or a directory): it counts as a problem, "
                      "and the other briefs were still checked. Re-save such a file as UTF-8 and run the check again; a directory under a brief's name is for the person to "
                      "move.", report)
        self.assertIn('print(f"{name}: {why}")', self.sources["check_brief"])
        self.assertIn('print(f"{path}: {why}")', self.sources["check_brief"])

    def test_the_assumed_builder_line_gives_the_hours_and_the_money_as_the_build_command_reads_them(self):
        # The command that builds from a brief drafts its time and budget lines from this one field. The hours in it
        # are the ones the strategy takes once it is built, and the capital limit is money the strategy may commit.
        builder = next(line for line in self.template.split("\n") if line.startswith("**Assumed builder:**"))
        self.assertIn("where they live; hours a week once it is built; monthly budget for data and hosting, and the capital limit; revenue target (income): the floor>", builder)
        self.assertIn('The command drafts its "My time" and "Budget" lines from the same field, where the hours are the ones the strategy takes once it is built and the '
                      'capital limit is money the strategy may commit, not money to build with: if the time you have for the build is different, choose "Correct it" and say '
                      "so.", self.template.split("## Who reads the brief next")[1])
        # The launch gives the workflow the same two numbers under the same meanings.
        block = self.skill.split("Workflow({")[1].split("})")[0]
        self.assertIn("hoursWeekly: <hours a week once it is built; ", block)
        self.assertIn("capitalLimit: <dollars of the operator's own money free for a new strategy; ", block)

    # ---- What the prompts and the documents send a reader to ----

    def test_the_line_agents_are_told_to_read_up_to_exists(self):
        self.assertIn('line that starts "Paths below are relative"', self.pipeline)
        self.assertEqual(len(re.findall(r"(?m)^Paths below are relative", self.skill)), 1)
        self.assertEqual(self.skill.count("Paths below are relative"), 1)
        top = self.skill.split("\nPaths below are relative")[0]
        # The prompt says what that part holds, and it holds it.
        self.assertIn("(the five fixed constraints, the hard lines, the done criteria, the outcomes, and the rule for legal concerns", self.pipeline)
        for part in ("1. **Private.**", "2. **Lawful, permitted, and taxed.**", "3. **Loss is bounded.**", "4. **Software does the work.**", "5. **The decay risk is stated.**",
                     "**Hard lines**", "**The hurdle and the floor.**", "**A strategy is done when it is:**", "**Outcomes.**", "**Legal concerns.**",
                     "**Private means not public.**"):
            self.assertIn(part, top, "the part of SKILL.md every agent reads has to hold this")
        self.assertNotRegex(top, r"(?m)^6\. \*\*")
        for stage in ("scan", "vet", "red", "finalize"):
            self.assertRegex(self.pipeline, r"(?m)^  " + stage + r": `Read \$\{SKILL\}/SKILL\.md \$\{TOP\}, ")
        self.assertLess(self.skill.index("\nPaths below are relative"), self.skill.index("\n## How a run works"))

    def test_the_stage_sections_the_prompts_name_exist(self):
        headings = re.findall(r"(?m)^## (.+)$", self.stages)
        self.assertEqual(headings, ["Scan for real payouts", "Generate candidates", "Quick screen", "Deep-vet the finalists", "Red-team the winner", "Tarpits"])
        self.assertEqual(re.findall(r"(?m)^\d\. (.+)$", self.stages.split("\n## ")[0]), headings, "the list that opens stages.md")
        for name in ("Scan for real payouts", "Generate candidates", "Quick screen", "Deep-vet the finalists", "Tarpits"):
            self.assertIn(f'"{name}"', self.pipeline)
        self.assertIn("references/stages.md", self.pipeline)
        self.assertNotIn("## Tarpits", self.skill, "the stage procedures live in references/stages.md")
        self.assertIn("(Scan for real payouts, Generate candidates, Quick screen, Deep-vet the finalists, Red-team the winner)", self.skill)
        # Names in quotes that SKILL.md and the stages send a reader to, in the other documents.
        self.assertIn("## Who reads the brief next", self.template)
        self.assertIn("## The ledger", self.template)
        for doc in (self.pipeline, self.skill):
            self.assertIn('"Who reads the brief next"', doc)
        self.assertIn('`references/brief-template.md`, "The ledger"', self.skill)
        variations = re.findall(r"(?m)^- \*\*([^*]+?):?\*\*", self.skill.split("\n## Variations\n")[1])
        for name in re.findall(r'\("([^"]+)", under Variations', self.skill) + re.findall(r'[^(]"([^"]+)", under Variations\)', self.skill):
            self.assertIn(name, variations, name)
        for title in ("How a run works", "1. Frame the run", "2. Draw territories", "3. Launch the workflow", "4. Write the brief and update the ledger", "5. Reply",
                      "Stages", "Variations"):
            self.assertRegex(self.skill, r"(?m)^## " + re.escape(title) + "$")

    def test_every_section_of_the_playbook_that_is_cited_exists_under_that_number_and_title(self):
        sections = playbook_sections(self.vetting)
        self.assertEqual(sorted(sections), list(range(1, 10)))
        self.assertEqual([sections[number][0] for number in range(1, 10)],
                         ["Edge evidence", "Persistence and crowding", "Return arithmetic", "Access and hands-off", "Loss, privacy, and tax", "Decay and publishing",
                          "Legal and terms", "Scorecard and gates", "Red-team brief for an independent agent"])
        self.assertEqual(len(re.findall(r"(?m)^## ", self.vetting)), 9, "the playbook has its nine numbered sections and no other")
        cited = 0
        for name, doc in (("the workflow", self.pipeline), ("vetting.md", self.vetting), ("stages.md", self.stages), ("SKILL.md", self.skill), ("brief-template.md", self.template)):
            for number in re.findall(r"\bsections? (\d+)", doc) + re.findall(r"\bsections \d+ to (\d+)", doc):
                self.assertIn(int(number), sections, f"{name} cites section {number}, and vetting.md has none")
            titled = [(number, title) for number, title in re.findall(r'\bsection (\d+), (?:under )?"([^"\n]+)"', doc)]
            titled += [(number, title) for title, number in re.findall(r'"([^"\n]+)",? in section (\d+)', doc)]
            for number, title in titled:
                own, parts = sections[int(number)]
                self.assertIn(title, [own, *parts], f'{name} cites section {number}, "{title}", and section {number} of vetting.md has no such title')
                cited += 1
        self.assertGreater(cited, 60, "the test still finds the citations")
        # The prompts name these, so they are checked by name as well as by form.
        for number, title in ((3, "Return arithmetic"), (7, "Legal and terms"), (6, "Decay and publishing"), (9, "Red-team brief for an independent agent"),
                              (8, "Scorecard and gates"), (1, "Edge evidence")):
            self.assertIn(f'section {number}, "{title}"', self.pipeline)
        self.assertIn("sections 1 to 8 of ${SKILL}/references/vetting.md", self.pipeline)
        self.assertIn("Wherever this file cites a section by number, it means that section of `vetting.md`", self.stages)

    def test_scripts_named_in_the_skill_exist(self):
        named = set(re.findall(r"scripts/([a-z_]+\.py)", self.skill))
        self.assertEqual(named, {f"{name}.py" for name in SCRIPT_NAMES})
        for name in named:
            self.assertTrue((SCRIPTS / name).exists(), name)
        self.assertEqual({path.name for path in SCRIPTS.glob("*.py")}, named, "a script the skill never names")
        for name in set(re.findall(r"`references/([a-z-]+\.md)`", self.skill)):
            self.assertTrue((SKILL / "references" / name).exists(), name)

    # ---- The brief: what the workflow writes, what the template shows, and what the checker asks for ----

    def test_the_pipeline_s_fixed_sentences_are_the_checker_s(self):
        fixed = re.findall(r"\['((?:[^'\\]|\\.)*)', '(open|close)', '((?:[^'\\]|\\.)*)'\]", between(self.pipeline, "const FIXED_LINES = [", "\n]\n"))
        fixed = [(heading.replace("\\'", "'"), side, sentence.replace("\\'", "'")) for heading, side, sentence in fixed]
        self.assertEqual(len(fixed), 5)
        self.assertEqual(sorted(fixed), sorted((heading, side, sentence) for heading, side, sentence, _ in self.checker.FIXED))
        body = between(self.template, "```markdown\n", "\n```")
        for heading, side, sentence in fixed:
            self.assertEqual(self.template.count(sentence), 1, sentence)
            lines = [line for line in between(body + "\n## ", f"\n## {heading}\n", "\n## ").split("\n") if line.strip()]
            self.assertEqual(lines[0 if side == "open" else -1], sentence, f'"{heading}" has to {side} with it')
        # The sixth is the research line: its opening words, the date, and the text after the date.
        rest = js_string(self.pipeline, "RESEARCH_REST")
        self.assertEqual(self.checker.RESEARCH_REST, ". " + rest)
        self.assertIn("`" + self.checker.RESEARCH_OPENS + "${DATE}. ${RESEARCH_REST}`", self.pipeline)
        self.assertIn("/^" + self.checker.RESEARCH_OPENS.strip() + "[^\\n]*$/m", self.pipeline)
        line = self.checker.RESEARCH_OPENS + "<YYYY-MM-DD>" + self.checker.RESEARCH_REST
        self.assertIn(f"\n\n{line}\n\n## ", body)
        self.assertTrue(self.checker.has_research_line(line.replace("<YYYY-MM-DD>", "2026-01-02")))
        self.assertIn("it does not mean the strategy is lawful or suitable for you, or that it will make money", rest)

    def test_the_private_wording_is_the_same_in_the_workflow_the_template_and_the_checker(self):
        head = between(self.template, "```markdown\n", "\n## What the build must keep")
        copy_rule, open_source = js_string(self.pipeline, "COPY_RULE"), js_string(self.pipeline, "OPEN_SOURCE")
        self.assertIn(f"**Open source:** {open_source} \u00b7 **Copy rule:** {copy_rule}\n", head)
        forms = (js_string(self.pipeline, "PRIVATE_FORM"), js_string(self.pipeline, "PUBLISH_FORM"))
        self.assertIn(f"**Repository:** <{forms[0]}: <", head)
        self.assertIn(f" | {forms[1]}: <", head)
        wording = dict(self.checker.PRIVATE_WORDING)
        self.assertEqual(sorted(wording), ["Copy rule", "Open source", "Repository"])
        self.assertTrue(copy_rule.startswith(wording["Copy rule"]))
        self.assertTrue(open_source.startswith(wording["Open source"]))
        for form in forms:
            self.assertTrue(form.startswith(wording["Repository"]), form)
        # The line the checker tells a low Copy-safe score apart by is the publishable form, and the fix it names is the private one.
        self.assertIn(f'.startswith("{forms[1].split(";")[0]}")', self.sources["check_brief"])
        self.assertIn(f'"{forms[0]}:"', self.sources["check_brief"])
        # The template says which wording the build pipeline reads, in the same words.
        self.assertIn(f'"{copy_rule}"', self.template.split("## Who reads the brief next")[1])
        self.assertIn(f'"{open_source}"', self.template.split("## Who reads the brief next")[1])

    def test_the_brief_sections_the_checker_asks_for_are_in_the_template(self):
        body = between(self.template, "```markdown\n", "\n```")
        head = body.split("\n## ")[0]
        self.assertEqual(re.findall(r"(?m)^## (.+)$", body), list(self.checker.SECTIONS))
        keep = between(body, "\n## What the build must keep\n", "\n## ")
        self.assertEqual(re.findall(r"(?m)^- \*\*([^*]+):\*\*", keep), list(self.checker.MUST_KEEP))
        labels = re.findall(r"(?m)^- \*\*([^*]+):\*\*", body)
        self.assertEqual(len(labels), len(set(labels)), "a label stands once in the template")
        for label in self.checker.REQUIRED:
            self.assertIn(label, labels, label)
        for label, heading in self.checker.READ_UNDER.items():
            self.assertIn(f"\n- **{label}:**", between(body + "\n## ", f"\n## {heading}\n", "\n## "), f"{label} stands under {heading}")
            self.assertIn(label, self.checker.REQUIRED)
        for label in self.checker.TEST_LINES:
            self.assertIn(label, self.checker.REQUIRED)
        # Every field of the header the checker looks for is in the template's header, and the template has no other.
        fields = re.findall(r"\*\*([^*]+):\*\*", head)
        self.assertEqual(sorted(set(fields) - {"Edge confidence", "Generated", "Territory"}), sorted(self.checker.HEADER_FIELDS))
        self.assertEqual(len(fields), len(set(fields)))
        for field in (*self.checker.ALWAYS, *self.checker.READ_BY_NAME):
            self.assertIn(field, self.checker.HEADER_FIELDS)
        self.assertEqual(list(self.checker.fields(self.checker.header(body))), fields, "the checker reads the template's header as the template writes it")
        # How a verdict may begin: the template's wordings are the checker's openings.
        verdict = between(head, "**Verdict:** <", "> \u00b7 **Edge confidence:**")
        begins = [re.split(r"[:,(]", option)[0].strip() for option in verdict.split(" | ")]
        self.assertEqual(set(begins), set(self.checker.OPENINGS) - {"Not confirmed", "Superseded"})
        for opening in ("Not confirmed", "Superseded"):
            self.assertIn(f'"{opening}', self.template.split("## Who reads the brief next")[1])
        # The placeholders the checker reports are read from this template.
        self.assertTrue(self.checker.TEMPLATE.samefile(SKILL / "references" / "brief-template.md"))
        self.assertIn("<Working name>: <one-line pitch>", body.split("\n")[0])

    # ---- What must not be in these files ----

    def test_the_controls_table_is_in_the_readme_and_not_where_a_vetter_reads(self):
        self.assertIn("| Control | Should end |\n|---|---|\n", self.section)
        rows = re.findall(r"(?m)^\| ([^|]+) \| ([^|]+) \|$", self.section.split("| Control | Should end |\n|---|---|\n")[1].split("\n\n")[0])
        self.assertEqual(len(rows), 13)
        self.assertIn("The table is an answer key, which is why it lives here and not in the playbook the vetters read.", self.section)
        for name, doc in (("vetting.md", self.vetting), ("stages.md", self.stages), ("SKILL.md", self.skill), ("brief-template.md", self.template),
                          ("the workflow", self.pipeline)):
            self.assertNotRegex(doc, r"(?im)^\|\s*controls?\s*\|", name)
            self.assertNotIn("Should end", doc, name)
            self.assertNotRegex(doc, r"(?i)\bcontrols? (?:table|check)\b", name)
            # No control is answered where an agent would read the answer.
            for control, _ in rows:
                self.assertNotIn(control, doc, f"{name} holds a control of the README's table")

    def test_no_rule_is_cited_from_memory(self):
        # A citation written into a document or a prompt is repeated as fact long after the rule has changed, and no
        # agent opened it: every rule is looked up when a brief is written, and linked. The same goes for the number
        # of a tax form.
        cited = re.compile(r"\u00a7|U\.S\.C|\bIRC\b|\bCFR\b|Rev\. Rul|\b(?:Section|Sec\.) \d{3,4}\b|\b(?:Title|Rule) \d")
        forms = re.compile(r"\b(?:Form|Schedule) [A-Z]?-?\d|\bSchedule [A-Z]\b|\bForms? [A-Z]\b|\bW-\d|\b\d{3,4}-[A-Z]{1,5}\b|\b(?:an?|the) \d{4}(?:s|\b)")
        docs = {"SKILL.md": self.skill, "stages.md": self.stages, "vetting.md": self.vetting, "brief-template.md": self.template, "strategy-pipeline.js": self.pipeline,
                "strategy-researcher.md": AGENT.read_text(encoding="utf-8"), "the README's section": self.section}
        docs.update({f"{name}.py": source for name, source in self.sources.items()})
        self.assertEqual(len(docs), 11)
        for name, text in docs.items():
            self.assertEqual(cited.findall(text), [], name)
            self.assertEqual(forms.findall(text), [], name)
        # Each pattern finds what it is for. The samples are made up: they have the shape of a citation and cite nothing.
        for sample in ("under 00 U.S.C. 0000", "see IRC 000", "00 CFR 000.0", "Rev. Rul. 00-00", "Section 0000 contracts", "Rule 00b-0", "\u00a7 000"):
            self.assertRegex(sample, cited)
        for sample in ("reported on Form 0000", "Schedule Z", "Form W-0", "a 0000-MISC", "on Schedule 0", "sends a 0000 in January"):
            self.assertRegex(sample, forms)
        for sample in ("section 5, \"Tax\"", "Section 8 says so", "the first 400 characters", "a schedule everyone can see", "2026-01-02", "at floor 50, capital limit 25000"):
            self.assertNotRegex(sample, cited)
            self.assertNotRegex(sample, forms)

    def test_no_wording_of_the_other_skill_is_left_in_the_workflow(self):
        # The workflow began as a copy of the other skill's. A prompt that still spoke of ideas or forks would send an
        # agent looking for a product.
        source = self.pipeline.replace("new-software-idea", "")
        for word in ("fork", "uniqueness", "incumbent", "long game", "first customer"):
            self.assertEqual(re.findall(r"(?i).{0,30}" + word + r".{0,20}", source), [], word)
        self.assertEqual(re.findall(r"(?i).{0,30}\bideas?\b.{0,20}", source), [])
        # What it may still say, because the constraints and the fixed lines say it.
        for word in ("customer", "product"):
            self.assertIn(word, source)
        # The other skill is named only to send a product there, and the workflow reads none of its files.
        self.assertNotIn("skills/new-software-idea", self.pipeline)
        self.assertNotIn("idea-pipeline", self.pipeline)
        self.assertNotIn("ideas/", self.pipeline)
        for name, source in self.sources.items():
            self.assertNotRegex(source, r"\bideas/", name)

    def test_no_file_of_the_skill_holds_a_dash_or_an_emoji(self):
        files = skill_files()
        self.assertTrue({"SKILL.md", "stages.md", "vetting.md", "brief-template.md", "strategy-pipeline.js", "strategy-researcher.md", "case.yaml", "prompt.md",
                         "LEDGER.md", "place-files.sh", *(f"{name}.py" for name in SCRIPT_NAMES)} <= {path.name for path in files})
        # Every eval case is read, with its graders.
        cases = {path.parent.name for path in files if path.name == "case.yaml"}
        self.assertEqual(len(cases), 8)
        self.assertEqual({path.parent.parent.name for path in files if path.parent.name == "graders"}, cases)
        tests = strategy_tests()
        self.assertEqual([path.name for path in tests], ["strategy_harness.mjs", "test_strategy_docs.py", "test_strategy_evals.py", "test_strategy_judge.mjs",
                                                         "test_strategy_pipeline.mjs", "test_strategy_scripts.py"])
        # The one place a dash may be spelled out is a character class that holds nothing else: the pattern of a check
        # like this one, which has to name the characters it looks for.
        named = re.compile("\\[[" + DASHES + "]+\\]")
        for path in [*files, *tests]:
            text = path.read_text(encoding="utf-8")
            where = str(path.relative_to(ROOT))
            for number, line in enumerate(text.split("\n"), 1):
                if path in tests:
                    line = named.sub("", line)
                self.assertNotRegex(line, "[" + DASHES + "]", f"{where}, line {number}")
                self.assertNotRegex(line, EMOJI, f"{where}, line {number}")
        section_lines = self.section.split("\n")
        for number, line in enumerate(section_lines, 1):
            self.assertNotRegex(line, "[" + DASHES + "]", f"the README's section, line {number} of it")
            self.assertNotRegex(line, EMOJI, f"the README's section, line {number} of it")
        self.assertRegex("a \u2014 b", "[" + DASHES + "]")
        self.assertRegex("2020\u20132024", "[" + DASHES + "]")
        self.assertRegex("done \u2705", EMOJI)
        self.assertRegex("\U0001F680", EMOJI)

    def test_no_document_promises_a_return(self):
        # In these documents the two words are only ever named, in quotation marks: by a rule that bans them, by a
        # tarpit's line that quotes its seller, or in the one term that is no promise. None of them says it of a return.
        seen = 0
        for name, doc in (("SKILL.md", self.skill), ("stages.md", self.stages), ("vetting.md", self.vetting), ("brief-template.md", self.template),
                          ("the README's section", self.section), ("the workflow", self.pipeline), ("the agent type", AGENT.read_text(encoding="utf-8"))):
            for found in re.finditer(r"(?i)guarant[eo]\w*|risk[- ]?free|riskless", doc):
                around = doc[max(0, found.start() - 60):found.end() + 30].replace("\n", " ")
                self.assertEqual(doc[found.start() - 1], '"', f"{name}: {around}")
                self.assertRegex(doc[found.end():found.end() + 10], r'^(?: delivery)?"', f"{name}: {around}")
                self.assertIn(found.group(0), ("guaranteed", "risk-free"), f"{name}: {around}")
                seen += 1
        self.assertGreaterEqual(seen, 9)
        self.assertIn('Never write "guaranteed" or "risk-free", and never a bare monthly figure.', self.skill)
        self.assertIn('never write "guaranteed"', self.stages)
        self.assertIn('Never write a bare monthly figure, and never "guaranteed" or "risk-free"', self.template)
        self.assertIn('"risk-free" is a claim made by whoever sells a method, never a finding', self.vetting)
        self.assertIn('Say "expected, in an average year", never a bare monthly figure and never "guaranteed".', self.vetting)
        self.assertIn('Say "expected, in an average year", never a bare monthly figure and never "guaranteed".', self.pipeline)
        # The checker reports the same two words in a brief, and leaves the same one term alone.
        self.assertEqual([word for word, _ in self.checker.PROMISES], ["guaranteed", "risk-free"])
        self.assertIn('the "guaranteed delivery" by which shares are tendered into an offer', self.template)
        self.assertTrue(self.checker.TERM_OF_ART.match("guaranteed delivery"))

    # ---- The README, the defaults, and the draw ----

    def test_the_readme_presents_the_skill_its_tests_and_its_eval_command(self):
        self.assertLess(self.readme.index("\n## Evals\n"), self.readme.index("\n## Private income strategies\n"))
        self.assertTrue(self.readme.rstrip().endswith(self.section.rstrip()), "the section is the last of the file")
        self.assertIn("`private-income-strategy`", self.section)
        # The layout lists every file of the skill a reader would open, and the agent type.
        layout = between(self.readme, "\n.claude/skills/private-income-strategy/\n", "\ntests/ ")
        for path in ("SKILL.md", "references/stages.md", "references/vetting.md", "references/brief-template.md", *(f"scripts/{name}.py" for name in SCRIPT_NAMES),
                     "workflows/strategy-pipeline.js", "evals/", ".claude/agents/strategy-researcher.md"):
            self.assertIn(path, layout, path)
            self.assertTrue((ROOT / path if path.startswith(".claude") else SKILL / path).exists(), path)
        cases = sorted(path.name for path in (SKILL / "evals").iterdir() if (path / "case.yaml").exists())
        self.assertEqual(len(cases), 8)
        self.assertIn("eight cases for `claude plugin eval` (see Private income strategies below)", layout)
        self.assertIn("The eight eval cases under the skill's `evals/` run like the ones above", self.section)
        # The tests, each by its file name, and the two commands that run them.
        tests = self.readme.split("\n## Tests\n")[1].split("\n## ")[0]
        self.assertIn("    node --test tests/test_*.mjs\n    python3 -m unittest discover -s tests\n", tests)
        for path in strategy_tests():
            self.assertIn(f"`{path.name}`" if path.name.startswith("test_") else f"`tests/{path.name}`", tests, path.name)
        self.assertIn("`tests/strategy_harness.mjs` stands in for the Workflow tool for `strategy-pipeline.js`", self.section)
        self.assertIn("`tests/test_strategy_judge.mjs` pins those rules.", self.section)
        # The eval command names a case this suite has, and grants the workflow.
        command = re.search(r"\n    claude plugin eval \.claude/skills/private-income-strategy --case (\S+) \\\n      (--scaffold --ablation none --allow-tools [^\n]+)\n", self.section)
        self.assertTrue(command, "the command to run one case")
        self.assertIn(command.group(1), cases)
        self.assertEqual(command.group(2), "--scaffold --ablation none --allow-tools Bash Write Edit WebSearch WebFetch Workflow")
        # The first eval command of the file is still the other skill's.
        self.assertLess(self.readme.index("claude plugin eval .claude/skills/new-software-idea"), self.readme.index("claude plugin eval .claude/skills/private-income-strategy"))
        # Where the briefs go, what else has to be copied, and what has not been run.
        for said in ("copy `.claude/skills/private-income-strategy` into `~/.claude/skills/` and `.claude/agents/strategy-researcher.md` into `~/.claude/agents/`",
                     "Briefs and the ledger are written to `strategies/` in the project you run it from. Keep that project private",
                     "`strategies/operator.md`", "**Not yet verified.**", "Nothing has been run live", "`/start-product`",
                     "It is not investment, legal, or tax advice"):
            self.assertIn(said, self.section)
        # What was checked and how is said as it was: by scripted agents, and with no live run of the workflow.
        self.assertIn("An adversarial review of the skill was run the same way, with scripted agents only: reviewers read the workflow, the scripts, and the documents and "
                      "probed the workflow with scripted answers, and none of them ran the workflow or an eval case live. Nothing has been run live:",
                      self.section.split("**Not yet verified.**")[1].split("\n")[0])
        self.assertIn("Keep that project private: a brief holds the operator's capital, where they live, their venues, and the edge.", self.skill)
        self.assertIn(self.saver.KEEP_PRIVATE.split(": ", 1)[1], self.skill)
        self.assertIn(self.saver.KEEP_PRIVATE.split(": ", 1)[1], self.section)

    def test_the_defaults_are_the_same_wherever_they_are_given(self):
        capital, floor, hours = (int(re.search(r"const " + name + r" = A\.(\w+) == null \? (\d+) : A\.\1\n", self.pipeline).group(2)) for name in ("CAPITAL", "FLOOR", "HOURS"))
        self.assertEqual((capital, floor, hours), (25000, 50, 3))
        # The index is built for a run with these inputs when it is given none.
        self.assertEqual((self.index.FLOOR, self.index.CAPITAL, self.index.HOURS), (floor, capital, hours))
        self.assertIn("FLOOR, CAPITAL, HOURS = 50, 25000, 3", self.sources["ledger_index"])
        # SKILL.md: the launch block, the optional args, and the two places the defaults are told to a reader.
        block = self.skill.split("Workflow({")[1].split("})")[0]
        self.assertIn(f"capitalLimit: <dollars of the operator's own money free for a new strategy; {capital} when defaulted>", block)
        self.assertIn(f"floorMonthly: <dollars a month over the hurdle; {floor} when defaulted>", block)
        self.assertIn(f"hoursWeekly: <hours a week once it is built; {hours} when defaulted>", block)
        self.assertIn(f"the script uses the default operator, {capital}, {floor}, and {hours}", self.skill)
        said = f"{capital:,}"
        self.assertIn(f"up to about {said} dollars of their own money, none borrowed; about three hours a week once built; a floor of about {floor} dollars a month over the hurdle", self.skill)
        self.assertIn(f"up to {said} dollars of their own money, none borrowed; about three hours a week once it is built; and a floor of {floor} dollars a month over the hurdle", self.skill)
        self.assertIn("weekly hours (default about three)", self.skill)
        self.assertEqual(hours, 3)
        # The default operator, word for word, where the workflow defaults it and where the skill says what the default is.
        operator = between(self.pipeline, "|| 'defaulted: ", "'\n")
        self.assertIn(operator, self.skill.split("**Not fixed**")[1].split("\n")[0])
        self.assertIn(operator, self.skill.split("## 1. Frame the run")[1])
        # The README gives the same three.
        self.assertIn(f"by default about {floor} dollars a month on up to about {said} dollars of the operator's own money, with about three hours a week of a person", self.section)
        # The floor as a share of the default capital, where the documents work it out.
        share = round(floor * 12 / capital * 100, 1)
        for doc in (self.skill, self.stages):
            self.assertIn(f"about {floor} dollars a month over the hurdle", doc)
            self.assertIn(f"about {share} percentage points a year on the default capital", doc)

    def test_the_budget_numbers_in_the_skill_are_the_workflow_s(self):
        constants = {name: int(value) for name, value in re.findall(r"const (SCAN_SEARCHES|VET_SEARCHES|RED_SEARCHES|FINAL_SEARCHES) = (\d+)", self.pipeline)}
        self.assertEqual(set(constants), {"SCAN_SEARCHES", "VET_SEARCHES", "RED_SEARCHES", "FINAL_SEARCHES"})
        budget = int(re.search(r"const BUDGET = Number\(A\.searchBudget\) \|\| (\d+)\n", self.pipeline).group(1))
        per_round, quick = re.search(r"const PER_ROUND = Number\(A\.perRound\) \|\| \(QUICK \? (\d+) : (\d+)\)", self.pipeline).groups()[::-1]
        rounds = int(re.search(r"\(Number\(A\.maxRounds\) \|\| (\d+)\)", self.pipeline).group(1))
        finalists = int(re.search(r"\(Number\(A\.maxFinalists\) \|\| (\d+)\)", self.pipeline).group(1))
        self.assertEqual((budget, int(per_round), int(quick), rounds, finalists), (250, 8, 2, 3, 4))
        round_cost = int(per_round) * constants["SCAN_SEARCHES"] + finalists * constants["VET_SEARCHES"]
        after_vetting = constants["RED_SEARCHES"] + constants["FINAL_SEARCHES"]
        to_start = int(per_round) * constants["SCAN_SEARCHES"] + constants["VET_SEARCHES"] + after_vetting
        revet = constants["VET_SEARCHES"] + after_vetting
        self.assertIn(f"A round of eight scans and four vets costs about {round_cost} searches, and each finalist that passes vetting costs about {after_vetting} more", self.skill)
        self.assertIn(f"plus one finalist all the way through (about {to_start} searches)", self.skill)
        self.assertIn(f"The default budget is {budget} searches for the run", self.skill)
        self.assertIn(f"`searchBudget` (default {budget})", self.skill)
        self.assertIn(f"`maxRounds` (default {rounds};", self.skill)
        self.assertIn(f"`maxFinalists` (default {finalists} a round)", self.skill)
        self.assertIn(f"`perRound` (default {per_round} territories a round, or {quick} when quick)", self.skill)
        self.assertIn(f"would finish the job for about {revet} searches", self.skill)
        table = between(self.skill, "| Stage | Searches |\n|---|---|\n", "\n\n")
        self.assertEqual(re.findall(r"(?:about|at most) (\d+) per", table), [str(constants[name]) for name in ("SCAN_SEARCHES", "VET_SEARCHES", "RED_SEARCHES", "FINAL_SEARCHES")])
        self.assertIn(f"A vetting slot has about {'seven' if constants['VET_SEARCHES'] == 7 else constants['VET_SEARCHES']} searches.", self.stages)
        self.assertIn(f"You have about {constants['RED_SEARCHES']} web searches", self.vetting.split("## 9.")[1])
        # An inline run's draw and its searches: four scans, two vets, and one finalist taken through.
        inline = 4 * constants["SCAN_SEARCHES"] + 2 * constants["VET_SEARCHES"] + constants["RED_SEARCHES"]
        self.assertEqual(self.skill.count(f"about {inline} searches"), 3)
        # The README gives the same budget for this skill, in its own section and in its own words: the other skill's
        # test looks for that skill's sentences anywhere in the file, and these must not answer for them.
        self.assertIn(f"Eight scans and four vets take about {round_cost} searches and each finalist that reaches the red team takes about {after_vetting} more, "
                      f"so a budget that defaults to {budget} searches usually allows three full rounds.", self.section)
        self.assertIn("up to three rounds of eight scans and four vets", self.section)
        self.assertNotRegex(self.section, r"cost about \d+ searches|costs about \d+ more|default budget of \d+ searches")
        # Three full rounds fit the default budget when one finalist a round reaches the red team.
        self.assertLessEqual(rounds * (round_cost + after_vetting), budget)
        # The draw covers every round of a launch at its default size, and a quick one at its own.
        self.assertIn(f"draw_seeds.py --n {rounds * int(per_round)} --avoid-file", self.skill)
        self.assertEqual(rounds * int(per_round), 24)
        self.assertIn('parser.add_argument("--n", type=int, default=24,', self.sources["draw_seeds"])
        self.assertIn(f"Draw {rounds * int(quick)} (three rounds of two) only for a quick run", self.skill)

    def test_the_draw_is_what_the_skill_says_it_is(self):
        families = [family for pool in self.seeds.POOLS.values() for family in pool]
        count = len(families)
        self.assertEqual(len(set(families)), count)
        self.assertIn(count, IN_WORDS, "a count of families this test has no word for")
        words = IN_WORDS[count]
        # The count the skill gives, the option that prints every family once, and the script's own account of itself.
        self.assertIn(f"The pools are small on purpose, about {words} families in all", self.skill)
        self.assertIn(f"`draw_seeds.py --n {count} --assets --labor` prints every family once", self.skill)
        self.assertIn(f"The pools are small on purpose, about {words} families in all.", self.seeds.__doc__)
        self.assertIn(f"With about {words} families and two dozen territories a launch", self.seeds.draw_families.__doc__)
        for text in (self.skill, self.seeds.__doc__, self.seeds.draw_families.__doc__):
            self.assertEqual(re.findall(r"about (\w+(?:-\w+)?) families", text), [words])
        # The three pools, their weights in a mixed draw, and the families that pay for a person's work.
        self.assertEqual(list(self.seeds.POOLS), ["markets", "programs", "assets"])
        self.assertEqual((self.seeds.POOL_WEIGHTS, self.seeds.ASSETS_WEIGHT), ({"markets": 6, "programs": 3, "assets": 0}, 3))
        self.assertIn("By default the draw mixes two of them, six market families to three program families", self.skill)
        self.assertIn("add `--assets`, which gives that pool three slots to the markets' six", self.skill)
        self.assertIn("Add `--pool markets|programs|assets`", self.skill)
        self.assertIn('choices=["all", *POOLS]', self.sources["draw_seeds"])
        self.assertEqual(len(self.seeds.LABOR), 3)
        self.assertIn("(bug and audit bounties, data science competitions, issue bounties) are drawn only with `--labor`", self.skill)
        # A family the skill or the template gives as an example is one the draw holds.
        for family in re.findall(r'\("([a-z][a-z ,-]+)"(?:, "([a-z][a-z ,-]+)")?\)', self.skill.split("A **family** is a class of venue")[1].split("\n")[0])[0]:
            self.assertIn(family, families)
        self.assertIn('--family "regulated event-contract exchanges"', self.seeds.__doc__)
        self.assertIn("regulated event-contract exchanges", families)
        # A Family cell's limits, as the template and step 3 give them and as the draw enforces them.
        self.assertEqual((self.seeds.FAMILY_MAX, self.seeds.FAMILY_BANNED), (60, ";|:"))
        self.assertIn("at most 60 characters, with no semicolon, pipe, or colon", self.skill)
        self.assertIn("at most 60 characters, with no `;`, `|`, or `:`", self.template)
        self.assertTrue(all(len(family) <= self.seeds.FAMILY_MAX and not set(family) & set(self.seeds.FAMILY_BANNED) for family in families))
        # The territory the draw prints is what the workflow reads from each one.
        for key in ("family", "mechanism", "shift", "explored"):
            self.assertIn(f'"{key}"', self.sources["draw_seeds"])
        self.assertIn('comes back marked `"explored": true`', self.skill)
        # The family's pool goes with it. The workflow shows it to the scan on a line of its own, and the stage the
        # scan reads says what each pool pays.
        pools = list(self.seeds.POOLS)
        self.assertIn('{"family": family, "pool": pool, "mechanism": mechanism, "shift": shift, ', self.sources["draw_seeds"])
        self.assertIn("const territoryText = t => [`- Family: ${t.family}`, [" + ", ".join(f"'{pool}'" for pool in pools) + "].includes(t.pool) && `- Pool: ${t.pool}`, "
                      "`- Mechanism: ${t.mechanism}`, `- Shift: ${t.shift}`,", self.pipeline)
        self.assertIn(f"The family's pool says what kind of payout to expect, and the territory names it on its Pool line: {', '.join(pools[:-1])}, or {pools[-1]}.",
                      self.stages.split("## Scan for real payouts")[1].split("\n## ")[0])

    def test_every_tarpit_word_the_draw_checks_its_pools_against_is_on_the_tarpits_list(self):
        # The draw refuses a family that names a tarpit, by a list of words. The words are short forms of the lines of
        # the two Tarpits lists, so each one is found, as written, in a line of those lists: a word the lists don't
        # hold guards nothing the stages call a tarpit.
        tarpits = self.stages.split("\n## Tarpits\n")[1]
        loses = between(tarpits, "**Loses money.**", "\n\nEach line names")
        lines = tarpits.split("**Hard lines, never proposed.**")[1]
        bullets = re.findall(r"(?m)^- (.+)$", loses) + re.findall(r"(?m)^- (.+)$", lines)
        self.assertEqual((len(re.findall(r"(?m)^- ", loses)), len(re.findall(r"(?m)^- ", lines))), (16, 5))
        words = self.seeds.TARPIT_WORDS
        self.assertEqual(len(words), len(set(words)))
        self.assertEqual(len(words), 16)
        for word in words:
            self.assertEqual(word, word.lower())
            self.assertTrue(any(word in bullet.lower() for bullet in bullets), f'no line of the Tarpits lists in stages.md holds "{word}"')
        # Each line of the second list names the hard line it crosses, by a name the judge knows.
        for bullet in re.findall(r"(?m)^- (.+)$", lines):
            named = ticked(bullet)
            self.assertTrue(named, bullet)
            for name in named:
                self.assertIn(name, js_list(self.judge, "HARD_LINES")[1:-1], bullet)
        # No family names a tarpit, and the stages say that the script checks it.
        for pool in self.seeds.POOLS.values():
            for family in pool:
                self.assertEqual([word for word in words if word in family.lower()], [], family)
        self.assertIn("no family in `draw_seeds.py` names one, and the script checks its pools against a list of tarpit words whenever it loads", tarpits)
        self.assertIn("assert not _tarpits", self.sources["draw_seeds"])
        self.assertIn("(see Tarpits in `references/stages.md`)", self.skill)
        self.assertIn("the two lists of tarpits are in `references/stages.md`", self.skill)
        self.assertIn("`killed: tarpit` (the Tarpits list in `references/stages.md`)", self.skill)
        # What SKILL.md says a model converges on are lines of that list, each by the mechanism the list names: the
        # arbitrage on it is the triangular kind inside one exchange, and no line of it is arbitrage between exchanges.
        converges = next(line for line in self.skill.split("\n") if line.startswith("Asked for a way to earn with software, a model converges"))
        self.assertIn("a bot that trades chart indicators, triangular arbitrage on a crypto exchange, a grid bot, options sold for \"income\" (see Tarpits in "
                      "`references/stages.md`)", converges)
        self.assertNotIn("arbitrage between crypto exchanges", self.skill)
        self.assertIn("- single-exchange triangular arbitrage at retail fees:", loses)
        self.assertIn("On a crypto exchange, what the venue itself pays or charges under published terms is the family, and a triangular gap, borrowed carry, or a yield "
                      "nobody can trace to a payer is the tarpit.", tarpits)
        self.assertEqual([bullet for bullet in bullets if "arbitrage" in bullet and "between" in bullet], [])


@unittest.skipUnless((STRATEGIES / "LEDGER.md").exists(), "no project ledger")
class ProjectStrategies(unittest.TestCase):
    """The repository's own briefs and ledger, when it has them, as the pipeline that builds a strategy would read them."""

    @classmethod
    def setUpClass(cls):
        cls.checker = load("check_brief")
        cls.index = load("ledger_index")
        cls.ledger = (STRATEGIES / "LEDGER.md").read_text(encoding="utf-8")
        cls.briefs = sorted(path for path in STRATEGIES.glob("*.md") if cls.checker.BRIEF_NAME.match(path.name))

    def test_the_ledger_has_the_header_and_only_rows_the_scripts_read_cleanly(self):
        self.assertTrue(self.ledger.startswith(load("save_run").LEDGER_HEADER), "the ledger opens with the template's header")
        warnings = []
        rows = list(self.index.parse_rows(self.ledger, warnings))
        self.assertTrue(rows, "a ledger holds at least one row")
        self.assertEqual(warnings, [])

    def test_every_file_beside_the_ledger_is_a_brief_or_one_of_the_files_that_belong_there(self):
        for path in STRATEGIES.glob("*.md"):
            self.assertTrue(self.checker.BRIEF_NAME.match(path.name) or self.checker.NOT_A_BRIEF.match(path.name), path.name)

    def test_every_brief_has_what_is_read_from_it(self):
        for path in self.briefs:
            with self.subTest(brief=path.name):
                head = self.checker.header(path.read_text(encoding="utf-8"))
                self.assertTrue(head and head[0].startswith("# "), "a title")
                self.assertTrue(self.checker.working_name(head[0]), "a working name before the first ':' or ' ('")
                found = self.checker.fields(head)
                for field in self.checker.ALWAYS:
                    self.assertIn(field, found, f"the header field the build is decided or kept private by: {field}")

    def test_every_brief_has_its_ledger_rows_and_a_passed_one_is_the_newest_selected_row(self):
        for path in self.briefs:
            with self.subTest(brief=path.name):
                head = self.checker.header(path.read_text(encoding="utf-8"))
                name = self.checker.working_name(head[0])
                rows = self.checker.ledger_rows(self.ledger, name)
                self.assertTrue(rows, f"the ledger has no row for {name}")
                if self.checker.reads_as(self.checker.fields(head).get("Verdict")) == "passed":
                    self.assertEqual(self.checker.status_of(rows[-1]), "selected")
                    self.assertEqual(self.checker.brief_linked(rows[-1]), path.name)

    def test_the_checker_finds_no_problem_in_any_brief(self):
        for path in self.briefs:
            with self.subTest(brief=path.name):
                _, problems, _ = self.checker.check(path.read_text(encoding="utf-8"), self.ledger, header_only=True, file_name=path.name)
                self.assertEqual(problems, [])

    def test_every_brief_the_ledger_links_exists_and_every_brief_is_linked(self):
        linked = {self.checker.brief_linked(line) for line in self.ledger.splitlines()} - {None}
        for name in linked:
            self.assertTrue((STRATEGIES / name).exists(), f"the ledger links {name}, which isn't in strategies/")
        for path in self.briefs:
            self.assertIn(path.name, linked, f"{path.name} is linked from no ledger row")


if __name__ == "__main__":
    unittest.main()
