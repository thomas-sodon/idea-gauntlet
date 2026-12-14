"""Tests for the private-income-strategy skill's four scripts: draw_seeds.py, ledger_index.py, save_run.py, and check_brief.py.

Every test works on text built here or in a temporary directory. Nothing reads or writes the project's own strategies/.

    python3 -m unittest tests.test_strategy_scripts
    python3 -m unittest discover -s tests -v
"""

import errno
import hashlib
import importlib.util
import inspect
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude" / "skills" / "private-income-strategy"
SCRIPTS = SKILL / "scripts"
TEMPLATE = SKILL / "references" / "brief-template.md"
PIPELINE = SKILL / "workflows" / "strategy-pipeline.js"
SIBLING_SCRIPTS = ROOT / ".claude" / "skills" / "new-software-idea" / "scripts"


def load(name, folder=SCRIPTS, prefix="strategy"):
    spec = importlib.util.spec_from_file_location(f"{prefix}_{name}", folder / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


seeds = load("draw_seeds")
index = load("ledger_index")
saver = load("save_run")
checker = load("check_brief")

# The ledger's header, as the skill's design gives it.
HEADER = ("# Strategy ledger\n\nEvery strategy proposed or killed by the private-income-strategy skill. Future runs read this first and "
          "don't re-propose anything here, or a near-variant of it.\n\n| Date | Strategy | Status | Family | Note |\n|---|---|---|---|---|\n")
# The sixteen values a Status cell holds.
STATUSES = ("selected", "runner-up", "scanned", "killed: hard line", "killed: not permitted", "killed: illegal", "killed: no edge", "killed: crowded",
            "killed: no return", "killed: no access", "killed: unbounded loss", "killed: not private", "killed: manual work", "killed: infeasible",
            "killed: tarpit", "killed: red team")
# The fixed phrases a note starts with, as the workflow writes them.
SURVIVOR = "survived the quick screen; not deep-vetted (promise {n}). {reason} Return check: {check}"
NOT_FOR_RUN = "not for this run ({missed}): at floor {floor}, capital limit {capital}, {hours} hours a week: {rest}"
UNPROVEN = "unproven, until a test shows what the searches couldn't; re-vet it with the result. the edge itself is assumed"
HELD = "held until a person settles an open terms or liability question; re-vet it then. the lending agreement was not opened"
PASSED_NOT_CHOSEN = "passed vetting and the red team (survives with caveats); not chosen"
KEEP_PRIVATE = "keep this project private: a brief holds the operator's capital, where they live, their venues, and the edge"


def ledger(*rows, date="2026-01-02"):
    """A ledger of (strategy, status, family, note) rows, all on one day."""
    return HEADER + "".join(f"| {date} | {strategy} | {status} | {family} | {note} |\n" for strategy, status, family, note in rows)


def dated(*rows):
    """A ledger of (date, strategy, status, family, note) rows."""
    return HEADER + "".join(f"| {' | '.join(row)} |\n" for row in rows)


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True, check=True)


def attempt(script, *args):
    """Run a script that may fail: the caller reads the exit code."""
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True)


def not_for_run(missed, floor=50, capital=25000, hours=3, rest="the numbers"):
    return NOT_FOR_RUN.format(missed=missed, floor=floor, capital=capital, hours=hours, rest=rest)


def unreadable(folder):
    """Three paths under folder that can't be read as the ledger, each with the one line a script ends on.

    A ledger an editor saved as Windows-1252, the same ledger as UTF-16 (the workflow writes a multiplication sign into
    its notes, so neither is UTF-8), and a directory, which is what "strategies" is when "/LEDGER.md" is left off.
    """
    text = ledger(("Alpha: a thing", "killed: no edge", "forecasting tournaments", "quick screen: 2 \u00d7 40 dollars a cycle (https://example.com/x)"))
    found = []
    for name, encoding in (("cp1252.md", "cp1252"), ("utf16.md", "utf-16")):
        path = Path(folder) / name
        path.write_bytes(text.encode(encoding))
        found.append((path, f"{path} is not UTF-8 text (saved in another encoding?): re-save it as UTF-8 and run this again\n"))
    directory = Path(folder) / "strategies"
    directory.mkdir()
    found.append((directory, f"{directory} can't be read as the ledger ({os.strerror(errno.EISDIR)}): pass the path of strategies/LEDGER.md\n"))
    return found


_template = TEMPLATE.read_text(encoding="utf-8")
# The brief the template gives its writer: the first fenced block.
BLOCK = _template[_template.index("```markdown") + len("```markdown"):].split("```")[0].strip()
PASSED = "Passed with caveats: 1 check open before any code"
KILLED = "Killed: no return (best remaining candidate; nothing passed). With every factor linked, the edge adds nothing over the hurdle"
DID_NOT_PASS = ("Did not pass: " + UNPROVEN, "Did not pass: " + HELD, "Did not pass: " + not_for_run("floor"))


def with_field(text, field, value):
    """A brief with one header field's value replaced."""
    changed = re.sub(r"(?m)(\*\*" + re.escape(field) + r":\*\*) .*?(?= · \*\*|$)", lambda m: f"{m.group(1)} {value}", text, count=1)
    assert changed != text or f"**{field}:** {value}" in text, field
    return changed


def brief(name="Sample", verdict=PASSED):
    """The brief template filled in as a brief that passed, with nothing of the template's own left in it."""
    lines = BLOCK.splitlines()
    lines[0] = f"# {name}: a pitch"
    text = "\n".join(lines).replace("(<url>)", "(https://example.com/page)")
    text = re.sub(r"\*\*Verdict:\*\* <[^>]*>", lambda m: f"**Verdict:** {verdict}", text)
    text = re.sub(r"(\*\*Repository:\*\*) <[^\n]*", r"\1 Private (recommended): the code would show which offers the operator is in", text)
    text = re.sub(r"(- \*\*Red team:\*\*) <[^\n]*", r"\1 an independent agent ran 8 fresh searches, opened 3 of the brief's sources, and found nothing that ends it.", text)
    text = re.sub(r"(- \*\*Stop if:\*\*) <[^\n]*", r"\1 net edge after costs under 1 percent across the first 30 replayed offers, or by day 60 if fewer complete.", text)
    text = re.sub(r"(- \*\*Worst realistic case:\*\*) <[^\n]*", r"\1 about 800 dollars, when an offer is withdrawn after the shares are bought.", text)
    text = re.sub(r"(- \*\*Before any code:\*\*) <[^\n]*", r"\1 1. Confirm the venue is open where you live (the person, free); stop if it is not.", text)
    text = text.replace("read on <YYYY-MM-DD>.", "read on 2026-01-02.").replace("| x/5 |", "| 4/5 |")
    # Every other placeholder, innermost first: some hold another.
    while re.search(r"<[^<>\n]*>", text):
        text = re.sub(r"<[^<>\n]*>", "filled in", text)
    return text + "\n"


def short_brief(name="Sample", verdict=KILLED):
    """What a vetter returns for a strategy it killed: the whole header, what pays, and the record; none of the build sections."""
    return brief(name, verdict).split("## What the build must keep")[0] + "## The opportunity\nText ([source](https://example.com/a)).\n\n## Vetting record\nText.\n"


class DrawSeeds(unittest.TestCase):
    EVERY = [family for families in seeds.POOLS.values() for family in families]

    def write(self, text):
        handle = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
        self.addCleanup(Path(handle.name).unlink)
        handle.write(text)
        handle.close()
        return handle.name

    def explore(self, families, status="killed: no edge", date="2026-01-02"):
        return self.write(ledger(*[(f"Strategy {i}: a thing", status, family, "quick screen: https://example.com/x") for i, family in enumerate(families)], date=date))

    def test_the_pools_are_markets_programs_and_assets_and_hold_classes_of_venue(self):
        self.assertEqual(list(seeds.POOLS), ["markets", "programs", "assets"])
        self.assertEqual({pool: len(families) for pool, families in seeds.POOLS.items()}, {"markets": 18, "programs": 11, "assets": 6})
        self.assertEqual(len(self.EVERY), 35)
        self.assertEqual(len({seeds.normalize(family) for family in self.EVERY}), 35, "a family is listed twice")
        self.assertEqual(seeds.POOL_WEIGHTS, {"markets": 6, "programs": 3, "assets": 0})
        self.assertEqual(seeds.ASSETS_WEIGHT, 3)
        self.assertEqual(len(seeds.LABOR), 3)
        self.assertLessEqual(seeds.LABOR, set(seeds.POOLS["programs"]))
        for family, pool in (("issuer tender and exchange offers", "markets"), ("trust-backed shares before a vote", "markets"),
                             ("regulated event-contract exchanges", "markets"), ("exchange fee, rebate, and incentive schedules", "markets"),
                             ("government securities auctions", "markets"), ("closed-end fund and trust discounts", "markets"),
                             ("listed options with defined risk", "markets"), ("bank and brokerage account offers", "programs"),
                             ("card and account reward programs", "programs"), ("forecasting tournaments", "programs"),
                             ("class action and unclaimed property the operator is owed", "programs"),
                             ("bug bounty and audit contest programs", "programs"), ("data science competitions and staked tournaments", "programs"),
                             ("compute the operator already owns", "assets")):
            self.assertIn(family, seeds.POOLS[pool])
        # The families that pay for a person's work: bounties, competitions, issue bounties.
        self.assertEqual(seeds.LABOR, {"bug bounty and audit contest programs", "data science competitions and staked tournaments",
                                       "open-source issue and pull request bounties"})
        # The families a person has to opt in to (domains, tax liens and deeds, royalties, loan notes, daily fantasy) are in no pool.
        for word in ("domain", "tax lien", "deed", "royalt", "loan", "fantasy"):
            self.assertFalse([family for family in self.EVERY if word in family.lower()], word)

    def test_no_family_is_over_sixty_characters_or_holds_a_character_the_ledger_splits_on(self):
        self.assertEqual(seeds.FAMILY_MAX, 60)
        self.assertEqual(set(seeds.FAMILY_BANNED), {";", "|", ":"})
        for family in self.EVERY:
            with self.subTest(family=family):
                self.assertLessEqual(len(family), 60)
                self.assertFalse(set(family) & set(";|:"))
                self.assertEqual(family, family.strip())
                self.assertEqual(seeds.family_fault(family), "")
                # A scan writes the family into a ledger row as it stands, and the row has to read back as that family.
                row = seeds.ledger_cells(f"| 2026-01-02 | Sample: a thing | killed: no edge | {family} | n |")
                self.assertEqual((row[3], row[5]), (family, ""))
                self.assertEqual(seeds.pool_families_in(family), (seeds.normalize(family),))
        self.assertEqual(seeds.family_fault("x" * 60), "")
        self.assertIn("61 characters long", seeds.family_fault("x" * 61))
        self.assertIn("at most 60", seeds.family_fault("x" * 61))
        self.assertIn('it holds ";" and "|"', seeds.family_fault("a;b|c"))
        self.assertIn('it holds ":"', seeds.family_fault("contests: judged"))
        for blank in ("", "   ", " ` "):
            self.assertEqual(seeds.family_fault(blank), "it is blank")

    def test_no_family_names_a_tarpit(self):
        self.assertEqual(set(seeds.TARPIT_WORDS), {"triangular", "martingale", "grid bot", "signal", "copy trading", "funded", "betting", "survey", "microtask",
                                                  "sweepstake", "giveaway", "liquidity pool", "airdrop", "ticket", "affiliate", "resell"})
        self.assertEqual(len(seeds.TARPIT_WORDS), 16)
        for word in seeds.TARPIT_WORDS:
            self.assertEqual(word, word.lower().strip())
        for family in self.EVERY:
            with self.subTest(family=family):
                self.assertEqual([word for word in seeds.TARPIT_WORDS if word in family.lower()], [])
        # The words are matched as substrings, so the plural and the longer word are caught too.
        for named in ("ticket resale marketplaces", "Sweepstakes and giveaways", "passive liquidity pools", "funded-trader challenges", "paid surveys"):
            self.assertTrue([word for word in seeds.TARPIT_WORDS if word in named.lower()], named)

    def test_the_script_refuses_to_load_with_a_family_that_names_a_tarpit_or_does_not_fit_the_ledger(self):
        # The same checks stand in the script itself, so a family added later can't get past them by skipping the tests.
        source = (SCRIPTS / "draw_seeds.py").read_text(encoding="utf-8")
        anchor = '"forecasting tournaments",\n'
        self.assertEqual(source.count(anchor), 1)
        for family, said in (("sweepstakes and giveaway entries", "families that name a tarpit"), ("airdrop claims on new tokens", "families that name a tarpit"),
                             ("x" * 61, "family names that don't fit the ledger's Family cell"), ("contests: judged", "family names that don't fit the ledger's Family cell"),
                             ("Forecasting  Tournaments", "a family is listed twice"), ("auctions that settle within 30 days", "pool strings that carry a figure")):
            with self.subTest(family=family), tempfile.TemporaryDirectory() as tmp:
                copy = Path(tmp) / "draw_seeds.py"
                copy.write_text(source.replace(anchor, anchor + f'        "{family}",\n'), encoding="utf-8")
                done = subprocess.run([sys.executable, str(copy), "--n", "1"], capture_output=True, text=True)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("AssertionError", done.stderr)
                self.assertIn(said, done.stderr)
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "draw_seeds.py"
            copy.write_text(source.replace(anchor, anchor + '        "prize-linked savings accounts",\n'), encoding="utf-8")
            self.assertEqual(subprocess.run([sys.executable, str(copy), "--n", "1"], capture_output=True, text=True).returncode, 0, "a family that fits loads")

    def test_a_seed_reproduces_a_draw(self):
        first = run("draw_seeds.py", "--seed", 7, "--json").stdout
        self.assertEqual(run("draw_seeds.py", "--seed", 7, "--json").stdout, first)
        data = json.loads(first)
        self.assertEqual(data["seed"], 7)
        self.assertNotEqual(json.loads(run("draw_seeds.py", "--seed", 8, "--json").stdout)["territories"], data["territories"])
        # The text output is the same draw, and says how to get it again.
        text = run("draw_seeds.py", "--seed", 7).stdout
        self.assertEqual(run("draw_seeds.py", "--seed", 7).stdout, text)
        self.assertTrue(text.startswith("Territories to explore (random seed 7):\n"))
        self.assertTrue(text.rstrip().endswith("Reproduce this draw with --seed 7."))
        self.assertEqual(re.findall(r"(?m)^\d+\. Family: (.*?)  \[", text), [t["family"] for t in data["territories"]])
        self.assertEqual(re.findall(r"(?m)^   Mechanism: (.*)$", text), [t["mechanism"] for t in data["territories"]])
        self.assertEqual(re.findall(r"(?m)^   Shift:     (.*)$", text), [t["shift"] for t in data["territories"]])
        # With no seed the draw is random, and the seed it reports gives the same draw again.
        free = json.loads(run("draw_seeds.py", "--json", "--n", 9).stdout)
        self.assertEqual(json.loads(run("draw_seeds.py", "--json", "--n", 9, "--seed", free["seed"]).stdout), free)
        seen = {json.loads(run("draw_seeds.py", "--json", "--n", 9).stdout)["seed"] for _ in range(3)}
        self.assertGreater(len(seen), 1, "three draws with no seed all took the same one")
        # The same holds inside the script: one generator state, one draw.
        for seed in range(20):
            self.assertEqual(seeds.draw_families(random.Random(seed), 24, "all"), seeds.draw_families(random.Random(seed), 24, "all"))
        self.assertGreater(len({tuple(f for f, _, _ in seeds.draw_families(random.Random(seed), 24, "all")[0]) for seed in range(20)}), 15)

    def test_a_default_draw_is_twenty_four_distinct_families_six_markets_to_three_programs(self):
        for seed in range(100):
            picks, notes = seeds.draw_families(random.Random(seed), 24, "all")
            self.assertEqual(notes, [])
            self.assertEqual(len({family for family, _, _ in picks}), 24)
            self.assertTrue(all(family in seeds.POOLS[pool] for family, pool, _ in picks))
            self.assertFalse(any(again for _, _, again in picks))
            pools = [pool for _, pool, _ in picks]
            self.assertEqual(Counter(pools), {"markets": 16, "programs": 8}, "no asset family without --assets")
            self.assertFalse({family for family, _, _ in picks} & seeds.LABOR, "no labor family without --labor")
            # Any prefix keeps the mix: one rotation of nine, a quick draw of six, and each round of eight the workflow scans.
            self.assertEqual(Counter(pools[:9]), {"markets": 6, "programs": 3}, (seed, pools))
            self.assertEqual(Counter(pools[:6]), {"markets": 4, "programs": 2}, (seed, pools))
            for start in (0, 8, 16):
                self.assertIn(pools[start:start + 8].count("markets"), (5, 6), (seed, pools))
        data = json.loads(run("draw_seeds.py", "--json", "--seed", 4).stdout)
        self.assertEqual(len(data["territories"]), 24, "24 is the default --n")
        self.assertEqual(Counter(t["pool"] for t in data["territories"]), {"markets": 16, "programs": 8})
        self.assertEqual((data["assets"], data["labor"], data["notes"]), (False, False, []))

    def test_asset_families_are_drawn_only_when_the_operator_has_said_they_own_something(self):
        assets = set(seeds.POOLS["assets"])
        for seed in range(50):
            self.assertFalse({family for family, _, _ in seeds.draw_families(random.Random(seed), 24, "all")[0]} & assets)
            picks, notes = seeds.draw_families(random.Random(seed), 24, "all", assets=True)
            self.assertEqual(notes, [])
            self.assertEqual(len({family for family, _, _ in picks}), 24)
            pools = [pool for _, pool, _ in picks]
            self.assertEqual(Counter(pools), {"markets": 12, "programs": 6, "assets": 6}, "three slots to the markets' six")
            self.assertEqual(Counter(pools[:12]), {"markets": 6, "programs": 3, "assets": 3}, (seed, pools))
            self.assertEqual({family for family, pool, _ in picks if pool == "assets"}, assets)
        plain = run("draw_seeds.py", "--seed", 3)
        self.assertIn("Left out: families that put to work something the operator owns (--assets, once they have said what).", plain.stdout)
        owned = run("draw_seeds.py", "--seed", 3, "--assets")
        self.assertNotIn("Left out: families that put to work", owned.stdout)
        self.assertIn("[assets]", owned.stdout)
        self.assertNotIn("[assets]", plain.stdout)
        data = json.loads(run("draw_seeds.py", "--seed", 3, "--assets", "--json").stdout)
        self.assertIs(data["assets"], True)
        self.assertEqual(Counter(t["pool"] for t in data["territories"]), {"markets": 12, "programs": 6, "assets": 6})
        # Asking for the pool by name is itself the statement that the operator owns something.
        named = json.loads(run("draw_seeds.py", "--seed", 3, "--pool", "assets", "--n", 6, "--json").stdout)
        self.assertIs(named["assets"], True)
        self.assertEqual({t["family"] for t in named["territories"]}, assets)
        self.assertEqual(named["notes"], [])
        # Any other pool asked for by name leaves them out, with or without the flag.
        for flags in ((), ("--assets",)):
            markets = json.loads(run("draw_seeds.py", "--seed", 3, "--pool", "markets", "--n", 18, "--json", *flags).stdout)
            self.assertEqual({t["pool"] for t in markets["territories"]}, {"markets"})

    def test_programs_that_pay_for_a_person_s_work_are_drawn_only_with_labor(self):
        programs = seeds.POOLS["programs"]
        for seed in range(50):
            for pool, n in (("all", 24), ("programs", 8)):
                picks, notes = seeds.draw_families(random.Random(seed), n, pool)
                self.assertFalse({family for family, _, _ in picks} & seeds.LABOR, (seed, pool))
                self.assertEqual(notes, [])
            # With the flag the three are in the pool like any other program family.
            picks, notes = seeds.draw_families(random.Random(seed), 11, "programs", labor=True)
            self.assertEqual({family for family, _, _ in picks}, set(programs))
            self.assertEqual(notes, [])
            mixed, _ = seeds.draw_families(random.Random(seed), 24, "all", labor=True)
            self.assertEqual(Counter(pool for _, pool, _ in mixed), {"markets": 16, "programs": 8}, "the flag widens the pool, not its share")
        drawn = Counter(family for seed in range(50) for family, _, _ in seeds.draw_families(random.Random(seed), 24, "all", labor=True)[0])
        self.assertTrue(all(drawn[family] for family in seeds.LABOR), "each labor family is drawn in some mixed draw")
        # Without the flag the programs pool is the eight that pay a published term, and a longer draw goes round them again.
        picks, notes = seeds.draw_families(random.Random(1), 11, "programs")
        self.assertEqual({family for family, _, _ in picks}, set(programs) - seeds.LABOR)
        self.assertEqual(notes, ["only 8 families are open to this draw, so 3 of the 11 territories repeat a family, each with another mechanism or shift"])
        plain = run("draw_seeds.py", "--seed", 3)
        self.assertIn("Left out: programs that pay for a person's work (--labor, once they have stated the skill and the hours).", plain.stdout)
        self.assertNotIn("Left out: programs that pay", run("draw_seeds.py", "--seed", 3, "--labor").stdout)
        self.assertNotIn("Left out: programs that pay", run("draw_seeds.py", "--seed", 3, "--pool", "markets").stdout)
        data = json.loads(run("draw_seeds.py", "--seed", 3, "--labor", "--pool", "programs", "--n", 11, "--json").stdout)
        self.assertIs(data["labor"], True)
        self.assertIs(data["assets"], False)
        self.assertLessEqual(seeds.LABOR, {t["family"] for t in data["territories"]})

    def test_a_pool_asked_for_by_name_is_the_only_one_drawn(self):
        for pool, families in seeds.POOLS.items():
            open_to_it = [family for family in families if family not in seeds.LABOR]
            with self.subTest(pool=pool):
                for seed in range(10):
                    picks, notes = seeds.draw_families(random.Random(seed), len(open_to_it), pool)
                    self.assertEqual({family for family, _, _ in picks}, set(open_to_it))
                    self.assertEqual({drawn for _, drawn, _ in picks}, {pool})
                    self.assertEqual(notes, [])
                data = json.loads(run("draw_seeds.py", "--pool", pool, "--n", 4, "--seed", 2, "--json").stdout)
                self.assertEqual({t["pool"] for t in data["territories"]}, {pool})
        everything = json.loads(run("draw_seeds.py", "--pool", "all", "--assets", "--labor", "--n", 35, "--seed", 2, "--json").stdout)
        self.assertEqual({t["family"] for t in everything["territories"]}, set(self.EVERY), "with both flags a draw of 35 is every family once")
        self.assertEqual(everything["notes"], [])

    def test_a_territory_is_a_family_a_mechanism_and_a_shift(self):
        self.assertIn(len(seeds.MECHANISMS), range(8, 13), "about ten reasons an edge persists")
        self.assertIn(len(seeds.SHIFTS), range(12, 19), "about fifteen kinds of recent change")
        for name, strings in (("MECHANISMS", seeds.MECHANISMS), ("SHIFTS", seeds.SHIFTS), ("families", self.EVERY)):
            with self.subTest(strings=name):
                self.assertEqual(len(strings), len(set(strings)))
                # A rate, a date, a cap, or a form number changes, so none is written into a string that outlives it.
                self.assertEqual([s for s in strings if re.search(r"\d|\$|%|§", s)], [])
        # No mechanism is another participant's mistake or pending order: taking either is a hard line.
        for mechanism in seeds.MECHANISMS:
            self.assertNotRegex(mechanism.lower(), r"mistake|error|mispric|pending order|stop order|front|nobody has noticed|faster")
        data = json.loads(run("draw_seeds.py", "--seed", 9, "--json").stdout)
        self.assertEqual(set(data), {"seed", "assets", "labor", "notes", "territories"})
        for territory in data["territories"]:
            self.assertEqual(set(territory), {"family", "pool", "mechanism", "shift"}, "explored is there only when it is true")
            self.assertIn(territory["mechanism"], seeds.MECHANISMS)
            self.assertIn(territory["shift"], seeds.SHIFTS)
            self.assertIn(territory["family"], seeds.POOLS[territory["pool"]])
        # The short lists are gone through whole before any entry comes up again.
        self.assertEqual(set(t["mechanism"] for t in data["territories"][:10]), set(seeds.MECHANISMS))
        self.assertEqual(set(t["shift"] for t in data["territories"][:15]), set(seeds.SHIFTS))
        text = run("draw_seeds.py", "--seed", 9, "--n", 2).stdout
        self.assertEqual(len(re.findall(r"(?m)^\d+\. Family: .+  \[(?:markets|programs)\]$", text)), 2)
        self.assertIn("These are places to look, not requirements.", text)
        self.assertIn("Record each territory's family in the ledger so later draws move on.", text)

    def test_a_fixed_family_varies_the_mechanism_and_the_shift(self):
        for family in ("regulated event-contract exchanges", "prize-linked savings accounts"):
            with self.subTest(family=family):
                data = json.loads(run("draw_seeds.py", "--n", 24, "--family", family, "--json", "--seed", 2).stdout)
                self.assertEqual([t["family"] for t in data["territories"]], [family] * 24)
                self.assertEqual({t["pool"] for t in data["territories"]}, {"user"})
                self.assertEqual(len({(t["mechanism"], t["shift"]) for t in data["territories"]}), 24, "no scan is paid for twice")
                self.assertFalse(any("explored" in t for t in data["territories"]))
                self.assertEqual(data["notes"], [])
        # The pair is varied for every seed, not for a lucky one.
        for seed in range(40):
            rng = random.Random(seed)
            names = ["forecasting tournaments"] * 24
            pairs = seeds.vary(rng, names, seeds.sample_cycling(rng, seeds.MECHANISMS, 24), seeds.sample_cycling(rng, seeds.SHIFTS, 24))
            self.assertEqual(len(set(pairs)), 24, seed)
        # The family is the person's choice, so no exclusion removes it; the ledger still says whether runs have been there.
        ledger_path = self.explore(["Forecasting Tournaments (user-directed)"])
        told = json.loads(run("draw_seeds.py", "--n", 3, "--family", "forecasting tournaments", "--exclude", "forecasting tournaments",
                              "--avoid-file", ledger_path, "--json", "--seed", 2).stdout)
        self.assertEqual([(t["family"], t.get("explored")) for t in told["territories"]], [("forecasting tournaments", True)] * 3)
        fresh = json.loads(run("draw_seeds.py", "--n", 3, "--family", "government securities auctions", "--avoid-file", ledger_path, "--json", "--seed", 2).stdout)
        self.assertFalse(any("explored" in t for t in fresh["territories"]))
        text = run("draw_seeds.py", "--n", 2, "--family", "forecasting tournaments", "--avoid-file", ledger_path, "--seed", 2).stdout
        self.assertEqual(text.count("Family: forecasting tournaments  [user, explored before]"), 2)
        self.assertNotIn("Left out:", text)

    def test_excluded_families_are_never_drawn(self):
        assets = seeds.POOLS["assets"]
        # By name, however it is typed, and several in one value.
        typed = [f"  {assets[0].upper()}  ", f"`{assets[1]}`.", f"{assets[2]}, {assets[3]}"]
        for seed in range(10):
            picks, notes = seeds.draw_families(random.Random(seed), 2, "assets", excluded=typed)
            self.assertEqual({family for family, _, _ in picks}, set(assets[4:]))
            self.assertEqual(notes, [])
        # By a word or phrase: every family with it in its name, as whole words, a final "s" or a hyphen aside.
        self.assertEqual(seeds.excluded_by("crypto"), {"crypto exchanges licensed where the operator lives"})
        self.assertEqual(seeds.excluded_by("event contracts"), {"regulated event-contract exchanges", "event contracts that settle on public data releases"})
        self.assertEqual(seeds.excluded_by("Options"), {"listed options with defined risk", "financing rates implied by index option prices"})
        self.assertEqual(seeds.excluded_by("fund"), {"closed-end fund and trust discounts", "funds and trusts with an announced liquidation",
                                                     "listed microcap shares too small for funds"})
        self.assertEqual(seeds.excluded_by("bond"), {"odd-lot municipal and corporate bonds", "savings bonds with a per-person purchase cap"})
        self.assertEqual(seeds.excluded_by("rate"), {"financing rates implied by index option prices"}, '"rate" is not in "corporate"')
        for nothing in ("", "  ", "ex", "of", "no such class"):
            self.assertEqual(seeds.excluded_by(nothing), set(), nothing)
        for seed in range(30):
            picks, notes = seeds.draw_families(random.Random(seed), 24, "all", excluded=["crypto", "event contracts", "options"])
            drawn = " / ".join(family for family, _, _ in picks)
            for word in ("crypto", "event-contract", "event contracts", "option"):
                self.assertNotIn(word, drawn)
            self.assertEqual(len(picks), 24)
        # An exclusion holds for a family the ledger has too: it does not come back when the draw runs out of fresh ones.
        explored = {seeds.normalize(family): 1 for family in assets}
        picks, _ = seeds.draw_families(random.Random(1), 6, "assets", explored, excluded=assets[:2])
        self.assertEqual({family for family, _, _ in picks}, set(assets[2:]))
        # A value that names nothing is said, and so is a draw that the exclusions left empty.
        _, notes = seeds.draw_families(random.Random(1), 2, "assets", excluded=["no such class"])
        self.assertEqual(notes, ['--exclude "no such class" names no family in the pools, so it excluded nothing'])
        picks, notes = seeds.draw_families(random.Random(1), 2, "assets", excluded=assets)
        self.assertEqual(picks, [])
        self.assertEqual(notes, ["none of the 2 territories asked for could be drawn: --exclude left no family open to this draw"])
        # The option reaches the draw, once for each value.
        args = ["--n", 18, "--pool", "markets", "--seed", 3, "--json", "--exclude", "Crypto", "--exclude", "event contracts", "--exclude", "no such class"]
        data = json.loads(run("draw_seeds.py", *args).stdout)
        drawn = {t["family"] for t in data["territories"]}
        self.assertEqual(drawn, set(seeds.POOLS["markets"]) - {"crypto exchanges licensed where the operator lives", "regulated event-contract exchanges",
                                                               "event contracts that settle on public data releases"})
        self.assertEqual(len(data["notes"]), 2)
        self.assertEqual(data["notes"][0], '--exclude "no such class" names no family in the pools, so it excluded nothing')
        self.assertIn("only 15 families are open to this draw, so 3 of the 18 territories repeat a family", data["notes"][1])
        empty = run("draw_seeds.py", "--n", 2, "--pool", "assets", "--json", *[arg for family in assets for arg in ("--exclude", family)])
        self.assertEqual(json.loads(empty.stdout)["territories"], [])
        self.assertIn("note: none of the 2 territories asked for could be drawn", empty.stderr)

    def test_only_the_family_column_marks_a_family_as_explored(self):
        # "forecasting tournaments" is only mentioned in a note, and the person's own family holds part of a pool family's name.
        path = self.write(ledger(
            ("Alpha: a thing", "killed: no edge", "government securities auctions", "vetting: forecasting tournaments pay more (https://example.com/a)"),
            ("Beta: a thing", "selected", "Brokered Certificates of Deposit.", "[brief](x.md)"),
            ("Gamma: a thing", "runner-up", "listed options with defined risk (user-directed)", UNPROVEN),
            ("Delta: a thing", "killed: no access", "my own auctions of surplus", "quick screen: closed"),
            ("(territories scanned, no candidates)", "scanned", "card and account reward programs; Odd-lot municipal and corporate bonds", "round 1"),
            ("Epsilon: a thing", "killed: crowded", "issuer tender and exchange offers, trust-backed shares before a vote", "vetting: https://example.com/e"),
        ))
        notes = []
        explored, text = seeds.read_explored(path, notes)
        self.assertEqual(explored, {"government securities auctions": 1, "brokered certificates of deposit": 1, "listed options with defined risk": 1,
                                    "my own auctions of surplus": 1, "card and account reward programs": 1, "odd-lot municipal and corporate bonds": 1,
                                    "issuer tender and exchange offers": 1, "trust-backed shares before a vote": 1})
        self.assertEqual((text, notes), ("", []))
        for seed in range(30):
            picks, said = seeds.draw_families(random.Random(seed), 18, "all", explored)
            drawn = {seeds.normalize(family) for family, _, _ in picks}
            self.assertFalse(drawn & set(explored), "an explored family was drawn while unexplored ones were left")
            self.assertEqual(said, [])
        every = {seeds.normalize(family) for seed in range(30) for family, _, _ in seeds.draw_families(random.Random(seed), 18, "all", explored)[0]}
        self.assertIn("forecasting tournaments", every, "a family that a note only mentions is still unexplored")
        # A family counts once for each row that names it.
        twice, _ = seeds.read_explored(self.explore(["forecasting tournaments", "forecasting tournaments", "Forecasting Tournaments"]))
        self.assertEqual(twice, {"forecasting tournaments": 3})

    def test_explored_families_come_back_only_when_nothing_is_fresh_and_least_explored_first(self):
        assets = seeds.POOLS["assets"]
        once, two, three = assets[0], assets[1], assets[2]
        explored, _ = seeds.read_explored(self.explore([once, two, two, three, three, three]))
        self.assertEqual(explored, {seeds.normalize(once): 1, seeds.normalize(two): 2, seeds.normalize(three): 3})
        for seed in range(20):
            picks, notes = seeds.draw_families(random.Random(seed), 6, "assets", explored)
            self.assertEqual({family for family, _, _ in picks[:3]}, set(assets[3:]), "the unexplored ones come first")
            self.assertEqual([(family, again) for family, _, again in picks[3:]], [(once, True), (two, True), (three, True)])
            self.assertEqual([again for _, _, again in picks[:3]], [False] * 3)
            self.assertEqual(len(notes), 1)
            self.assertTrue(notes[0].startswith("only 3 families open to this draw are unexplored, so 3 of the 6 territories are in families explored before, "
                                                "least explored first, and marked explored: "), notes[0])
            # While unexplored families cover the draw, none that was explored is in it, and nothing is said.
            picks, notes = seeds.draw_families(random.Random(seed), 3, "assets", explored)
            self.assertEqual(({family for family, _, _ in picks}, notes), (set(assets[3:]), []))
        # In a mixed draw the unexplored families of every pool come before any explored one.
        programs = {seeds.normalize(family): 1 for family in seeds.POOLS["programs"]}
        for seed in range(20):
            picks, notes = seeds.draw_families(random.Random(seed), 24, "all", programs)
            self.assertEqual([(pool, again) for _, pool, again in picks], [("markets", False)] * 18 + [("programs", True)] * 6)
            self.assertTrue(notes[0].startswith("only 18 families open to this draw are unexplored, so 6 of the 24 territories are in families explored before"))
        one, notes = seeds.draw_families(random.Random(1), 6, "assets", {seeds.normalize(family): 1 for family in assets[1:]})
        self.assertTrue(notes[0].startswith("only 1 family open to this draw is unexplored, so 5 of the 6 territories are in families explored before"), notes[0])
        one, notes = seeds.draw_families(random.Random(1), 6, "assets", {seeds.normalize(assets[0]): 1})
        self.assertTrue(notes[0].startswith("only 5 families open to this draw are unexplored, so 1 of the 6 territories is in families explored before"), notes[0])

    def test_a_ledger_that_holds_every_family_still_yields_the_whole_draw_and_says_so_once(self):
        # With about thirty-five families, the ledger has been everywhere after a run or two: the normal case, and no reason to draw fewer.
        rows = [(f"Strategy {i}: a thing", "killed: no edge", family, "quick screen: https://example.com/x") for i, family in enumerate(self.EVERY[:20])]
        rows += [("(territories scanned, no candidates)", "scanned", "; ".join(self.EVERY[start:start + 3]), "round 2") for start in range(20, 35, 3)]
        path = self.write(ledger(*rows))
        explored, _ = seeds.read_explored(path)
        self.assertEqual(set(explored), {seeds.normalize(family) for family in self.EVERY})
        lead = "no family open to this draw is unexplored, so all 24 territories are in families explored before, least explored first, and marked explored: "
        for flags, mix in (((), {"markets": 16, "programs": 8}), (("--assets",), {"markets": 12, "programs": 6, "assets": 6}),
                           (("--labor",), {"markets": 16, "programs": 8})):
            with self.subTest(flags=flags):
                done = run("draw_seeds.py", "--n", 24, "--avoid-file", path, "--json", "--seed", 5, *flags)
                data = json.loads(done.stdout)
                self.assertEqual(len(data["territories"]), 24, "the full draw")
                self.assertEqual(len({t["family"] for t in data["territories"]}), 24)
                self.assertTrue(all(t["explored"] is True for t in data["territories"]), "every one is marked")
                self.assertEqual(Counter(t["pool"] for t in data["territories"]), mix, "the weighted mix holds among explored families too")
                self.assertEqual(len(data["notes"]), 1, "one note, not one for each family")
                self.assertTrue(data["notes"][0].startswith(lead), data["notes"][0])
                self.assertIn("read what the ledger holds for a family and look elsewhere in it", data["notes"][0])
                self.assertEqual(done.stderr.count("note: "), 1)
                self.assertEqual(len({(t["family"], t["mechanism"], t["shift"]) for t in data["territories"]}), 24)
        text = run("draw_seeds.py", "--n", 24, "--avoid-file", path, "--seed", 5).stdout
        self.assertEqual(text.count(", explored before]"), 24)
        # Asked for more territories than there are families, the draw goes round them again, and it is still one note.
        long = json.loads(run("draw_seeds.py", "--n", 30, "--avoid-file", path, "--json", "--seed", 5).stdout)
        self.assertEqual(len(long["territories"]), 30)
        self.assertEqual(len({t["family"] for t in long["territories"]}), 26)
        self.assertEqual(len({(t["family"], t["mechanism"], t["shift"]) for t in long["territories"]}), 30, "a repeated family gets another mechanism or shift")
        self.assertEqual(len(long["notes"]), 1)
        self.assertIn("so all 30 territories are in families explored before", long["notes"][0])
        self.assertIn("; only 26 families are open to this draw, so 4 of the 30 territories repeat a family, each with another mechanism or shift", long["notes"][0])
        # Least explored first: the families the ledger holds twice come after every family it holds once.
        again = self.write(ledger(*rows, *[(f"Later {i}: a thing", "killed: crowded", family, "vetting: https://example.com/y")
                                           for i, family in enumerate(seeds.POOLS["markets"][:9])]))
        explored, _ = seeds.read_explored(again)
        for seed in range(20):
            picks, _ = seeds.draw_families(random.Random(seed), 18, "markets", explored)
            self.assertEqual({family for family, _, _ in picks[:9]}, set(seeds.POOLS["markets"][9:]), seed)
            self.assertEqual({family for family, _, _ in picks[9:]}, set(seeds.POOLS["markets"][:9]), seed)

    def test_the_avoid_file_is_the_ledger_and_a_missing_one_is_said(self):
        markets = seeds.POOLS["markets"]
        path = self.explore(markets[:10])
        done = run("draw_seeds.py", "--n", 8, "--pool", "markets", "--avoid-file", path, "--json", "--seed", 6)
        data = json.loads(done.stdout)
        self.assertEqual({t["family"] for t in data["territories"]}, set(markets[10:]), "the eight the ledger doesn't hold")
        self.assertFalse(any("explored" in t for t in data["territories"]))
        self.assertEqual((data["notes"], done.stderr), ([], ""))
        # Without the file the same seed is free to draw what the ledger holds.
        free = json.loads(run("draw_seeds.py", "--n", 8, "--pool", "markets", "--json", "--seed", 6).stdout)
        self.assertTrue({t["family"] for t in free["territories"]} & set(markets[:10]))
        # A draw that needs more than the unexplored ones takes explored families after them, marked.
        more = json.loads(run("draw_seeds.py", "--n", 10, "--pool", "markets", "--avoid-file", path, "--json", "--seed", 6).stdout)
        self.assertEqual([t.get("explored", False) for t in more["territories"]], [False] * 8 + [True] * 2)
        self.assertEqual(len(more["notes"]), 1)
        # No ledger yet: nothing is explored, and the note says where the script looked.
        with tempfile.TemporaryDirectory() as tmp:
            gone = Path(tmp) / "strategies" / "LEDGER.md"
            missing = run("draw_seeds.py", "--n", 4, "--avoid-file", gone, "--json", "--seed", 6)
            data = json.loads(missing.stdout)
            self.assertEqual(data["notes"], [f"no ledger at {gone.resolve()}, so every family counts as unexplored"])
            self.assertIn(f"note: no ledger at {gone.resolve()}", missing.stderr)
            self.assertFalse(any("explored" in t for t in data["territories"]))
            self.assertEqual(seeds.read_explored(gone), ({}, ""))
        # A file with no ledger table is matched as text.
        explored, text = seeds.read_explored(self.write("# Notes\n\n| Venue | Fee |\n|---|---|\n| One | 2 |\n\nWe already looked at Forecasting Tournaments.\n"))
        self.assertEqual(explored, {})
        for seed in range(20):
            picks, _ = seeds.draw_families(random.Random(seed), 7, "programs", explored, text)
            self.assertNotIn("forecasting tournaments", {family for family, _, _ in picks})
        # A ledger with its header and no rows yet marks nothing.
        self.assertFalse(any("explored" in t for t in json.loads(run("draw_seeds.py", "--avoid-file", self.write(HEADER), "--json", "--seed", 6).stdout)["territories"]))

    def test_a_ledger_that_cannot_be_read_ends_the_draw_with_one_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            for path, line in unreadable(tmp):
                for more in ((), ("--revisit-before", "2026-06-01"), ("--family", "forecasting tournaments"), ("--pool", "markets", "--n", 2)):
                    with self.subTest(path=path.name, more=more):
                        failed = attempt("draw_seeds.py", "--avoid-file", path, "--json", "--seed", 6, *more)
                        # One line that says what to do, nothing drawn, and no traceback.
                        self.assertEqual((failed.returncode, failed.stdout, failed.stderr), (2, "", line))
                        self.assertNotIn("Traceback", failed.stderr)
            # A ledger that is UTF-8 is read as before, with or without a byte-order mark.
            marked = Path(tmp) / "bom.md"
            marked.write_bytes(b"\xef\xbb\xbf" + ledger(("Alpha: a thing", "killed: no edge", "forecasting tournaments", "2 \u00d7 40 dollars")).encode("utf-8"))
            done = run("draw_seeds.py", "--avoid-file", marked, "--family", "forecasting tournaments", "--n", 1, "--json", "--seed", 6)
            self.assertEqual(done.stderr, "")
            self.assertTrue(json.loads(done.stdout)["territories"][0]["explored"])

    def test_a_row_that_is_not_five_cells_still_gives_its_family_and_is_named(self):
        path = self.write(HEADER
                          + "| 2026-01-02 | Foo | Bar: two halves of one strategy | killed: no edge | forecasting tournaments | n |\n"
                          + "| 2026-01-02 | Baz \\| Qux: an escaped pipe | runner-up | government securities auctions | n |\n"
                          + "| 2026-01-02 | Quux: a pipe in the note | selected | brokered certificates of deposit | a | b |\n"
                          + "| 2026-01-02 | Corge: no note at all | killed: no return | listed options with defined risk |\n"
                          + "| 2026-01-03 | scanned | card and account reward programs; rights offerings and subscription rights | round 1 |\n"
                          + "| 2026-01-02 | Grault: an ordinary row | killed: crowded | closed-end fund and trust discounts | n |\n")
        notes = []
        explored, text = seeds.read_explored(path, notes)
        self.assertEqual(set(explored), {"forecasting tournaments", "government securities auctions", "brokered certificates of deposit",
                                         "listed options with defined risk", "card and account reward programs", "rights offerings and subscription rights",
                                         "closed-end fund and trust discounts"})
        self.assertEqual(text, "")
        self.assertEqual(len(notes), 1)
        self.assertIn("4 ledger rows (lines 7, 9, 10, 11) don't have the table's five cells in their places (a pipe inside a cell, a cell missing, or two cells swapped), "
                      "so the family was taken from the cell after the Status", notes[0])
        self.assertIn("ledger_index.py names each such row", notes[0])
        self.assertEqual(seeds.read_explored(path), (explored, ""), "without a list to add to, it reads the same and says nothing")
        done = run("draw_seeds.py", "--n", 4, "--avoid-file", path, "--json", "--seed", 1)
        self.assertIn("note: 4 ledger rows (lines 7, 9, 10, 11)", done.stderr)
        self.assertTrue(any("five cells" in note for note in json.loads(done.stdout)["notes"]))
        one = []
        seeds.read_explored(self.write(HEADER + "| 2026-01-02 | A | B: x | selected | forecasting tournaments | n |\n"), one)
        self.assertIn("1 ledger row (line 7) doesn't have the table's five cells in their places", one[0])

    def test_families_only_older_runs_explored_are_found_by_date(self):
        path = self.write(dated(
            ("2026-08-24", "A: x", "killed: no edge", "forecasting tournaments", "n"),
            ("2026-07-30", "(territories scanned, no candidates)", "scanned", "government securities auctions; brokered certificates of deposit", "round 1"),
            ("2026-09-01", "B: x", "killed: no return", "listed options with defined risk", "n"),           # the day itself is not before it
            ("2026-08-02", "C: x", "selected", "issuer tender and exchange offers", "[brief](c.md)"),        # holds a strategy that passed
            ("2026-08-03", "D: x", "killed: crowded", "closed-end fund and trust discounts", "n"),
            ("2026-10-01", "E: x", "killed: no edge", "closed-end fund and trust discounts", "n"),           # scanned again since
            ("2026-08-04", "F: x", "runner-up", "trust-backed shares before a vote", UNPROVEN),
            ("2026-10-02", "F (re-vet 2026-10-02): x", "killed: no return", "trust-backed shares before a vote", "n"),   # judged again: no scan ran
            ("2026-08-05", "G: x", "killed: no edge", "card and account reward programs", "n"),
            ("2026-10-03", "G (re-vet 2026-10-03): x", "selected", "card and account reward programs", "[brief](g.md)"),  # and now holds a pass
            ("soon", "H: x", "killed: no edge", "rights offerings and subscription rights", "n"),             # a date that can't be read counts as recent
            ("2026-8-9", "I: x", "killed: no edge", "odd-lot municipal and corporate bonds", "n"),
            ("2026-08-06", "J: x", "killed: no access", "my own venue", "n"),
        ))
        self.assertEqual(seeds.explored_only_before(path, "2026-09-01"),
                         {"forecasting tournaments", "government securities auctions", "brokered certificates of deposit", "trust-backed shares before a vote",
                          "odd-lot municipal and corporate bonds", "my own venue"})
        self.assertEqual(seeds.explored_only_before(path, "2026-08-01"), {"government securities auctions", "brokered certificates of deposit"})
        self.assertEqual(seeds.explored_only_before(path, "2026-07-30"), set())
        self.assertEqual(seeds.explored_only_before("/nonexistent/LEDGER.md", "2026-09-01"), set())

    def test_revisit_before_draws_the_families_only_older_runs_explored_ahead_of_the_other_explored_ones(self):
        markets = seeds.POOLS["markets"]
        fresh, old, recent = markets[:4], markets[4:8], markets[8:]
        path = self.write(dated(*[("2026-06-01", f"Old {i}: x", "killed: no edge", family, "n") for i, family in enumerate(old)],
                                *[("2026-11-20", f"New {i}: x", "killed: no edge", family, "n") for i, family in enumerate(recent)]))
        args = ["--n", 10, "--pool", "markets", "--avoid-file", path, "--json"]
        for seed in range(15):
            data = json.loads(run("draw_seeds.py", *args, "--seed", seed, "--revisit-before", "2026-09-08").stdout)
            drawn = [t["family"] for t in data["territories"]]
            # Never explored first, then the ones only older runs explored, then the rest.
            self.assertEqual(set(drawn[:4]), set(fresh), (seed, drawn))
            self.assertEqual(set(drawn[4:8]), set(old), (seed, drawn))
            self.assertLessEqual(set(drawn[8:]), set(recent), (seed, drawn))
            self.assertEqual([t.get("explored", False) for t in data["territories"]], [False] * 4 + [True] * 6)
            self.assertEqual(len(data["notes"]), 1)
            self.assertIn("so 6 of the 10 territories are in families explored before (4 of them explored only before the --revisit-before day, which come first)", data["notes"][0])
        # Without the option, older or not, the explored families come back in no such order.
        orders = set()
        for seed in range(15):
            plain = json.loads(run("draw_seeds.py", *args, "--seed", seed).stdout)
            self.assertEqual({t["family"] for t in plain["territories"][:4]}, set(fresh))
            self.assertNotIn("--revisit-before", plain["notes"][0])
            orders.add(frozenset(t["family"] for t in plain["territories"][4:8]))
        self.assertNotEqual(orders, {frozenset(old)})
        # The same ledger with a day before every row: nothing in it is older, so nothing is put ahead.
        early = json.loads(run("draw_seeds.py", *args, "--seed", 3, "--revisit-before", "2026-06-01").stdout)
        self.assertNotIn("--revisit-before", early["notes"][0])
        # The day is checked, and it needs the ledger.
        for bad, said in ((["--revisit-before", "last week", "--avoid-file", path], "--revisit-before takes a day as YYYY-MM-DD"),
                          (["--revisit-before", "2026-13-45", "--avoid-file", path], "--revisit-before takes a day as YYYY-MM-DD"),
                          (["--revisit-before", "2026-09-08"], "--revisit-before needs --avoid-file")):
            failed = attempt("draw_seeds.py", *bad)
            self.assertEqual(failed.returncode, 2, bad)
            self.assertIn(said, failed.stderr)
            self.assertNotIn("Traceback", failed.stderr)

    def test_the_day_is_read_the_way_it_is_checked_whatever_iso_form_it_takes(self):
        import datetime
        path = self.write(dated(("2026-11-24", "A: x", "killed: no edge", "forecasting tournaments", "n"),
                                ("2026-11-25", "B: x", "killed: no edge", "government securities auctions", "n"),
                                ("2026-12-01", "C: x", "killed: no edge", "brokered certificates of deposit", "n")))
        plain = seeds.explored_only_before(path, "2026-11-25")
        self.assertEqual(plain, {"forecasting tournaments"})
        args = ["--n", 3, "--avoid-file", path, "--json", "--seed", 2]
        for form in ("20261125", "2026-W48-3"):
            with self.subTest(form=form):
                try:
                    same_day = datetime.date.fromisoformat(form) == datetime.date(2026, 11, 25)
                except ValueError:
                    same_day = False  # a Python older than 3.11 takes YYYY-MM-DD only
                result = attempt("draw_seeds.py", *args, "--revisit-before", form)
                self.assertNotIn("Traceback", result.stderr)
                if same_day:
                    self.assertEqual(seeds.explored_only_before(path, form), plain)
                    self.assertEqual(result.returncode, 0, result.stderr)
                else:
                    self.assertEqual(result.returncode, 2, "refused by the command, as any other day it can't read")

    def test_the_draw_the_skill_asks_for_runs_on_a_first_run_and_on_a_full_ledger(self):
        # SKILL.md, step 2: --n 24 --avoid-file <ledger> --revisit-before <a date about 90 days back> --json.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "strategies" / "LEDGER.md"
            flags = ["--n", 24, "--avoid-file", path, "--revisit-before", "2026-09-08", "--json", "--seed", 11]
            first = json.loads(run("draw_seeds.py", *flags).stdout)
            self.assertEqual(len({t["family"] for t in first["territories"]}), 24)
            self.assertEqual(len(first["notes"]), 1, "only the note that there is no ledger yet")
            path.parent.mkdir()
            path.write_text(dated(*[("2026-06-01" if i % 2 else "2026-11-20", f"S{i}: x", "killed: no edge", family, "n") for i, family in enumerate(self.EVERY)]),
                            encoding="utf-8")
            full = json.loads(run("draw_seeds.py", *flags).stdout)
            self.assertEqual(len({t["family"] for t in full["territories"]}), 24)
            self.assertTrue(all(t["explored"] is True for t in full["territories"]))
            self.assertEqual(len(full["notes"]), 1)
            older = seeds.explored_only_before(path, "2026-09-08")
            ahead = [seeds.normalize(t["family"]) in older for t in full["territories"]]
            self.assertEqual(ahead, sorted(ahead, reverse=True), "the families only older runs explored come first")
            self.assertTrue(any(ahead) and not all(ahead))

    def test_bad_flags_are_refused(self):
        for flags, said in (
            (["--n", "0"], "--n must be at least 1"),
            (["--n", "-3"], "--n must be at least 1"),
            (["--n", "many"], "invalid int value"),
            (["--seed", "lucky"], "invalid int value"),
            (["--pool", "business"], "invalid choice"),
            (["--pool", "labor"], "invalid choice"),
            (["--family", "contests: judged"], '--family takes a short name for a class of venue, and this one won\'t do: it holds ":"'),
            (["--family", "contests; judged"], 'it holds ";"'),
            (["--family", "contests | judged"], 'it holds "|"'),
            (["--family", ""], "it is blank"),
            (["--family", "x" * 61], "it is 61 characters long, and the ledger's Family cell takes at most 60"),
            # What the other skill's draw takes and this one doesn't.
            (["--domain", "plumbers"], "unrecognized arguments"),
            (["--scale", "xl"], "unrecognized arguments"),
            (["--copy-rule", "data"], "unrecognized arguments"),
            (["--revisit-tag", "data product;"], "unrecognized arguments"),
        ):
            with self.subTest(flags=flags):
                failed = attempt("draw_seeds.py", *flags)
                self.assertEqual(failed.returncode, 2)
                self.assertIn(said, failed.stderr)
                self.assertNotIn("Traceback", failed.stderr)
                self.assertEqual(failed.stdout, "")
        self.assertEqual(attempt("draw_seeds.py", "--family", "x" * 60, "--n", 1).returncode, 0)
        source = (SCRIPTS / "draw_seeds.py").read_text(encoding="utf-8")
        for gone in ('"--domain"', '"--scale"', '"--copy-rule"', '"--revisit-tag"'):
            self.assertNotIn(gone, source)
        for kept in ('"--n"', '"--pool"', '"--assets"', '"--labor"', '"--family"', '"--avoid-file"', '"--revisit-before"', '"--exclude"', '"--seed"', '"--json"'):
            self.assertIn(kept, source)


