"""The skill's documents and code name each other's parts; these tests check that the names still resolve.

    python3 -m unittest discover -s tests -v
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude" / "skills" / "new-software-idea"


def read(*parts):
    return SKILL.joinpath(*parts).read_text(encoding="utf-8")


def js_list(source, name):
    """The quoted strings in `const NAME = [...]`."""
    body = re.search(r"const " + name + r" = \[(.*?)\]\n", source, re.S).group(1)
    return re.findall(r"'((?:[^'\\]|\\.)*)'", body)


class Documents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skill = read("SKILL.md")
        cls.stages = read("references", "stages.md")
        cls.vetting = read("references", "vetting.md")
        cls.template = read("references", "brief-template.md")
        cls.pipeline = read("workflows", "idea-pipeline.js")
        cls.index = read("scripts", "ledger_index.py")

    def test_the_description_fits_the_limit_and_covers_both_requests(self):
        description = re.search(r"^description: (.*)$", self.skill, re.M).group(1)
        self.assertLessEqual(len(description), 1024)
        self.assertIn("asks what they should build", description)
        self.assertIn("vet, check, or red-team a software idea of their own", description)

    def test_the_skill_file_survives_being_loaded_with_arguments(self):
        # When the skill is invoked with a request, the loader replaces "$<number>" in SKILL.md with that numbered
        # word of the request: "$20-50 a month" reached the model as "is-50 a month". Amounts are written in words.
        self.assertEqual(re.findall(r".{0,30}\$\d.{0,10}", self.skill), [])
        self.assertNotIn("$ARGUMENTS", self.skill)

    def test_a_single_idea_is_sent_through_the_workflow_and_the_ledger_is_append_only(self):
        how = self.skill.split("## How a run works")[1].split("\n## 1.")[0]
        self.assertIn("A single idea goes through the same workflow.", how)
        self.assertIn("`userIdea`", how)
        self.assertIn("Rows already in the ledger are never edited or removed", how)

    def test_the_skill_says_its_own_invocation_is_the_opt_in_the_workflow_tool_asks_for(self):
        # The Workflow tool tells a model to call it only when the person opted in. A real run read that, ran the
        # stages itself on fifteen searches with no red team, and told the person "the multi-agent workflow, which
        # you hadn't asked for". A skill whose instructions say to call the tool is one of the opt-ins the tool lists.
        how = self.skill.split("## How a run works")[1].split("\n## 1.")[0]
        self.assertIn("Launch the workflow without waiting to be asked for it by name.", how)
        self.assertIn("a skill whose instructions say to call it is one of the opt-ins the tool itself lists", how)
        # In most sessions the person never types the skill's name: the model loads it for a request it covers.
        self.assertIn("That holds whether the person typed this skill's name or you loaded it because they asked for an idea", how)
        self.assertIn("Only if the Workflow tool isn't available in this session, or the person says not to use it, run the stages", how)
        self.assertLess(how.index("Launch the workflow without waiting"), how.index("Only if the Workflow tool isn't available"))

    def test_the_skill_cuts_a_run_only_as_far_as_something_requires(self):
        # "Do the same when the session states a time limit shorter than a full launch", beside "a launch takes from
        # ten minutes to an hour and a half", had every run with an hour cut itself to one round, some to one finalist.
        step = self.skill.split("## 3. Launch the workflow")[1].split("\n## 4.")[0]
        self.assertNotIn("time limit shorter than a full launch", step)
        sizing = step.split("Size the launch by the first of these that applies")[1].split("\n\nThe workflow runs in the background")[0]
        rules = re.findall(r"^(\d)\. (.*)$", sizing, re.M)
        self.assertEqual([n for n, _ in rules], ["1", "2", "3", "4"], "one ordered list, so two rules can't both claim a session")
        small, cannot_wait, limit, otherwise = (text for _, text in rules)
        # The smallest launch is the size a round had before it was widened: four territories, one finalist.
        self.assertIn("guideline is small, or the person asks for a cheap run: pass `maxRounds: 1`, `maxFinalists: 1`, and `perRound: 4`", small)
        self.assertIn("shell can't wait", cannot_wait)
        # A stated limit is fitted by how fast the agents run.
        self.assertIn("cut only what the limit needs", limit)
        self.assertIn("counted from the session's start", limit)
        self.assertIn("With an hour, that is no cut on a mid-size model, two rounds when you can't tell, and one round on the largest, "
                      "the last two narrowed where the agents queue.", limit)
        minutes = {"mid": 5, "unknown": 20, "largest": 30}
        self.assertIn("about five minutes with the agents on a mid-size model and half an hour or more on the largest", limit)
        self.assertIn("if you can't place your model, allow twenty", limit)
        self.assertIn("keep ten minutes of it", limit)
        self.assertIn("Those times were measured on rounds of four territories and two finalists.", limit)
        rounds = lambda per_round: {k: max(1, min(3, (60 - 10) // v)) for k, v in per_round.items()}
        self.assertEqual(rounds(minutes), {"mid": 3, "unknown": 2, "largest": 1})
        # A round's eight scans run together only where the Workflow tool has eight slots: it runs min(16, CPUs - 2)
        # agents at once. Where they queue, a round at the default width takes about twice as long. Only a mid-size
        # model still fits three such rounds in an hour, so the others narrow the round to the size that was timed
        # before they cut rounds, and the hour then holds what it held before the round was widened.
        self.assertIn("sixteen agents at a time at most, and two fewer than the machine's CPUs where that is less", limit)
        self.assertIn("with fewer than ten CPUs a round's eight scans queue", limit)
        self.assertIn("narrow the round before you cut rounds: pass `perRound: 4` and `maxFinalists: 2`, and count the rounds at the measured times", limit)
        queued = rounds({k: 2 * v for k, v in minutes.items()})
        self.assertEqual(queued, {"mid": 3, "unknown": 1, "largest": 1})
        self.assertEqual([k for k in minutes if queued[k] < 3], ["unknown", "largest"], "the two the hour narrows")
        self.assertIn("never fewer than one", limit)
        # Anything else is the default: a guideline that isn't small doesn't cut, and the skill says what the caps do.
        self.assertIn("Otherwise pass none of the three.", otherwise)
        self.assertIn("a guideline that isn't small", otherwise)
        self.assertIn("is not a reason to cut rounds or finalists, or to narrow a round", otherwise)
        self.assertIn("`maxFinalists` caps the finalists vetted in each round and `perRound` the territories scanned in it", otherwise)
        self.assertIn("(Number(A.maxFinalists) || 4)", self.pipeline)
        self.assertIn("Number(A.perRound) || (QUICK ? 2 : 8)", self.pipeline)
        self.assertEqual(step.count("`maxRounds: 1`, `maxFinalists: 1`, and `perRound: 4`"), 1, "said once, in the list")

    def test_six_territories_are_drawn_only_for_a_quick_run_the_person_asked_for(self):
        # A run with an hour drew six territories and launched at the default size: a cut nobody asked for, made
        # where no sizing rule looks.
        step = self.skill.split("## 2. Draw territories")[1].split("\n## 3.")[0]
        self.assertIn("draw_seeds.py --n 24", step)
        self.assertIn("Draw 6 (three rounds of two) only for a quick run, which is run only when the person asks for one", step)
        self.assertIn("otherwise draw 24", step)

    def test_the_draw_covers_every_round_of_a_launch_at_its_default_size(self):
        per_round = int(re.search(r"Number\(A\.perRound\) \|\| \(QUICK \? 2 : (\d+)\)", self.pipeline).group(1))
        rounds = int(re.search(r"\(Number\(A\.maxRounds\) \|\| (\d+)\)", self.pipeline).group(1))
        drawn = int(re.search(r"draw_seeds\.py --n (\d+)", self.skill).group(1))
        self.assertEqual(drawn, per_round * rounds, "a launch that scans every round should not run out of territories")
        self.assertIn("The workflow takes the next eight territories each round it scans", self.skill)
        self.assertIn("`perRound` (default 8 territories a round, or 2 when quick)", self.skill)
        self.assertIn("`maxFinalists` (default 4 a round)", self.skill)
        self.assertIn("draw enough fresh territories to make twenty-four", self.skill)
        # The Workflow tool runs at most sixteen agents at once, so a round's scans and its vets each fit in one wave.
        self.assertLessEqual(per_round, 16)

    def test_domains_explored_only_under_the_data_rule_are_drawn_again(self):
        # From 2026-11-25 to 2026-11-28 a candidate had to be a dataset a fork couldn't collect again, so the domains
        # explored only then were never searched for a problem people pay to solve. The draw is told so by the tag
        # those rows carry, and the ledger's notes say which rule a row was judged under.
        step = self.skill.split("## 2. Draw territories")[1].split("\n## 3.")[0]
        self.assertIn('--revisit-tag "data product;" --json', step)
        self.assertIn("`--revisit-tag` as in step 2", self.skill)
        draw = read("scripts", "draw_seeds.py")
        self.assertIn('"--revisit-tag"', draw)
        self.assertIn('"--copy-rule"', draw)
        self.assertIn('A row tagged "data product;" was judged under data is the product', self.template)
        self.assertIn('A row tagged "free for most;" was judged before 2026-11-25', self.template)

    def test_the_ledger_is_read_once_a_round_by_the_ledger_check_and_not_by_every_agent(self):
        # At 611 ideas the index ran to about 51,000 tokens, and every scan and vet agent read all of it before its own
        # work: twelve times a round, growing with every run. The index script now also writes the index as parts one
        # Read long, and a ledger check gives each part to one agent. The names the three files use have to agree.
        step = self.skill.split("## 1. Frame the run")[1].split("\n## 2.")[0]
        self.assertIn("the index's path as `ledgerIndexPath`, and the number of parts as `ledgerIndexParts`", step)
        self.assertIn("pass it as `ledgerIndexPath` without `ledgerIndexParts`: one agent of the check then reads the whole index", step)
        self.assertIn("launch without `ledgerIndexPath`: the check then pages through the ledger itself", step)
        self.assertIn("Read the index yourself only when you run the stages inline, and then all of it", step)
        self.assertNotIn("each of its agents that proposes or judges a candidate reads all of it", self.skill)
        self.assertIn('Pass the workflow ledgerIndexPath: \\"{out.resolve()}\\" and ledgerIndexParts: {len(parts)}', self.index)
        known = js_list(self.pipeline, "KNOWN_ARGS")
        for arg in ("ledgerIndexPath", "ledgerIndexParts"):
            self.assertIn(arg, known)
            self.assertIn(f"        {arg}: ", self.skill.split("Workflow({")[1].split("})")[0])
        # The last line of a part is the one its reader is told to reach.
        self.assertIn('end = f"END OF PART {number} of {len(parts)}: {ideas} ideas"', self.index)
        self.assertIn('It ends with a line that starts "END OF PART ${i + 1}"', self.pipeline)
        # Only two prompts send an agent through the whole index: the check's, where the script wrote no parts, and
        # the vetter's, where the check didn't finish. No scan does.
        self.assertEqual(self.pipeline.count('"END OF INDEX"'), 2)
        scan = self.pipeline.split("const LEDGER_LINES = {")[1].split("  vet: [")[0]
        self.assertIn("Don't read all of it", scan)
        self.assertNotIn("END OF INDEX", scan)
        # The stage is named where a run is described, where the stages are, and where the workflow shows its phases.
        how = self.skill.split("## How a run works")[1].split("\n## 1.")[0]
        self.assertIn("2. **Ledger check:**", how)
        self.assertIn("**Ledger check.**", self.stages.split("## Quick screen")[1].split("\n## ")[0])
        self.assertIn("{ title: 'Ledger check',", self.pipeline)
        self.assertIn("phase: 'Ledger check'", self.pipeline)
        # What it drops comes back to the conversation, which tells the person.
        self.assertIn("  ledgerRepeats: repeats,", self.pipeline)
        result = self.skill.split("## 4. Write the brief and update the ledger")[1].split("\n## 5.")[0]
        self.assertIn("`ledgerRepeats` (survivors dropped because they repeat an idea the ledger already holds", result)
        self.assertIn("each named with the idea it was matched to (`ledgerRepeats`)", self.skill.split("## 5. Reply")[1].split("\n## ")[0])
        # The agent type's description names the stage, and the judging model covers it.
        agent = (ROOT / ".claude" / "agents" / "idea-researcher.md").read_text(encoding="utf-8")
        self.assertIn("(scan, ledger check, vet, red team, finalize, second review)", agent)
        self.assertIn('`judgeModel: "<model>"` for the ledger check, vet, red team, finalize, and second review agents', self.skill)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("a ledger check gives each part to one small agent", readme)

    def test_one_run_at_a_time_is_a_requirement_with_a_check_and_two_guards_behind_it(self):
        # Runs started together from one ledger vetted the same carried-over survivors, and the verdict that stood was
        # whichever merged last. The skill says how to keep runs apart, and what catches the ones that weren't.
        rule = self.skill.split("**One run at a time.**")[1].split("\n## ")[0]
        self.assertIn("This is a requirement.", rule)
        self.assertIn("ideas/.run-lock", rule)
        self.assertIn("Never commit it.", rule)
        self.assertIn("ideas/.run-lock", (ROOT / ".gitignore").read_text(encoding="utf-8"))
        self.assertIn("git fetch origin", rule)
        self.assertIn("grep -cvxFf <(git show origin/main:ideas/LEDGER.md)", rule)
        self.assertIn("If either check finds another run, don't launch.", rule)
        self.assertIn("A one-shot or scheduled session ends there", rule)
        # The two guards it names are the ones the code has.
        self.assertIn("re-reads the ledger just before a carried-over survivor takes a vetting slot", rule)
        self.assertIn("foundBy: 'ledger re-read'", self.pipeline)
        self.assertIn('One found by the "ledger re-read" is a carried-over survivor', self.skill)
        self.assertIn("`Name (re-vet <date>): ...`", rule)
        saver = read("scripts", "save_run.py")
        self.assertIn('"--also-ledger"', saver)
        step = self.skill.split("## 4. Write the brief")[1].split("\n## ")[0]
        self.assertIn("--also-ledger <file>", step)
        self.assertIn("WARNING: <Name> was vetted by another run as well", step)
        self.assertIn('f"WARNING: {line}"', saver)
        self.assertIn("was vetted by another run as well", saver)
        self.assertIn("Keep `ideas/.run-lock` while the launches go on", self.skill)

    def test_the_skill_gives_one_figure_for_how_long_a_run_takes(self):
        # Step 1 had the model promise "several minutes" for a run step 3 said could take an hour and a half.
        self.assertNotIn("It takes several minutes", self.skill)
        self.assertNotIn("a couple of hours", self.skill)
        self.assertEqual(self.skill.count("from ten minutes to a few hours"), 2)

    def test_saving_by_hand_writes_the_brief_the_ledger_links_before_any_other_copy(self):
        # A run asked for a second copy of the brief wrote that one, then the ledger, and left the row linking a
        # file it said it "did not create".
        step = self.skill.split("## 4. Write the brief and update the ledger")[1].split("\n## 5.")[0]
        self.assertIn("before any other copy of the brief the session asks for, since a ledger row must never link a brief that isn't there", step)
        self.assertLess(step.index("write exactly that text to `ideas/<date>-<slug>.md`"), step.index("(2) append the lines of `ledgerMarkdown`"))

    def test_every_arg_the_skill_names_is_one_the_workflow_takes(self):
        known = set(js_list(self.pipeline, "KNOWN_ARGS"))
        step = self.skill.split("## 3. Launch the workflow")[1].split("\n## 4.")[0]
        block = step.split("Workflow({")[1].split("})")[0]
        for arg in re.findall(r"(?m)^        (\w+):", block):
            self.assertIn(arg, known, arg)
        optional = step.split("Optional args:")[1].split("\n")[0]
        named = set(re.findall(r"`(\w+)(?::[^`]*)?`", optional)) - {"name", "text", "domain", "unvetted"}
        self.assertTrue({"copyRule", "existsRule", "revenueTiming", "carryOver", "agentType", "searchBudget"} <= named, named)
        self.assertLessEqual(named, known, "step 3 names an arg the workflow would ignore")
        # Every arg the script reads is one it lists as known.
        for arg in set(re.findall(r"\bA\.(\w+)", self.pipeline)):
            self.assertIn(arg, known, arg)
        self.assertIn("userIdea: { revetOf:", step, "the launch for a single idea is shown where the launch is described")
        # Every `arg: value` the skill writes in code, anywhere, names an arg the workflow takes: one it doesn't know
        # stops the launch.
        written = {arg for arg in re.findall(r"`(\w+): [^`]*`", self.skill) if re.search(r"[a-z][A-Z]", arg) or arg == "variation"}
        self.assertTrue({"maxRounds", "maxFinalists", "copyRule", "existsRule", "revenueTiming", "ideasWanted", "variation", "agentType"} <= written, written)
        for arg in written:
            self.assertIn(arg, known, f"SKILL.md writes `{arg}: ...`, which the workflow would refuse")
        # The keys the skill gives userIdea are the ones the workflow reads.
        reads = set(re.findall(r"\bu\.(\w+)", self.pipeline)) | set(re.findall(r"A\.userIdea\.(\w+)", self.pipeline))
        for braces in re.findall(r"userIdea: \{([^}]*)\}", self.skill):
            for key in re.findall(r"(\w+)(?=:|,|$)", braces.replace(" ", "")):
                if key in ("revetOf", "name", "text", "domain"):
                    self.assertIn(key, reads, key)
            self.assertLessEqual(set(re.findall(r"(?:^|,)\s*(\w+)\s*(?=:|,|$)", braces)), {"revetOf", "name", "text", "domain"}, braces)

    def test_the_wait_the_skill_names_is_one_a_shell_tool_lets_finish(self):
        step = self.skill.split("## 3. Launch the workflow")[1].split("\n## 4.")[0]
        wait = re.search(r"`timeout (\d+) tail -f /dev/null \|\| true`", step)
        self.assertTrue(wait, "the wait is named, and exits cleanly")
        self.assertLess(int(wait.group(1)), 120, "a shell command is moved to the background after two minutes")
        self.assertNotRegex(self.skill, r"`sleep \d+`[^.]*again and again")
        # The check that the shell can wait comes before the launch, and the resume instruction is for every session.
        self.assertLess(step.index("check that the shell can wait"), step.index("Workflow({"))
        self.assertLess(step.index("resumeFromRunId"), step.index("Keeping a turn open (a one-shot session):"))

    def test_the_workflow_is_not_named_like_the_skill(self):
        # Loaded as a plugin, a workflow whose meta.name is the skill's name is listed as "<plugin>:<name>" just as
        # the skill is, and the Skill tool then starts the workflow: in three live eval runs the model never saw SKILL.md.
        skill_name = re.search(r"^name: (.+)$", self.skill, re.M).group(1).strip()
        self.assertTrue(self.pipeline.startswith("export const meta = {\n"), "a workflow script begins with its meta block")
        workflow_name = re.search(r"^  name: '([^']+)',$", self.pipeline, re.M).group(1)
        self.assertNotEqual(workflow_name, skill_name)

    def test_the_pipeline_s_fixed_sentences_are_the_checker_s(self):
        checker = read("scripts", "check_brief.py")
        for sentence in re.findall(r'^(?:BINDING|NOT_BINDING) = "([^"]+)"', checker, re.M):
            self.assertIn(sentence, self.pipeline)
            self.assertIn(sentence, self.template)

    def test_the_line_agents_are_told_to_read_up_to_exists(self):
        self.assertIn('line that starts "Paths below are relative"', self.pipeline)
        self.assertRegex(self.skill, r"(?m)^Paths below are relative")
        top = self.skill.split("\nPaths below are relative")[0]
        for part in ("Hands-off revenue.", "Open source.", "The fork risk is stated.", "An idea is done when it is:", "**Three outcomes.**", "**Legal concerns.**"):
            self.assertIn(part, top, "the part of SKILL.md every agent reads has to hold this")
        # The third constraint asks for an honest account of what a fork would take. It is scored, and it kills nothing.
        self.assertIn("It doesn't kill an idea.", top)
        self.assertIn("Money may come from a hosted plan (the software run for the customer), from data the product holds, or from both", top)
        # The rule that made the fork test a gate is an opt-in, and the skill says what it did while it was the default.
        self.assertIn("**Data is the product (opt-in).**", top)
        self.assertIn("131 were deep-vetted and none passed", top)
        self.assertNotIn("The data is the product.**", top)
        self.assertNotIn("Free for most.", top)

    def test_the_stage_sections_the_prompts_name_exist(self):
        headings = re.findall(r"(?m)^## (.+)$", self.stages)
        for name in ("Scan for real signals", "Generate candidates", "Quick screen", "Deep-vet the finalists", "Red-team the winner", "Tarpits"):
            self.assertIn(name, headings)
        for name in ("Scan for real signals", "Generate candidates", "Quick screen", "Deep-vet the finalists", "Tarpits"):
            self.assertIn(f'"{name}"', self.pipeline)
        self.assertIn("references/stages.md", self.pipeline)
        self.assertNotIn("## Tarpits", self.skill, "the stage procedures live in references/stages.md")

    def test_what_the_prompts_tell_agents_to_read_exists(self):
        headings = re.findall(r"(?m)^#{2,3} (.+)$", self.vetting)
        # Every numbered section a prompt sends an agent to, and every part of one it names in quotes.
        sections = set(re.findall(r"section (\d)", self.pipeline))
        self.assertTrue(sections)
        for number in sections:
            self.assertTrue(any(h.startswith(f"{number}. ") for h in headings), f"vetting.md has no section {number}")
        named = set(re.findall(r'"([^"\n]+)" (?:in|at the end of) section \d', self.pipeline)) | set(re.findall(r'section \d, "([^"\n]+)"', self.pipeline))
        self.assertTrue(named)
        for name in named:
            self.assertTrue(any(h == name or h.startswith(name) or h.startswith(f"{name[0]}. {name}") or h.split(". ", 1)[-1].startswith(name) for h in headings), f'vetting.md has no "{name}"')
        self.assertIn("## Who reads the brief next", self.template)
        for doc in (self.pipeline, self.skill, (ROOT / "README.md").read_text(encoding="utf-8")):
            self.assertIn("Who reads the brief next", doc)

    def test_step_4_names_only_what_the_workflow_returns_and_what_the_scripts_accept(self):
        step = self.skill.split("## 4. Write the brief and update the ledger")[1].split("\n## 5.")[0]
        returned = set(re.findall(r"(?m)^  (\w+)[,:]", self.pipeline.split("\nreturn {\n")[-1]))
        self.assertIn("unfinished", returned)
        listed = set(re.findall(r"`(\w+)`", step.split("\n\n")[1]))
        self.assertTrue({"chosen", "runnersUp", "bestRemaining", "ledgerMarkdown", "unvetted", "unfinished", "territoriesUnused", "searchRefused"} <= listed, listed)
        # Fields of one idea in the result, and the argument a relaunch passes `unvetted` back as.
        other = {"brief", "slug", "verdict", "designChanges", "secondReview", "status", "redTeam", "carryOver", "gateFailures"}
        self.assertLessEqual(listed - other, returned, "step 4 names a result field the workflow doesn't return")
        self.assertIn("// carryOver ", self.pipeline)
        # Each option the skill gives a script is one the script has. A line can name two scripts, so the text
        # after each script's name runs to the next one.
        seen = set()
        for line in self.skill.split("\n"):
            parts = re.split(r"scripts/(\w+\.py)", line)
            for script, text in zip(parts[1::2], parts[2::2]):
                source = read("scripts", script)
                for flag in re.findall(r"(--[a-z][a-z-]+)", text):
                    self.assertIn(f'"{flag}"', source, f"{script} has no {flag}")
                    seen.add((script, flag))
        for expected in (("save_run.py", "--project"), ("check_brief.py", "--ledger"), ("check_brief.py", "--others"), ("ledger_index.py", "--out"),
                         ("draw_seeds.py", "--avoid-file"), ("draw_seeds.py", "--revisit-tag")):
            self.assertIn(expected, seen, "the test no longer sees this command in SKILL.md")
        # The save bullet names only fields the workflow returns.
        for field in re.findall(r"`(chosen|runnersUp|bestRemaining|ledgerMarkdown|ledger\w+|unfinished|designChanges|secondReview)(?:\.\w+)?`", step):
            self.assertIn(field, returned | other, field)
        # The verdict openings step 4 explains are the ones the workflow writes and the checker accepts.
        checker = read("scripts", "check_brief.py")
        for opening in ("Not red-teamed", "Not confirmed", "Not chosen", "Did not pass"):
            self.assertIn(f'"{opening}"', step)
            self.assertIn(f"'{opening}'", self.pipeline)
            self.assertIn(f'"{opening}"', checker)
        # The runner-up verdict the workflow writes is the one the promotion instruction takes apart.
        self.assertIn("`Passed with caveats, as the runner-up (${why", self.pipeline)
        self.assertIn('delete ", as the runner-up" from that brief\'s Verdict value together with the reason', step)

    def test_the_budget_numbers_in_the_skill_are_the_workflow_s(self):
        constants = {name: int(value) for name, value in re.findall(r"const (SCAN_SEARCHES|VET_SEARCHES|RED_SEARCHES|FINAL_SEARCHES) = (\d+)", self.pipeline)}
        self.assertEqual(set(constants), {"SCAN_SEARCHES", "VET_SEARCHES", "RED_SEARCHES", "FINAL_SEARCHES"})
        round_cost = 8 * constants["SCAN_SEARCHES"] + 4 * constants["VET_SEARCHES"]
        after_vetting = constants["RED_SEARCHES"] + constants["FINAL_SEARCHES"]
        to_start = 8 * constants["SCAN_SEARCHES"] + constants["VET_SEARCHES"] + after_vetting
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"cost about {round_cost} searches", readme)
        self.assertIn(f"costs about {after_vetting} more", readme)
        self.assertIn("default budget of 250 searches", readme)
        self.assertIn(f"A round of eight scans and four vets costs about {round_cost} searches, and each finalist that passes vetting costs about {after_vetting} more", self.skill)
        self.assertIn(f"plus one finalist all the way through (about {to_start} searches)", self.skill)
        self.assertIn("The default budget is 250 searches for the run", self.skill)
        self.assertIn("`searchBudget` (default 250)", self.skill)
        self.assertIn("const BUDGET = Number(A.searchBudget) || 250", self.pipeline)
        self.assertIn("(Number(A.maxRounds) || 3)", self.pipeline)
        # Three full rounds fit the default budget when one finalist a round reaches the red team.
        self.assertLessEqual(3 * (round_cost + after_vetting), 250)

    def test_the_at_gate_scoring_rule_is_the_same_wherever_it_is_stated(self):
        rule = "An outside-world condition with nothing to link is unmet, and the score falls below its gate."
        for doc in (self.vetting, self.stages, self.pipeline):
            self.assertIn(rule, doc)
            self.assertIn("for a Hands-off 4, the path with its likeliest failure and what resolves it", doc)

    def test_the_playbook_sections_the_prompts_name_exist(self):
        headings = re.findall(r"(?m)^#{2,3} (.+)$", self.vetting)
        for name in ("1. Uniqueness search", "2. Demand evidence", "3. Revenue and acquisition", "4. Hands-off check", "5. The fork risk and the data",
                     "6. Feasibility and legal", "7. Scorecard and gates", "8. Red-team brief for an independent agent",
                     "Direct venue lookups", "Better than an incumbent (the default)", "Long-game ideas", "The fork risk (the default)", "The data",
                     "Data is the product (opt-in)", "Copies help (opt-in)", "Legal concerns", "Killed or unproven"):
            self.assertIn(name, headings)

    def test_the_copy_rule_is_named_the_same_in_the_workflow_the_template_and_the_index(self):
        # The workflow tags every ledger row with the rule it was judged under, and sets the brief's Copy rule line.
        self.assertIn("const RULE_TAGS = `${{ help: 'copies help', data: 'data product', private: 'private source', risk: 'fork risk scored' }[COPY]}; ",
                      self.pipeline)
        self.assertIn('then the copy rule ("fork risk scored;", "data product;", "copies help;", or "private source;")', self.template)
        header = self.template.split("```markdown")[1].split("\n## ")[0]
        self.assertIn("**Copy rule:** <Fork risk scored (default) | Data is the product (asked for) | Copies help (asked for) | Private source (asked for)>",
                      header)
        for value in ("Fork risk scored (default)", "Data is the product (asked for)", "Copies help (asked for)", "Private source (asked for)"):
            self.assertIn(f'set the brief\'s Copy rule line to "{value}"', self.pipeline)
        self.assertIn("`copyRule` (`\"risk\"`, the fork risk is scored, by default; `\"data\"` only when the person asks for data is the product, "
                      "`\"help\"` only when they ask for copies help, or `\"private\"` only when they ask to keep the code closed)", self.skill)
        # The index and the backlog know each rule by the same tag.
        for tag in ('"fork risk scored;"', '"data product;"', '"copies help;"', '"private source;"'):
            self.assertIn(tag, self.index)
        # The header field the template gives the data is the one the workflow tells agents to keep.
        self.assertIn("**Data:** <", header)
        self.assertIn("Open source, Data, Acquisition", self.pipeline)
        self.assertNotIn("Shared asset", header)

    def test_the_fork_risk_is_written_out_and_scored_and_kills_nothing_by_default(self):
        section = self.vetting.split("## 5. The fork risk and the data")[1].split("\n## 6.")[0]
        default = section.split("### The data")[0]
        self.assertIn("It isn't a gate.", default)
        for part in ("**What's free:**", "**What's paid, and who pays:**", "**What a fork would take:**", "**What it wouldn't have:**",
                     "**What the builder does about it:**"):
            self.assertIn(part, default)
        for copy in ("**A fork or host that sells the same thing with ten times your marketing budget.**", "**A self-hosted copy.**",
                     "**An incumbent or platform that builds it in or gives it away**"):
            self.assertIn(copy, default)
        self.assertIn("never write `killed: copyable` under the default rule", default)
        # The brief writes the same account out, under a heading that claims no more than the rule does.
        fork = self.template.split("## What a fork would take")[1].split("Under data is the product (the fork test")[0]
        for line in ("**What a fork would take:**", "**What it wouldn't have:**", "**What the builder does about it:**",
                     "**A fork or host that sells the same thing with ten times the marketing budget:**", "**A self-hosted copy:**",
                     "**An incumbent or platform that builds it in or gives it away:**"):
            self.assertIn(line, fork)
        row = next(line for line in self.vetting.splitlines() if line.startswith("| Copy-safe |"))
        self.assertIn("the three copies are written out", row)
        self.assertIn("a hosted service or data", row)
        # Every stage is told the same thing, and nothing in the workflow can record the kill under this rule.
        self.assertIn("don't use the status \"killed: copyable\", at any stage", self.pipeline)
        self.assertIn("const SCORED = COPY === 'risk' || COPY === 'private'", self.pipeline)
        self.assertIn("const OFFERED = STATUSES.filter(s => !SCORED || s !== 'killed: copyable')", self.pipeline)
        self.assertIn("if (SCORED && x.status === 'killed: copyable') {", self.pipeline)
        self.assertIn("Object.assign(x, { status: x[flag] ? passing : 'not stated', namedOnlyTheFork: true })", self.pipeline)
        # In vetting, an idea whose only objection was the fork has cleared its gates and goes on to its red team.
        self.assertIn("if (flag === 'passesGates' && !x[flag] && !below.length && !found) {", self.pipeline)
        # After the red team as well: a finalizer that names only the fork has named no kill, and nothing permanent is recorded.
        self.assertIn("if (!fin.survives && fin.namedOnlyTheFork && fin.status === 'not stated') {", self.pipeline)
        self.assertIn("It fails no gate and kills nothing, at any stage", default)
        self.assertIn("What a better-funded fork would take is never a reason to kill on the screen under the default rule", self.stages)

    def test_under_data_is_the_product_the_fork_test_concedes_the_code_and_tests_the_data(self):
        section = self.vetting.split("## 5. The fork risk and the data")[1].split("\n## 6.")[0]
        data = section.split("### The data")[1].split("### Data is the product (opt-in)")[0]
        for part in ("**What it holds:**", "**Where it comes from:**", "**How software builds it:**", "**Who else holds it:**",
                     "**What a copy can't collect again:**", "**What it costs to run:**"):
            self.assertIn(part, data)
        # The three marks say how long a fork goes without each part of the data.
        for mark in ("*for good:*", "*for months:*", "*for days:*"):
            self.assertIn(mark, data)
        optin = section.split("### Data is the product (opt-in)")[1].split("### Copies help (opt-in)")[0]
        self.assertIn("a fork or a host with ten times the budget wins the audience for the code", optin)
        for copy in ("**A fork with ten times your marketing budget that runs the same pipeline from the day it forks.**",
                     "**A copy of the data itself.**", "**The source, an incumbent, or a platform that publishes the same data.**"):
            self.assertIn(copy, optin)
        self.assertIn("money for hosting the code, capacity, seats, or team features, with no data of its own behind it", optin)
        # The brief writes out the same three copies, and the scorecard's row asks for them.
        for line in ("**A fork with ten times the marketing budget, running the same pipeline from the day it forks:**",
                     "**A copy of the data itself, pulled out through the paid tier or the free slice and resold:**",
                     "**The source, an incumbent, or a platform that publishes the same data:**"):
            self.assertIn(line, self.template)
        row = next(line for line in self.vetting.splitlines() if line.startswith("| Copy-safe (data is the product) |"))
        self.assertIn("nothing in the price or the ceiling rests on hosting the code", row)
        self.assertIn("the three copies are written out", row)
        # Two ways round the test are closed where it is stated, scored, and attacked. A fork that buys the history once
        # and runs the pipeline from then on has both halves, so no account may carry the whole away. And a customer's
        # own records sold back to them are a hosted plan, so the paid data has to be worth it to someone who didn't supply it.
        self.assertIn("to seed its own copy and then keep that current with the same pipeline", optin)
        self.assertIn("Passes when no account can take the whole", optin)
        self.assertIn("a page per record that shows its current value and not its history", optin)
        self.assertIn("a customer's own records sold back to that customer are a hosted plan", optin)
        self.assertIn("no account can carry the whole of it away", row)
        self.assertIn("the paid data is worth paying for to buyers who didn't supply it", row)
        for doc in (self.skill.split("\nPaths below are relative")[0], self.pipeline, self.template):
            self.assertRegex(doc, r"customer\\?'s own records|buyers who didn't supply it")
        self.assertIn("could seed a copy that the fork then keeps current with the same pipeline", self.pipeline)
        self.assertIn('A product whose paid data is all "for days" fails.', optin)

    def test_a_source_s_terms_are_held_to_one_standard(self):
        # Section 6 passes terms that are silent on a use as a risk. The data's sources are core dependencies like any
        # other, so nothing may ask them for a clause that allows the use and nothing less.
        section = self.vetting.split("## 5. The fork risk and the data")[1].split("\n## 6.")[0]
        self.assertIn("Section 6 is the standard, here as for any core dependency", section)
        self.assertIn("terms that are silent on it, after a full look, are a risk to state", section)
        self.assertIn("*Silent:* nothing in the terms reaches this use; that's a risk", self.vetting)
        sources = next(line for line in self.template.splitlines() if line.startswith("- **Sources:**"))
        self.assertIn('or "silent" with what was looked for', sources)
        keep = next(line for line in self.template.splitlines() if line.startswith("- **The data:**"))
        self.assertIn("whose terms were opened and don't forbid the use", keep)
        self.assertNotIn("nothing else", keep, "under data is the product extras may be sold; the price and the ceiling rest on the data")

    def test_a_runner_up_from_before_the_terms_were_read_is_vetted_again_and_not_promoted(self):
        step = self.skill.split("## 4. Write the brief and update the ledger")[1].split("\n## 5.")[0]
        self.assertIn("A runner-up whose brief is dated before 2026-11-23 passed before the terms of its dependencies were read", step)
        self.assertIn("so it isn't promoted: re-vet it", step)
        # A pass under free for most cleared a fork test that today's default only scores, so it stands.
        self.assertIn('One whose ledger note says "free for most;" cleared a fork test that today\'s default only scores', step)
        checker = read("scripts", "check_brief.py")
        self.assertIn('TERMS_READ_SINCE = "2026-11-23"', checker)
        self.assertIn('passed under "free for most"', checker)

    def test_the_dataset_lookups_are_listed_wherever_the_venues_are(self):
        table = self.vetting.split("### Direct venue lookups")[1].split("\n### ")[0]
        self.assertIn("https://huggingface.co/api/datasets?search=<terms>", table)
        self.assertIn("https://catalog.data.gov/search?q=<terms>", table)
        for doc in (self.skill, self.pipeline):
            self.assertIn("Hugging Face and data.gov", doc)

    def test_every_status_the_workflow_writes_is_documented_and_indexed(self):
        statuses = js_list(self.pipeline, "STATUSES")[1:] + ["selected", "runner-up", "scanned", "killed: red team"]
        listed = self.template.split("- **Status:**")[1].split("\n")[0]
        for status in statuses:
            self.assertIn(f"`{status}`", listed)
            self.assertIn(f'"{status}"', self.index)
        self.assertIn('unvetted (no web access);', self.template)

    def test_every_red_team_verdict_is_in_the_brief_the_red_team_reads(self):
        section = self.vetting.split("## 8. Red-team brief for an independent agent")[1]
        for verdict in js_list(self.pipeline, "RED_KILLS") + ["survives with caveats", "survives"]:
            self.assertIn(f'"{verdict}"', section)

    def test_private_source_lifts_only_the_open_source_constraint_and_scores_a_clone(self):
        # The opt-in is named the same way in the skill, the playbook, the template, and the workflow.
        self.assertIn("**Private source (opt-in).**", self.skill)
        self.assertIn("lift the second with **private source**", self.skill)
        self.assertIn("A request to keep the code closed doesn't conflict: it is the private-source opt-in.", self.skill)
        self.assertNotIn("a closed-source product), say which constraint", self.skill)
        section = self.vetting.split("### Private source (opt-in)")[1].split("\n## 6.")[0]
        for part in ("**What a clone would take, and when:**", "**What can't be seen from outside:**", "**What it wouldn't have on its first day:**",
                     "**What the builder does about it:**", "**A clone with ten times your marketing budget,**",
                     "**An incumbent or platform that builds it in or gives it away**"):
            self.assertIn(part, section)
        self.assertIn("never write `killed: copyable` under this rule", section)
        self.assertTrue(any(line.startswith("| Copy-safe (private source) |") for line in self.vetting.splitlines()))
        clone = self.template.split("Under private source (no fork;")[1].split("## MVP")[0]
        for line in ("**What a clone would take, and when:**", "**What can't be seen from outside:**", "**A clone with ten times the marketing budget:**"):
            self.assertIn(line, clone)
        self.assertIn('title it "What a clone would take"', self.template)
        # The workflow scores the clone risk as it scores the fork risk: never a gate, never a kill.
        self.assertIn("if (['private', 'private source', 'closed', 'closed source', 'proprietary'].includes(c)) return 'private'", self.pipeline)
        self.assertIn('title the brief\'s copy section "## What a clone would take"', self.pipeline)
        self.assertIn('the brief\'s Open source line says "No: private repository (asked for)"', self.pipeline)
        self.assertIn('"No: private repository (asked for)"', self.template)

    def test_the_gates_in_the_workflow_match_the_playbook(self):
        gates = self.vetting.split("**Gates:**")[1].split("\n")[0]
        for name, floor in (("Uniqueness", 3), ("Evidence", 3), ("Pain", 3), ("Revenue", 3), ("Acquisition", 3), ("Feasibility", 3), ("Hands-off", 4)):
            self.assertIn(f"{name} ≥ {floor}", gates)
        # Copy-safe is scored under the default rule and a gate only under the two opt-ins.
        self.assertIn("Copy-safe is not a gate under the default rule or under private source", gates)
        self.assertIn("Under data is the product it is a gate, Copy-safe ≥ 3 on its row", gates)
        self.assertIn("under copies help, ≥ 4 on its row", gates)
        self.assertIn("const GATES = { uniqueness: 3, evidence: 3, pain: 3, revenue: 3, acquisition: 3, feasibility: 3, handsOff: 4, "
                      "...(SCORED ? {} : { copySafe: COPY === 'help' ? 4 : 3 }) }", self.pipeline)
        # The playbook's order names the outcome, and the workflow's keys are in that order.
        order = [gates.index(f"{name} ≥") for name in ("Uniqueness", "Evidence", "Pain", "Revenue", "Acquisition", "Feasibility", "Hands-off")]
        self.assertEqual(order, sorted(order))

    def test_a_kill_for_want_of_evidence_needs_disproof_everywhere_it_is_made(self):
        # A kill is permanent. One that an agent can reach by finding nothing is recorded as unproven unless a page shows the contrary.
        section = self.vetting.split("### Killed or unproven")[1].split("\nScore honestly.")[0]
        for part in ("is a kill only with disproof: a linked page that shows the contrary", "Without disproof it is **unproven**",
                     '"Did not pass: unproven"', "`userIdea: {revetOf, ...}`"):
            self.assertIn(part, section)
        self.assertIn("const UNPROVEN = 'unproven'", self.pipeline)
        self.assertIn("const NEEDS_SEARCH = ['killed: no demand', 'killed: no revenue', 'killed: unreachable']", self.pipeline)
        self.assertIn("const SOFT_GATES = ['evidence', 'pain', 'revenue', 'acquisition']", self.pipeline)
        self.assertIn("NEEDS_SEARCH.includes(x.status) && !linksIn(x.disproof).size", self.pipeline)
        for doc in (self.skill, self.template, self.stages):
            self.assertIn("unproven", doc)
        self.assertIn('| Did not pass: unproven, (what the first experiment has to show) |', self.template)
        self.assertIn('"Did not pass: unproven, <what the first experiment has to show>"', self.pipeline)
        # The quick screen follows the same rule: no kill for what it couldn't find.
        self.assertIn("A kill is for what a page shows, never for what the screen couldn't find.", self.stages)
        self.assertIn("A kill rests on what a page shows, never on what you couldn't find", self.pipeline)
        # The index marks what no run settled, and the workflow tells its agents what the marks mean.
        for mark in ('"unvetted"', '"never vetted"', '"unproven"', '"under the data rule"'):
            self.assertIn(mark, self.index)
            self.assertIn(mark, self.pipeline)

    def test_the_brief_sections_the_checker_asks_for_are_in_the_template(self):
        checker = read("scripts", "check_brief.py")
        sections = re.search(r"SECTIONS = \((.*?)\)\n", checker, re.S).group(1)
        for name in re.findall(r'"([^"]+)"', sections):
            self.assertIn(f"## {name}", self.template)
        for label in re.findall(r'"([^"]+)"', re.search(r"MUST_KEEP = \((.*?)\)\n", checker, re.S).group(1)):
            self.assertIn(f"- **{label}:**", self.template)

    def test_the_agent_type_the_skill_names_ships_with_read_and_search_tools_only(self):
        agent = (ROOT / ".claude" / "agents" / "idea-researcher.md").read_text(encoding="utf-8")
        self.assertIn("name: idea-researcher", agent)
        self.assertRegex(agent, r"(?m)^tools: Read, Grep, Glob, WebSearch, WebFetch$")
        self.assertIn('agentType: "idea-researcher"', self.skill)

    def test_scripts_named_in_the_skill_exist(self):
        for name in re.findall(r"scripts/([a-z_]+\.py)", self.skill):
            self.assertTrue((SKILL / "scripts" / name).exists(), name)


if __name__ == "__main__":
    unittest.main()