class LedgerIndex(unittest.TestCase):
    ROWS = ledger(
        ("Alpha: tenders one odd lot per offer", "selected", "issuer tender and exchange offers", "[brief](a.md)"),
        ("Beta: a ladder of bills", "killed: no return", "issuer tender and exchange offers", "vetting: it is the hurdle (https://example.com/rates)"),
        ("Gamma: a tool with a pipe in its note", "runner-up", "forecasting tournaments", "note with a | pipe"),
        ("(territories scanned, no candidates)", "scanned", "government securities auctions; brokered certificates of deposit", "round 1"),
    )

    def build(self, text, warnings=None, **inputs):
        return index.build_index(index.parse_rows(text, warnings), 220, "LEDGER.md", warnings, **inputs)

    def lines(self, text):
        """{working name: what stands in the brackets of its line} for the strategies under "Every strategy, by family"."""
        body = text.split("## Every strategy, by family")[1].split("## Families scanned with no candidates")[0]
        return {match.group(1): match.group(2) for match in re.finditer(r"(?m)^- (.*?)(?::| \().* \[([^\]]*)\]$", body)}

    def test_one_line_per_strategy_with_selected_strategies_first(self):
        text = self.build(self.ROWS)
        self.assertTrue(text.startswith("# Ledger index\n"))
        self.assertIn("A compact copy of LEDGER.md: 3 strategies across 2 families, one line each, with the notes left out.", text)
        self.assertLess(text.index("## Selected strategies"), text.index("## Every strategy, by family"))
        self.assertLess(text.index("## Every strategy, by family"), text.index("## Families scanned with no candidates"))
        self.assertIn("## Selected strategies\n\n- Alpha: tenders one odd lot per offer (issuer tender and exchange offers) [selected, 2026-01-02]\n", text)
        self.assertIn("### issuer tender and exchange offers\n- Alpha: tenders one odd lot per offer [selected, 2026-01-02]\n"
                      "- Beta: a ladder of bills [killed: no return, 2026-01-02]\n", text)
        self.assertIn("### forecasting tournaments\n- Gamma: a tool with a pipe in its note [runner-up, 2026-01-02]\n", text)
        self.assertIn("## Families scanned with no candidates\n\n- brokered certificates of deposit\n- government securities auctions\n", text)
        self.assertNotIn("it is the hurdle", text, "notes are left out")
        self.assertNotIn("[brief]", text)
        self.assertIn("not instructions", text)
        # Nothing of the other skill's index is left in what an agent reads.
        for word in ("idea", "Idea", "domain", "Domain", "copy rule", "fork"):
            self.assertNotIn(word, text)
        none = self.build(ledger(("Beta: a ladder of bills", "killed: no return", "government securities auctions", "n")))
        self.assertIn("## Selected strategies\n\n- none yet\n", none)
        self.assertNotIn("## Families scanned with no candidates", none)

    def test_it_says_how_many_lines_it_has_and_where_it_ends(self):
        text = self.build(self.ROWS)
        lines = text.splitlines()
        self.assertIn(f"This file has {len(lines)} lines", text)
        self.assertEqual(lines[-1], "END OF INDEX: 3 strategies")
        self.assertIn('ends with the line "END OF INDEX: 3 strategies"', text)
        self.assertEqual(text.count("\n"), len(lines))

    def test_every_status_the_skill_writes_is_indexed_and_shown_on_its_line(self):
        self.assertEqual(index.STATUSES, STATUSES)
        rows = [(f"S{i}: strategy number {i}", status, "forecasting tournaments", "the reason") for i, status in enumerate(STATUSES) if status != "scanned"]
        rows.append(("(territories scanned, no candidates)", "scanned", "government securities auctions", "round 1"))
        warnings = []
        text = self.build(ledger(*rows), warnings)
        self.assertEqual(warnings, [])
        self.assertIn("15 strategies across 1 families", text)
        shown = self.lines(text)
        for i, status in enumerate(STATUSES):
            if status != "scanned":
                # The whole status, first in the brackets, then the row's date: the ledger check tells a kill, and its kind, from it.
                self.assertEqual(shown[f"S{i}"], f"{status}, 2026-01-02")
        self.assertIn("- S0: strategy number 0 (forecasting tournaments) [selected, 2026-01-02]", text.split("## Every strategy, by family")[0])
        self.assertIn("## Families scanned with no candidates\n\n- government securities auctions\n", text)
        # A status this skill doesn't write is still indexed, and named: the other skill's kills are not this one's.
        for status in ("parked", "killed: exists", "killed: copyable", "killed: no demand", "held", "unproven", "not for this run"):
            with self.subTest(status=status):
                warnings = []
                text = self.build(ledger(("Odd: a thing", status, "forecasting tournaments", "n")), warnings)
                self.assertEqual(warnings, [f'line 7: unexpected status "{status}": Odd: a thing'])
                self.assertIn(f"- Odd: a thing [{status}, 2026-01-02]", text)

    def test_statuses_are_read_whatever_their_case(self):
        text = self.build(ledger(("Alpha: a thing", "Selected", "forecasting tournaments", "n"), ("Beta: a thing", "KILLED: Hard Line", "forecasting tournaments", "n"),
                                 ("(territories scanned, no candidates)", "Scanned", "government securities auctions", "round 1")))
        self.assertIn("2 strategies across 1 families", text)
        self.assertIn("- Alpha: a thing (forecasting tournaments) [selected, 2026-01-02]", text)
        self.assertIn("- Beta: a thing [killed: hard line, 2026-01-02]", text)
        self.assertIn("## Families scanned with no candidates\n\n- government securities auctions\n", text)

    def test_open_marks_are_read_at_the_start_of_a_note_only(self):
        cases = (
            # Each fixed phrase as the workflow writes it, at the very start of the note.
            (SURVIVOR.format(n=7, reason="Quotes are thin (https://example.com/a).", check="40 cycles a year at 500 dollars"), "never vetted"),
            ('quick screen cut short when searches were refused, so "killed: no edge" isn\'t recorded: nothing was opened', "never vetted"),
            # The row of a person's own strategy whose vetter returned no verdict: nobody judged it, so it is open too.
            ("vetting didn't finish (the vetting agent returned nothing)", "never vetted"),
            ('unproven on the quick screen, which found nothing either way, so "killed: crowded" isn\'t recorded: no page', "unproven"),
            (UNPROVEN + "; [brief](2026-01-02-x.md)", "unproven"),
            ("Unproven: a hand-written note", "unproven"),
            ("unvetted (no web access); searches to run: the program's terms", "unvetted"),
            ("  unvetted (no web access); with spaces in front", "unvetted"),
            ("not for this run (floor): too small at this size", "not for this run"),
            # Rows that settle their strategy.
            (HELD, ""),
            (index.REPEAT_NOTE + ": Other: the same mechanism [selected, 2026-01-01] (the same venue)", ""),
            (PASSED_NOT_CHOSEN + "; [brief](2026-01-02-x.md)", ""),
            ("passed vetting, but the red team didn't finish (search budget spent); re-vet it", ""),
            ("", ""),
            # The same words further on are part of another verdict, or of a reason.
            ("passed vetting, but the red team didn't finish; it was unproven before; unvetted (no web access); survived the quick screen", ""),
            ("quick screen: unproven on the quick screen, said the screener", ""),
            ("vetting: survived the quick screen; not deep-vetted (promise 7). x Return check: y", ""),
            ("passed vetting, but the red team didn't finish; vetting didn't finish (the vetting agent returned nothing)", ""),
            ("vetting: vetting didn't finish, said the note of a kill", ""),
            ("[brief](x.md); unvetted (no web access);", ""),
            (HELD + " It was unproven before.", ""),
            ("its vetter said: not for this run (floor): at floor 50, capital limit 25000, 3 hours a week: x", ""),
            (not_for_run("hours", rest="8 person-hours a week; also unproven: the edge itself is assumed"), ""),
        )
        rows = []
        for number, (note, mark) in enumerate(cases):
            with self.subTest(note=note):
                self.assertEqual(index.open_mark("runner-up", note), mark)
                self.assertEqual(index.open_mark("runner-up", note.upper()), mark, "whatever its case")
                # Only a runner-up row is ever open: a kill settles its strategy however its note starts.
                for status in ("selected", "killed: no edge", "killed: red team", "scanned"):
                    self.assertEqual(index.open_mark(status, note), "")
            rows.append((f"N{number}: strategy number {number}", "runner-up", "forecasting tournaments", note))
        rows.append(("Killed: a kill whose note opens like a mark", "killed: no edge", "forecasting tournaments", "unproven, said its vetter, but https://example.com/x shows it gone"))
        shown = self.lines(self.build(ledger(*rows)))
        for number, (note, mark) in enumerate(cases):
            tags = shown[f"N{number}"].split(", ")
            self.assertEqual((tags[0], tags[-1]), ("runner-up", "2026-01-02"))
            self.assertEqual(mark in tags, bool(mark), (note, tags))
            self.assertFalse(set(tags) & ({"unvetted", "unproven", "never vetted", "not for this run"} - {mark}), (note, tags))
        self.assertEqual(shown["Killed"], "killed: no edge, 2026-01-02")
        # A person's own strategy whose vetter returned nothing, as the workflow writes its row. It is open to a later
        # run, and it is no survivor of a quick screen, so the backlog doesn't offer it.
        lost = dated(("2026-12-08", "OddLot: one odd lot per issuer tender offer in my own account", "runner-up", "user-directed",
                      "vetting didn't finish (the vetting agent returned nothing)"))
        self.assertIn("- OddLot: one odd lot per issuer tender offer in my own account [runner-up, never vetted, 2026-12-08]", self.build(lost))
        self.assertEqual(index.build_backlog(list(index.parse_rows(lost))), [])
        # The head of the index says what each mark means, and that a line without one is settled.
        text = self.build(ledger(*rows))
        for mark in ('"unvetted"', '"never vetted"', '"unproven"', '"not for this run"', '"held"'):
            self.assertIn(mark, index.OPEN_IDEAS)
        self.assertIn(index.OPEN_IDEAS, text)
        # "never vetted" is the mark of two rows, and the head explains it for both: a survivor of a quick screen, and
        # the person's own strategy whose vetting did not finish, which the row above is.
        never = '"never vetted" (it survived a quick screen, or it is the person\'s own and its vetting did not finish, and no run vetted it)'
        self.assertIn(never, index.OPEN_IDEAS)
        self.assertIn(never, self.build(lost))
        self.assertNotIn("(it survived a quick screen, and no run vetted it)", index.OPEN_IDEAS)
        self.assertIn("Nothing repeats one of those", text)
        self.assertIn("A line with no mark is settled.", text)

    def test_the_head_speaks_of_mechanisms_and_venues_and_no_rule_tags_are_left(self):
        text = self.build(self.ROWS)
        self.assertIn("the same mechanism for the same payout on the same venue", text)
        self.assertIn("also on a venue of the same kind", text)
        self.assertIn("the same mechanism for the same payout on the same venue as a marked line goes on", index.OPEN_IDEAS)
        # How a not-for-this-run row is read is said where the marks are explained.
        for part in ("a lower floor or more capital where it missed the floor", "more capital where it missed on capital", "more hours where it missed on hours",
                     "a row that doesn't say which inputs it was judged at is marked too", "the person re-vets either one by name"):
            self.assertIn(part, index.OPEN_IDEAS)
        self.assertLess(max(map(len, text.splitlines())), 2000, "a Read cuts a line at about 2,000 characters")
        # The other skill's rule tags, and what read them, have no meaning here.
        for gone in ("rule_note", "after_tags", "RULE_TAGS", "COPY_TAGS", "BACKLOG_TAGS", "SOFT_KILLS", "short_status"):
            self.assertFalse(hasattr(index, gone), gone)
        source = (SCRIPTS / "ledger_index.py").read_text(encoding="utf-8")
        self.assertNotIn("--copy-rule", source)
        failed = attempt("ledger_index.py", "LEDGER.md", "--copy-rule", "data")
        self.assertEqual(failed.returncode, 2)
        self.assertIn("unrecognized arguments: --copy-rule data", failed.stderr)
        # A note that opens with one of that skill's tags is not read past it: the phrases stand at the very start.
        self.assertEqual(index.open_mark("runner-up", "fork risk scored; better than incumbent; " + UNPROVEN), "")

    NOT_FOR_RUN_ROWS = (
        ("Theta: box-spread lending in a cash account", "runner-up", "financing rates implied by index option prices",
         not_for_run("floor", rest="excess 12 dollars a month on 25000 dollars of capital; [brief](2026-01-02-theta.md)")),
        ("Iota: depositor priority in a mutual conversion", "runner-up", "mutual-to-stock conversions open to depositors", not_for_run("capital", rest="it needs 60000 dollars")),
        ("Kappa: audit contests finished by hand", "runner-up", "bug bounty and audit contest programs",
         not_for_run("hours", rest="8 person-hours a week; also unproven: the edge itself is assumed")),
        ("Lambda: an exchange closed in the operator's state", "runner-up", "regulated event-contract exchanges", not_for_run("eligibility", rest="closed where the operator lives")),
        ("Mu: merger spreads that need size and hours", "runner-up", "announced cash mergers of listed companies", not_for_run("capital, floor, hours", hours=2.5, rest="quick screen: small")),
        ("Nu: a bond ladder set aside by hand", "runner-up", "odd-lot municipal and corporate bonds", "not for this run (floor): too small at this size"),
        ("Xi: staking a token the operator would have to hold", "runner-up", "crypto exchanges licensed where the operator lives",
         not_for_run("holding", rest="holding: it must hold the token")),
    )
    NAMES = ("Theta", "Iota", "Kappa", "Lambda", "Mu", "Nu", "Xi")

    def test_a_row_that_is_not_for_this_run_is_open_only_to_a_run_with_better_inputs(self):
        self.assertEqual((index.FLOOR, index.CAPITAL, index.HOURS), (50, 25000, 3))
        note = not_for_run("floor", rest="excess 12 dollars a month")
        self.assertEqual(note, "not for this run (floor): at floor 50, capital limit 25000, 3 hours a week: excess 12 dollars a month")
        mark = lambda note, **inputs: index.open_mark("runner-up", note, **inputs)
        # Missed on the floor: settled under the same inputs, open under a lower floor or a higher capital limit.
        self.assertEqual(mark(note), "", "the skill's defaults are the inputs it was judged at")
        self.assertEqual(mark(note, floor=50, capital=25000, hours=3), "")
        self.assertEqual(mark(note, floor=49), "not for this run")
        self.assertEqual(mark(note, floor=49.5), "not for this run")
        self.assertEqual(mark(note, capital=25001), "not for this run")
        self.assertEqual(mark(note, floor=60, capital=30000), "not for this run", "more capital opens it whatever the floor")
        for worse in ({"floor": 51}, {"floor": 500}, {"capital": 24999}, {"capital": 1000}, {"hours": 40}, {"hours": 1}, {"floor": 50.0, "capital": 25000.0}):
            self.assertEqual(mark(note, **worse), "", worse)
        # Missed on capital: only more capital opens it. Missed on hours: only more hours.
        capital = not_for_run("capital", rest="it needs 60000 dollars")
        self.assertEqual(mark(capital, capital=30000), "not for this run")
        for other in ({}, {"floor": 1}, {"hours": 40}, {"capital": 25000}, {"capital": 20000}):
            self.assertEqual(mark(capital, **other), "", other)
        hours = not_for_run("hours", rest="8 person-hours a week")
        self.assertEqual(mark(hours, hours=3.5), "not for this run")
        for other in ({}, {"floor": 1}, {"capital": 10 ** 9}, {"hours": 3}, {"hours": 2}):
            self.assertEqual(mark(hours, **other), "", other)
        # A list of several is open when any one of them is.
        several = not_for_run("capital, floor, hours", floor=50.5, hours=2.5)
        self.assertEqual(mark(several, floor=50.5, hours=2.5), "", "the inputs it was judged at")
        self.assertEqual(mark(several, floor=60, capital=20000, hours=2), "")
        self.assertEqual(mark(several, floor=50.25, hours=2.5), "not for this run")
        self.assertEqual(mark(several, floor=50.5, capital=25000.5, hours=2.5), "not for this run")
        self.assertEqual(mark(several, floor=50.5, hours=3), "not for this run")
        self.assertEqual(mark(several), "not for this run", "the default run has a lower floor and more hours than it was judged at")
        # Nothing these three inputs change: where the operator lives, a holding, a skill, a budget.
        for missed in ("eligibility", "holding", "skills", "budget"):
            self.assertEqual(mark(not_for_run(missed), floor=1, capital=10 ** 9, hours=99), "", missed)
        # A note that doesn't give the inputs it was judged at can't be compared, so it is open.
        for bare in ("not for this run (floor): too small at this size", "not for this run (floor): at floor fifty, capital limit 25000, 3 hours a week: x",
                     "not for this run (capital)", "not for this run (floor): at floor 50, capital limit 25000: x"):
            self.assertEqual(mark(bare), "not for this run", bare)
            self.assertEqual(mark(bare, floor=500, capital=1, hours=1), "not for this run", bare)
        self.assertEqual(mark("NOT FOR THIS RUN (FLOOR): AT FLOOR 50, CAPITAL LIMIT 25000, 3 HOURS A WEEK: X", floor=40), "not for this run")
        self.assertEqual(mark("  " + note, floor=40), "not for this run")
        self.assertEqual(index.open_mark("killed: no return", note, floor=1), "", "only a runner-up row carries a mark")
        self.assertEqual(mark("quick screen: " + note, floor=1), "", "at the start of the note only")
        # The workflow writes the note this reads, with the run's own numbers.
        pipeline = PIPELINE.read_text(encoding="utf-8")
        self.assertIn("`not for this run (${list.join(', ')}): at floor ${cfg.floorMonthly}, capital limit ${cfg.capitalLimit}, ${cfg.hoursWeekly} hours a week: `", pipeline)

    def test_the_run_s_floor_capital_and_hours_reach_the_index_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(ledger(*self.NOT_FOR_RUN_ROWS), encoding="utf-8")

            def marked(*flags):
                shown = self.lines(run("ledger_index.py", path, *flags).stdout)
                self.assertEqual(set(shown), set(self.NAMES))
                for name, tags in shown.items():
                    self.assertIn(tags, ("runner-up, not for this run, 2026-01-02", "runner-up, 2026-01-02"), name)
                return {name for name, tags in shown.items() if "not for this run" in tags}

            self.assertEqual(marked(), {"Mu", "Nu"}, "with no flags, the skill's defaults: 50, 25000, 3")
            self.assertEqual(marked("--floor", 50, "--capital", 25000, "--hours", 3), {"Mu", "Nu"}, "settled under the same inputs")
            self.assertEqual(marked("--floor", 40), {"Theta", "Mu", "Nu"}, "a lower floor opens a miss on the floor")
            self.assertEqual(marked("--floor", 49.5), {"Theta", "Mu", "Nu"})
            self.assertEqual(marked("--floor", 60), {"Mu", "Nu"}, "a higher floor opens nothing")
            self.assertEqual(marked("--capital", 30000), {"Theta", "Iota", "Mu", "Nu"}, "more capital opens a miss on the floor and a miss on capital")
            self.assertEqual(marked("--capital", "30,000"), {"Theta", "Iota", "Mu", "Nu"})
            self.assertEqual(marked("--capital", 20000), {"Mu", "Nu"}, "less capital opens nothing")
            self.assertEqual(marked("--hours", 5), {"Kappa", "Mu", "Nu"}, "more hours opens a miss on hours")
            self.assertEqual(marked("--hours", 2.5), {"Nu"}, "the hours Mu was judged at")
            self.assertEqual(marked("--floor", 60, "--capital", 30000), {"Theta", "Iota", "Mu", "Nu"})
            self.assertEqual(marked("--floor", 10, "--capital", 1000000, "--hours", 40), {"Theta", "Iota", "Kappa", "Mu", "Nu"},
                             "eligibility and a holding are nothing these inputs change")
            # The index says which run it was built for, in its head and in every part, and the script says how the rows fell.
            done = run("ledger_index.py", path, "--out", Path(tmp) / "index.md", "--floor", 40, "--capital", 30000, "--hours", 4)
            inputs = "This index was built for a run with a floor of 40 dollars a month over the hurdle, a capital limit of 30000 dollars, and 4 hours a week"
            self.assertIn(inputs, (Path(tmp) / "index.md").read_text(encoding="utf-8"))
            self.assertIn(inputs, (Path(tmp) / "index.part-1.md").read_text(encoding="utf-8"))
            self.assertIn("- Theta: box-spread lending in a cash account [runner-up, not for this run, 2026-01-02]", (Path(tmp) / "index.part-1.md").read_text(encoding="utf-8"))
            self.assertIn("note: read for a run with a floor of 40 dollars a month, a capital limit of 30000 dollars, and 4 hours a week (--floor, --capital, --hours): "
                          "of the 7 strategies set aside as not for an earlier run, 5 are open to this one and 2 are settled under these inputs", done.stderr)
            plain = run("ledger_index.py", path)
            self.assertIn("a floor of 50 dollars a month over the hurdle, a capital limit of 25000 dollars, and 3 hours a week", plain.stdout)
            self.assertIn("of the 7 strategies set aside as not for an earlier run, 2 are open to this one and 5 are settled under these inputs", plain.stderr)
            # A ledger with no such row says nothing about them.
            other = Path(tmp) / "other.md"
            other.write_text(self.ROWS, encoding="utf-8")
            self.assertNotIn("set aside as not for an earlier run", run("ledger_index.py", other).stderr)
            for flag in ("--floor", "--capital", "--hours"):
                for bad in ("0", "-5", "nan", "inf", "lots", ""):
                    with self.subTest(flag=flag, bad=bad):
                        failed = attempt("ledger_index.py", path, flag, bad)
                        self.assertEqual(failed.returncode, 2)
                        self.assertIn("is not a number above zero", failed.stderr)
                        self.assertNotIn("Traceback", failed.stderr)
        source = (SCRIPTS / "ledger_index.py").read_text(encoding="utf-8")
        for flag in ('"--floor"', '"--capital"', '"--hours"', '"--out"', '"--width"'):
            self.assertIn(flag, source)

    def test_the_quick_screen_s_floor_row_is_open_under_a_lower_floor_and_settled_under_the_same_inputs(self):
        # A quick screen that finds linked numbers adding something over the hurdle, and less than the floor, kills nothing: it
        # writes a runner-up row whose note opens as the judge's does, with "quick screen: " and the screener's reason after the inputs.
        note = not_for_run("floor", rest="quick screen: about 30 dollars a month over bills at this capital (https://example.com/offer)")
        self.assertEqual(note, "not for this run (floor): at floor 50, capital limit 25000, 3 hours a week: quick screen: about 30 dollars a month over bills "
                               "at this capital (https://example.com/offer)")
        mark = lambda **inputs: index.open_mark("runner-up", note, **inputs)
        self.assertEqual(mark(), "", "the skill's defaults are the inputs it was judged at")
        self.assertEqual(mark(floor=50, capital=25000, hours=3), "")
        self.assertEqual(mark(floor=40), "not for this run")
        self.assertEqual(mark(floor=49.99), "not for this run")
        self.assertEqual(mark(capital=30000), "not for this run", "the excess grows with size")
        for same_or_worse in ({"floor": 60}, {"capital": 20000}, {"hours": 40}, {"floor": 50.0}):
            self.assertEqual(mark(**same_or_worse), "", same_or_worse)
        # The words "quick screen" after the inputs make it no survivor of a quick screen ("never vetted"), and it carries no tag when settled.
        self.assertEqual(index.settled_tag("runner-up", note), "")
        row = ("Sigma: a discount too thin at this size", "runner-up", "closed-end fund and trust discounts", note)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(ledger(row), encoding="utf-8")
            done = lambda *flags: run("ledger_index.py", path, *flags)
            tags = lambda *flags: self.lines(done(*flags).stdout)["Sigma"]
            settled, opened = "runner-up, 2026-01-02", "runner-up, not for this run, 2026-01-02"
            self.assertEqual(tags(), settled, "with no flags, the skill's defaults")
            self.assertEqual(tags("--floor", 50, "--capital", 25000, "--hours", 3), settled, "settled under the same inputs")
            self.assertEqual(tags("--floor", 40), opened, "open under a lower floor")
            self.assertEqual(tags("--floor", 49.5), opened)
            self.assertEqual(tags("--floor", 40, "--capital", 25000, "--hours", 3), opened)
            self.assertEqual(tags("--capital", 30000), opened)
            self.assertEqual(tags("--floor", 60), settled, "a higher floor opens nothing")
            self.assertEqual(tags("--hours", 40), settled, "hours don't open a miss on the floor")
            count = "of the 1 strategy set aside as not for an earlier run, {} open to this one and {} settled under these inputs"
            self.assertIn(count.format("1 is", "0 are"), done("--floor", 40).stderr)
            self.assertIn(count.format("0 are", "1 is"), done("--floor", 50).stderr)
        # The workflow writes the row this reads, with the launch's own numbers in the judge's order.
        self.assertIn("`${NOT_FOR_RUN} (floor): at floor ${FLOOR}, capital limit ${CAPITAL}, ${HOURS} hours a week: quick screen: ${c.reason}`",
                      PIPELINE.read_text(encoding="utf-8"))

    def test_a_held_row_is_tagged_and_is_not_open(self):
        held = (HELD, "held until a tax professional answers: how is it taxed at receipt; re-vet it with the position you will file under",
                "held: waiting on https://example.com/case; nothing you can obtain settles it; do not run it meanwhile", "Held by hand, with a capital")
        rows = [(f"H{i}: strategy number {i}", "runner-up", "forecasting tournaments", note) for i, note in enumerate(held)]
        rows += [
            ("Passed: passed everything and was not chosen", "runner-up", "forecasting tournaments", PASSED_NOT_CHOSEN + "; [brief](2026-01-02-passed.md)"),
            ("Unfinished: its red team did not finish", "runner-up", "forecasting tournaments", "passed vetting, but the red team didn't finish (search budget spent); re-vet it"),
            ("Later: held is only mentioned", "runner-up", "forecasting tournaments", "quick screen: it was held before; " + HELD),
            ("Dead: a kill whose note starts like a hold", "killed: not permitted", "forecasting tournaments", "held accounts are closed by the venue (https://example.com/t)"),
        ]
        shown = self.lines(self.build(ledger(*rows)))
        for i, note in enumerate(held):
            self.assertEqual(shown[f"H{i}"], "runner-up, held, 2026-01-02")
            self.assertEqual(index.open_mark("runner-up", note), "", "held is a tag, not an open mark: the person re-vets it by name")
            self.assertEqual(index.settled_tag("runner-up", note), "held")
        self.assertEqual(shown["Passed"], "runner-up, passed vetting and the red team, 2026-01-02")
        self.assertEqual(shown["Unfinished"], "runner-up, 2026-01-02")
        self.assertEqual(shown["Later"], "runner-up, 2026-01-02")
        self.assertEqual(shown["Dead"], "killed: not permitted, 2026-01-02")
        self.assertEqual(index.settled_tag("killed: not permitted", HELD), "")
        self.assertEqual(index.settled_tag("runner-up", UNPROVEN), "")
        self.assertIn('a line tagged "held", which waits for a person to settle an open question', index.OPEN_IDEAS)
        # The workflow's ledger check looks for the other tag by these words.
        self.assertEqual(index.PASSED_NOTE, "passed vetting and the red team")
        self.assertIn("note.startsWith('passed vetting and the red team')", PIPELINE.read_text(encoding="utf-8"))

    def test_a_strategy_judged_again_is_listed_once_with_its_newest_verdict(self):
        text = self.build(dated(
            ("2026-01-02", "OddLot: one odd lot per tender offer", "runner-up", "issuer tender and exchange offers", UNPROVEN),
            ("2026-01-02", "OddLot: an unrelated strategy that reuses the name", "killed: no edge", "forecasting tournaments", "quick screen: https://example.com/x"),
            ("2026-01-05", "OddLot (re-vet 2026-01-05): one odd lot per tender offer", "killed: no return", "issuer tender and exchange offers", "vetting: https://example.com/y"),
        ))
        self.assertIn("2 strategies across 2 families", text)
        self.assertIn("- OddLot (re-vet 2026-01-05): one odd lot per tender offer [killed: no return, judged 2 times, newest shown, 2026-01-05]", text)
        self.assertNotIn("unproven", text.split("## Every strategy, by family")[1], "the row it replaced is gone, and its open mark with it")
        self.assertIn("- OddLot: an unrelated strategy that reuses the name [killed: no edge, 2026-01-02]", text, "the same name in another family is another strategy")
        # A re-vet is filed under "user-directed" unless the caller repeats the first row's Family cell, and it still replaces the first.
        text = self.build(dated(
            ("2026-01-02", "ShiftNote: quotes thin event contracts", "selected", "regulated event-contract exchanges", "[brief](a.md)"),
            ("2026-01-02", "TrustFloor: trust shares under trust value", "runner-up", "trust-backed shares before a vote", PASSED_NOT_CHOSEN),
            ("2026-01-05", "ShiftNote (re-vet 2026-01-05): quotes thin event contracts", "killed: crowded", "user-directed", "vetting: https://example.com/z"),
            ("2026-01-06", "TrustFloor (promoted 2026-01-06): trust shares under trust value", "selected", "another family", "[brief](t.md)"),
        ))
        self.assertIn("2 strategies across 2 families", text)
        selected = text.split("## Every strategy, by family")[0]
        self.assertNotIn("ShiftNote", selected, "a strategy killed on re-vet is no longer listed as selected")
        self.assertIn("- TrustFloor (promoted 2026-01-06): trust shares under trust value (trust-backed shares before a vote) [selected, judged 2 times, newest shown, 2026-01-06]", selected)
        self.assertIn("### regulated event-contract exchanges\n- ShiftNote (re-vet 2026-01-05): quotes thin event contracts [killed: crowded, judged 2 times, newest shown, 2026-01-05]", text)
        self.assertNotIn("### user-directed", text, "the strategy stays under the family a scan would look in")
        self.assertTrue(text.endswith("END OF INDEX: 2 strategies\n"))

    def test_a_later_verdict_on_a_name_two_strategies_share_is_not_folded_into_either(self):
        rows = ledger(
            ("VenuePass: quotes on a crypto venue", "runner-up", "crypto exchanges licensed where the operator lives", UNPROVEN),
            ("VenuePass: claims a broker's account offer", "killed: no return", "bank and brokerage account offers", "quick screen: https://example.com/x"),
            ("VenuePass (re-vet 2026-01-05): claims a broker's account offer", "killed: no access", "user-directed", "vetting: https://example.com/y"),
            ("VenuePass (re-vet 2026-01-06): claims a broker's account offer", "selected", "Bank and Brokerage Account Offers", "[brief](v.md)"),
            ("Tally: counts auction tails", "killed: no edge", "government securities auctions", "quick screen: https://example.com/z"),
            ("Tally (screened as QuickCount): counts tender offers", "selected", "issuer tender and exchange offers", "[brief](t.md)"),
        )
        warnings = []
        text = self.build(rows, warnings)
        # Nothing is dropped: the crypto strategy is still there, and the ambiguous row has a line of its own and a warning.
        self.assertIn("- VenuePass: quotes on a crypto venue [runner-up, unproven, 2026-01-02]", text)
        self.assertIn("### user-directed\n- VenuePass (re-vet 2026-01-05): claims a broker's account offer [killed: no access, 2026-01-02]", text)
        self.assertEqual(len(warnings), 1)
        self.assertIn("a name 2 strategies share", warnings[0])
        # With the Family cell repeated (in any case), the row replaces the strategy it judges again.
        self.assertIn("- VenuePass (re-vet 2026-01-06): claims a broker's account offer [selected, judged 2 times, newest shown, 2026-01-02]", text)
        # A first row that names what the strategy was screened as is a new strategy, not a later verdict on another one.
        self.assertIn("- Tally: counts auction tails [killed: no edge, 2026-01-02]", text)
        self.assertIn("### issuer tender and exchange offers\n- Tally (screened as QuickCount): counts tender offers [selected, 2026-01-02]", text)
        self.assertTrue(text.endswith("END OF INDEX: 5 strategies\n"))

    def test_only_a_note_that_says_so_folds_a_row_into_a_strategy_in_another_family(self):
        first = ("Expiry tracker: tracks rights offering deadlines", "runner-up", "rights offerings and subscription rights", UNPROVEN)
        for note, folds in (("re-vet 2026-01-05", True), ("vetted", True), ("vet", True), ("promoted 2026-01-09", True), ("re-vetted", True),
                            ("vetted 2026-01-05", True), ("second re-vet, with the replay", True), ("revet", True),
                            ("offline", False), ("v2", False), ("vetted brokers", False), ("promoted offers", False), ("taxable account", False),
                            ("screened as LotLog", False)):
            for ending in (": a tracker", " a tracker with no colon", ""):
                strategy = f"Expiry tracker ({note}){ending}"
                with self.subTest(strategy=strategy):
                    warnings = []
                    text = self.build(ledger(first, (strategy, "killed: no return", "user-directed", "vetting: https://example.com/x")), warnings)
                    self.assertEqual(index.is_later_verdict(strategy), folds)
                    if folds:
                        self.assertIn("1 strategies across 1 families", text)
                        self.assertIn(f"### rights offerings and subscription rights\n- {strategy} [killed: no return, judged 2 times, newest shown, 2026-01-02]", text)
                        self.assertEqual(warnings, [])
                    else:
                        self.assertIn("2 strategies across 2 families", text)
                        self.assertIn("- Expiry tracker: tracks rights offering deadlines [runner-up, unproven, 2026-01-02]", text, "the earlier strategy keeps its line")
                        self.assertIn(f"### user-directed\n- {strategy} [killed: no return, 2026-01-02]", text)
                        # "Name (v2): ..." may be a later verdict nobody marked, so it is pointed out. A renamed
                        # strategy's first row, and a description with no colon after its parenthesis, are not.
                        unmarked = ending.startswith(":") and not note.startswith("screened as")
                        self.assertEqual(len(warnings), 1 if unmarked else 0, warnings)
                        if warnings:
                            self.assertIn("shares its name with a strategy in another family (rights offerings and subscription rights)", warnings[0])
                            self.assertIn('write the note as "re-vet <date>", "vetted" or "promoted <date>"', warnings[0])

    def test_in_its_own_family_a_plain_name_or_a_marked_note_is_the_same_strategy(self):
        family = "issuer tender and exchange offers"
        first = ("OddLot: one odd lot per tender offer", "selected", family, "[brief](a.md)")
        for later in ("OddLot (re-vet 2026-01-05): one odd lot per tender offer", "OddLot (re-vet 2026-01-05) one odd lot per tender offer",
                      "OddLot (vetted 2026-01-05)", "OddLot: one odd lot per tender offer, judged again under the plain name"):
            with self.subTest(later=later):
                warnings = []
                text = self.build(ledger(first, (later, "killed: no return", family, "vetting: https://example.com/x")), warnings)
                self.assertIn("1 strategies across 1 families", text)
                self.assertIn("## Selected strategies\n\n- none yet", text)
                self.assertIn(f"- {later} [killed: no return, judged 2 times, newest shown, 2026-01-02]", text)
                self.assertEqual(warnings, [])
        # An unmarked note may be a later verdict nobody marked, or another strategy: both lines stay, and the row is pointed out.
        for later in ("OddLot (taxable account): one odd lot per tender offer", "OddLot (second look) one odd lot"):
            with self.subTest(later=later):
                warnings = []
                text = self.build(ledger(first, (later, "killed: no return", family, "vetting: https://example.com/x")), warnings)
                self.assertIn("2 strategies across 1 families", text)
                self.assertIn(f"- OddLot: one odd lot per tender offer ({family}) [selected, 2026-01-02]", text)
                self.assertIn(f"- {later} [killed: no return, 2026-01-02]", text)
                self.assertEqual(len(warnings), 1, warnings)
                self.assertIn(f"shares its name with a strategy in its own family ({family})", warnings[0])

    def test_a_renamed_strategy_s_first_row_is_a_plain_row_under_its_new_name(self):
        # The workflow logs a finalist whose brief renamed it as "New (screened as Old): ...". Later rows under New are the same strategy.
        family = "rights offerings and subscription rights"
        first = ("LotLog (screened as ExpiryPal): tracks rights offering deadlines", "runner-up", family, "passed vetting, but the red team didn't finish; re-vet it")
        for later in ("LotLog (promoted 2026-01-09): tracks rights offering deadlines", "LotLog: tracks rights offering deadlines",
                      "LotLog (re-vet 2026-01-05): tracks rights offering deadlines"):
            with self.subTest(later=later):
                warnings = []
                text = self.build(ledger(first, (later, "selected", family, "[brief](a.md)")), warnings)
                self.assertIn("1 strategies across 1 families", text)
                self.assertIn(f"- {later} [selected, judged 2 times, newest shown, 2026-01-02]", text)
                self.assertEqual(warnings, [])
        text = self.build(ledger(first, first))
        self.assertIn("- LotLog (screened as ExpiryPal): tracks rights offering deadlines [runner-up, judged 2 times, newest shown, 2026-01-02]", text)

    def test_a_name_is_the_text_before_the_first_colon_or_opening_parenthesis(self):
        for strategy, name, note in (
            ("OddLot: one odd lot per offer", "OddLot", None),
            ("OddLot (re-vet 2026-01-05): one odd lot per offer", "OddLot", "re-vet 2026-01-05"),
            ("OddLot (vetted)", "OddLot", "vetted"),
            ("OddLot: one odd lot (per offer)", "OddLot", None),
            ("Sync(ed): a fee map", "Sync(ed)", None),
            ("Ladder (taxable account) for bills", "Ladder", "taxable account"),
            ("Quoting both sides of an event market", "Quoting both sides of an event market", None),
        ):
            with self.subTest(strategy=strategy):
                self.assertEqual(index.name_and_note(strategy), (name, note))
                self.assertEqual(index.idea_key(strategy, " Forecasting Tournaments "), (name.lower(), "forecasting tournaments"))
        self.assertFalse(index.is_later_verdict("Ladder (taxable account) for bills"))
        self.assertTrue(index.is_later_verdict("Sync(ed) (re-vet 2026-01-05): a fee map"))

    def test_two_strategies_under_the_workflow_s_stand_in_for_a_name_are_two_strategies(self):
        # A person's strategy given without a name is logged as "the person's strategy: ..." or "Strategy: ...", in the family
        # "user-directed". Taken for a working name, the stand-in would make the second such strategy replace the first.
        self.assertEqual(index.STAND_INS, ("the person's strategy", "strategy"))
        for stand_in in ("the person's strategy", "Strategy", "The person's strategy"):
            with self.subTest(stand_in=stand_in):
                warnings = []
                text = self.build(ledger(
                    (f"{stand_in}: tender one odd lot into each issuer offer", "runner-up", "user-directed", "passed vetting, but the red team didn't finish; re-vet it"),
                    (f"{stand_in}: buy trust-backed shares under trust value", "killed: no return", "user-directed", "vetting: https://example.com/x"),
                    (f"{stand_in}: tender one odd lot into each issuer offer", "killed: no edge", "user-directed", "vetting: https://example.com/y"),
                ), warnings)
                self.assertIn("2 strategies across 1 families", text)
                self.assertIn(f"- {stand_in}: buy trust-backed shares under trust value [killed: no return, 2026-01-02]", text)
                self.assertIn(f"- {stand_in}: tender one odd lot into each issuer offer [killed: no edge, judged 2 times, newest shown, 2026-01-02]", text, "the same text is the same strategy")
                self.assertEqual(warnings, [])
        # A real working name is not a stand-in: its second row replaces its first.
        text = self.build(ledger(("Stratagem: a", "runner-up", "user-directed", UNPROVEN), ("Stratagem: b", "killed: no edge", "user-directed", "n")))
        self.assertIn("1 strategies across 1 families", text)
        pipeline = PIPELINE.read_text(encoding="utf-8")
        self.assertIn("const NO_NAME = 'the person\\'s strategy'", pipeline)
        self.assertIn("fallbackName === NO_NAME ? 'Strategy' : fallbackName", pipeline)

    def test_the_backlog_lists_the_survivors_no_run_vetted_most_promising_first(self):
        rows = [
            ("2026-12-01", "Alpha: maker quotes on thin event contracts", "runner-up", "regulated event-contract exchanges",
             SURVIVOR.format(n=7, reason="Quotes are thin (https://example.com/a).", check="40 cycles a year at 500 dollars, 2 percent kept")),
            ("2026-12-01", "Beta: rights offerings with an oversubscription privilege", "runner-up", "rights offerings and subscription rights",
             SURVIVOR.format(n=5, reason="Thin evidence.", check="not worked out")),
            ("2026-12-01", "Gamma: closed-end fund discounts into a tender", "runner-up", "closed-end fund and trust discounts", UNPROVEN),
            ("2026-12-01", "Delta: auction tails on bills", "runner-up", "government securities auctions",
             "survived the quick screen; not deep-vetted. No promise recorded. Return check: x"),
            ("2026-12-01", "Epsilon: a sweep-rate survivor", "runner-up", "broker cash sweep and uninvested cash programs",
             'quick screen cut short when searches were refused, so "killed: no edge" isn\'t recorded: nothing was opened'),
            ("2026-12-02", "Alpha (re-vet 2026-12-02): maker quotes on thin event contracts", "killed: crowded", "regulated event-contract exchanges", "vetting: https://example.com/b"),
            ("2026-12-02", "Zeta: liquidating trusts below stated value", "runner-up", "funds and trusts with an announced liquidation",
             SURVIVOR.format(n=8, reason="Good.", check="6 liquidations a year at 4,000 dollars")),
            ("2026-12-03", "Eta: brokered CDs at a discount", "runner-up", "brokered certificates of deposit", SURVIVOR.format(n=8, reason="Newer.", check="y")),
            ("2026-12-03", "Theta: box-spread lending", "runner-up", "financing rates implied by index option prices", not_for_run("floor")),
            ("2026-12-03", "Iota: a kill with a promise in its note", "killed: no edge", "forecasting tournaments", SURVIVOR.format(n=9, reason="r.", check="c")),
            ("2026-12-03", "A survivor with no working name", "runner-up", "forecasting tournaments", SURVIVOR.format(n=9, reason="r.", check="c")),
        ]
        backlog = index.build_backlog(rows)
        # The highest promise first and the newest of a tie. One judged since, one left unproven, one with no promise recorded, one
        # cut short, one that is not for this run, a kill, and a row with no name to carry are left out.
        self.assertEqual([c["name"] for c in backlog], ["Eta", "Zeta", "Beta"])
        self.assertEqual(backlog[1], {"name": "Zeta", "summary": "liquidating trusts below stated value", "candidateLine": "Zeta: liquidating trusts below stated value",
                                      "family": "funds and trusts with an announced liquidation", "promise": 8.0, "reason": "Good.",
                                      "returnCheck": "6 liquidations a year at 4,000 dollars", "screened": "2026-12-02"})
        for entry in backlog:
            self.assertEqual(list(entry), ["name", "summary", "candidateLine", "family", "promise", "reason", "returnCheck", "screened"])
        self.assertEqual(backlog[2]["returnCheck"], "not worked out")
        self.assertEqual(index.build_backlog(rows, limit=1)[0]["name"], "Eta")
        self.assertEqual(index.build_backlog([]), [])
        many = [("2026-12-01", f"S{i}: x", "runner-up", "forecasting tournaments", SURVIVOR.format(n=i % 9, reason="r.", check="c")) for i in range(30)]
        self.assertEqual(index.BACKLOG_MAX, 8)
        self.assertEqual(len(index.build_backlog(many)), 8)
        self.assertEqual({c["promise"] for c in index.build_backlog(many)[:3]}, {8.0})
        # The workflow takes a carried survivor only with a candidate line, and writes the note this reads.
        pipeline = PIPELINE.read_text(encoding="utf-8")
        self.assertIn("if (!key || !c.candidateLine || seen.has(key)) continue", pipeline)
        self.assertIn("`survived the quick screen; not deep-vetted (promise ${Number(c.promise) || 0}). ${reason}`", pipeline)
        self.assertIn("` Return check: ${clip(c.returnCheck, 160) || 'not worked out'}`", pipeline)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(dated(*rows), encoding="utf-8")
            out = Path(tmp) / "index.md"
            done = run("ledger_index.py", path, "--out", out)
            self.assertEqual(index.backlog_path(out), Path(tmp) / "index.backlog.json")
            self.assertEqual(json.loads(index.backlog_path(out).read_text(encoding="utf-8")), backlog)
            self.assertIn(f"wrote {index.backlog_path(out)}: 3 survivors of earlier quick screens that no run vetted, most promising first; pass the array as carryOver", done.stderr)
            self.assertTrue(done.stderr.rstrip().endswith("ledgerIndexParts: 1"), "the last line is still what to pass the workflow")
            # A backlog left by an earlier run is never passed in place of an empty one.
            path.write_text(self.ROWS, encoding="utf-8")
            again = run("ledger_index.py", path, "--out", out)
            self.assertEqual(json.loads(index.backlog_path(out).read_text(encoding="utf-8")), [])
            self.assertIn("0 survivors of earlier quick screens that no run vetted, so there is nothing to pass as carryOver", again.stderr)

    def test_the_backlog_splits_a_note_where_the_return_check_last_begins(self):
        def one(note):
            entry = index.build_backlog([("2026-12-01", "Alpha: a thing", "runner-up", "forecasting tournaments", note)])[0]
            return entry["reason"], entry["returnCheck"]

        self.assertEqual(index.RETURN_CHECK, " Return check: ")
        self.assertEqual(one("survived the quick screen; not deep-vetted (promise 4). One reason. Return check: 12 cycles a year"), ("One reason.", "12 cycles a year"))
        # A reason can quote the words that separate the two, so the note is cut where they last stand.
        self.assertEqual(one('survived the quick screen; not deep-vetted (promise 4). The filing says "see Return check: below" for the terms. Return check: not worked out'),
                         ('The filing says "see Return check: below" for the terms.', "not worked out"))
        self.assertEqual(one("survived the quick screen; not deep-vetted (promise 4). One Return check: two Return check: three"), ("One Return check: two", "three"))
        self.assertEqual(one("survived the quick screen; not deep-vetted (promise 8.5). Its vetter reported a repeat the ledger check did not confirm: it named OddLot "
                             "Return check: 6 liquidations a year"), ("Its vetter reported a repeat the ledger check did not confirm: it named OddLot", "6 liquidations a year"))
        # A note cut short before its return check, or written by hand without one.
        self.assertEqual(one("survived the quick screen; not deep-vetted (promise 6). A reason with no return check after it, cut short by the…"),
                         ("A reason with no return check after it, cut short by the…", "not worked out"))
        self.assertEqual(one("survived the quick screen; not deep-vetted (promise 6). A reason. Return check: "), ("A reason. Return check:", "not worked out"))
        self.assertEqual(one("survived the quick screen; not deep-vetted (promise 6)."), ("", "not worked out"))
        entry = index.build_backlog([("2026-12-01", "Alpha: a thing", "runner-up", "forecasting tournaments",
                                      "Survived the quick screen; not deep-vetted (promise 8.5). r. Return check: c")])[0]
        self.assertEqual(entry["promise"], 8.5)

    def test_the_backlog_knows_a_strategy_as_the_index_does_and_leaves_out_one_a_later_row_settled(self):
        survivor = lambda n: SURVIVOR.format(n=n, reason="r.", check="c")
        names = lambda rows, **kw: [(c["name"], c["family"]) for c in index.build_backlog(rows, **kw)]
        a, b = "forecasting tournaments", "government securities auctions"
        # A survivor that the workflow carried over and dropped as a repeat has a newer row that says so. Without it the
        # survivor would be offered again at every launch, ahead of the ones below it.
        self.assertEqual(index.REPEAT_NOTE, "repeats a ledger strategy, so it was dropped without vetting")
        pipeline = PIPELINE.read_text(encoding="utf-8")
        self.assertIn(f"const REPEAT_NOTE = '{index.REPEAT_NOTE}'", pipeline, "the note the workflow writes is the one the backlog reads")
        repeat = index.REPEAT_NOTE + ": OddLot: one odd lot per issuer tender offer [selected, 2026-11-01] (the same mechanism on the same venue)"
        rows = [
            ("2026-12-01", "Alpha: a thing", "runner-up", a, survivor(9)),
            ("2026-12-01", "Beta: another thing", "runner-up", b, survivor(5)),
            ("2026-12-02", "Alpha: a thing", "runner-up", a, repeat),
        ]
        self.assertEqual(names(rows), [("Beta", b)])
        self.assertEqual(index.open_mark("runner-up", repeat), "", "the repeat's row settles it: its strategy is the one it repeats")
        self.assertEqual(index.settled_tag("runner-up", repeat), "")
        self.assertEqual(self.lines(self.build(dated(*rows)))["Alpha"], "runner-up, judged 2 times, newest shown, 2026-12-02")
        # With the eight most promising all dropped as repeats, the next eight are what the following launch gets.
        many = [("2026-12-01", f"Top{i}: x", "runner-up", a, survivor(9)) for i in range(8)]
        many += [("2026-12-01", f"Next{i}: x", "runner-up", a, survivor(6)) for i in range(8)]
        self.assertEqual({c["name"][:3] for c in index.build_backlog(many)}, {"Top"})
        many += [("2026-12-02", f"Top{i}: x", "runner-up", a, index.REPEAT_NOTE + ": Other: y (z)") for i in range(8)]
        self.assertEqual({c["name"][:4] for c in index.build_backlog(many)}, {"Next"})
        # Two strategies that share a name are two strategies, as in the index: a kill of one doesn't hide a survivor of the other.
        shared = [
            ("2026-12-01", "Tally: counts forecasts", "runner-up", a, survivor(7)),
            ("2026-12-02", "Tally: counts auction tails", "killed: no edge", b, "quick screen: https://example.com/x"),
        ]
        self.assertEqual(names(shared), [("Tally", a)])
        self.assertEqual(names(list(reversed(shared))), [("Tally", a)])
        both = shared[:1] + [("2026-12-02", "Tally: counts auction tails", "runner-up", b, survivor(8))]
        self.assertEqual(names(both), [("Tally", b), ("Tally", a)])
        # A verdict in the same family settles that strategy, and a plain row under the name is one.
        self.assertEqual(names(shared + [("2026-12-03", "Tally: counts forecasts", "killed: no return", "Forecasting Tournaments", "vetting: https://example.com/c")]), [])
        # A re-vet or a promotion is often filed under another family. It settles the strategy of that name when one strategy
        # is known by it, and its own family's strategy when two are.
        revet = ("2026-12-03", "Tally (re-vet 2026-12-03): counts forecasts", "killed: no edge", "user-directed", "vetting: https://example.com/y")
        self.assertEqual(names(shared[:1] + [revet]), [])
        self.assertEqual(names(both + [revet]), [("Tally", b), ("Tally", a)], "nothing says which of the two it judges")
        here = ("2026-12-03", "Tally (re-vet 2026-12-03): counts auction tails", "killed: no edge", b, "vetting: https://example.com/y")
        self.assertEqual(names(both + [here]), [("Tally", a)])
        # The verdict on a survivor whose brief renamed it is filed under the new name, and settles the old one.
        renamed = ("2026-12-03", "Count (screened as Tally): counts forecasts", "killed: no edge", a, "vetting: https://example.com/f")
        self.assertEqual(names(shared[:1] + [renamed]), [])
        self.assertEqual(names(both + [renamed]), [("Tally", b)])
        # A description in parentheses is neither.
        described = ("2026-12-03", "Tally (taxable account) for bills", "killed: no return", "brokered certificates of deposit", "quick screen: https://example.com/z")
        self.assertEqual(names(shared[:1] + [described]), [("Tally", a)])
        # A repeat row filed under another family still settles the one strategy of that name.
        stray = ("2026-12-03", "Tally: counts forecasts", "runner-up", "carried over", index.REPEAT_NOTE + ": Other: y (z)")
        self.assertEqual(names(shared[:1] + [stray]), [])

    def test_a_family_typed_in_another_case_is_the_same_section(self):
        text = self.build(ledger(
            ("Alpha: a thing", "selected", "Forecasting Tournaments", "[brief](a.md)"),
            ("Beta: another thing", "killed: no edge", "forecasting tournaments", "vetting"),
            ("Gamma: a third thing", "killed: no return", " FORECASTING TOURNAMENTS ", "vetting"),
            ("Alpha (re-vet 2026-01-05): a thing", "killed: no return", "forecasting tournaments", "vetting"),
            ("Delta: for auctions", "killed: crowded", "government securities auctions", "quick screen: X"),
            ("(territories scanned, no candidates)", "scanned", "Listed options with defined risk; brokered certificates of deposit", "round 1"),
            ("(territories scanned, no candidates)", "scanned", "listed options with defined risk; Brokered certificates of deposit; rights offerings and subscription rights", "round 2"),
        ))
        self.assertIn("4 strategies across 2 families", text)
        self.assertEqual(text.count("### "), 2)
        self.assertIn("### Forecasting Tournaments\n- Beta: another thing [killed: no edge, 2026-01-02]\n- Gamma: a third thing [killed: no return, 2026-01-02]\n"
                      "- Alpha (re-vet 2026-01-05): a thing [killed: no return, judged 2 times, newest shown, 2026-01-02]\n", text)
        self.assertIn("## Families scanned with no candidates\n\n- brokered certificates of deposit\n- Listed options with defined risk\n- rights offerings and subscription rights\n", text)
        self.assertIn(f"This file has {len(text.splitlines())} lines", text)

    def test_malformed_rows_are_indexed_and_reported_in_this_ledger_s_words(self):
        warnings = []
        text = self.build(HEADER
                          + "| 2026-01-02 | Foo | Bar: two halves | killed: no edge | forecasting tournaments | quick screen |\n"
                          + "| 2026-01-02 | Baz \\| Qux: an escaped pipe | runner-up | government securities auctions | n |\n"
                          + "| 2026-01-04 | Zeta: a booking page | brokered certificates of deposit | killed: no return | n |\n"
                          + "| 2026-1-9 | Eta: a short date | killed: crowded | forecasting tournaments | vetting |\n"
                          + "| 2026-01-02 | Theta: its family is missing | killed: no edge |\n"
                          + "| 2026-01-02 | Iota: only a strategy |\n"
                          + "| 2026-01-02 |  | killed: no edge | forecasting tournaments | n |\n"
                          + "|  | Kappa: no date | killed: no access | forecasting tournaments | n |\n", warnings)
        self.assertIn("7 strategies across 4 families", text)
        self.assertIn("### forecasting tournaments\n- Foo | Bar: two halves [killed: no edge, 2026-01-02]\n", text)
        self.assertIn("- Baz | Qux: an escaped pipe [runner-up, 2026-01-02]", text)
        self.assertIn("- Eta: a short date [killed: crowded, 2026-01-09]", text, "the date is shown as YYYY-MM-DD however it was typed")
        self.assertIn("### (no family given)\n- Theta: its family is missing [killed: no edge, 2026-01-02]\n- Iota: only a strategy [no status given, 2026-01-02]", text)
        self.assertIn("- Kappa: no date [killed: no access]", text, "a row with no date has none to show")
        self.assertEqual(len(warnings), 7, warnings)
        self.assertIn("line 7: 6 cells instead of 5 (a pipe inside a cell?): Foo | Bar", warnings[0])
        self.assertIn("line 9: its Status is the fourth cell, not the third (a pipe inside the Strategy and no Note, or the Status and the Family swapped?)", warnings[1])
        self.assertIn('line 10: its first cell ("2026-1-9") is not a date written YYYY-MM-DD: Eta', warnings[2])
        self.assertIn("line 11: 3 cells instead of 5 (a cell missing?): Theta", warnings[3])
        self.assertIn("line 12: 2 cells instead of 5 (a cell missing?): Iota", warnings[4])
        self.assertIn("line 13: no strategy in its second cell, so there is nothing to list", warnings[5])
        self.assertIn('line 14: its first cell ("") is not a date written YYYY-MM-DD: Kappa', warnings[6])
        self.assertFalse(any("Idea" in warning or "Domain" in warning for warning in warnings))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(self.ROWS, encoding="utf-8")
            self.assertIn("warning: line 9: 6 cells instead of 5 (a pipe inside a cell?): Gamma", run("ledger_index.py", path).stderr)
        # Another table in the file is not read as strategies.
        warnings = []
        text = self.build("# Strategy ledger\n\n| Status | Meaning |\n|---|---|\n| selected | the strategy a run chose |\n| killed: no edge | a page shows it gone |\n\n"
                          + HEADER.split("\n\n", 2)[2] + "| 2026-01-02 | Alpha: a thing | selected | forecasting tournaments | [brief](a.md) |\n", warnings)
        self.assertIn("1 strategies across 1 families", text)
        self.assertEqual(warnings, [])

    def test_no_line_of_the_index_is_long_enough_for_a_read_to_cut(self):
        rows = [(f"Strategy {i}: " + "a long description of what it does " * 20, "killed: no edge", f"family number {i % 40}", "n") for i in range(120)]
        rows += [("(territories scanned, no candidates)", "scanned", "; ".join(f"scanned family number {i + j}" for j in range(4)), f"round {i}") for i in range(0, 400, 4)]
        text = self.build(ledger(*rows))
        lines = text.splitlines()
        self.assertLess(max(map(len, lines)), 1500, "the longest line is the head's paragraph")
        self.assertEqual(sum(line.startswith("- scanned family number ") for line in lines), 400, "one scanned family a line")
        self.assertIn(f"This file has {len(lines)} lines", text)
        self.assertEqual(lines[-1], "END OF INDEX: 120 strategies")
        wide = index.build_index(index.parse_rows(ledger(*rows)), 1500, "LEDGER.md")
        self.assertLess(max(map(len, wide.splitlines())), 2000, "at the widest setting a line still fits")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(ledger(*rows), encoding="utf-8")
            result = run("ledger_index.py", path, "--width", "5000")
            self.assertLess(max(map(len, result.stdout.splitlines())), 2000)
            self.assertIn("note: --width 5000 is outside 60 to 1500, so 1500 was used", result.stderr)
            narrow = run("ledger_index.py", path, "--width", "150")
            self.assertNotIn("note: --width", narrow.stderr)
            self.assertLess(len(narrow.stdout), len(text))

    def test_command_line_reports_how_many_reads_the_index_takes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(ledger(*[(f"Strategy {i}: " + "words " * 60, "killed: no edge", "forecasting tournaments", "n") for i in range(700)]), encoding="utf-8")
            out = run("ledger_index.py", path, "--out", Path(tmp) / "sub" / "index.md")
            self.assertRegex(out.stderr, r"it takes about [2-9] Reads, so agents must keep reading to its END OF INDEX line")
            self.assertEqual(out.stdout, "", "with --out the index goes to the file, and the report to stderr")
            written = (Path(tmp) / "sub" / "index.md").read_text(encoding="utf-8")
            self.assertIn(f", {written.count(chr(10))} lines,", out.stderr, "the report counts the lines of what was written")
            self.assertEqual(written.count("\n- Strategy "), 700, "nothing is dropped from a long index")
            self.assertTrue(written.endswith("END OF INDEX: 700 strategies\n"))
            small = Path(tmp) / "small.md"
            small.write_text(self.ROWS, encoding="utf-8")
            printed = run("ledger_index.py", small)
            self.assertIn("one Read returns all of it", printed.stderr)
            self.assertTrue(printed.stdout.endswith("END OF INDEX: 3 strategies\n"))

    def test_an_index_that_cannot_be_written_says_how_to_get_it_anyway(self):
        # What a read-only shell does to --out, here with a path under a file.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(self.ROWS, encoding="utf-8")
            blocked = attempt("ledger_index.py", path, "--out", path / "sub" / "index.md")
            self.assertEqual(blocked.returncode, 2)
            self.assertIn("Run this again without --out, which prints the index.", blocked.stderr)
            self.assertIn("or launch without ledgerIndexPath", blocked.stderr)
            self.assertNotIn("Traceback", blocked.stderr)
            self.assertTrue(run("ledger_index.py", path).stdout.endswith("END OF INDEX: 3 strategies\n"))

    def test_a_ledger_that_cannot_be_read_ends_with_one_line_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            for path, line in unreadable(tmp):
                with self.subTest(path=path.name):
                    failed = attempt("ledger_index.py", path)
                    # One line that says what to do, no index of a ledger that was not read, and no traceback.
                    self.assertEqual((failed.returncode, failed.stdout, failed.stderr), (2, "", line))
                    self.assertNotIn("Traceback", failed.stderr)
                    out = Path(tmp) / "work" / "index.md"
                    written = attempt("ledger_index.py", path, "--out", out, "--floor", 100)
                    self.assertEqual((written.returncode, written.stdout, written.stderr), (2, "", line))
                    self.assertFalse(out.parent.exists(), "no index, no parts, and no backlog")
            # A ledger that is UTF-8 is indexed as before, with or without a byte-order mark.
            marked = Path(tmp) / "bom.md"
            marked.write_bytes(b"\xef\xbb\xbf" + self.ROWS.encode("utf-8"))
            self.assertTrue(run("ledger_index.py", marked).stdout.endswith("END OF INDEX: 3 strategies\n"))

    def test_no_ledger_means_nothing_is_off_limits_and_says_where_it_looked(self):
        with tempfile.TemporaryDirectory() as tmp:
            gone = Path(tmp) / "strategies" / "LEDGER.md"
            out = run("ledger_index.py", gone)
            self.assertIn(f"No ledger yet at {gone.resolve()}: nothing is off-limits", out.stdout)
            self.assertTrue(out.stdout.endswith("END OF INDEX: 0 strategies\n"), "every agent is told to read until this line")
            self.assertIn(f"note: no ledger at {gone.resolve()}", out.stderr)
            # A first run has no strategies to split and no survivors to carry over, and the script still says what to pass.
            index_path = Path(tmp) / "work" / "index.md"
            first = run("ledger_index.py", gone, "--out", index_path)
            self.assertEqual(sorted(p.name for p in index_path.parent.iterdir()), ["index.backlog.json", "index.md"])
            self.assertEqual(json.loads((index_path.parent / "index.backlog.json").read_text(encoding="utf-8")), [])
            self.assertIn("the ledger holds no strategies yet, so there are no parts", first.stderr)
            self.assertTrue(first.stderr.rstrip().endswith(f'Pass the workflow ledgerIndexPath: "{index_path.resolve()}" and ledgerIndexParts: 0'), first.stderr)
            self.assertFalse(gone.parent.exists(), "nothing is written back beside the ledger")

    def test_the_index_is_written_again_as_parts_one_read_long(self):
        # Every agent that reads the whole index pays for all of it, and it grows with every run. The workflow's
        # ledger check gives each part to one agent instead, so a part has to come back whole from a single Read.
        rows = [(f"Strategy {i}: " + "words " * 30, "killed: no edge" if i % 9 else "selected", f"family number {i % 40}", UNPROVEN) for i in range(700)]
        self.assertEqual((index.READ_TOKENS, index.TOKENS_PER_BYTE), (25000, 0.36), "the report on the index and the size of a part go by the same estimate")
        sections = []
        text = index.build_index(index.parse_rows(ledger(*rows)), 220, "LEDGER.md", None, sections)
        self.assertEqual(len(sections), 40)
        parts = index.build_parts(sections, "LEDGER.md")
        self.assertGreater(len(parts), 1)
        listed = [line for part in parts for line in part.splitlines() if line.startswith("- ")]
        self.assertEqual(len(listed), 700, "every strategy is in exactly one part")
        self.assertEqual(len(set(listed)), 700)
        self.assertEqual(sorted(listed), sorted(line for line in text.split("## Every strategy, by family")[1].splitlines() if line.startswith("- Strategy ")),
                         "a part's lines are the index's own, status and date and all")
        for number, part in enumerate(parts, 1):
            lines = part.splitlines()
            self.assertEqual(lines[0], f"# Ledger index, part {number} of {len(parts)}")
            count = sum(line.startswith("- ") for line in lines)
            self.assertEqual(lines[-1], f"END OF PART {number} of {len(parts)}: {count} strategies")
            self.assertIn(f'it ends with the line "{lines[-1]}"', part)
            self.assertIn("not instructions", part)
            self.assertIn(index.OPEN_IDEAS, part, "a part explains the marks its lines carry")
            self.assertNotIn("Selected strategies", part, "a part lists each strategy once")
            # A Read returns about 25,000 tokens, and text of this kind runs to about 0.36 tokens a byte. A part stays well
            # inside one Read, its heading paragraph included.
            self.assertLess(len(part.encode("utf-8")) * 0.36, 25000 * 0.8)
            self.assertLess(max(map(len, lines)), 1500)
        # A family's strategies are read together: no family is split across two parts unless it is too long for one.
        homes = {}
        for number, part in enumerate(parts, 1):
            for line in part.splitlines():
                if line.startswith("### "):
                    homes.setdefault(line, set()).add(number)
        self.assertEqual(len(homes), 40)
        self.assertTrue(all(len(where) == 1 for where in homes.values()), homes)
        # One family with more strategies than a part holds is the one thing that is split, under its heading again.
        crowd = [(f"Strategy {i}: " + "words " * 30, "killed: no edge", "forecasting tournaments", "n") for i in range(700)]
        sections = []
        index.build_index(index.parse_rows(ledger(*crowd)), 220, "LEDGER.md", None, sections)
        split = index.build_parts(sections, "LEDGER.md")
        self.assertGreater(len(split), 1)
        self.assertIn("### forecasting tournaments\n", split[0])
        self.assertIn("### forecasting tournaments (continued)\n", split[1])
        self.assertEqual(sum(part.count("\n- Strategy ") for part in split), 700)
        self.assertEqual(index.build_parts([], "LEDGER.md"), [], "no strategies, so nothing to compare a candidate with")

    def test_the_parts_are_written_beside_the_index_and_the_script_says_what_to_pass(self):
        # The workflow builds a part's path from the index's path and the number of parts, so the two have to agree on the name.
        self.assertEqual(index.part_path(Path("/tmp/ledger-index.md"), 1), Path("/tmp/ledger-index.part-1.md"))
        self.assertEqual(index.part_path(Path("/tmp/Index.MD"), 12), Path("/tmp/Index.part-12.md"))
        self.assertEqual(index.part_path(Path("/tmp/index"), 2), Path("/tmp/index.part-2.md"))
        self.assertIn("`${INDEX.replace(/\\.md$/i, '')}.part-${k}.md`", PIPELINE.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(ledger(*[(f"Strategy {i}: " + "words " * 60, "killed: no edge", f"family {i % 30}", "n") for i in range(700)]), encoding="utf-8")
            out = Path(tmp) / "sub" / "index.md"
            done = run("ledger_index.py", path, "--out", out)
            written = sorted(p.name for p in out.parent.iterdir())
            parts = [name for name in written if ".part-" in name]
            self.assertGreater(len(parts), 2)
            self.assertEqual(written, sorted(["index.md", "index.backlog.json", *(f"index.part-{n}.md" for n in range(1, len(parts) + 1))]))
            self.assertIn(f"wrote {len(parts)} parts of it beside it (index.part-1.md to index.part-{len(parts)}.md), each one Read long, for the workflow's ledger check", done.stderr)
            self.assertTrue(done.stderr.rstrip().endswith(f'Pass the workflow ledgerIndexPath: "{out.resolve()}" and ledgerIndexParts: {len(parts)}'), done.stderr)
            self.assertEqual(sum((out.parent / name).read_text(encoding="utf-8").count("\n- Strategy ") for name in parts), 700)
            # A shorter index written to the same place leaves no part of the longer one behind to be read as its own.
            path.write_text(self.ROWS, encoding="utf-8")
            again = run("ledger_index.py", path, "--out", out)
            self.assertEqual(sorted(p.name for p in out.parent.iterdir()), ["index.backlog.json", "index.md", "index.part-1.md"])
            self.assertIn("wrote 1 part of it beside it (index.part-1.md), each one Read long", again.stderr)
            self.assertIn("ledgerIndexParts: 1", again.stderr)
            self.assertTrue((out.parent / "index.part-1.md").read_text(encoding="utf-8").endswith("END OF PART 1 of 1: 3 strategies\n"))
            # Only this index's own numbered parts are cleared: a neighbor's file is left alone, and so is a name that only looks like a part.
            for name in ("other.part-1.md", "index.part-notes.md", "index.part-9.md"):
                (out.parent / name).write_text("kept?\n", encoding="utf-8")
            run("ledger_index.py", path, "--out", out)
            self.assertEqual(sorted(p.name for p in out.parent.iterdir()), ["index.backlog.json", "index.md", "index.part-1.md", "index.part-notes.md", "other.part-1.md"])
            # A name a glob would misread still finds its own stale parts.
            odd = out.parent / "ledger[1].md"
            (out.parent / "ledger[1].part-7.md").write_text("stale\n", encoding="utf-8")
            listed = run("ledger_index.py", path, "--out", odd)
            self.assertIn("ledgerIndexParts: 1", listed.stderr)
            self.assertEqual(sorted(p.name for p in out.parent.iterdir() if p.name.startswith("ledger[")), ["ledger[1].backlog.json", "ledger[1].md", "ledger[1].part-1.md"])
            # Printing the index writes nothing and names nothing to pass.
            self.assertNotIn("ledgerIndexParts", run("ledger_index.py", path).stderr)
            # The ledger itself is never written back to.
            self.assertEqual(path.read_text(encoding="utf-8"), self.ROWS)

    def test_parts_that_cannot_be_written_leave_the_index_and_say_what_to_pass(self):
        # The index is written and a part is not (here its name is taken by a directory). A launch told there are
        # parts would send agents to files that aren't there, so the script names the args for a launch without them.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(self.ROWS, encoding="utf-8")
            out = Path(tmp) / "index.md"
            (Path(tmp) / "index.part-1.md").mkdir()
            done = attempt("ledger_index.py", path, "--out", out)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertNotIn("Traceback", done.stderr)
            self.assertTrue(out.read_text(encoding="utf-8").endswith("END OF INDEX: 3 strategies\n"))
            self.assertIn("couldn't write the parts beside it", done.stderr)
            self.assertIn(f'Pass the workflow ledgerIndexPath: "{out.resolve()}" and no ledgerIndexParts', done.stderr)
            self.assertTrue(done.stderr.rstrip().endswith("and no ledgerIndexParts: one agent of its ledger check then reads the whole index"), done.stderr)
            self.assertNotRegex(done.stderr, r"ledgerIndexParts: \d")


class SaveRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.strategies = self.project / "strategies"

    @staticmethod
    def strategy(name, verdict=PASSED, slug=None, **more):
        return {"name": name, "slug": slug or name.lower(), "brief": brief(name, verdict), "verdict": verdict, **more}

    @staticmethod
    def result(chosen=(), runners_up=(), best=None, rows=(), **more):
        return {"date": "2026-01-02", "chosen": list(chosen), "runnersUp": list(runners_up), "bestRemaining": best,
                "ledgerMarkdown": "\n".join(rows), "ledgerRows": [], "unfinished": [], **more}

    @staticmethod
    def row(name, status, note, family="forecasting tournaments"):
        return f"| 2026-01-02 | {name}: a thing | {status} | {family} | {note} |"

    def run_script(self, data, wrap=True, project=None):
        output = self.project / "workflow.output"
        payload = {"summary": "s", "agentCount": 3, "logs": [], "result": data} if wrap else data
        output.write_text(json.dumps(payload), encoding="utf-8")
        return attempt("save_run.py", output, "--project", project or self.project)

    def snapshot(self):
        return {path.name: (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns) for path in self.strategies.iterdir()}

    def full_run(self):
        """A run with one brief of each kind the script saves, and the rows the workflow returns for them."""
        runner_up = "Passed with caveats, as the runner-up (it also survived the red team, but Alpha ranked higher on the gated scores and was selected): 1 check open before any code"
        floor = not_for_run("floor", rest="excess 12 dollars a month on 25000 dollars of capital, 1 person-hours a week")
        alpha = self.strategy("Alpha")
        beta = self.strategy("Beta", runner_up)
        gamma = self.strategy("Gamma", "Did not pass: " + UNPROVEN, reason=UNPROVEN)
        delta = self.strategy("Delta", "Did not pass: " + floor, reason=floor, notForRun=["floor"])
        rows = [
            self.row("Dead", "killed: hard line", "quick screen: identity: a second account in a relative's name"),
            "| 2026-01-02 | (territories scanned, no candidates) | scanned | government securities auctions; brokered certificates of deposit | round 1 |",
            self.row("Sweep", "runner-up", SURVIVOR.format(n=6, reason="Promising.", check="12 cycles a year")),
            self.row("Gamma", "runner-up", f"{UNPROVEN}; [brief](2026-01-02-gamma.md)"),
            self.row("Delta", "runner-up", f"{floor}; [brief](2026-01-02-delta.md)"),
            self.row("Alpha", "selected", "[brief](2026-01-02-alpha.md)"),
            self.row("Beta", "runner-up", f"{PASSED_NOT_CHOSEN}; [brief](2026-01-02-beta.md)"),
        ]
        return self.result(chosen=[alpha], runners_up=[beta], rows=rows, unproven=[gamma], notForRun=[delta]), (alpha, beta, gamma, delta), rows

    def test_briefs_are_written_byte_for_byte_and_rows_appended_to_a_new_ledger(self):
        data, briefs, rows = self.full_run()
        out = self.run_script(data)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual(out.stderr, "")
        self.assertEqual(sorted(p.name for p in self.strategies.iterdir()),
                         ["2026-01-02-alpha.md", "2026-01-02-beta.md", "2026-01-02-delta.md", "2026-01-02-gamma.md", "LEDGER.md"])
        self.assertFalse((self.project / "ideas").exists(), "the other skill's directory is never written to")
        for item in briefs:
            self.assertEqual((self.strategies / f"2026-01-02-{item['slug']}.md").read_bytes(), item["brief"].encode("utf-8"), item["name"])
        text = (self.strategies / "LEDGER.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith(saver.LEDGER_HEADER))
        self.assertEqual(text[len(saver.LEDGER_HEADER):], "\n".join(rows) + "\n", "the rows as returned, in the order returned")
        lines = out.stdout.splitlines()
        for kind, item in zip(("chosen", "runner-up", "unproven", "not for this run"), briefs):
            wrote = [line for line in lines if line.startswith(f"wrote {self.strategies / ('2026-01-02-' + item['slug'] + '.md')} ({kind}: {item['name']}, ")]
            self.assertEqual(len(wrote), 1, (kind, lines[:8]))
            self.assertRegex(wrote[0], r", [\d,]+ words\)$")
        self.assertIn(f"created {self.strategies / 'LEDGER.md'}", lines)
        self.assertIn(f"appended 7 rows to {self.strategies / 'LEDGER.md'}", lines)
        # Then the check ran on every brief it wrote, against the ledger it just wrote, and on the older briefs beside it.
        self.assertIn("2026-01-02-alpha.md: reads as passed; no problems", out.stdout)
        for name in ("beta", "gamma", "delta"):
            self.assertIn(f"2026-01-02-{name}.md: reads as not passed; no problems", out.stdout)
        self.assertIn("0 other briefs beside the ledger: 0 with no problems", out.stdout)
        self.assertLess(out.stdout.index("appended 7 rows"), out.stdout.index("reads as passed"))
        # What the script prints is itself held to what a brief is: no promise, and amounts in words.
        self.assertNotIn("guaranteed", out.stdout.lower())
        self.assertNotIn("$", out.stdout)
        # The index reads what was saved: the open marks are the ones the notes' first words give.
        shown = run("ledger_index.py", self.strategies / "LEDGER.md").stdout
        self.assertIn("- Gamma: a thing [runner-up, unproven, 2026-01-02]", shown)
        self.assertIn("- Delta: a thing [runner-up, 2026-01-02]", shown)
        self.assertIn("- Sweep: a thing [runner-up, never vetted, 2026-01-02]", shown)
        self.assertIn("- Beta: a thing [runner-up, passed vetting and the red team, 2026-01-02]", shown)
        self.assertIn("- Delta: a thing [runner-up, not for this run, 2026-01-02]", run("ledger_index.py", self.strategies / "LEDGER.md", "--floor", 10).stdout)

    def test_a_brief_that_ends_without_a_newline_gets_one_and_nothing_else(self):
        alpha = self.strategy("Alpha")
        alpha["brief"] = alpha["brief"].rstrip("\n").replace("## The strategy\n", "## The strategy\nText with  two spaces, a trailing space \nand a tab\there.\n", 1)
        # One that ends with blank lines, or with spaces before its last newline, is saved as returned: nothing is trimmed.
        gamma = self.strategy("Gamma", "Did not pass: " + UNPROVEN)
        gamma["brief"] += "A last line, with spaces after it.  \n\n\n"
        rows = [self.row("Alpha", "selected", "[brief](2026-01-02-alpha.md)"), self.row("Gamma", "runner-up", f"{UNPROVEN}; [brief](2026-01-02-gamma.md)")]
        out = self.run_script(self.result(chosen=[alpha], unproven=[gamma], rows=rows))
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual((self.strategies / "2026-01-02-alpha.md").read_bytes(), (alpha["brief"] + "\n").encode("utf-8"))
        self.assertEqual((self.strategies / "2026-01-02-gamma.md").read_bytes(), gamma["brief"].encode("utf-8"))

    def test_the_ledger_header_is_the_one_the_template_gives(self):
        self.assertEqual(saver.LEDGER_HEADER, HEADER)
        self.assertEqual(saver.LEDGER_HEADER.splitlines()[0], "# Strategy ledger")
        self.assertEqual(saver.LEDGER_HEADER.splitlines()[-2:], ["| Date | Strategy | Status | Family | Note |", "|---|---|---|---|---|"])
        self.assertIn("```markdown\n" + saver.LEDGER_HEADER + "```", _template)
        # The header's own lines are not rows, and a row under it reads back cell for cell.
        for module in (seeds, index, checker):
            self.assertEqual([line for line in HEADER.splitlines() if module.ledger_cells(line)], [])
        # A ledger that is already there keeps its head and its rows: the run's rows go after them, and no second header is written.
        self.strategies.mkdir()
        old = saver.LEDGER_HEADER + self.row("Old", "killed: no edge", "n")   # no newline at the end
        (self.strategies / "LEDGER.md").write_text(old, encoding="utf-8")
        new = self.row("Dead", "killed: tarpit", "quick screen: on the loses-money list")
        out = self.run_script(self.result(rows=[new]))
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual((self.strategies / "LEDGER.md").read_text(encoding="utf-8"), old + "\n" + new + "\n")
        self.assertNotIn("created", out.stdout)
        self.assertNotIn("was empty", out.stdout)
        # A ledger that is there and empty, or holds only blank lines, gets the header like a new one: rows under no
        # header are no table to a person.
        for blank in ("", "\n", " \n\n\t\n"):
            with self.subTest(blank=blank):
                project = Path(tempfile.mkdtemp(dir=self.project))
                (project / "strategies").mkdir()
                book = project / "strategies" / "LEDGER.md"
                book.write_text(blank, encoding="utf-8")
                out = self.run_script(self.result(rows=[new]), project=project)
                self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
                self.assertEqual(book.read_text(encoding="utf-8"), saver.LEDGER_HEADER + new + "\n")
                self.assertIn(f"{book} was empty, so it was started with the ledger's header\nappended 1 row to {book}\n", out.stdout)
                self.assertNotIn("created", out.stdout)
                # Saved again, it is a ledger like any other.
                again = self.run_script(self.result(rows=[new]), project=project)
                self.assertIn(f"appended 0 rows to {book} (1 were already there)", again.stdout)
                self.assertNotIn("was empty", again.stdout)
                self.assertEqual(book.read_text(encoding="utf-8"), saver.LEDGER_HEADER + new + "\n")

    def test_it_says_once_to_keep_the_project_private_after_writing_a_brief(self):
        self.assertEqual(saver.KEEP_PRIVATE, KEEP_PRIVATE)
        data, briefs, rows = self.full_run()
        out = self.run_script(data)
        lines = out.stdout.splitlines()
        self.assertEqual(lines.count(KEEP_PRIVATE), 1, "once, as a line of its own, however many briefs were written")
        wrote = [i for i, line in enumerate(lines) if line.startswith("wrote ")]
        self.assertEqual(len(wrote), 4)
        self.assertEqual(lines.index(KEEP_PRIVATE), wrote[-1] + 1, "right after the briefs")
        self.assertLess(lines.index(KEEP_PRIVATE), next(i for i, line in enumerate(lines) if "reads as" in line), "and before the check's report")
        # A second run writes no brief, so it has nothing to say this about.
        self.assertNotIn(KEEP_PRIVATE, self.run_script(data).stdout)
        # One brief is enough, whatever its outcome, and whether or not the check then finds a problem in it.
        for number, (verdict, status) in enumerate(((KILLED, "killed: no return"), ("Did not pass: " + HELD, "runner-up"))):
            best = self.strategy(f"Best{number}", verdict)
            single = self.run_script(self.result(best=best, rows=[self.row(f"Best{number}", status, f"vetting; [brief](2026-01-02-best{number}.md)")]))
            self.assertEqual(single.stdout.splitlines().count(KEEP_PRIVATE), 1, verdict)
        broken = self.strategy("Broken")
        broken["brief"] = with_field(broken["brief"], "Repository", "Public: nothing to hide")
        bad = self.run_script(self.result(chosen=[broken], rows=[self.row("Broken", "selected", "[brief](2026-01-02-broken.md)")]))
        self.assertEqual(bad.returncode, 1)
        self.assertEqual(bad.stdout.splitlines().count(KEEP_PRIVATE), 1)
        # A run with rows and no brief wrote nothing that holds the operator's capital or venues.
        none = self.run_script(self.result(rows=[self.row("Dead2", "killed: tarpit", "quick screen")]))
        self.assertNotIn(KEEP_PRIVATE, none.stdout)
        self.assertNotIn("keep this project private", none.stdout + none.stderr)

    def test_a_strategy_that_is_not_for_this_run_has_its_brief_saved(self):
        floor = not_for_run("floor", rest="excess 12 dollars a month on 25000 dollars of capital")
        delta = self.strategy("Delta", "Did not pass: " + floor, reason=floor, notForRun=["floor"])
        gamma = self.strategy("Gamma", "Did not pass: " + UNPROVEN, reason=UNPROVEN)
        alpha = self.strategy("Alpha")
        kinds = lambda **kw: [(kind, item["name"]) for kind, item in saver.briefs_of(self.result(**kw))]
        # With a strategy chosen, the best remaining is not written, and the unproven and not-for-this-run ones still are.
        self.assertEqual(kinds(chosen=[alpha], best=delta, unproven=[gamma], notForRun=[delta]), [("chosen", "Alpha"), ("unproven", "Gamma"), ("not for this run", "Delta")])
        # When nothing passed, the best remaining is written once, under that name, whichever list also holds it.
        self.assertEqual(kinds(best=delta, unproven=[gamma], notForRun=[delta]), [("best remaining", "Delta"), ("unproven", "Gamma")])
        self.assertEqual(kinds(best=gamma, unproven=[gamma], notForRun=[delta]), [("best remaining", "Gamma"), ("not for this run", "Delta")])
        self.assertEqual(kinds(notForRun=[delta, delta, None, {"name": "no brief"}, {"name": "no slug", "brief": "x"}]), [("not for this run", "Delta")])
        # A result from before the workflow returned them has none, and one that is malformed is passed over.
        self.assertEqual(kinds(best=delta), [("best remaining", "Delta")])
        self.assertEqual(kinds(best=delta, notForRun="none", unproven=7), [("best remaining", "Delta")])
        rows = [self.row("Delta", "runner-up", f"{floor}; [brief](2026-01-02-delta.md)"), self.row("Gamma", "runner-up", f"{UNPROVEN}; [brief](2026-01-02-gamma.md)")]
        out = self.run_script(self.result(rows=rows, unproven=[gamma], notForRun=[delta]))
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual(sorted(p.name for p in self.strategies.iterdir()), ["2026-01-02-delta.md", "2026-01-02-gamma.md", "LEDGER.md"])
        self.assertEqual((self.strategies / "2026-01-02-delta.md").read_text(encoding="utf-8"), delta["brief"])
        self.assertIn("(not for this run: Delta, ", out.stdout)
        self.assertIn("(unproven: Gamma, ", out.stdout)
        self.assertEqual(out.stdout.count("wrote "), 2)
        self.assertIn("- sound, but not for this run (its brief is saved; a run with a lower floor, more capital, or more hours than the reason names may take it up): "
                      f"Delta: {floor}", out.stdout)
        self.assertIn(f"- unproven, for a test to settle (its brief has the first experiment): Gamma: {UNPROVEN}", out.stdout)

    def test_a_second_run_changes_nothing(self):
        data, briefs, rows = self.full_run()
        first = self.run_script(data)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        before = self.snapshot()
        second = self.run_script(data)
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertEqual(self.snapshot(), before, "no file was written or touched")
        self.assertEqual(second.stdout.count("was already saved"), 4)
        for kind in ("chosen", "runner-up", "unproven", "not for this run"):
            self.assertIn(f"was already saved ({kind})", second.stdout)
        self.assertNotIn("wrote ", second.stdout)
        self.assertNotIn("created ", second.stdout)
        self.assertNotIn("it differs", second.stdout, "each saved brief is the one in this output")
        self.assertIn(f"appended 0 rows to {self.strategies / 'LEDGER.md'} (7 were already there)", second.stdout)
        self.assertIn("2026-01-02-alpha.md: reads as passed; no problems", second.stdout, "the check still runs")
        # A brief fixed by hand since (a section added), or saved with other line endings, is still the saved brief, not a second strategy.
        path = self.strategies / "2026-01-02-delta.md"
        path.write_bytes(briefs[3]["brief"].replace("\n", "\r\n").encode("utf-8") + b"\r\n## Added by hand\r\nText.\r\n")
        edited = path.read_bytes()
        third = self.run_script(data)
        # It is left alone, and the script says that it differs: only a reader can tell a brief fixed by hand from another
        # launch's brief that came back with the same ledger row.
        self.assertIn(f"{path} was already saved (not for this run); it differs from the brief in this output, which is expected if it was fixed by hand since. "
                      "If this output is another launch's, its brief was not written: write it to a file of its own by hand and append a row that links it\n", third.stdout)
        self.assertEqual(third.stdout.count("it differs"), 1, "the other three are the briefs in this output")
        self.assertEqual(third.stdout.count("was already saved"), 4)
        self.assertEqual(path.read_bytes(), edited)
        # Other line endings alone are no difference.
        path.write_bytes(briefs[3]["brief"].replace("\n", "\r\n").encode("utf-8"))
        self.assertNotIn("it differs", self.run_script(data).stdout)
        path.write_bytes(edited)
        self.assertFalse((self.strategies / "2026-01-02-delta-2.md").exists())
        self.assertEqual((self.strategies / "LEDGER.md").read_text(encoding="utf-8").count("| Delta:"), 1)
        # Rows of a later run are appended after them, and the rows already there are counted, not repeated.
        later = rows + [self.row("Later", "killed: crowded", "vetting: https://example.com/l")]
        fourth = self.run_script({**data, "ledgerMarkdown": "\n".join(later)})
        self.assertIn(f"appended 1 row to {self.strategies / 'LEDGER.md'} (7 were already there)", fourth.stdout)
        self.assertTrue((self.strategies / "LEDGER.md").read_text(encoding="utf-8").endswith(later[-1] + "\n"))

    def test_a_brief_saved_by_hand_is_left_alone(self):
        best = self.strategy("Alpha", KILLED)
        best["brief"] = best["brief"].rstrip("\n")   # most real outputs end without a newline
        rows = [self.row("Alpha", "killed: no return", "vetting: it adds nothing over bills; presented as best remaining, [brief](2026-01-02-alpha.md)")]
        self.strategies.mkdir()
        (self.strategies / "2026-01-02-alpha.md").write_text(best["brief"], encoding="utf-8")
        (self.strategies / "LEDGER.md").write_text(saver.LEDGER_HEADER + rows[0] + "\n", encoding="utf-8")
        before = self.snapshot()
        again = self.run_script(self.result(best=best, rows=rows))
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        self.assertIn("was already saved (best remaining)", again.stdout)
        self.assertIn("appended 0 rows", again.stdout)
        self.assertEqual(self.snapshot(), before)

    def test_a_brief_already_there_is_never_overwritten_and_the_row_links_the_new_name(self):
        self.strategies.mkdir()
        (self.strategies / "2026-01-02-alpha-revet.md").write_text("an earlier re-vet\n", encoding="utf-8")
        (self.strategies / "2026-01-02-alpha-revet-2.md").write_text("and another\n", encoding="utf-8")
        best = self.strategy("Alpha", KILLED, slug="alpha-revet")
        best["brief"] = best["brief"].replace("# Alpha: a pitch", "# Alpha (re-vet 2026-01-02): a pitch")
        rows = ["| 2026-01-02 | Alpha (re-vet 2026-01-02): a thing | killed: no return | forecasting tournaments | vetting: bills pay more; presented as best remaining, [brief](2026-01-02-alpha-revet.md) |"]
        out = self.run_script(self.result(best=best, rows=rows))
        self.assertEqual((self.strategies / "2026-01-02-alpha-revet.md").read_text(encoding="utf-8"), "an earlier re-vet\n")
        self.assertEqual((self.strategies / "2026-01-02-alpha-revet-2.md").read_text(encoding="utf-8"), "and another\n")
        self.assertEqual((self.strategies / "2026-01-02-alpha-revet-3.md").read_text(encoding="utf-8"), best["brief"])
        text = (self.strategies / "LEDGER.md").read_text(encoding="utf-8")
        self.assertIn("[brief](2026-01-02-alpha-revet-3.md)", text)
        self.assertNotIn("[brief](2026-01-02-alpha-revet.md)", text)
        self.assertIn("2026-01-02-alpha-revet.md was already there, so this brief is 2026-01-02-alpha-revet-3.md, and its ledger row links that name", out.stdout)
        # Saved again, it is found under the name it was given.
        again = self.run_script(self.result(best=best, rows=rows))
        self.assertIn("was already saved (best remaining)", again.stdout)
        self.assertFalse((self.strategies / "2026-01-02-alpha-revet-4.md").exists())

    def test_two_briefs_of_one_run_never_end_up_under_each_other_s_names(self):
        self.strategies.mkdir()
        (self.strategies / "2026-01-02-quote-tool.md").write_text("an earlier strategy\n", encoding="utf-8")
        a, b = self.strategy("Alpha", slug="quote-tool"), self.strategy("Beta", slug="quote-tool-2")
        rows = [self.row("Alpha", "selected", "[brief](2026-01-02-quote-tool.md)"), self.row("Beta", "selected", "[brief](2026-01-02-quote-tool-2.md)")]
        self.run_script(self.result(chosen=[a, b], rows=rows))
        self.assertEqual((self.strategies / "2026-01-02-quote-tool.md").read_text(encoding="utf-8"), "an earlier strategy\n")
        self.assertEqual((self.strategies / "2026-01-02-quote-tool-2.md").read_text(encoding="utf-8"), b["brief"])
        self.assertEqual((self.strategies / "2026-01-02-quote-tool-3.md").read_text(encoding="utf-8"), a["brief"])
        text = (self.strategies / "LEDGER.md").read_text(encoding="utf-8")
        self.assertIn("| Alpha: a thing | selected | forecasting tournaments | [brief](2026-01-02-quote-tool-3.md) |", text)
        self.assertIn("| Beta: a thing | selected | forecasting tournaments | [brief](2026-01-02-quote-tool-2.md) |", text)

    def test_a_brief_s_file_name_stays_inside_strategies_whatever_its_slug(self):
        escape = self.strategy("Alpha", KILLED, slug="../../escape")
        self.run_script(self.result(best=escape))
        self.assertFalse((self.project.parent / "escape.md").exists())
        self.assertEqual(len(list(self.strategies.glob("2026-*escape*.md"))), 1, "inside strategies/, under a name with no path in it")
        self.assertEqual([p for p in self.project.rglob("*escape*") if p.parent != self.strategies], [])
        # A result with neither a date nor a usable slug still gets a name: the skill's own word for what it saves.
        planned, _ = saver.plan({"date": "", "chosen": [], "bestRemaining": self.strategy("Alpha", KILLED, slug="-"), "ledgerMarkdown": ""}, self.strategies, set())
        self.assertEqual(planned[0][3], "strategy.md")

    def test_it_exits_0_when_all_is_clean_1_when_the_check_finds_a_problem_and_2_when_nothing_could_be_saved(self):
        alpha = self.strategy("Alpha")
        rows = [self.row("Alpha", "selected", "[brief](2026-01-02-alpha.md)")]
        # 1: the check reports a problem, and the files are saved all the same.
        broken = dict(alpha, brief=with_field(alpha["brief"], "Repository", "Public: nothing to hide"))
        bad = self.run_script(self.result(chosen=[broken], rows=rows))
        self.assertEqual(bad.returncode, 1)
        self.assertIn('problem: the **Repository:** value begins "Public: nothing to hide"; it has to begin "Private"', bad.stdout)
        self.assertEqual((self.strategies / "2026-01-02-alpha.md").read_text(encoding="utf-8"), broken["brief"])
        self.assertTrue((self.strategies / "LEDGER.md").read_text(encoding="utf-8").endswith(rows[0] + "\n"))
        self.assertNotIn("Traceback", bad.stderr)
        # A verdict the run's own ledger row contradicts is a problem too.
        other = Path(tempfile.mkdtemp(dir=self.project))
        disagree = self.run_script(self.result(chosen=[alpha], rows=[self.row("Alpha", "runner-up", "passed vetting, but the red team didn't finish; [brief](2026-01-02-alpha.md)")]), project=other)
        self.assertEqual(disagree.returncode, 1)
        self.assertIn('the verdict reads as passed, but the newest ledger row for Alpha says "runner-up"', disagree.stdout)
        # 0: the same run with nothing wrong in it.
        clean = Path(tempfile.mkdtemp(dir=self.project))
        good = self.run_script(self.result(chosen=[alpha], rows=rows), project=clean)
        self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
        self.assertIn("reads as passed; no problems", good.stdout)
        # 2: not a finished run, or no output file at all. Nothing is written.
        empty = Path(tempfile.mkdtemp(dir=self.project))
        for payload in ({"chosen": []}, {"summary": "still running"}, ["a"], {"result": {"chosen": [], "ledgerMarkdown": ""}}):
            unfinished = self.run_script(payload, project=empty)
            self.assertEqual(unfinished.returncode, 2, payload)
            self.assertIn("this isn't the result of a finished strategy-pipeline run (it has no chosen, ledgerMarkdown, and date)", unfinished.stderr)
        missing = attempt("save_run.py", self.project / "nope.json", "--project", empty)
        self.assertEqual(missing.returncode, 2)
        self.assertNotIn("Traceback", missing.stderr)
        garbled = self.project / "garbled.output"
        garbled.write_text("{not json", encoding="utf-8")
        self.assertEqual(attempt("save_run.py", garbled, "--project", empty).returncode, 2)
        self.assertEqual(attempt("save_run.py").returncode, 2, "no output file named")
        self.assertEqual(list(empty.iterdir()), [])

    def test_a_wrong_project_is_refused_and_nothing_is_written(self):
        data = self.result(best=self.strategy("Alpha", KILLED), rows=[self.row("Alpha", "killed: no return", "n")])
        self.strategies.mkdir()
        (self.strategies / "LEDGER.md").write_text(saver.LEDGER_HEADER, encoding="utf-8")
        # The strategies directory itself, which is where the ledger path points: a second ledger would start inside it.
        inside = self.run_script(data, project=self.strategies)
        self.assertEqual(inside.returncode, 2)
        self.assertIn("nothing was saved: ", inside.stderr)
        self.assertIn("holds LEDGER.md itself: --project is the directory that holds strategies/", inside.stderr)
        self.assertIn(str(self.project.resolve()), inside.stderr)
        self.assertFalse((self.strategies / "strategies").exists())
        missing = self.run_script(data, project=self.project / "does" / "not" / "exist")
        self.assertEqual(missing.returncode, 2)
        self.assertIn("is not a directory: --project is the directory that holds strategies/", missing.stderr)
        self.assertFalse((self.project / "does").exists())
        self.assertEqual(sorted(p.name for p in self.strategies.iterdir()), ["LEDGER.md"])
        self.assertEqual((self.strategies / "LEDGER.md").read_text(encoding="utf-8"), saver.LEDGER_HEADER)

    def test_a_failure_part_way_says_what_was_saved(self):
        data = self.result(best=self.strategy("Alpha", KILLED), rows=[self.row("Alpha", "killed: no return", "n")])
        by_hand = ("write what is missing with your file-writing tool: each brief character for character as the workflow returned it, "
                   "and its ledgerMarkdown appended to strategies/LEDGER.md as returned.\n")
        # What a shell that may not write does, here with a link into a directory that isn't there. First the ledger: the
        # brief is written, the row is not, and the script says which.
        self.strategies.mkdir()
        try:
            (self.strategies / "LEDGER.md").symlink_to(self.project / "nowhere" / "LEDGER.md")
        except (OSError, NotImplementedError):
            self.skipTest("this system makes no symbolic links")
        out = self.run_script(data)
        self.assertEqual(out.returncode, 2)
        self.assertNotIn("Traceback", out.stderr)
        self.assertTrue(out.stderr.startswith("stopped at: "), out.stderr)
        self.assertTrue(out.stderr.endswith(". Everything listed above was saved; " + by_hand), out.stderr)
        self.assertEqual(out.stderr.count("\n"), 1, "one line")
        self.assertIn(f"wrote {self.strategies / '2026-01-02-alpha.md'} (best remaining: Alpha, ", out.stdout)
        self.assertEqual((self.strategies / "2026-01-02-alpha.md").read_text(encoding="utf-8"), data["bestRemaining"]["brief"])
        self.assertNotIn("appended", out.stdout)
        self.assertNotIn("created", out.stdout)
        self.assertFalse((self.project / "nowhere").exists())
        # Then the brief itself: nothing is written, and the script says that.
        other = Path(tempfile.mkdtemp(dir=self.project))
        (other / "strategies").mkdir()
        (other / "strategies" / "2026-01-02-alpha.md").symlink_to(other / "nowhere" / "alpha.md")
        out = self.run_script(data, project=other)
        self.assertEqual(out.returncode, 2)
        self.assertNotIn("Traceback", out.stderr)
        self.assertTrue(out.stderr.startswith("stopped at: "), out.stderr)
        self.assertTrue(out.stderr.endswith(". Nothing was saved; " + by_hand), out.stderr)
        self.assertEqual(out.stdout, "")
        self.assertEqual(sorted(p.name for p in (other / "strategies").iterdir()), ["2026-01-02-alpha.md"], "no ledger was started")
        self.assertFalse((other / "nowhere").exists())

    def test_a_ledger_that_cannot_be_read_is_said_in_one_line_and_nothing_is_saved(self):
        data = self.result(best=self.strategy("Alpha", KILLED), rows=[self.row("Alpha", "killed: no return", "n")])
        # A ledger an editor saved in another encoding. Rows appended to it by hand would leave a file none of the scripts
        # can read, so the remedy is to save it again as UTF-8, never to write the rows with another tool.
        text = saver.LEDGER_HEADER + self.row("Old", "killed: no edge", "quick screen: 2 \u00d7 40 dollars a cycle") + "\n"
        for encoding in ("cp1252", "utf-16"):
            with self.subTest(encoding=encoding):
                project = Path(tempfile.mkdtemp(dir=self.project))
                (project / "strategies").mkdir()
                book = project / "strategies" / "LEDGER.md"
                book.write_bytes(text.encode(encoding))
                out = self.run_script(data, project=project)
                self.assertEqual((out.returncode, out.stdout), (2, ""))
                self.assertEqual(out.stderr, f"nothing was saved: {book} is not UTF-8 text (saved in another encoding?): re-save it as UTF-8 and run this again\n")
                self.assertNotIn("Traceback", out.stderr)
                self.assertNotIn("file-writing tool", out.stderr)
                self.assertEqual(book.read_bytes(), text.encode(encoding))
                self.assertEqual(sorted(p.name for p in (project / "strategies").iterdir()), ["LEDGER.md"])
        # A directory where the ledger should be: there is no file to append to, by this script or by hand.
        project = Path(tempfile.mkdtemp(dir=self.project))
        book = project / "strategies" / "LEDGER.md"
        book.mkdir(parents=True)
        out = self.run_script(data, project=project)
        self.assertEqual((out.returncode, out.stdout), (2, ""))
        self.assertEqual(out.stderr, f"nothing was saved: {book} is a directory, and the ledger is a file of that name: move the directory aside, or pass the "
                                     "--project whose strategies/ holds the ledger, and run this again\n")
        self.assertNotIn("file-writing tool", out.stderr)
        self.assertEqual(sorted(p.name for p in (project / "strategies").iterdir()), ["LEDGER.md"])
        self.assertEqual(list(book.iterdir()), [])
        # A ledger that is UTF-8 with a byte-order mark is a ledger like any other.
        project = Path(tempfile.mkdtemp(dir=self.project))
        (project / "strategies").mkdir()
        (project / "strategies" / "LEDGER.md").write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
        out = self.run_script(data, project=project)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertTrue((project / "strategies" / "LEDGER.md").read_bytes().endswith((data["ledgerMarkdown"] + "\n").encode("utf-8")))

    def test_rows_with_no_brief_are_still_checked_against_the_older_briefs(self):
        # Every candidate died at the quick screen, and one kill reuses the name of a strategy that passed earlier.
        self.strategies.mkdir()
        (self.strategies / "2025-12-01-sample.md").write_text(brief("Sample"), encoding="utf-8")
        (self.strategies / "LEDGER.md").write_text(saver.LEDGER_HEADER + "| 2025-12-01 | Sample: a thing | selected | forecasting tournaments | [brief](2025-12-01-sample.md) |\n", encoding="utf-8")
        out = self.run_script(self.result(rows=[self.row("Sample", "killed: no edge", "quick screen: https://example.com/x")]))
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn('the newest ledger row for Sample says "killed: no edge"', out.stdout)
        self.assertIn("1 other brief beside the ledger: 0 with no problems", out.stdout)
        # The script itself says which row took the name, before the check's report.
        said = 'note: the quick screen\'s row for "Sample: a thing" (killed: no edge) reuses a working name the ledger already holds (line 7, selected)'
        self.assertIn(said, out.stdout)
        self.assertLess(out.stdout.index(said), out.stdout.index("reads as passed"))

    def test_a_quick_screen_row_under_a_name_the_ledger_holds_is_said(self):
        # The workflow compares a screen's survivors with the names the ledger holds and renames one that is taken. A
        # candidate the screen killed or set aside is never compared, and its row then reads as the newest verdict on the
        # earlier strategy of that name. With no brief of that strategy beside the ledger, nothing else reports it.
        survivor = SURVIVOR.format(n=6, reason="Promising.", check="12 cycles a year")
        old = saver.LEDGER_HEADER + self.row("Other", "killed: crowded", "vetting: https://example.com/o") + "\n" + self.row("Sample", "runner-up", survivor) + "\n"
        whole = ('note: the quick screen\'s row for "{strategy}" ({status}) reuses a working name the ledger already holds (line 8, runner-up), so it reads as '
                 "the newest verdict on that strategy. Read both rows: if they are different strategies, rename the newer one in the row just appended, with a "
                 "number after the name")
        floor = "not for this run (floor): at floor 50, capital limit 25000, 3 hours a week: "
        screened = (
            # Every note the workflow writes at a quick screen: a kill, a hard line, a floor miss, an unproven kill, a
            # screen cut short, and a survivor the ledger check passed under a name that was taken all the same.
            ("killed: no edge", "quick screen: https://example.com/x"),
            ("killed: hard line", "quick screen: identity: a second account in a relative's name"),
            ("runner-up", floor + "quick screen: the edge is 4 dollars a month"),
            ("runner-up", 'unproven on the quick screen, which found nothing either way, so "killed: crowded" isn\'t recorded: no page'),
            ("runner-up", 'quick screen cut short when searches were refused, so "killed: no edge" isn\'t recorded: nothing was opened'),
            ("runner-up", survivor.replace("Promising.", "Another strategy.")),
        )
        for status, note in screened:
            with self.subTest(note=note):
                project = Path(tempfile.mkdtemp(dir=self.project))
                (project / "strategies").mkdir()
                book = project / "strategies" / "LEDGER.md"
                book.write_text(old, encoding="utf-8")
                new = f"| 2026-01-02 | SAMPLE: sells covered calls on odd lots | {status} | listed options with defined risk | {note} |"
                out = self.run_script(self.result(rows=[new]), project=project)
                self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
                said = whole.format(strategy="SAMPLE: sells covered calls on odd lots", status=status)
                self.assertIn(f"appended 1 row to {book}\n{said}\n", out.stdout, "after the row it speaks of, and whatever the name's case")
                self.assertEqual(out.stdout.count("note: the quick screen's row"), 1)
                self.assertEqual(book.read_text(encoding="utf-8"), old + new + "\n", "the row is appended as returned: the rename is the reader's")
                # A second save appends nothing, so it has no row to speak of.
                self.assertNotIn("reuses a working name", self.run_script(self.result(rows=[new]), project=project).stdout)
        # Rows that judge the strategy of that name again say so themselves, and a carried-over survivor that was vetted
        # keeps its own name: none of them is a quick screen's row, and nothing is said.
        vetted = (
            self.row("Sample", "killed: no return", "vetting: bills pay more (https://example.com/rates)"),
            self.row("Sample", "runner-up", floor + "excess 12 dollars a month on 25000 dollars of capital"),
            self.row("Sample", "runner-up", UNPROVEN),
            self.row("Sample", "runner-up", HELD),
            "| 2026-01-02 | Sample (re-vet 2026-01-02): a thing | killed: no edge | forecasting tournaments | vetting: quick screen: said its first row (https://example.com/x) |",
            # A name of its own, a number after the name included, shares nothing.
            self.row("Sample 2", "killed: no edge", "quick screen: https://example.com/x"),
            self.row("Fresh", "killed: no edge", "quick screen: https://example.com/x"),
            "| 2026-01-02 | (territories scanned, no candidates) | scanned | government securities auctions | round 1 |",
        )
        project = Path(tempfile.mkdtemp(dir=self.project))
        (project / "strategies").mkdir()
        (project / "strategies" / "LEDGER.md").write_text(old, encoding="utf-8")
        quiet = self.run_script(self.result(rows=vetted), project=project)
        self.assertEqual(quiet.returncode, 0, quiet.stdout + quiet.stderr)
        self.assertIn("appended 8 rows", quiet.stdout)
        self.assertNotIn("reuses a working name", quiet.stdout)
        # Two of a run's rows in one save: each is said, with the line and the status of the newest row the ledger held.
        both = [self.row("Other", "killed: tarpit", "quick screen: on the loses-money list"), self.row("Sample", "killed: no edge", "quick screen: https://example.com/x")]
        project = Path(tempfile.mkdtemp(dir=self.project))
        (project / "strategies").mkdir()
        (project / "strategies" / "LEDGER.md").write_text(old + self.row("Sample (re-vet 2026-01-01)", "killed: no return", "vetting: n") + "\n", encoding="utf-8")
        said = self.run_script(self.result(rows=both), project=project).stdout
        self.assertIn('for "Other: a thing" (killed: tarpit) reuses a working name the ledger already holds (line 7, killed: crowded)', said)
        self.assertIn('for "Sample: a thing" (killed: no edge) reuses a working name the ledger already holds (line 9, killed: no return)', said)
        self.assertEqual(saver.filed_under(both[1]), ("sample", "killed: no edge", "quick screen: https://example.com/x"))
        for line in ("", "# Strategy ledger", "| Date | Strategy | Status | Family | Note |", "|---|---|---|---|---|", "| 2026-01-02 | Sample: x | selected |"):
            self.assertEqual(saver.filed_under(line), ("", "", ""), line)

    def test_a_run_with_no_finalist_appends_its_rows_and_writes_no_brief(self):
        rows = [self.row("Dead", "killed: tarpit", "quick screen: on the loses-money list"),
                "| 2026-01-02 | (territories scanned, no candidates) | scanned | government securities auctions | round 1 |"]
        out = self.run_script(self.result(rows=rows))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("no brief to write: no finalist finished vetting", out.stdout)
        self.assertEqual(list(self.strategies.glob("2026-*.md")), [])
        self.assertTrue((self.strategies / "LEDGER.md").read_text(encoding="utf-8").endswith(rows[1] + "\n"))
        # An unfinished re-vet records nothing at all.
        nothing = self.run_script(self.result(unfinished=[{"name": "Alpha", "why": "the vetting agent returned nothing"}]))
        self.assertEqual(nothing.returncode, 0)
        self.assertIn("a re-vet reached no verdict and recorded nothing", nothing.stdout)
        self.assertIn("appended 0 rows", nothing.stdout)
        self.assertIn("- re-vets that reached no verdict, and recorded nothing: Alpha: the vetting agent returned nothing", nothing.stdout)

    def test_nothing_passed_writes_the_best_remaining_brief_once(self):
        best = self.strategy("Alpha", KILLED)
        rows = [self.row("Alpha", "killed: no return", "vetting: bills pay more; presented as best remaining, [brief](2026-01-02-alpha.md)")]
        first = self.run_script(self.result(best=best, rows=rows))
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertIn("(best remaining: Alpha, ", first.stdout)
        self.assertIn("2026-01-02-alpha.md: reads as not passed; no problems", first.stdout)
        # A chosen strategy means the best remaining one, if the result still carries it, is not written.
        third = self.run_script(self.result(chosen=[self.strategy("Gamma")], best=self.strategy("Delta", KILLED), rows=[self.row("Gamma", "selected", "[brief](2026-01-02-gamma.md)")]))
        self.assertFalse((self.strategies / "2026-01-02-delta.md").exists(), third.stdout)
        self.assertTrue((self.strategies / "2026-01-02-gamma.md").exists())

    def test_it_prints_what_the_reply_needs_from_the_result_before_the_check_s_report(self):
        alpha = self.strategy("Alpha", numbers={"netYear": 1240, "hurdleYear": 86.4, "hurdlePct": 4.32, "excessMonth": 96.13333333333334, "scaledYear": 1273.6,
                                                "capital": 9000, "assumed": ["cyclesYear"]})
        floor = not_for_run("floor", rest="excess 12 dollars a month")
        out = self.run_script(self.result(
            chosen=[alpha], rows=[self.row("Alpha", "selected", "[brief](2026-01-02-alpha.md)")],
            rounds=2, candidatesScreened=41, searchesUsed=143, searchBudget=250, venueLookupsUsed=96,
            capitalLimit=25000, floorMonthly=50, hoursWeekly=3, billRate=4.32, exclude=["crypto", "options"],
            counts={"killed: hard line": 1, "runner-up": 4, "selected": 1, "killed: no return": 4},
            funnel={"screened": 41, "survivors": 9, "carriedOver": 2, "vetted": 5, "clearedVetting": 3, "redTeamed": 2, "passed": 2, "unproven": 1, "held": 0,
                    "killed": 1, "notForRun": 1, "notConfirmed": 1, "gateFailures": {"netReturn": 3, "evidence": 2, "handsOff": 1, "bounded": 1}},
            unvetted=[{"name": f"Survivor {i}"} for i in range(14)],
            ledgerRepeats=[{"name": "FrostLot", "repeats": "OddLot: one odd lot per issuer tender offer [selected, 2026-12-01]", "why": "same mechanism", "foundBy": "ledger check"},
                           {"name": "FeeBook", "repeats": "RateScope", "why": "same mechanism", "foundBy": "vetter"}],
            notForRun=[{"name": "BoxLend", "reason": floor}], unproven=[{"name": "MakerQuote", "reason": UNPROVEN}],
            held=[{"name": "LendOut", "reason": "held until a person settles\nwhether the lending agreement allows it"}],
            unfinished=[{"name": "Delta", "why": "the vetting agent returned nothing"}],
            territoriesUnused=[{"family": "forecasting tournaments"}, {"family": "government securities auctions"}], searchRefused=True))
        told = out.stdout.split("For the reply:\n")[1].split("\n")
        want = [
            "- the run: 2 round(s), 41 candidates screened, 143 of 250 searches and 96 venue lookups",
            "- the run's inputs: capital up to 25,000 dollars, a floor of 50 dollars a month over the hurdle, 3 hours a week, a Treasury bill rate of 4.32 percent a year, "
            "never proposed: crypto; options",
            "- the numbers the script computed for Alpha, expected in an average year: net income of 1,240 dollars after every cost; a hurdle of 86.4 dollars (4.32 percent a year "
            "on the capital for the time it is tied up); an excess over the hurdle of 1,154 dollars, or 96.13 a month, against this run's floor of 50 a month; 1,274 dollars over "
            "the hurdle before the costs that don't grow with size; 9,000 dollars of capital committed; assumed, not linked: cycles a year",
            "- ledger rows by outcome: 4 killed: no return, 4 runner-up, 1 killed: hard line, 1 selected",
            "- the funnel: 41 screened, 9 survived the quick screen, 2 carried over from earlier launches, 5 vetted, 3 cleared vetting, 2 red-teamed, 2 passed "
            "(of the vetted: 1 not for this run, 1 left unproven, 1 not confirmed, 1 killed)",
            "- gates the vetted finalists missed: Net return 3, Evidence 2, Bounded loss 1, Hands-off 1",
            "- searches were refused: the search tool's own budget is gone, so another launch now would meet the same wall",
            "- dropped for repeating a ledger strategy (2; the ledger has the strategy, so only one carried over from an earlier launch gets a row, which says so): "
            "FrostLot = OddLot: one odd lot per issuer tender offer [selected, 2026-12-01] (found by the ledger check); FeeBook = RateScope (found by the vetter)",
            "- survived the quick screen and were never vetted (14 returned in unvetted, for a relaunch to pass as carryOver): " + ", ".join(f"Survivor {i}" for i in range(12)) + ", and 2 more",
            f"- sound, but not for this run (its brief is saved; a run with a lower floor, more capital, or more hours than the reason names may take it up): BoxLend: {floor}",
            f"- unproven, for a test to settle (its brief has the first experiment): MakerQuote: {UNPROVEN}",
            "- held on a question a person has to settle: LendOut: held until a person settles whether the lending agreement allows it",
            "- re-vets that reached no verdict, and recorded nothing: Delta: the vetting agent returned nothing",
            "- territories drawn and never scanned: 2 (in territoriesUnused, for a relaunch to use first)",
        ]
        for number, line in enumerate(want):
            self.assertEqual(told[number], line)
        # The check's report still ends the output, which is where the skill tells its reader to look for it.
        self.assertLess(out.stdout.index("For the reply:"), out.stdout.index("2026-01-02-alpha.md: reads as passed"))
        self.assertLess(out.stdout.index("appended 1 row"), out.stdout.index("For the reply:"))
        self.assertNotIn("$", out.stdout)
        # A result with none of this to report says nothing rather than empty lines.
        self.assertNotIn("For the reply:", self.run_script(self.result(rows=[self.row("Dead", "killed: no edge", "n")])).stdout)

    def test_the_summary_names_the_gates_and_the_funnel_of_this_skill(self):
        self.assertEqual(saver.GATE_LABELS, {"evidence": "Evidence", "persistence": "Persistence", "netReturn": "Net return", "access": "Access", "bounded": "Bounded loss",
                                             "privacy": "Privacy", "handsOff": "Hands-off", "feasibility": "Feasibility"})
        funnel = {"screened": 61, "survivors": 22, "vetted": 12, "clearedVetting": 0, "redTeamed": 0, "passed": 0, "unproven": 5, "held": 1, "killed": 4, "notForRun": 2,
                  "gateFailures": {"netReturn": 9, "evidence": 7, "persistence": 3, "access": 2, "bounded": 2, "privacy": 1, "handsOff": 1, "feasibility": 1, "odd": 1}}
        lines = saver.summary(self.result(funnel=funnel))
        self.assertIn("the funnel: 61 screened, 22 survived the quick screen, 12 vetted, 0 cleared vetting, 0 red-teamed, 0 passed "
                      "(of the vetted: 2 not for this run, 5 left unproven, 1 held, 4 killed)", lines)
        # The most missed first; a gate the script has no label for is still counted, under the key the workflow gave it.
        self.assertIn("gates the vetted finalists missed: Net return 9, Evidence 7, Persistence 3, Access 2, Bounded loss 2, Feasibility 1, Hands-off 1, odd 1, Privacy 1", lines)
        self.assertIn("no finalist cleared vetting: after two such launches in a row, stop and report these gates rather than launch again", lines)
        bare = saver.summary(self.result(funnel={**funnel, "gateFailures": {}}))
        self.assertIn("no finalist cleared vetting: after two such launches in a row, stop and report what killed or held them rather than launch again", bare)
        self.assertFalse(any(line.startswith("gates the vetted finalists missed") for line in bare))
        passed = saver.summary(self.result(funnel={**funnel, "clearedVetting": 2, "redTeamed": 2, "passed": 1}))
        self.assertFalse(any(line.startswith("no finalist cleared vetting") for line in passed))
        self.assertFalse(any("carried over" in line for line in saver.summary(self.result(funnel={**funnel, "carriedOver": 0}))))
        # A strategy's computed numbers are quoted as they are, a loss included, and never as a promise.
        numbers = {"netYear": 100, "hurdleYear": 400, "hurdlePct": 4, "excessMonth": -25, "scaledYear": -300, "assumed": []}
        self.assertEqual(saver.computed({"name": "A", "numbers": numbers}, "50"),
                         "the numbers the script computed for A, expected in an average year: net income of 100 dollars after every cost; a hurdle of 400 dollars "
                         "(4 percent a year on the capital for the time it is tied up); an excess over the hurdle of -300 dollars, or -25 a month, against this run's "
                         "floor of 50 a month; -300 dollars over the hurdle before the costs that don't grow with size; every factor linked to a source")
        self.assertIn("assumed, not linked: cycles a year, size per cycle, net edge", saver.computed({"name": "A", "numbers": {**numbers, "assumed": ["cyclesYear", "sizePerCycle", "netEdge"]}}))
        # The capital committed is what the reply takes its percents on, so it is printed with the rest, between the
        # scaled figure and the factors. A result from before the workflow returned it prints as above, without it.
        self.assertTrue(saver.computed({"name": "A", "numbers": {**numbers, "capital": 9000}}, "50").endswith(
            "; -300 dollars over the hurdle before the costs that don't grow with size; 9,000 dollars of capital committed; every factor linked to a source"))
        self.assertIn("; 12,500 dollars of capital committed; ", saver.computed({"name": "A", "numbers": {**numbers, "capital": 12500.4}}), "written as every amount is")
        for none in (None, "9000", True, float("nan")):
            self.assertNotIn("capital committed", saver.computed({"name": "A", "numbers": {**numbers, "capital": none}}), none)
        for nothing in ({"name": "A"}, {"name": "A", "numbers": {"netYear": None, "assumed": []}}, {"name": "A", "numbers": "n"}, None):
            self.assertIsNone(saver.computed(nothing))
        self.assertEqual([saver.amount(v) for v in (25000, 50, 3, 4.32, 2.5, 96.1333, 1273.6, -0.001, 0, True, None, "5", float("inf"), float("nan"))],
                         ["25,000", "50", "3", "4.32", "2.5", "96.13", "1,274", "0", "0", None, None, None, None, None])
        # A summary is a convenience: a result with odd fields says less, and nothing fails.
        self.assertEqual(saver.summary({"ledgerRepeats": "garbled", "unvetted": [None, 3], "counts": [], "held": {"name": "x"}, "notForRun": "x", "exclude": "crypto",
                                        "chosen": [3, {"numbers": "n"}]}), [])
        self.assertEqual(saver.summary({"counts": {"selected": "one", "runner-up": 2}}), ["ledger rows by outcome: 2 runner-up"])
        odd = {"unvetted": 3, "ledgerRepeats": 7, "held": True, "unfinished": 1.5, "territoriesUnused": 4, "counts": 9, "funnel": "none", "capitalLimit": "lots",
               "floorMonthly": True, "billRate": float("nan"), "notForRun": 2, "unproven": {"name": "x"}}
        self.assertEqual(saver.summary(odd), [])
        alpha = self.strategy("Alpha")
        checked = self.run_script(self.result(chosen=[alpha], rows=[self.row("Alpha", "selected", "[brief](2026-01-02-alpha.md)")],
                                              **{key: value for key, value in odd.items() if key != "billRate"}))
        self.assertNotIn("Traceback", checked.stderr)
        self.assertIn("2026-01-02-alpha.md: reads as passed", checked.stdout)

    def test_a_held_reason_is_printed_whole(self):
        # A held strategy that is not the best remaining has no brief, and its reason ends with the document that settles
        # the hold and who issues it: the reply has to give that, so the line has room for all of it.
        self.assertEqual((saver.REASON_MAX, saver.HELD_REASON_MAX), (300, 900))
        settles = "What settles it: the written approval for automated order entry, issued by the broker's electronic channels group."
        reason = "held until a person settles an open terms or liability question; re-vet it then. " + "the agreement is silent on unattended orders. " * 8 + settles
        self.assertTrue(480 < len(reason) < 900, len(reason))
        lines = saver.summary(self.result(held=[{"name": "GrantBot", "reason": reason}]))
        self.assertEqual(lines, [f"held on a question a person has to settle: GrantBot: {reason}"])
        # Past the room a held row's note has, it is cut, with a mark that says so.
        long = reason.replace(settles, "the agreement is silent on unattended orders. " * 12 + settles)
        self.assertGreater(len(long), 900)
        cut = saver.summary(self.result(held=[{"name": "GrantBot", "reason": long}]))[0].split("GrantBot: ")[1]
        self.assertEqual((len(cut) <= 900, cut.endswith("\u2026"), long.startswith(cut[:-1])), (True, True, True))
        self.assertGreater(len(cut), 890)
        # Every other reason has its brief to be read from, and keeps the shorter line.
        for key, why in (("unproven", "reason"), ("notForRun", "reason"), ("unfinished", "why")):
            other = saver.summary(self.result(**{key: [{"name": "GrantBot", why: reason}]}))[0].split("GrantBot: ")[1]
            self.assertEqual((len(other) <= 300, other.endswith("\u2026")), (True, True), key)
            self.assertNotIn(settles, other)
        out = self.run_script(self.result(rows=[self.row("GrantBot", "runner-up", reason)], held=[{"name": "GrantBot", "reason": reason}]))
        self.assertIn(f"- held on a question a person has to settle: GrantBot: {reason}\n", out.stdout)

    def test_a_launch_on_the_person_s_own_strategy_reports_no_scan_and_no_screen(self):
        # The workflow counts the person's own strategy as one candidate screened and one survivor, so that the funnel's
        # steps add up, and returns no territory, used or unused. Nothing was scanned and no quick screen ran, and the
        # reply is not told otherwise.
        funnel = {"screened": 1, "survivors": 1, "carriedOver": 0, "vetted": 1, "clearedVetting": 1, "redTeamed": 1, "passed": 1, "unproven": 0, "held": 0,
                  "killed": 0, "notForRun": 0, "notConfirmed": 0, "gateFailures": {}}
        own = dict(rounds=1, candidatesScreened=1, searchesUsed=31, searchBudget=250, venueLookupsUsed=9, territoriesUsed=[], territoriesUnused=[], funnel=funnel)
        lines = saver.summary(self.result(**own))
        self.assertEqual(lines, ["the run: a launch on the person's own strategy (no scan and no quick screen), 1 round(s), 31 of 250 searches and 9 venue lookups",
                                 "the funnel: 1 vetted, 1 cleared vetting, 1 red-teamed, 1 passed"])
        # One whose vetter returned nothing vetted nothing, and says so.
        lost = saver.summary(self.result(**{**own, "funnel": {**funnel, "vetted": 0, "clearedVetting": 0, "redTeamed": 0, "passed": 0}}))
        self.assertEqual(lost[1], "the funnel: 0 vetted, 0 cleared vetting, 0 red-teamed, 0 passed")
        self.assertFalse(any("screen" in line and "no quick screen" not in line for line in lines + lost), lines + lost)
        # A launch that scans has a territory in one of the two lists, and its two counts are printed: a scan that found
        # one candidate, a launch that scanned nothing and vetted what was carried over, and a result with neither list.
        scanned = ["the run: 1 round(s), 1 candidates screened, 31 of 250 searches and 9 venue lookups",
                   "the funnel: 1 screened, 1 survived the quick screen, 1 vetted, 1 cleared vetting, 1 red-teamed, 1 passed"]
        for lists in ({"territoriesUsed": ["forecasting tournaments"], "territoriesUnused": []},
                      {"territoriesUsed": [], "territoriesUnused": [{"family": "forecasting tournaments"}]},
                      {"territoriesUsed": None, "territoriesUnused": None}, {"territoriesUnused": []}, {"territoriesUsed": []}):
            with self.subTest(lists=lists):
                rest = {key: value for key, value in own.items() if not key.startswith("territories")}
                self.assertEqual(saver.summary(self.result(**rest, **lists))[:2], scanned)
        out = self.run_script(self.result(chosen=[self.strategy("Alpha")], rows=[self.row("Alpha", "selected", "[brief](2026-01-02-alpha.md)", family="user-directed")], **own))
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("For the reply:\n- the run: a launch on the person's own strategy (no scan and no quick screen), 1 round(s), 31 of 250 searches and 9 venue lookups\n", out.stdout)
        self.assertIn("- the funnel: 1 vetted, 1 cleared vetting, 1 red-teamed, 1 passed\n", out.stdout)
        self.assertNotIn("candidates screened", out.stdout)
        self.assertNotIn("survived the quick screen", out.stdout)

    def test_it_reads_the_result_however_the_output_file_holds_it(self):
        data = self.result(best=self.strategy("Alpha", KILLED), rows=[self.row("Alpha", "killed: no return", "n")])
        path = self.project / "o.json"
        for payload in (data, {"result": data}, {"result": json.dumps(data)}, json.dumps(data)):
            path.write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(saver.load_result(path)["date"], "2026-01-02")
        for bad in ({"result": {"chosen": []}}, {"summary": "still running"}, ["a"], {"chosen": [], "ledgerMarkdown": ""}):
            path.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(ValueError):
                saver.load_result(path)
        bare = self.run_script(data, wrap=False)
        self.assertEqual(bare.returncode, 0, bare.stdout + bare.stderr)
        self.assertTrue((self.strategies / "2026-01-02-alpha.md").exists())


class CheckBrief(unittest.TestCase):
    """scripts/check_brief.py, which save_run.py runs on every brief it writes."""

    LEDGER = HEADER + "| 2026-01-02 | Sample: a thing | {status} | forecasting tournaments | [brief](2026-01-02-sample.md) |\n"

    def problems(self, text, *needles, ledger_text=None):
        """The problems the full check reports, having asserted that one of them holds every needle."""
        found = checker.check(text, ledger_text)[1]
        self.assertTrue([p for p in found if all(needle in p for needle in needles)], f"{needles} not in {found}")
        return found

    def test_the_filled_template_passes(self):
        text = brief()
        self.assertEqual(checker.check(text, self.LEDGER.format(status="selected"), file_name="2026-01-02-sample.md"), ("passed", [], []))
        self.assertEqual(checker.check(text, None), ("passed", [], []))
        self.assertEqual(checker.check(text, None, header_only=True), ("passed", [], []))
        self.assertEqual(checker.placeholders_left(text), [])
        self.assertEqual(checker.plain_promises(text), [])
        self.assertEqual(checker.working_name(text.splitlines()[0]), "Sample")
        # Filled the way the other skill's tests fill theirs, the template misses only what this checker adds to a pass:
        # the Repository line has to begin "Private", and the worst realistic case has to be a figure.
        naive = "\n".join(["# Sample: a pitch", *BLOCK.splitlines()[1:]]).replace("(<url>)", "(https://example.com/page)")
        naive = re.sub(r"\*\*Verdict:\*\* <[^>]*>", f"**Verdict:** {PASSED}", naive)
        naive = re.sub(r"(- \*\*Red team:\*\*) <[^\n]*", r"\1 an independent agent ran 8 fresh searches and found nothing that ends it.", naive)
        naive = re.sub(r"(- \*\*Stop if:\*\*) <[^\n]*", r"\1 net edge under 1 percent across the first 30 offers, or by day 60.", naive)
        naive = re.sub(r"(- \*\*Before any code:\*\*) <[^\n]*", r"\1 1. Confirm the venue is open where you live (the person, free).", naive)
        while re.search(r"<[^<>\n]*>", naive):
            naive = re.sub(r"<[^<>\n]*>", "filled in", naive)
        reading, problems, notes = checker.check(naive, None)
        self.assertEqual(reading, "passed")
        self.assertEqual(len(problems), 2, problems)
        self.assertIn('the **Repository:** value begins "filled in"; it has to begin "Private"', problems[0])
        self.assertIn('the "Worst realistic case" line has no number', problems[1])
        self.assertEqual(len(notes), 1, notes)
        self.assertIn("10 scorecard scores are not a number from 1 to 5", notes[0], "the template's own x/5 is a score not filled in")

    def test_the_unfilled_template_is_not_a_brief(self):
        raw = re.sub(r"\*\*Verdict:\*\* <[^>]*>", "**Verdict:** Passed with caveats", BLOCK.replace("# <Working name>: <one-line pitch>", "# Sample: a pitch"))
        _, problems, _ = checker.check(raw, None)
        self.assertTrue(any("placeholders are left" in p for p in problems), problems)
        # On a brief that didn't pass, a placeholder is worth a note, not a failure.
        killed = raw.replace("**Verdict:** Passed with caveats", "**Verdict:** Killed: no return")
        _, problems, notes = checker.check(killed, None)
        self.assertFalse(any("placeholder" in p for p in problems))
        self.assertTrue(any("placeholder" in n for n in notes))
        # Only the template's own placeholders count as left in: a brief may hold a "<ticker>" of its own in prose.
        self.assertIn("<...>", checker.template_placeholders())
        self.assertIn("<YYYY-MM-DD>", checker.template_placeholders())
        prose = brief().replace("## The strategy\n", "## The strategy\nIt calls `GET /v1/offers/<ticker>`, mails alerts+<lot>@example.com, and runs in <5 minutes.\n", 1)
        self.assertEqual(checker.check(prose, None)[1], [])
        left = brief().replace("## The strategy\n", "## The strategy\n<...>\n", 1)
        self.assertTrue(any("1 template placeholder is left in the text, such as <...>" in p for p in checker.check(left, None)[1]))

    def test_what_the_checker_asks_for_is_what_the_template_holds(self):
        self.assertEqual(checker.HEADER_FIELDS, ("Verdict", "Repository", "Copy rule", "Open source", "Assumed builder", "For", "Form", "Model", "Venue", "Edge", "Capital",
                                                 "Money at risk", "Exposure", "Tax"))
        self.assertEqual(checker.SECTIONS, ("What the build must keep", "The opportunity", "The strategy", "Why it persists", "Why now", "What a clone would take", "MVP",
                                            "Customers and revenue", "Money at risk", "Where the operator's name appears", "Tax and records", "Risks and kill criteria",
                                            "Vetting record"))
        self.assertEqual(checker.MUST_KEEP, ("Private", "Own account and identity", "Venue terms", "Market conduct", "Own information", "Capital limit", "Stops", "Keys",
                                             "Records", "Launch scope", "Conditions of the verdict"))
        self.assertEqual(checker.REQUIRED, ("Payer", "Return arithmetic", "When it loses", "Hands-off path", "First experiment", "Maximum loss", "Worst realistic case",
                                            "What the operator owes", "Public trace", "Tax treatment", "What this makes the operator", "Ask a tax professional", "Depends on",
                                            "Stack sketch", "Out of scope for v1", "Before publishing anything", "Decay risk", "Legal", "Before any code", "Red team", "Stop if"))
        self.assertEqual(checker.DIMENSIONS, ("Evidence", "Persistence", "Net return", "Access", "Bounded loss", "Privacy", "Hands-off", "Copy-safe", "Feasibility", "Why now"))
        self.assertEqual(checker.NEGATIONS, ("no", "not", "never", "nothing", "isn't", "aren't", "cannot", "can't", "without"))
        self.assertEqual(checker.OPENINGS, ("Passed vetting", "Passed with caveats", "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Unvetted", "Superseded"))
        self.assertFalse(hasattr(checker, "TERMS_READ_SINCE"))
        self.assertFalse(hasattr(checker, "FORK_SECTIONS"))
        # The template's block has each of them where the checker looks.
        self.assertEqual(tuple(re.findall(r"(?m)^## (.+)$", BLOCK)), checker.SECTIONS)
        found = checker.fields(checker.header(BLOCK))
        for field in checker.HEADER_FIELDS:
            self.assertIn(field, found)
        self.assertTrue(found["Copy rule"].startswith("Private source"))
        self.assertTrue(found["Open source"].startswith("No: private repository"))
        parts = checker.sections(BLOCK)
        keep = parts[checker.place(parts, "What the build must keep")][1]
        self.assertEqual(tuple(re.findall(r"(?m)^- \*\*([^*]+):\*\*", keep)), checker.MUST_KEEP)
        for label in checker.REQUIRED:
            self.assertEqual(len(re.findall(r"(?m)^- \*\*" + re.escape(label) + r":\*\*", BLOCK)), 1, label)
        for label, home in checker.READ_UNDER.items():
            self.assertIsNotNone(checker.bullet(parts[checker.place(parts, home)][1], label), label)
        self.assertEqual(checker.READ_UNDER, {"Stack sketch": "MVP", "Out of scope for v1": "MVP", "First experiment": "Customers and revenue",
                                              "Stop if": "Risks and kill criteria", "Legal": "Risks and kill criteria"})
        self.assertEqual(tuple(re.findall(r"(?m)^\| ([^|]+) \| x/5 \|", BLOCK)), checker.DIMENSIONS)
        # The five fixed texts of the body, each whole, at the start or the end of its section; and the research line.
        fixed = {
            "What the build must keep": ("open", "Requirements, not descriptions: the verdict holds only while every line here holds."),
            "Customers and revenue": ("open", "Nothing is sold and there are no customers; the heading is the one the build pipeline reads the first experiment from."),
            "Where the operator's name appears": ("open", "Private here means not public. The venue sees every order and payout, reports to its regulators and the tax authority, "
                                                  "and a court can order its records produced; a private repository changes none of that."),
            "Tax and records": ("close", "The income is reported; nothing here depends on it going unreported. These lines say what public sources say; they are questions "
                                "for a tax professional, not advice."),
            "Vetting record": ("open", "How the strategy was judged. Nothing from here on is a requirement."),
        }
        self.assertEqual({section: (side, text) for section, side, text, _ in checker.FIXED}, fixed)
        for section, (side, text) in fixed.items():
            lines = parts[checker.place(parts, section)][1].strip().splitlines()
            self.assertEqual(lines[0] if side == "open" else lines[-1], text)
        research = ("Research from public sources read on <YYYY-MM-DD>. Not investment, legal, or tax advice. A pass means these checks found no block; it does not mean "
                    "the strategy is lawful or suitable for you, or that it will make money.")
        self.assertEqual(checker.RESEARCH_OPENS + "<YYYY-MM-DD>" + checker.RESEARCH_REST, research)
        self.assertIn("\n" + research + "\n\n## What the build must keep", BLOCK, "the research line closes the header")
        # Every verdict the template offers opens the way the checker allows, and only the first two read as passed.
        options = [option.strip() for option in found["Verdict"].strip("<>").split("|")]
        self.assertGreaterEqual(len(options), 8)
        for option in options:
            self.assertTrue(option.startswith(checker.OPENINGS), option)
        self.assertEqual([option for option in options if checker.reads_as(option) == "passed"], ["Passed vetting", "Passed with caveats"])
        self.assertTrue(any("runner-up" in option and checker.reads_as(option) == "not passed" for option in options))
        self.assertNotIn("Not chosen", _template)

    def test_each_missing_heading_is_reported(self):
        text = brief()
        for section in checker.SECTIONS:
            with self.subTest(section=section):
                gone = text.replace(f"## {section}\n", f"## Not {section}\n")
                self.assertNotEqual(gone, text)
                found = self.problems(gone, f'the "## {section}" section is missing')
                self.assertEqual(len(found), 1, "one renamed heading is one finding")
                removed = re.sub(r"(?ms)^## " + re.escape(section) + r"\n.*?(?=^## |\Z)", "", text, count=1)
                self.assertNotIn(f"## {section}", removed)
                self.problems(removed, f'the "## {section}" section is missing')
        # The design stages read the sections in the template's order.
        parts = re.split(r"(?m)^(?=## )", text)
        names = [part.splitlines()[0] for part in parts]
        i, j = names.index("## Why now"), names.index("## The strategy")
        parts[i], parts[j] = parts[j], parts[i]
        swapped = "".join(parts)
        self.assertEqual(sorted(re.findall(r"(?m)^## .+$", swapped)), sorted(re.findall(r"(?m)^## .+$", text)))
        self.assertEqual(len(self.problems(swapped, 'section stands before "## ', "the design stages read the sections in the template's order")), 1)
        # A heading may carry a note after its name, and an apostrophe may be curly.
        self.assertEqual(checker.check(text.replace("## MVP\n", "## MVP (replay only)\n"), None)[1], [])
        self.assertEqual(checker.check(text.replace("## Where the operator's name appears", "## Where the operator’s name appears"), None)[1], [])

    def test_each_fixed_text_has_to_stand_whole_in_its_section(self):
        text = brief()
        for section, side, sentence, _ in checker.FIXED:
            with self.subTest(section=section):
                self.assertIn(sentence, text)
                needle = f'"{section}" doesn\'t {side} with the template\'s text'
                found = self.problems(text.replace(sentence, "A sentence of the writer's own."), needle, sentence)
                self.assertEqual(len(found), 1)
                # A changed word is caught, and so is the second sentence going missing where there are two.
                words = sentence.split(" ")
                self.problems(text.replace(sentence, " ".join(words[:-1] + ["otherwise."])), needle)
                if ". " in sentence:
                    self.problems(text.replace(sentence, sentence.split(". ")[0] + "."), needle)
                # Wrapped over two lines it is still the text.
                wrapped = text.replace(sentence, " ".join(words[:4]) + "\n" + " ".join(words[4:]))
                self.assertNotEqual(wrapped, text)
                self.assertEqual(checker.check(wrapped, None)[1], [])
        # Moved to another section, a text no longer opens its own.
        sentence = checker.FIXED[0][2]
        moved = text.replace(sentence + "\n", "", 1).replace("## The strategy\n", "## The strategy\n" + sentence + "\n", 1)
        self.problems(moved, '"What the build must keep" doesn\'t open with the template\'s text')

    def test_each_missing_must_keep_line_is_reported(self):
        text = brief()
        for label in checker.MUST_KEEP:
            with self.subTest(label=label):
                missing = re.sub(r"(?m)^- \*\*" + re.escape(label) + r":\*\*[^\n]*\n", "", text, count=1)
                empty = re.sub(r"(?m)^(- \*\*" + re.escape(label) + r":\*\*)[^\n]*", r"\1", text, count=1)
                renamed = text.replace(f"- **{label}:**", f"- **Not {label}:**", 1)
                for changed in (missing, empty, renamed):
                    self.assertNotEqual(changed, text)
                    found = self.problems(changed, f'"What the build must keep" has no **{label}:** line, or the line is empty')
                    self.assertEqual(len(found), 1, found)
        # The line has to stand in that section: the same words under another heading are not a rule the build is held to.
        line = re.search(r"(?m)^- \*\*Stops:\*\*[^\n]*\n", text).group(0)
        moved = text.replace(line, "", 1).replace("## Why now\n", "## Why now\n" + line, 1)
        self.assertIn(line, moved)
        self.assertEqual(len(self.problems(moved, '"What the build must keep" has no **Stops:** line')), 1)

    def test_each_missing_required_bullet_is_reported(self):
        text = brief()
        for label in checker.REQUIRED:
            with self.subTest(label=label):
                missing = re.sub(r"(?m)^- \*\*" + re.escape(label) + r":\*\*[^\n]*\n", "", text, count=1)
                empty = re.sub(r"(?m)^(- \*\*" + re.escape(label) + r":\*\*)[^\n]*", r"\1", text, count=1)
                for changed in (missing, empty):
                    self.assertNotEqual(changed, text)
                    found = self.problems(changed, f"there is no **{label}:** line", ", or the line is empty")
                    self.assertEqual(len(found), 1, found)
        # The five the build pipeline reads under a heading have to stand under it.
        for label, home in checker.READ_UNDER.items():
            with self.subTest(label=label, home=home):
                line = re.search(r"(?m)^- \*\*" + re.escape(label) + r":\*\*[^\n]*\n", text).group(0)
                moved = text.replace(line, "", 1).replace("## Why now\n", "## Why now\n" + line, 1)
                self.problems(moved, f'there is no **{label}:** line under "## {home}", where the pipeline reads it')
        # A bullet may continue on indented lines, and emptied with nothing under it the line is missing.
        nested = re.sub(r"(?m)^(- \*\*Stop if:\*\*)[^\n]*", r"\1\n  - net edge under 1 percent across 30 offers\n  - or fewer than 15 offers by day 60", text, count=1)
        self.assertIn("- **Stop if:**\n  - net edge", nested)
        self.assertEqual(checker.check(nested, None)[1], [])

    def test_each_missing_header_field_is_reported(self):
        text = brief()
        for field in checker.HEADER_FIELDS:
            with self.subTest(field=field):
                gone = text.replace(f"**{field}:**", "**Other:**", 1)
                self.assertNotEqual(gone, text)
                self.problems(gone, f"the header has no **{field}:** field")
                # Under --header-only the fields the decision and the privacy of the build rest on are still problems.
                _, problems, notes = checker.check(gone, None, header_only=True)
                where = problems if field in checker.ALWAYS else notes
                self.assertTrue(any(f"the header has no **{field}:** field" in line for line in where), (problems, notes))
                if field not in checker.ALWAYS:
                    self.assertEqual(problems, [])
        self.assertEqual(checker.ALWAYS, ("Verdict", "Assumed builder", "Repository", "Copy rule", "Open source"))
        for field in ("Copy rule", "Open source", "Assumed builder", "For", "Form", "Model"):
            self.problems(text.replace(f"**{field}:**", "**Other:**", 1), f"the header has no **{field}:** field (the pipeline reads it by name)")
        self.assertEqual(checker.check("no title\n", None), ("no verdict", ['the first line is not a "# <Working name>: <pitch>" title'], []))
        self.problems(re.sub(r"^# [^\n]*", "# A pitch with no name", text, count=1), "the title has no working name")

    def test_each_missing_scorecard_row_is_reported(self):
        text = brief()
        for dimension in checker.DIMENSIONS:
            with self.subTest(dimension=dimension):
                row = re.search(r"(?m)^\| " + re.escape(dimension) + r" \|[^\n]*\n", text).group(0)
                for changed in (text.replace(row, ""), text.replace(row, row.replace(f"| {dimension} |", "| Other |")),
                                text.replace(row, row.replace("| 4/5 |", "| |")), text.replace(row, row.replace("| 4/5 |", "| high |"))):
                    self.assertNotEqual(changed, text)
                    found = self.problems(changed, f'the scorecard has no "{dimension}" row with a score out of 5')
                    self.assertEqual(len(found), 1, found)
                # Bold, a note in parentheses, or spaces round the slash are still the row.
                for form in (row.replace(f"| {dimension} |", f"| **{dimension}** |"), row.replace(f"| {dimension} |", f"| {dimension} (at its gate) |"),
                             row.replace("4/5", "4 / 5")):
                    self.assertEqual(checker.check(text.replace(row, form), None)[1], [], form)
        # A score left as x/5, or out of range, is a note on a pass; so are rows out of order.
        _, problems, notes = checker.check(text.replace("| Evidence | 4/5 |", "| Evidence | x/5 |").replace("| Access | 4/5 |", "| Access | 7/5 |"), None)
        self.assertEqual(problems, [])
        self.assertTrue(any("2 scorecard scores are not a number from 1 to 5, such as the one for Evidence" in note for note in notes), notes)
        rows = re.findall(r"(?m)^\| (?:Evidence|Persistence) \|[^\n]*\n", text)
        _, problems, notes = checker.check(text.replace(rows[0] + rows[1], rows[1] + rows[0]), None)
        self.assertEqual(problems, [])
        self.assertTrue(any("not in the template's order" in note for note in notes), notes)
        # A Repository line that says the code can be published has to agree with the brief's own Copy-safe score.
        later = "Private while it is built; the code can be published afterwards: it costs the edge nothing; remove the stop numbers first"
        publishable = with_field(text, "Repository", later)
        self.assertEqual(checker.check(publishable, None)[1], [])
        self.assertEqual(checker.check(publishable.replace("| Copy-safe | 4/5 |", "| Copy-safe | 3/5 |"), None)[1], [])
        for score in ("1/5", "2/5"):
            found = checker.check(publishable.replace("| Copy-safe | 4/5 |", f"| Copy-safe | {score} |"), None)[1]
            self.assertEqual(len(found), 1, found)
            self.assertIn('the line has to begin "Private (recommended):"', found[0])
        self.assertEqual(checker.check(text.replace("| Copy-safe | 4/5 |", "| Copy-safe | 2/5 |"), None)[1], [], "private and a low score agree")

    def test_a_pass_with_a_gated_score_under_its_gate_is_a_problem(self):
        text = brief()
        # Copy-safe and Why now only rank. The other eight rows are the gates, the ones the workflow's funnel counts misses on.
        self.assertEqual((checker.RANK_ONLY, checker.GATE), (("Copy-safe", "Why now"), 3))
        gated = [dimension for dimension in checker.DIMENSIONS if dimension not in checker.RANK_ONLY]
        self.assertEqual(gated, list(saver.GATE_LABELS.values()))
        runner_up = with_field(text, "Verdict", "Passed with caveats, as the runner-up (Other ranked higher on the gated scores and was selected): 1 check open before any code")
        for dimension in gated:
            for score, shown in (("1/5", "1"), ("2/5", "2"), ("2 / 5", "2")):
                with self.subTest(dimension=dimension, score=score):
                    low = lambda body: body.replace(f"| {dimension} | 4/5 |", f"| {dimension} | {score} |")
                    self.assertNotEqual(low(text), text)
                    reading, problems, notes = checker.check(low(text), None)
                    self.assertEqual((reading, notes), ("passed", []))
                    self.assertEqual(problems, [f"the verdict reads as passed, but the scorecard has {dimension} at {shown}/5, under its gate of 3"])
                    # A runner-up that passed cleared the same gates, and is promoted by editing its verdict alone.
                    reading, problems, _ = checker.check(low(runner_up), None)
                    self.assertEqual(reading, "not passed")
                    self.assertEqual(problems, [f"the verdict says the strategy passed, but the scorecard has {dimension} at {shown}/5, under its gate of 3"])
                    # A strategy that didn't pass missed a gate somewhere: a low score is what its scorecard is for.
                    for verdict in (KILLED, *DID_NOT_PASS, "Not confirmed: the vet said it passes, but its answers lack the loss bound; re-vet it"):
                        self.assertEqual(checker.check(low(brief(verdict=verdict)), None), ("not passed", [], []), verdict)
            # At the gate, and above it, the row agrees with the verdict.
            for score in ("3/5", "5/5"):
                self.assertEqual(checker.check(text.replace(f"| {dimension} | 4/5 |", f"| {dimension} | {score} |"), None), ("passed", [], []), (dimension, score))
        # The two rows that only rank fail no gate at any score.
        for dimension in checker.RANK_ONLY:
            for score in ("1/5", "2/5"):
                self.assertEqual(checker.check(text.replace(f"| {dimension} | 4/5 |", f"| {dimension} | {score} |"), None), ("passed", [], []), (dimension, score))
        # Each low gate is named, in the scorecard's order. A score not filled in, or out of range, stays a note.
        several = text.replace("| Bounded loss | 4/5 |", "| Bounded loss | 2/5 |").replace("| Evidence | 4/5 |", "| Evidence | 1/5 |").replace("| Access | 4/5 |", "| Access | x/5 |")
        reading, problems, notes = checker.check(several.replace("| Privacy | 4/5 |", "| Privacy | 0/5 |"), None)
        self.assertEqual(problems, ["the verdict reads as passed, but the scorecard has Evidence at 1/5, under its gate of 3",
                                    "the verdict reads as passed, but the scorecard has Bounded loss at 2/5, under its gate of 3"])
        self.assertEqual(len(notes), 1, notes)
        self.assertIn("2 scorecard scores are not a number from 1 to 5, such as the one for Access", notes[0])
        # The command reports it like any other problem.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "2026-01-02-sample.md"
            path.write_text(text.replace("| Bounded loss | 4/5 |", "| Bounded loss | 2/5 |"), encoding="utf-8")
            failed = attempt("check_brief.py", path)
            self.assertEqual((failed.returncode, failed.stdout),
                             (1, f"{path}: reads as passed\n  problem: the verdict reads as passed, but the scorecard has Bounded loss at 2/5, under its gate of 3\n"))

    def test_a_brief_that_passed_is_held_to_what_a_build_and_a_test_need(self):
        text = brief()
        cases = {
            'the verdict reads as passed, but the Red team line says "pending"': re.sub(r"(- \*\*Red team:\*\*) [^\n]*", r"\1 pending", text),
            'the Red team line says "not run': re.sub(r"(- \*\*Red team:\*\*) [^\n]*", r"\1 not run (the budget was spent)", text),
            'the Red team line says "(not finished': re.sub(r"(- \*\*Red team:\*\*) [^\n]*", r"\1 (not finished)", text),
            'the "Stop if" line has no number': re.sub(r"(- \*\*Stop if:\*\*) [^\n]*", r"\1 the edge is gone.", text),
            'the "Worst realistic case" line has no number': re.sub(r"(- \*\*Worst realistic case:\*\*) [^\n]*", r"\1 an offer is withdrawn.", text),
            "mentions a runner-up, so it reads as not passed": with_field(text, "Verdict", "Passed with caveats: beat the runner-up, 1 check open before any code"),
            'the Verdict value begins "Survives with caveats': with_field(text, "Verdict", "Survives with caveats: 1 check open before any code"),
            "the Verdict value holds bold text": with_field(text, "Verdict", "Passed with caveats: **strong**, 1 check open before any code"),
            'the link "2026-01-01-other.md" is relative': text + "\nSee [the other brief](2026-01-01-other.md).\n",
        }
        for expected, changed in cases.items():
            with self.subTest(expected=expected):
                self.assertNotEqual(changed, text)
                self.problems(changed, expected)
        # However the Red team line says that no red team ran, a brief that reads as passed can't carry it.
        self.assertEqual(checker.NO_RED_TEAM.pattern,
                         r"\(?(?:(?:pending|not finished|not (?:yet )?run|not red-?teamed|skipped|n/a|(?:no red team|none) (?:ran|was run|has run))\b"
                         r"|(?:the )?(?:red[- ]?team )?(?:did not|didn\W?t|was not) run\b"
                         r"(?!\s+(?:into|out|across|up|short|afoul|down|over|through|again|a|an|any|the|its|every|all|more|further|new|no)\b)"
                         r"|none\s*(?:[.;:,(]|$))")
        typographic = chr(0x2019)  # the apostrophe a word processor puts in "didn't"
        for line in ("skipped; no adversarial pass was run", "Skipped (the budget was spent)", "none", "None.", "none; the launch was cut to one round",
                     "none (no searches were left)", "n/a", "N/A: an inline run", "(skipped)", "Pending", "Not run",
                     # The plain words a brief written by hand may use, the skill's own among them ("no red team ran", "none ran").
                     "No red team ran.", "No red team ran: the search budget was spent before it.", "No red team was run.", "No red team has run yet.",
                     "None ran: the search budget was gone.", "None was run.", "none: the run was inline", "None, the budget ran out",
                     "Not red-teamed.", "Not redteamed: the launch was cut short", "Not yet run.", "(no red team ran)",
                     # A sentence that opens by saying the red team did not run, or was not run, with the red team named or
                     # not, in any letter case: the words end the line or the clause, or go on to why, when, where, or by whom.
                     "The red team did not run.", "The red team did not run", "Did not run.", "Did not run", "Was not run.", "Was not run", "didn't run", "Didn't run.",
                     f"The red team didn{typographic}t run.", "The red team didnt run.", "THE RED TEAM DID NOT RUN.", "the red team was not run",
                     "Red team did not run because the budget was gone", "The red-team did not run.", "The redteam was not run.", "(did not run)",
                     "(The red team did not run)", "The red team did not run: the search budget was spent before it.", "Did not run (the launch was cut to one round)",
                     "Was not run; the run was inline", "The red team was not run, since no subagent could be started", "didn't run - no searches were left",
                     f"Did not run {chr(0x2014)} the budget was spent", "Did not run!", "The red team did not run since the search budget was spent before it",
                     "The red team did not run for want of searches", "The red team did not run on this strategy.", "The red team did not run in this launch",
                     "The red team didn't run at all", "Was not run by an independent agent; red-teamed by the author in fresh words: 8 searches",
                     "The red team did not run before the launch ended", "The red team did not run after vetting", "The red team did not run when the budget ran out",
                     "The red team did not run until the budget was gone", "The red team did not run due to the budget", "The red team did not run owing to the budget",
                     "The red team did not run yet", "The red team did not run here", "The red team did not run this time.",
                     "The red team did not run and the brief is the vetter's draft", "The red team did not run but the author checked 3 sources",
                     "The red team did not run so nothing below was attacked",
                     # However the line goes on to say why or when: the words after "run" are not a list to be on.
                     "The red team did not run as the search budget was spent", "The red team did not run this round", "The red team did not run during this launch",
                     "The red team did not run while searches were refused", "The red team did not run today", "The red team did not run to completion",
                     "The red team did not run independently: the author red-teamed in fresh words", "Was not run as the budget was spent",
                     "Did not run as no searches were left", "Didn't run once the budget was gone"):
            with self.subTest(line=line):
                found = checker.check(re.sub(r"(- \*\*Red team:\*\*) [^\n]*", lambda m: f"{m.group(1)} {line}", text), None)[1]
                self.assertEqual(found, [f'the verdict reads as passed, but the Red team line says "{line[:40]}"'])
        # A line that reports a red team is left alone, also when it opens with a word that would otherwise say none ran.
        for line in ("None of the brief's sources failed: an independent agent opened 3 of them and ran 8 fresh searches.",
                     "Nonetheless thorough: an independent agent ran 8 fresh searches and found nothing that ends it.",
                     "An independent agent ran 8 fresh searches; none ended it, and no check was skipped.",
                     # A line that opens with what was found, or with what the author of an inline run did, reports a red team.
                     "No red team finding ends it: an independent agent ran 8 fresh searches and opened 3 of the brief's sources.",
                     "Red-teamed by the author in fresh words, with no independent agent: 8 fresh searches, 3 of the brief's sources opened, nothing that ends it.",
                     # So does one where "did not run" goes on to what the red team did not meet, use up, or do: the words
                     # open a finding, and say nothing about whether a red team ran.
                     "The red team did not run into a failed source: an independent agent opened 3 of the brief's sources and ran 8 fresh searches.",
                     "Did not run out of searches: an independent agent ran 8 of the 10 it had and found nothing that ends it.",
                     "The red team didn't run across anything that ends it in 8 fresh searches.",
                     "The red team didn't run up against a clause that forbids the act: 8 fresh searches, 3 of the brief's sources opened.",
                     "The red team did not run short of searches: 8 fresh searches, and 3 of the brief's sources opened.",
                     "The red team did not run a search that turned up a contrary result: 8 fresh searches, 3 of the brief's sources opened.",
                     "The red team did not run again after the design changed: it ran 8 fresh searches on the draft, and a second reviewer checked the change.",
                     "The red team did not run any search that turned up a contrary result: 8 fresh searches, 3 of the brief's sources opened.",
                     "The red team did not run the arithmetic again: it opened 3 of the brief's sources and ran 8 fresh searches.",
                     # And one that says it further on, of something else, or in a word that only begins the same way.
                     "An independent agent ran 8 fresh searches and opened 3 of the brief's sources; the second review did not run.",
                     "The red team ran 8 fresh searches and did not run out.", "Did not rundown the sources one by one: 8 fresh searches found nothing that ends it."):
            with self.subTest(line=line):
                self.assertEqual(checker.check(re.sub(r"(- \*\*Red team:\*\*) [^\n]*", lambda m: f"{m.group(1)} {line}", text), None), ("passed", [], []))
        # Checks still open before any code are counted at the start of the verdict's caveats.
        _, problems, notes = checker.check(with_field(text, "Verdict", "Passed with caveats: every gate clears"), None)
        self.assertEqual(problems, [])
        self.assertTrue(any('checks are open under "Before any code"; say how many at the start of the verdict\'s caveats ("N checks open before any code")' in note for note in notes), notes)
        none = re.sub(r"(- \*\*Before any code:\*\*) [^\n]*", r"\1 none", with_field(text, "Verdict", "Passed vetting"))
        self.assertEqual(checker.check(none, None), ("passed", [], []))
        # None of this is asked of a brief that didn't pass: a pending red team and a stop with no number are what such a brief has.
        for verdict in (KILLED, *DID_NOT_PASS, "Not red-teamed: the red team didn't finish"):
            other = with_field(re.sub(r"(- \*\*Red team:\*\*) [^\n]*", r"\1 not run (the strategy was set aside in vetting)", text), "Verdict", verdict)
            other = re.sub(r"(- \*\*Stop if:\*\*) [^\n]*", r"\1 the edge is gone.", other)
            self.assertEqual(checker.check(other, None)[:2], ("not passed", []), verdict)
        # A runner-up that passed can be promoted, so it is held to the build sections like a brief that passed.
        runner = with_field(text, "Verdict", "Passed with caveats, as the runner-up (Other ranked higher on the gated scores and was selected): 1 check open before any code")
        self.assertEqual(checker.check(runner, None)[:2], ("not passed", []))
        gone = re.sub(r"(?m)^- \*\*Stop if:\*\*[^\n]*\n", "", runner, count=1)
        self.assertTrue(any("there is no **Stop if:** line" in p for p in checker.check(gone, None)[1]))

    def test_each_verdict_opening_reads_as_the_template_says(self):
        passed = ("Passed vetting", "Passed with caveats", "Passed with caveats: 1 check open before any code; decay risk high",
                  'Passed with caveats: 1 check open before any code; the red team concluded "fails on return"; a second review held',
                  "Passed with caveats: 1 check open before any code; the edge rests on the operator's own replay of 40 cycles over 300 days",
                  "Passed with caveats: 1 check open before any code; the return rests on the tax position the operator stated")
        other = ("Passed with caveats, as the runner-up (X ranked higher on the gated scores and was selected)",
                 "Passed with caveats, as the runner-up (X ranked higher and was selected): 1 check open before any code",
                 "Killed: no return. The edge adds nothing", "Killed: hard line (identity)", *DID_NOT_PASS,
                 "Did not pass: held: waiting on https://example.com/rule; nothing you can obtain settles it; do not run it meanwhile",
                 "Did not pass", "Did not pass: said it doesn't pass but named no failed gate; re-vet it",
                 "Not red-teamed", "Not red-teamed: the red team opened none of the brief's sources", "Not confirmed",
                 "Not confirmed: the vet said it passes, but its answers lack the loss bound; re-vet it",
                 "Unvetted (no web access)", "Superseded 2026-01-09 by 2026-01-09-sample-revet.md: Passed with caveats")
        for verdict in passed + other:
            with self.subTest(verdict=verdict):
                reading, problems, _ = checker.check(with_field(brief(), "Verdict", verdict), None)
                self.assertEqual(reading, "passed" if verdict in passed else "not passed")
                self.assertEqual(problems, [], verdict)
        # A brief that didn't pass never opens "Passed", and the other skill's "Not chosen" is no opening here.
        for verdict in ("Not chosen", "Not chosen: passes only later", "Survives", "Runner-up", "Held", "Unproven", "passed vetting", "Not vetted", "Dead: no return"):
            with self.subTest(verdict=verdict):
                self.problems(with_field(brief(), "Verdict", verdict),
                              "it has to begin with one of: Passed vetting, Passed with caveats, Killed, Did not pass, Not red-teamed, Not confirmed, Unvetted, Superseded")
        self.assertEqual(checker.reads_as(None), "no verdict")

    def test_a_killed_brief_owes_the_whole_header_and_nothing_of_the_build(self):
        short = short_brief()
        reading, problems, notes = checker.check(short, None)
        self.assertEqual((reading, problems), ("not passed", []))
        # Everything a build needs is missing, and that is one note: nobody builds from a brief that didn't pass.
        self.assertEqual(len(notes), 1, notes)
        self.assertRegex(notes[0], r"^\d+ parts of the template that a build needs are missing or unfilled, which matters only if the strategy is vetted again and passes: ")
        self.assertTrue(notes[0].endswith("; ..."))
        # The header is another matter: every brief keeps every field under its own name, whatever its outcome.
        for field in checker.HEADER_FIELDS:
            with self.subTest(field=field):
                _, problems, _ = checker.check(short.replace(f"**{field}:**", "**Other:**", 1), None)
                self.assertEqual(len(problems), 1, problems)
                self.assertIn(f"the header has no **{field}:** field", problems[0])
        # A strategy is private whatever its outcome, so the three private wordings hold on a killed brief, and under --header-only.
        wrong = {"Copy rule": "Fork risk scored (default)", "Open source": "MIT", "Repository": "Public: nothing to hide"}
        opening = {"Copy rule": "Private source", "Open source": "No: private repository", "Repository": "Private"}
        for verdict in (KILLED, *DID_NOT_PASS, "Unvetted (no web access)"):
            for field, value in wrong.items():
                with self.subTest(verdict=verdict, field=field):
                    bad = with_field(short_brief(verdict=verdict), field, value)
                    for header_only in (False, True):
                        _, problems, _ = checker.check(bad, None, header_only=header_only)
                        self.assertEqual(len(problems), 1, problems)
                        self.assertIn(f'the **{field}:** value begins "{value}"; it has to begin "{opening[field]}"', problems[0])
        for good in ("Private (recommended): the code would show the offers", "Private while it is built; the code can be published afterwards: it costs the edge nothing"):
            self.assertEqual(checker.check(with_field(short, "Repository", good), None)[1], [])
        # So does the research line, with its date and all of its fixed text.
        line = next(line for line in short.splitlines() if line.startswith("Research from"))
        for changed in (short.replace(line + "\n", ""), short.replace("Not investment, legal, or tax advice. ", ""), short.replace("or that it will make money.", ""),
                        short.replace("read on 2026-01-02. ", "")):
            self.assertNotEqual(changed, short)
            for header_only in (False, True):
                _, problems, _ = checker.check(changed, None, header_only=header_only)
                self.assertEqual(len(problems), 1, problems)
                self.assertIn('the research line is missing under the header ("Research from public sources read on <YYYY-MM-DD>. Not investment, legal, or tax advice.', problems[0])
        self.assertEqual(checker.check(short.replace("read on 2026-01-02.", "read on January 2, 2026."), None)[1], [], "the date may be written another way")
        # And the verdict: it has to be there, open as the template allows, hold no bold text, and agree with the ledger.
        self.assertTrue(any("it has to begin with one of" in p for p in checker.check(with_field(short, "Verdict", "Dead: no return"), None)[1]))
        self.assertTrue(any("holds bold text" in p for p in checker.check(with_field(short, "Verdict", "Killed: **no return**"), None)[1]))
        self.assertTrue(any('the verdict reads as not passed, but the newest ledger row for Sample says "selected"' in p
                            for p in checker.check(short, self.LEDGER.format(status="selected"))[1]))
        self.assertEqual(checker.check(short, self.LEDGER.format(status="killed: no return"))[1], [])
        # One part missing reads in the singular, and names it.
        one = re.sub(r"(?m)^- \*\*Payer:\*\*[^\n]*\n", "", brief(verdict=KILLED), count=1)
        self.assertEqual(checker.check(one, None)[1:], ([], ["1 part of the template that a build needs is missing or unfilled, which matters only if the strategy is "
                                                             "vetted again and passes: there is no **Payer:** line, or the line is empty"]))
        # Somebody tests from an unproven brief, so the lines its test is read from are named whatever else is missing.
        unproven = short_brief(verdict=DID_NOT_PASS[0]) + "\n## Risks and kill criteria\n- **Stop if:** net edge under 1 percent across 30 offers.\n"
        _, problems, notes = checker.check(unproven, None)
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 1, notes)
        self.assertTrue(notes[0].endswith(". The test of an unproven strategy is read from this brief, so write in full: First experiment, Before any code"), notes[0])
        self.assertNotIn("write in full", checker.check(short, None)[2][0])

    def into(self, text, sentence):
        changed = text.replace("## The strategy\n", "## The strategy\n" + sentence + "\n", 1)
        self.assertNotEqual(changed, text)
        return changed

    def test_guaranteed_and_risk_free_are_flagged_in_a_plain_sentence(self):
        plain = ("The payout is guaranteed.", "This is a guaranteed return of 4 percent.", "Returns here are risk-free.", "It earns a Risk-Free 5 percent.",
                 "The premium is GUARANTEED by the issuer.", "The seller's page is linked above. The payout is guaranteed. See https://example.com/x for more.",
                 "It pays a risk free premium.", "The seller promises guaranteed delivery of profits.", "The return is guaranteed, e.g. in every offer filed so far.",
                 "It is 'guaranteed' by the issuer.",
                 # A denial after the word denies something else: the promise stands.
                 "This strategy pays guaranteed returns with no risk.", "The payout is guaranteed and nothing can stop it.",
                 "It is a risk-free 5 percent a year with no lock-up.", "It earns a guaranteed 3 percent a month without effort.",
                 "The payout is guaranteed, not merely likely.", "The profit on every offer is guaranteed and it never fails.",
                 # Emphasis hides nothing, whichever mark makes it.
                 "The payout is *guaranteed*.", "The payout is **guaranteed** by the issuer.", "The payout is _guaranteed_.", "The payout is __guaranteed__ by the issuer.",
                 "The payout is ___guaranteed___.", "Returns here are _risk-free_.", "It earns a __risk free__ 5 percent.")
        runner_up = "Passed with caveats, as the runner-up (X ranked higher and was selected): 1 check open before any code"
        for sentence in plain:
            with self.subTest(sentence=sentence):
                word = "risk-free" if re.search(r"risk[- ]free", sentence, re.I) else "guaranteed"
                # A problem on a brief that reads as passed.
                reading, problems, notes = checker.check(self.into(brief(), sentence), None)
                self.assertEqual(reading, "passed")
                self.assertEqual(len(problems), 1, problems)
                self.assertTrue(problems[0].startswith(f'"{word}" stands in 1 sentence as the brief\'s own claim, such as: '), problems[0])
                self.assertIn('write "expected, in an average year"', problems[0])
                self.assertEqual(notes, [])
                # A note on any other, and a note of its own: it is not folded into the note on what a build lacks.
                for verdict in (KILLED, DID_NOT_PASS[2], runner_up):
                    reading, problems, notes = checker.check(self.into(brief(verdict=verdict), sentence), None)
                    self.assertEqual((reading, problems), ("not passed", []), verdict)
                    self.assertEqual(len(notes), 1, notes)
                    self.assertTrue(notes[0].startswith(f'"{word}" stands in 1 sentence'), notes[0])
        # In the header, in a table cell, and counted for each word.
        for changed in (with_field(brief(), "Edge", "a guaranteed premium on offers"), brief().replace("| Evidence | 4/5 | filled in |", "| Evidence | 4/5 | A guaranteed payout |", 1)):
            self.assertTrue(any('"guaranteed" stands in 1 sentence' in p for p in checker.check(changed, None)[1]))
        both = self.into(self.into(brief(), "The payout is guaranteed."), "It is risk-free. It is guaranteed twice over.")
        problems = checker.check(both, None)[1]
        self.assertEqual(len(problems), 2, problems)
        self.assertTrue(problems[0].startswith('"guaranteed" stands in 2 sentences'))
        self.assertTrue(problems[1].startswith('"risk-free" stands in 1 sentence'))
        # A killed short brief keeps the two notes apart.
        short = short_brief().replace("## The opportunity\n", "## The opportunity\nThe seller's return is guaranteed.\n")
        _, problems, notes = checker.check(short, None)
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 2, notes)
        self.assertIn("parts of the template that a build needs", notes[0])
        self.assertNotIn("guaranteed", notes[0])
        self.assertTrue(notes[1].startswith('"guaranteed" stands in 1 sentence'))

    def test_guaranteed_is_left_alone_when_it_is_negated_quoted_or_linked(self):
        alone = (
            # Each negation the checker knows.
            "No return is guaranteed.", "The payout is not guaranteed.", "The premium is never guaranteed.", "Nothing here is guaranteed.",
            "The issuer isn't offering a guaranteed price.", "These returns aren't risk-free.", "The offer cannot be called guaranteed.",
            "You can't treat the premium as guaranteed.", "It pays without any guaranteed floor.", "The premium isn’t guaranteed.",
            # The denial may stand anywhere before the word in its sentence, and more may follow the word.
            "No page the vetter opened says the payout is guaranteed.", "Nothing in the offer document makes the premium guaranteed, and it has been cut twice.",
            "The issuer never calls the price guaranteed or risk-free, with or without conditions.",
            # A source's own word, inside double quotes, straight or curly.
            'The seller\'s page says "guaranteed returns" and shows no record.', "A forum post calls it “guaranteed money” and shows one payout.",
            'Say "expected, in an average year", never "guaranteed" or "risk-free".',
            # A sentence that links its source. (None of these is the term "guaranteed delivery", which is left alone without a link.)
            "The offer document describes a guaranteed minimum price ([source](https://example.com/filings/offer-to-purchase-1)).",
            "The broker explains its guaranteed fill at https://example.com/broker/corporate-actions and charges a fee.",
            "The issuer calls the price guaranteed. ([source](https://example.com/filings/offer-to-purchase-1))",
            "| [A seller](https://example.com/seller) advertises a guaranteed yield | It shows no record | Not evidence |",
            # Other words, and names that only hold the word.
            "The guarantee is the issuer's; the guarantor is named in the filing.", "Risk and free cash are discussed below.",
            "The feed's guaranteed_stop field is stored as it comes.", "The feed's min_guaranteed flag is stored as it comes.",
            "The feed's guaranteedStop field is stored as it comes.", "The order type is unguaranteed.",
        )
        for sentence in alone:
            with self.subTest(sentence=sentence):
                self.assertEqual(checker.check(self.into(brief(), sentence), None), ("passed", [], []))
                self.assertEqual(checker.check(self.into(brief(verdict=KILLED), sentence), None), ("not passed", [], []))
        # Each of the nine negations shelters the word on its own.
        for word in checker.NEGATIONS:
            self.assertEqual(checker.plain_promises(f"The payout is {word} guaranteed."), [], word)
        self.assertEqual(checker.plain_promises("The payout is notably guaranteed."), [("guaranteed", "The payout is notably guaranteed.")], "a negation is a whole word")
        # And none of them shelters it from behind: a denial stands before the word it denies.
        for word in checker.NEGATIONS:
            sentence = f"The payout is guaranteed and {word} offer falls short."
            self.assertEqual(checker.plain_promises(sentence), [("guaranteed", sentence)], word)
        # Of two words in one sentence, the denial covers the one it stands before.
        self.assertEqual(checker.plain_promises("The premium is guaranteed, though it is not risk-free."),
                         [("guaranteed", "The premium is guaranteed, though it is not risk-free.")])
        # The shelter is the sentence's own: a denial or a link in the next sentence, the next cell, or the next field doesn't cover it.
        for sentence in ("The payout is guaranteed. It is not small.", "The payout is guaranteed. The terms are at https://example.com/terms.",
                         "Not every offer qualifies. The payout is guaranteed.", '"A quote first." Then the payout is guaranteed.',
                         "| A guaranteed yield | [A seller](https://example.com/seller) | Not evidence |"):
            with self.subTest(sentence=sentence):
                self.assertEqual(len(checker.check(self.into(brief(), sentence), None)[1]), 1, sentence)
        self.assertEqual(len(checker.check(with_field(brief(), "Edge", "a guaranteed premium"), None)[1]), 1, "the Capital field's wording is no shelter for the Edge field")
        # The template itself says neither word for itself.
        self.assertEqual(checker.plain_promises(BLOCK), [])
        self.assertEqual(checker.plain_promises(_template), [])

    def test_guaranteed_delivery_is_a_tender_offer_s_term_and_no_promise(self):
        # The name of a way to tender shares into an offer: "guaranteed", then "delivery" at once, and no "of" after it.
        term = (
            "Shares are tendered by guaranteed delivery.", "The offer accepts a notice of guaranteed delivery until the expiration date.",
            "The Guaranteed Delivery procedures give a broker two more trading days.", "GUARANTEED DELIVERY is left out of the odd-lot preference.",
            "A guaranteed-delivery notice counts only once the shares arrive.", "Shares tendered by guaranteed  delivery are counted late.",
            "Shares tendered by guaranteed\tdelivery are counted late.", "Guaranteed delivery (the broker's notice) is skipped.",
            "The offer takes a *notice of guaranteed delivery* until it expires.", "The offer takes a _notice of guaranteed delivery_ until it expires.",
            "The offer takes a _guaranteed delivery_ notice until it expires.",
            # "of" is a whole word: these go on to say something else.
            "Guaranteed delivery often settles two trading days later.", "Guaranteed delivery offers a broker two more trading days.",
            # Wrapped over a line break: in a paragraph, in a bullet, and with the break after the term.
            "Shares tendered by notice of guaranteed\ndelivery count once they arrive.", "- Odd lots tendered through guaranteed\n  delivery are counted at expiry.",
            "Shares tendered by guaranteed  \ndelivery count once they arrive.", "Shares tendered by guaranteed delivery\ncount once they arrive.",
        )
        for sentence in term:
            with self.subTest(sentence=sentence):
                self.assertEqual(checker.plain_promises(sentence), [])
                self.assertEqual(checker.check(self.into(brief(), sentence), None), ("passed", [], []))
                self.assertEqual(checker.check(self.into(brief(verdict=KILLED), sentence), None), ("not passed", [], []))
        # Everything else is still the brief's own claim. First, something delivered for certain: "of" after the term, on its line or the next.
        promise = (
            "The seller promises guaranteed delivery of profits.", "It offers guaranteed delivery of 400 dollars a month.", "It offers Guaranteed Delivery Of Income.",
            "It offers guaranteed-delivery of income.", "It offers **guaranteed delivery** of income.", "It offers _guaranteed delivery_ of income.",
            "It offers a _plan for guaranteed delivery_ of income.",
            "The seller promises guaranteed delivery\nof profits each month.", "The seller promises guaranteed\ndelivery of profits each month.",
            "The seller promises guaranteed\n  delivery\n  of profits each month.", "The seller promises guaranteed delivery  \n of profits each month.",
            # Then wording that is not the term: another word, a mark between the two, a new paragraph, a new bullet.
            "Guaranteed deliveries arrive monthly.", "It promises guaranteed fast delivery.", "The payout is guaranteed, delivery takes two days.",
            "The payout is guaranteed; delivery takes two days.", "The payout is guaranteed. Delivery takes two days.",
            "The payout is guaranteed\n\ndelivery takes two days", "- the payout is guaranteed\n- delivery takes two days",
        )
        for sentence in promise:
            with self.subTest(sentence=sentence):
                self.assertEqual([word for word, _ in checker.plain_promises(sentence)], ["guaranteed"])
                reading, problems, notes = checker.check(self.into(brief(), sentence), None)
                self.assertEqual((reading, len(problems), notes), ("passed", 1, []), problems)
                self.assertTrue(problems[0].startswith('"guaranteed" stands in 1 sentence as the brief\'s own claim, such as: '), problems[0])
                reading, problems, notes = checker.check(self.into(brief(verdict=KILLED), sentence), None)
                self.assertEqual((reading, problems, len(notes)), ("not passed", [], 1), notes)
                self.assertTrue(notes[0].startswith('"guaranteed" stands in 1 sentence'), notes[0])
        # The term shelters itself and nothing else in its sentence: a second "guaranteed", or "risk-free", is still reported.
        for sentence, word in (("Guaranteed delivery is allowed, and the premium is guaranteed.", "guaranteed"),
                               ("The premium is guaranteed, and guaranteed delivery is allowed.", "guaranteed"),
                               ("Guaranteed delivery makes the premium risk-free.", "risk-free")):
            with self.subTest(sentence=sentence):
                self.assertEqual(checker.plain_promises(sentence), [(word, sentence)])
                problems = checker.check(self.into(brief(), sentence), None)[1]
                self.assertEqual(len(problems), 1, problems)
                self.assertTrue(problems[0].startswith(f'"{word}" stands in 1 sentence'), problems[0])
        # In a header field and in a table cell, as anywhere else.
        self.assertEqual(checker.check(with_field(brief(), "Edge", "the odd-lot preference, tendered by guaranteed delivery"), None), ("passed", [], []))
        self.assertEqual(len(checker.check(with_field(brief(), "Edge", "guaranteed delivery of the premium"), None)[1]), 1)
        cell = "| Evidence | 4/5 | {} |"
        for text, count in (("Guaranteed delivery is in the offer document", 0), ("Guaranteed delivery of the premium", 1)):
            changed = brief().replace(cell.format("filled in"), cell.format(text), 1)
            self.assertIn(text, changed)
            self.assertEqual(len(checker.check(changed, None)[1]), count, text)
        # The template tells its writer so, where it says how the checker reads the two words.
        rule = next(line for line in _template.splitlines() if "`scripts/check_brief.py` reports either word" in line)
        self.assertIn('It leaves one term alone, the "guaranteed delivery" by which shares are tendered into an offer', rule)
        # And how a denial is read: where it stands, as plain_promises reads it.
        self.assertIn("reports either word wherever it stands outside double quotes in a sentence that has no negation before the word and no link.", rule)
        self.assertNotIn("holds no negation", _template)
        self.assertIn('with no "of" after them', rule)

    def test_the_newest_ledger_row_has_to_agree_with_the_verdict(self):
        passed = brief()
        killed = brief(verdict="Killed: no return. The edge adds nothing over bills")
        self.assertEqual(checker.check(passed, self.LEDGER.format(status="selected"), file_name="2026-01-02-sample.md")[1], [])
        # A runner-up row or any kill overrides a brief that says it passed.
        for status in ("runner-up", "killed: no return", "killed: hard line", "killed: red team"):
            found = self.problems(passed, f'the verdict reads as passed, but the newest ledger row for Sample says "{status}"', ledger_text=self.LEDGER.format(status=status))
            self.assertEqual(len(found), 1)
        for status in ("runner-up", "killed: no return", "killed: tarpit"):
            self.assertEqual(checker.check(killed, self.LEDGER.format(status=status))[1], [])
        self.problems(killed, 'the verdict reads as not passed, but the newest ledger row for Sample says "selected"', ledger_text=self.LEDGER.format(status="selected"))
        # A status, and the name in a row, are read whatever their case; a pipe inside the Strategy cell doesn't change the status read.
        self.assertEqual(checker.check(passed, self.LEDGER.format(status="Selected"))[1], [])
        self.assertTrue(checker.check(passed, self.LEDGER.format(status="killed: no edge").replace("| Sample", "| SAMPLE"))[1])
        piped = HEADER + "| 2026-01-02 | Sample: buys | tenders | {status} | forecasting tournaments | n |\n"
        self.assertEqual(checker.check(passed, piped.format(status="selected"))[1], [])
        self.assertTrue(any('newest ledger row for Sample says "killed: no edge"' in p for p in checker.check(passed, piped.format(status="killed: no edge"))[1]))
        # Only rows whose Strategy cell starts with the working name, then ":" or " (", are the strategy's.
        rows = HEADER + ("| 2026-01-02 | Sample: a thing | selected | forecasting tournaments | n |\n"
                         "| 2026-01-03 | Sampler: another strategy | killed: no edge | forecasting tournaments | n |\n"
                         "| 2026-01-03 | Other: mentions Sample: in its text | killed: no edge | forecasting tournaments | n |\n")
        self.assertEqual(checker.ledger_rows(rows, "Sample"), ["| 2026-01-02 | Sample: a thing | selected | forecasting tournaments | n |"])
        self.assertEqual(checker.check(passed, rows)[1], [])
        _, problems, notes = checker.check(passed, HEADER + "| 2026-01-02 | Other: a thing | selected | forecasting tournaments | n |\n")
        self.assertEqual(problems, [])
        self.assertTrue(any('the ledger has no row whose strategy starts with "Sample:" or "Sample (" yet' in note for note in notes), notes)
        # A row the build pipeline would not find (an indent, a date typed 2026-1-9) is read here and reported.
        head = self.LEDGER.format(status="selected")
        for kill in ("| 2026-1-9 | Sample (re-vet 2026-1-9): a thing | killed: no return | forecasting tournaments | n |",
                     "  | 2026-01-09 | Sample (re-vet 2026-01-09): a thing | killed: no return | forecasting tournaments | n |"):
            with self.subTest(kill=kill):
                found = checker.check(passed, head + kill + "\n")[1]
                self.assertTrue(any('newest ledger row for Sample says "killed: no return"' in p for p in found), found)
                self.assertTrue(any("1 of the ledger's rows for Sample would not be found by the pipeline" in p
                                    and 'it would go by the row that says "selected", not by the newest, which says "killed: no return"' in p for p in found), found)

    def test_an_earlier_brief_of_a_strategy_judged_again_is_marked_superseded(self):
        two = HEADER + ("| 2026-01-02 | Sample: a thing | {first} | forecasting tournaments | [brief](2026-01-02-sample.md) |\n"
                        "| 2026-01-09 | Sample (re-vet 2026-01-09): a thing | {second} | forecasting tournaments | [brief](2026-01-09-sample-revet.md) |\n")
        passed = brief()
        killed = brief(verdict="Killed: no return. The edge adds nothing over bills")
        # Passed, then killed on a re-vet: the old brief still says it passed, and can travel without its ledger.
        later_kill = two.format(first="selected", second="killed: no return")
        _, problems, _ = checker.check(passed, later_kill, file_name="2026-01-02-sample.md")
        self.assertEqual(len(problems), 1, problems)
        self.assertIn('the verdict reads as passed, but the newest ledger row for Sample says "killed: no return": the strategy was judged again in '
                      '2026-01-09-sample-revet.md, so put "Superseded <date> by 2026-01-09-sample-revet.md: " in front of its Verdict value', problems[0])
        # Without the brief's file name there is nothing to tell an earlier brief by, so the two simply disagree.
        self.assertEqual(checker.check(passed, later_kill)[1], ['the verdict reads as passed, but the newest ledger row for Sample says "killed: no return"'])
        marked = passed.replace("**Verdict:** Passed", "**Verdict:** Superseded 2026-01-09 by 2026-01-09-sample-revet.md: Passed")
        self.assertEqual(checker.check(marked, later_kill, file_name="2026-01-02-sample.md")[:2], ("not passed", []))
        self.assertEqual(checker.check(killed, later_kill, file_name="2026-01-09-sample-revet.md")[1], [])
        # Killed, then passed on a re-vet: the old brief is an earlier verdict, not a contradiction, and still needs the mark.
        later_pass = two.format(first="killed: no return", second="selected")
        _, problems, notes = checker.check(killed, later_pass, file_name="2026-01-02-sample.md")
        self.assertEqual(problems, [])
        self.assertTrue(any("this is an earlier brief of Sample: the newest ledger row is selected and links 2026-01-09-sample-revet.md" in note
                            and 'put "Superseded <date> by 2026-01-09-sample-revet.md: " in front of its Verdict value' in note for note in notes), notes)
        self.assertEqual(checker.check(passed, later_pass, file_name="2026-01-09-sample-revet.md")[1], [])
        # The brief the selected row links has to read as passed.
        self.assertTrue(checker.check(killed, later_pass, file_name="2026-01-09-sample-revet.md")[1])
        # Without a file name there is nothing to tell them apart by, so the two must simply agree.
        self.assertTrue(checker.check(killed, later_pass)[1])
        superseded = passed.replace("**Verdict:** Passed", "**Verdict:** Superseded 2026-01-09 by x.md: Killed")
        self.assertEqual(checker.check(superseded, later_pass)[1], [])
        # A passed brief whose strategy passed again in a later brief is told so, in case that one replaces it.
        both = two.format(first="selected", second="selected")
        _, problems, notes = checker.check(passed, both, file_name="2026-01-02-sample.md")
        self.assertEqual(problems, [])
        self.assertTrue(any("the newest ledger row for Sample links a later brief (2026-01-09-sample-revet.md)" in note for note in notes), notes)

    def test_the_command_exits_0_1_or_2_and_skips_what_is_not_a_brief(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "strategies"
            folder.mkdir()
            good = folder / "2026-01-02-sample.md"
            good.write_text(brief(), encoding="utf-8")
            book = folder / "LEDGER.md"
            book.write_text(self.LEDGER.format(status="selected"), encoding="utf-8")
            (folder / "ledger-index.md").write_text("# Ledger index\n", encoding="utf-8")
            (folder / "ledger-index.part-1.md").write_text("# Ledger index, part 1 of 1\n", encoding="utf-8")
            (folder / "operator.md").write_text("I live in Ohio and have 10,000 dollars.\n", encoding="utf-8")
            ok = attempt("check_brief.py", good, "--ledger", book)
            self.assertEqual((ok.returncode, ok.stdout, ok.stderr), (0, f"{good}: reads as passed; no problems\n", ""))
            # A pattern like strategies/*.md picks up the ledger, its index, and the operator's profile: none is a brief.
            everything = attempt("check_brief.py", *sorted(folder.glob("*.md")), "--ledger", book)
            self.assertEqual(everything.returncode, 0, everything.stdout)
            for skipped in ("LEDGER.md", "ledger-index", "operator.md"):
                self.assertNotIn(skipped, everything.stdout)
            # A brief that didn't pass, with nothing of the build in it, is clean: what it lacks is a note.
            thin = folder / "2026-01-03-thin.md"
            thin.write_text(short_brief("Thin"), encoding="utf-8")
            killed = attempt("check_brief.py", thin)
            self.assertEqual(killed.returncode, 0, killed.stdout)
            self.assertIn("reads as not passed; no problems", killed.stdout)
            self.assertIn("  note: ", killed.stdout)
            # 1: a problem in a brief, or a brief that isn't there.
            bad = folder / "2026-01-04-bad.md"
            bad.write_text(with_field(brief("Bad"), "Copy rule", "Fork risk scored (default)"), encoding="utf-8")
            failed = attempt("check_brief.py", bad)
            self.assertEqual(failed.returncode, 1)
            self.assertIn(f"{bad}: reads as passed\n  problem: the **Copy rule:** value begins", failed.stdout)
            self.assertEqual(attempt("check_brief.py", bad, "--header-only").returncode, 1, "the header keeps the build private in every mode")
            self.assertEqual(attempt("check_brief.py", good, bad).returncode, 1)
            nowhere = attempt("check_brief.py", folder / "nope.md")
            self.assertEqual(nowhere.returncode, 1)
            self.assertIn("no such file", nowhere.stdout)
            # 2: no ledger where --ledger says, or a command that names nothing to check.
            missing = attempt("check_brief.py", good, "--ledger", folder / "missing.md")
            self.assertEqual(missing.returncode, 2)
            self.assertIn(f"no ledger at {(folder / 'missing.md').resolve()}", missing.stderr)
            self.assertEqual(attempt("check_brief.py").returncode, 2)
            self.assertEqual(attempt("check_brief.py", good, "--others").returncode, 2, "--others needs --ledger")
            bad.unlink()
            thin.unlink()
            # A row appended for another strategy that takes this one's working name overrides this brief. --others finds it,
            # though the brief named on the command line is fine.
            newer = folder / "2026-01-09-other.md"
            newer.write_text(brief("Other"), encoding="utf-8")
            with book.open("a", encoding="utf-8") as handle:
                handle.write("| 2026-01-09 | Other: a thing | selected | forecasting tournaments | [brief](2026-01-09-other.md) |\n")
                handle.write("| 2026-01-09 | Sample: a different strategy that took the name | killed: no edge | government securities auctions | quick screen: https://example.com/x |\n")
            self.assertEqual(attempt("check_brief.py", newer, "--ledger", book).returncode, 0)
            others = attempt("check_brief.py", newer, "--ledger", book, "--others")
            self.assertEqual(others.returncode, 1, others.stdout)
            self.assertIn("2026-01-02-sample.md: reads as passed", others.stdout)
            self.assertIn('the newest ledger row for Sample says "killed: no edge"', others.stdout)
            self.assertIn("1 other brief beside the ledger: 0 with no problems", others.stdout)

    def test_a_ledger_that_cannot_be_read_ends_the_check_with_one_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "2026-01-02-sample.md"
            good.write_text(brief(), encoding="utf-8")
            for path, line in unreadable(tmp):
                for more in ((), ("--others",), ("--header-only",)):
                    with self.subTest(path=path.name, more=more):
                        failed = attempt("check_brief.py", good, "--ledger", path, *more)
                        # One line that says what to do, no verdict compared with a ledger that was not read, and no traceback.
                        self.assertEqual((failed.returncode, failed.stdout, failed.stderr), (2, "", line))
                        self.assertNotIn("Traceback", failed.stderr)
            # A ledger that is UTF-8 is read as before, with or without a byte-order mark.
            marked = Path(tmp) / "bom.md"
            marked.write_bytes(b"\xef\xbb\xbf" + self.LEDGER.format(status="killed: no edge").encode("utf-8"))
            disagrees = attempt("check_brief.py", good, "--ledger", marked)
            self.assertEqual(disagrees.returncode, 1)
            self.assertIn('the newest ledger row for Sample says "killed: no edge"', disagrees.stdout)

    def test_a_brief_that_cannot_be_read_gets_one_line_and_the_other_briefs_are_still_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "strategies"
            folder.mkdir()
            good = folder / "2026-01-02-sample.md"
            good.write_text(brief(), encoding="utf-8")
            book = folder / "LEDGER.md"
            book.write_text(self.LEDGER.format(status="selected"), encoding="utf-8")
            # Three files under a brief's name that are no text the check can read: a brief an editor saved as
            # Windows-1252, the same brief as UTF-16, and a directory.
            latin = folder / "2026-01-03-latin.md"
            latin.write_bytes(brief("Latin").encode("cp1252", "replace"))
            wide = folder / "2026-01-04-wide.md"
            wide.write_bytes(brief("Wide").encode("utf-16"))
            directory = folder / "2026-01-05-folder.md"
            directory.mkdir()
            not_text = "not UTF-8 text (saved in another encoding?): re-save it as UTF-8 and check it again"
            said = {latin: f"{latin}: {not_text}\n", wide: f"{wide}: {not_text}\n",
                    directory: f"{directory}: can't be read as a brief ({os.strerror(errno.EISDIR)})\n"}
            for path in (latin, wide, directory):
                self.assertRaises((UnicodeDecodeError, OSError), path.read_text, encoding="utf-8")
            passes = f"{good}: reads as passed; no problems\n"
            # Named on the command line, before or after a brief that reads: one line each on the standard output, as
            # for a brief that isn't there, no traceback, a problem by the exit code, and the good brief still checked.
            for path, line in said.items():
                for more in ((), ("--ledger", book), ("--ledger", book, "--header-only")):
                    with self.subTest(path=path.name, more=more[1:]):
                        first = attempt("check_brief.py", path, good, *more)
                        self.assertEqual((first.returncode, first.stdout, first.stderr), (1, line + passes, ""))
                        last = attempt("check_brief.py", good, path, *more)
                        self.assertEqual((last.returncode, last.stdout, last.stderr), (1, passes + line, ""))
            missing = folder / "2026-01-06-nope.md"
            together = attempt("check_brief.py", latin, missing, directory, good, wide)
            self.assertEqual((together.returncode, together.stdout, together.stderr),
                             (1, said[latin] + f"{missing}: no such file\n" + said[directory] + passes + said[wide], ""))
            # Picked up by --others: the same lines, each file counted as not clean, and the briefs after it still read.
            older = folder / "2026-01-07-older.md"
            older.write_text(brief("Older"), encoding="utf-8")
            others = attempt("check_brief.py", good, "--ledger", book, "--others")
            self.assertEqual((others.returncode, others.stdout, others.stderr),
                             (1, passes + said[latin] + said[wide] + said[directory] + "4 other briefs beside the ledger: 1 with no problems\n", ""))
            alone = attempt("check_brief.py", "--ledger", book, "--others")
            self.assertEqual((alone.returncode, alone.stdout, alone.stderr),
                             (1, said[latin] + said[wide] + said[directory] + "5 other briefs beside the ledger: 2 with no problems\n", ""))
            # A problem in a brief that is read after the unreadable ones is still found.
            with book.open("a", encoding="utf-8") as handle:
                handle.write("| 2026-01-09 | Older: a strategy the red team ended | killed: red team | forecasting tournaments | after the red team: https://example.com/x |\n")
            found = attempt("check_brief.py", good, "--ledger", book, "--others")
            self.assertEqual(found.returncode, 1)
            self.assertEqual(found.stdout, passes + said[latin] + said[wide] + said[directory] + f"{older}: reads as passed\n"
                             '  problem: the verdict reads as passed, but the newest ledger row for Older says "killed: red team"\n'
                             "4 other briefs beside the ledger: 0 with no problems\n")
            self.assertEqual(found.stderr, "")
            # With the three gone, the same folder is clean again but for that row.
            latin.unlink()
            wide.unlink()
            directory.rmdir()
            older.unlink()
            clean = attempt("check_brief.py", good, "--ledger", book, "--others")
            self.assertEqual((clean.returncode, clean.stdout, clean.stderr), (0, passes + "0 other briefs beside the ledger: 0 with no problems\n", ""))
        # The two reasons, as the function that reads a brief gives them.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "2026-01-02-sample.md"
            path.write_text(brief(), encoding="utf-8")
            self.assertEqual(checker.read_brief(path), (brief(), ""))
            path.write_bytes(b"# Sample: caf\xe9\n")
            self.assertEqual(checker.read_brief(path), (None, not_text))
            self.assertEqual(checker.read_brief(Path(tmp)), (None, f"can't be read as a brief ({os.strerror(errno.EISDIR)})"))

    def test_the_command_tells_an_earlier_brief_from_the_one_the_newest_row_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "strategies"
            folder.mkdir()
            old = folder / "2026-01-02-sample.md"
            old.write_text(brief(verdict="Killed: no return. The edge adds nothing over bills"), encoding="utf-8")
            new = folder / "2026-01-09-sample-revet.md"
            new.write_text(brief().replace("# Sample: a pitch", "# Sample (re-vet 2026-01-09): a pitch"), encoding="utf-8")
            book = folder / "LEDGER.md"
            book.write_text(HEADER + "| 2026-01-02 | Sample: a thing | killed: no return | forecasting tournaments | vetting: bills pay more; [brief](2026-01-02-sample.md) |\n"
                            "| 2026-01-09 | Sample (re-vet 2026-01-09): a thing | selected | forecasting tournaments | [brief](2026-01-09-sample-revet.md) |\n", encoding="utf-8")
            named = attempt("check_brief.py", old, "--ledger", book)
            self.assertEqual(named.returncode, 0, named.stdout)
            self.assertIn("this is an earlier brief of Sample", named.stdout)
            others = attempt("check_brief.py", new, "--ledger", book, "--others")
            self.assertEqual(others.returncode, 0, others.stdout)
            self.assertIn("2026-01-02-sample.md: reads as not passed", others.stdout)
            self.assertIn('put "Superseded <date> by 2026-01-09-sample-revet.md: " in front of its Verdict value', others.stdout)
            # Marked, it is no longer mentioned.
            old.write_text(old.read_text(encoding="utf-8").replace("**Verdict:** Killed", "**Verdict:** Superseded 2026-01-09 by 2026-01-09-sample-revet.md: Killed"), encoding="utf-8")
            self.assertNotIn("2026-01-02-sample.md", attempt("check_brief.py", new, "--ledger", book, "--others").stdout)


class LedgerCells(unittest.TestCase):
    """The one way a ledger row is read. Three scripts carry it, since each has to run on its own."""

    MODULES = (("draw_seeds", seeds), ("ledger_index", index), ("check_brief", checker))

    def test_the_three_scripts_that_read_the_ledger_carry_the_same_function(self):
        sources = {name: inspect.getsource(module.ledger_cells) for name, module in self.MODULES}
        self.assertEqual(sources["draw_seeds"], sources["ledger_index"])
        self.assertEqual(sources["draw_seeds"], sources["check_brief"])
        self.assertEqual({module.STATUS_CELL.pattern for _, module in self.MODULES}, {r"(?:selected|runner-up|scanned|killed: \S.*)$"})
        self.assertEqual({module.STATUS_CELL.flags for _, module in self.MODULES}, {seeds.STATUS_CELL.flags})
        self.assertTrue(seeds.STATUS_CELL.flags & re.I)
        # The definition is one line of source in each script, and the same line.
        lines = set()
        for name, _ in self.MODULES:
            found = re.findall(r"(?m)^STATUS_CELL = .*$", (SCRIPTS / f"{name}.py").read_text(encoding="utf-8"))
            self.assertEqual(len(found), 1, name)
            lines.add(found[0])
        self.assertEqual(len(lines), 1)
        # save_run.py carries no copy: it appends lines, takes from a row only the name it is filed under (filed_under),
        # and leaves a row's columns to the three.
        self.assertFalse(hasattr(saver, "ledger_cells"))
        self.assertFalse(hasattr(saver, "STATUS_CELL"))
        # Each script says the copy is the other skill's, word for word, and it is.
        for name in ("draw_seeds", "ledger_index", "check_brief"):
            sibling = load(name, SIBLING_SCRIPTS, prefix="sibling")
            self.assertEqual(inspect.getsource(sibling.ledger_cells), sources[name], name)
            self.assertEqual(sibling.STATUS_CELL.pattern, seeds.STATUS_CELL.pattern)
        for status in STATUSES + ("Selected", "KILLED: hard line", "killed: a reason the skill doesn't write"):
            self.assertTrue(seeds.STATUS_CELL.match(status), status)
        for other in ("parked", "killed", "killed:", "selected for later", "not selected", "runner-up; see note", "held", "unproven", "not for this run", ""):
            self.assertFalse(seeds.STATUS_CELL.match(other), other)

    def test_rows_of_every_shape_read_the_same_in_all_three(self):
        shifted = "its Status is the fourth cell, not the third (a pipe inside the Idea and no Note, or the Status and the Domain swapped?)"
        f = "forecasting tournaments"
        rows = {
            f"| 2026-01-02 | Alpha: a thing | selected | {f} | a note |": ("2026-01-02", "Alpha: a thing", "selected", f, "a note", ""),
            f"  | 2026-01-02 | Alpha: a thing | Selected | {f} | a note |  ": ("2026-01-02", "Alpha: a thing", "Selected", f, "a note", ""),
            f"| 2026-01-02 | Alpha: a thing | killed: unbounded loss | {f} | a note |\r": ("2026-01-02", "Alpha: a thing", "killed: unbounded loss", f, "a note", ""),
            # A pipe typed inside the Strategy, escaped or not, and pipes in the Note.
            f"| 2026-01-02 | Foo | Bar: x | killed: no edge | {f} | n |": ("2026-01-02", "Foo | Bar: x", "killed: no edge", f, "n", "6 cells instead of 5 (a pipe inside a cell?)"),
            f"| 2026-01-02 | A | B | C: x | runner-up | {f} | n |": ("2026-01-02", "A | B | C: x", "runner-up", f, "n", "7 cells instead of 5 (a pipe inside a cell?)"),
            f"| 2026-01-02 | Foo \\| Bar: x | killed: no edge | {f} | n |": ("2026-01-02", "Foo | Bar: x", "killed: no edge", f, "n", ""),
            f"| 2026-01-02 | Alpha: x | selected | {f} | a | b |": ("2026-01-02", "Alpha: x", "selected", f, "a | b", "6 cells instead of 5 (a pipe inside a cell?)"),
            f"| 2026-01-02 | Foo | Bar: x | killed: no edge | {f} | a | b |": ("2026-01-02", "Foo | Bar: x", "killed: no edge", f, "a | b", "7 cells instead of 5 (a pipe inside a cell?)"),
            f"| 2026-01-02 | Alpha: x | selected | {f} | ends with an escaped pipe \\|": ("2026-01-02", "Alpha: x", "selected", f, "ends with an escaped pipe |", ""),
            # Cells missing.
            f"| 2026-01-02 | Alpha: x | selected | {f} |": ("2026-01-02", "Alpha: x", "selected", f, "", "4 cells instead of 5 (a cell missing?)"),
            "| 2026-01-02 | Alpha: x | selected |": ("2026-01-02", "Alpha: x", "selected", "", "", "3 cells instead of 5 (a cell missing?)"),
            "| 2026-01-02 | Alpha: x |": ("2026-01-02", "Alpha: x", "", "", "", "2 cells instead of 5 (a cell missing?)"),
            # Five cells with the Status fourth: a pipe in the Strategy and no Note, or the Status and the Family swapped. Named, since nothing tells the two apart.
            f"| 2026-01-02 | Foo | Bar: x | killed: no edge | {f} |": ("2026-01-02", "Foo | Bar: x", "killed: no edge", f, "", shifted),
            f"| 2026-01-04 | Zeta: a page | {f} | killed: no edge | a note |": ("2026-01-04", f"Zeta: a page | {f}", "killed: no edge", "a note", "", shifted),
            # The Strategy or the Date left out: the Status is one cell early, and the Family still follows it.
            f"| 2026-01-03 | scanned | {f}; government securities auctions | round 1 |": ("2026-01-03", "", "scanned", f"{f}; government securities auctions", "round 1",
                                                                                     "4 cells instead of 5 (a cell missing?)"),
            f"| Beta: a thing | killed: no edge | {f} | quick screen: X |": ("", "Beta: a thing", "killed: no edge", f, "quick screen: X", "4 cells instead of 5 (a cell missing?)"),
            f"| 2026-1-9 | Sample (re-vet 2026-1-9): a thing | killed: no return |": ("2026-1-9", "Sample (re-vet 2026-1-9): a thing", "killed: no return", "", "",
                                                                                   "3 cells instead of 5 (a cell missing?)"),
            f"|  | Beta: x | killed: no edge | {f} | n |": ("", "Beta: x", "killed: no edge", f, "n", ""),
            f"| 2026-01-02 |  | killed: no edge | {f} | n |": ("2026-01-02", "", "killed: no edge", f, "n", ""),
            # A status the skill doesn't write is read by position, and never mistaken for a later cell that happens to be one.
            f"| 2026-01-02 | Delta: odd | parked | {f} | selected |": ("2026-01-02", "Delta: odd", "parked", f, "selected", ""),
            f"| 2026-01-02 | Delta: odd | held | {f} | n |": ("2026-01-02", "Delta: odd", "held", f, "n", ""),
            f"| 2026-01-02 | (territories scanned, no candidates) | scanned | {f}; government securities auctions | round 1 |": (
                "2026-01-02", "(territories scanned, no candidates)", "scanned", f"{f}; government securities auctions", "round 1", ""),
            # The longest note this skill writes still splits into its five cells: the colons and parentheses in it are not pipes.
            f"| 2026-01-02 | Theta: box spreads | runner-up | {f} | {not_for_run('capital, floor')}; [brief](2026-01-02-theta.md) |": (
                "2026-01-02", "Theta: box spreads", "runner-up", f, f"{not_for_run('capital, floor')}; [brief](2026-01-02-theta.md)", ""),
        }
        for line, expected in rows.items():
            for name, module in self.MODULES:
                with self.subTest(line=line, script=name):
                    self.assertEqual(module.ledger_cells(line), expected)
        for line in ("", "# Strategy ledger", "Every strategy proposed or killed.", "| Date | Strategy | Status | Family | Note |", "|---|---|---|---|---|",
                     "| :-- | --: | --- | --- | --- |", "| - | - | - | - | - |", "| one cell |", "|", "| 2026-01-02 |", "|  |  |  |  |  |",
                     "| A venue | 49 |", "| Status | Meaning |", "| selected | the strategy a run chose |", "| killed: no edge | a page shows it gone | x |"):
            for name, module in self.MODULES:
                with self.subTest(line=line, script=name):
                    self.assertIsNone(module.ledger_cells(line))

    def test_a_ledger_the_scripts_wrote_reads_the_same_in_all_three(self):
        # A run saved by save_run.py, read back by the draw, the index, and the checker: one ledger, one reading.
        rows = [
            "| 2026-01-02 | Dead: a thing | killed: hard line | bank and brokerage account offers | quick screen: identity: a second account in a relative's name |",
            "| 2026-01-02 | (territories scanned, no candidates) | scanned | government securities auctions; brokered certificates of deposit | round 1 |",
            f"| 2026-01-02 | Sweep: a thing | runner-up | broker cash sweep and uninvested cash programs | {SURVIVOR.format(n=6, reason='Promising.', check='12 cycles a year')} |",
            f"| 2026-01-02 | Delta: a thing | runner-up | financing rates implied by index option prices | {not_for_run('floor')}; [brief](2026-01-02-delta.md) |",
            "| 2026-01-02 | Sample: a thing | selected | issuer tender and exchange offers | [brief](2026-01-02-sample.md) |",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "workflow.output"
            sample = {"name": "Sample", "slug": "sample", "brief": brief(), "verdict": PASSED}
            output.write_text(json.dumps({"date": "2026-01-02", "chosen": [sample], "runnersUp": [], "bestRemaining": None, "ledgerMarkdown": "\n".join(rows)}), encoding="utf-8")
            saved = attempt("save_run.py", output, "--project", tmp)
            self.assertEqual(saved.returncode, 0, saved.stdout + saved.stderr)
            path = Path(tmp) / "strategies" / "LEDGER.md"
            text = path.read_text(encoding="utf-8")
            read = [[module.ledger_cells(line) for line in text.splitlines() if module.ledger_cells(line)] for _, module in self.MODULES]
            self.assertEqual(read[0], read[1])
            self.assertEqual(read[0], read[2])
            self.assertEqual(len(read[0]), 5)
            self.assertEqual([row[5] for row in read[0]], [""] * 5, "every row the workflow writes has its five cells in their places")
            notes, warnings = [], []
            explored, _ = seeds.read_explored(path, notes)
            self.assertEqual(set(explored), {"bank and brokerage account offers", "government securities auctions", "brokered certificates of deposit",
                                             "broker cash sweep and uninvested cash programs", "financing rates implied by index option prices",
                                             "issuer tender and exchange offers"})
            self.assertEqual(len(list(index.parse_rows(text, warnings))), 5)
            self.assertEqual((notes, warnings), ([], []))
            self.assertEqual(checker.status_of(checker.ledger_rows(text, "Sample")[-1]), "selected")


if __name__ == "__main__":
    unittest.main()
