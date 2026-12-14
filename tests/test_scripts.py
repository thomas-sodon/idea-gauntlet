"""Tests for draw_seeds.py and ledger_index.py (check_brief.py is covered in test_handoff.py).

    python3 -m unittest discover -s tests -v
"""

import importlib.util
import inspect
import json
import random
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / ".claude" / "skills" / "new-software-idea" / "scripts"
LEDGER = ROOT / "ideas" / "LEDGER.md"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


seeds = load("draw_seeds")
index = load("ledger_index")
checker = load("check_brief")

HEADER = "# Idea ledger\n\n| Date | Idea | Status | Domain | Note |\n|---|---|---|---|---|\n"


def ledger(*rows):
    return HEADER + "".join(f"| 2026-01-02 | {idea} | {status} | {domain} | {note} |\n" for idea, status, domain, note in rows)


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True, check=True)


class DrawSeeds(unittest.TestCase):
    def write(self, text):
        handle = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
        self.addCleanup(Path(handle.name).unlink)
        handle.write(text)
        handle.close()
        return handle.name

    def explore(self, domains, status="killed: exists"):
        return self.write(ledger(*[(f"Idea {i}: a thing", status, d, "free for most; better than incumbent; note") for i, d in enumerate(domains)]))

    def test_pools_and_tiers_are_consistent(self):
        every = [d for domains in seeds.POOLS.values() for d in domains]
        self.assertEqual(len(every), len(set(every)), "a domain is listed twice")
        self.assertLessEqual(seeds.XL, seeds.LARGE)
        self.assertLessEqual(seeds.LARGE, set(every))
        self.assertEqual(set(seeds.POOL_WEIGHTS), set(seeds.POOLS))

    def test_the_command_draws_from_very_large_markets_unless_told_otherwise(self):
        data = json.loads(run("draw_seeds.py", "--n", 12, "--json", "--seed", 4).stdout)
        self.assertEqual(data["scale"], "xl")
        self.assertTrue(all(t["domain"] in seeds.XL for t in data["territories"]))
        anywhere = json.loads(run("draw_seeds.py", "--n", 40, "--scale", "any", "--json", "--seed", 4).stdout)
        self.assertFalse(all(t["domain"] in seeds.XL for t in anywhere["territories"]))

    def test_a_default_draw_is_twelve_distinct_domains_in_the_documented_mix(self):
        for seed in range(25):
            picks, notes = seeds.draw_domains(random.Random(seed), 12, "all", scale="any")
            self.assertEqual(len({d for d, _, _ in picks}), 12)
            self.assertEqual(Counter(p for _, p, _ in picks), {"business": 6, "consumer": 3, "public": 2, "developer": 1})
            self.assertEqual(notes, [])

    def test_every_round_of_four_and_a_quick_draw_of_six_keep_the_weighted_mix(self):
        for seed in range(200):
            picks, _ = seeds.draw_domains(random.Random(seed), 12, "all", scale="any")
            pools = [p for _, p, _ in picks]
            for start in (0, 4, 8):
                self.assertIn(pools[start:start + 4].count("business"), (1, 2, 3), (seed, pools))
            self.assertEqual(pools[:6].count("business"), 3, (seed, pools))
            self.assertIn(pools[:6].count("consumer"), (1, 2), (seed, pools))

    def test_every_round_of_eight_in_a_draw_of_twenty_four_keeps_the_weighted_mix(self):
        # The workflow scans eight territories a round, so each round should look like the whole draw: half businesses.
        for seed in range(200):
            picks, notes = seeds.draw_domains(random.Random(seed), 24, "all", scale="any")
            self.assertEqual(len({d for d, _, _ in picks}), 24)
            self.assertEqual(notes, [])
            pools = [p for _, p, _ in picks]
            for start in (0, 8, 16):
                counts = Counter(pools[start:start + 8])
                self.assertEqual((counts["business"], counts["consumer"]), (4, 2), (seed, pools))
                self.assertEqual(counts["public"] + counts["developer"], 2, (seed, pools))

    def test_scale_limits_the_domains(self):
        for scale, tier in (("xl", seeds.XL), ("large", seeds.LARGE)):
            for seed in range(10):
                picks, _ = seeds.draw_domains(random.Random(seed), 12, "business", scale=scale)
                self.assertTrue(all(d in tier for d, _, _ in picks))

    def test_only_the_domain_column_marks_a_domain_as_explored(self):
        # "caterers" is only mentioned in a note, and "hunters" only inside "fossil hunters".
        path = self.write(ledger(
            ("Idea A: for plumbers", "killed: exists", "plumbers", "free for most; caterers already use Product X"),
            ("Idea B: for diggers", "selected", "fossil hunters", "free for most; [brief](x.md)"),
            ("(territories scanned, no candidates)", "scanned", "florists; Notaries", "round 1"),
        ))
        explored, text = seeds.read_explored(path)
        self.assertEqual(explored, {"plumbers": 1, "fossil hunters": 1, "florists": 1, "notaries": 1})
        self.assertEqual(text, "")
        seen = set()
        for seed in range(200):
            picks, _ = seeds.draw_domains(random.Random(seed), 12, "all", explored, scale="any")
            seen.update(d for d, _, _ in picks)
        self.assertFalse(seen & {"plumbers", "fossil hunters", "florists", "notaries"})
        self.assertLessEqual({"caterers", "hunters"}, seen)

    def test_a_pipe_inside_a_cell_does_not_hide_the_row_s_domain(self):
        # Read by position, a pipe in the Idea made the Status the "domain", so florists read as unexplored
        # and could be drawn again, with no warning. A pipe the row escapes is not a column break at all.
        path = self.write(HEADER
                          + "| 2026-01-02 | Foo | Bar: two halves of one idea | killed: exists | florists | n |\n"
                          + "| 2026-01-02 | Baz \\| Qux: an escaped pipe | runner-up | notaries | n |\n"
                          + "| 2026-01-02 | Quux: a pipe in the note | selected | plumbers | a | b |\n"
                          + "| 2026-01-02 | Corge: no note at all | killed: no demand | caterers |\n"
                          + "| 2026-01-02 | Grault: an ordinary row | killed: exists | locksmiths | n |\n")
        notes = []
        explored, text = seeds.read_explored(path, notes)
        self.assertEqual(explored, {"florists": 1, "notaries": 1, "plumbers": 1, "caterers": 1, "locksmiths": 1})
        self.assertEqual(text, "")
        # The rows a person should repair are named by line; the escaped pipe and the ordinary row are not among them.
        self.assertEqual(len(notes), 1)
        self.assertIn("3 ledger rows (lines 5, 7, 8) don't have the table's five cells in their places", notes[0])
        self.assertEqual(seeds.read_explored(path), (explored, ""), "without a list to add to, it reads the same and says nothing")
        for seed in range(100):
            picks, _ = seeds.draw_domains(random.Random(seed), 12, "business", explored, scale="any")
            self.assertFalse({d for d, _, _ in picks} & set(explored))
        result = run("draw_seeds.py", "--n", "4", "--avoid-file", path, "--json", "--seed", "1")
        self.assertIn("note: 3 ledger rows (lines 5, 7, 8)", result.stderr)
        self.assertTrue(any("five cells" in note for note in json.loads(result.stdout)["notes"]))

    def test_a_row_with_a_cell_missing_is_named_and_another_file_s_tables_are_not(self):
        notes = []
        explored, _ = seeds.read_explored(self.write(HEADER
                                                     + "| 2026-01-02 | Alpha: a thing | selected | florists | n |\n"
                                                     + "| 2026-01-02 | Beta: its status and domain were merged | killed: exists florists |\n"
                                                     + "| 2026-01-02 | Gamma: only an idea |\n"), notes)
        self.assertEqual(explored, {"florists": 1})
        self.assertIn("2 ledger rows (lines 6, 7) don't have the table's five cells in their places (a pipe inside a cell, a cell missing, or two cells swapped)", notes[0])
        notes = []
        explored, text = seeds.read_explored(self.write("# Notes\n\n| Tool | Price |\n|---|---|\n| Jobber | 49 |\n\nWe looked at plumbers.\n"), notes)
        self.assertEqual((explored, notes), ({}, []), "no ledger table: matched as text, with nothing to repair")
        self.assertIn("plumbers", text)
        notes = []
        explored, _ = seeds.read_explored(self.write("| Status | Meaning |\n|---|---|\n| selected | the idea a run chose |\n\n" + HEADER
                                                     + "| 2026-01-02 | Alpha: a thing | selected | florists | n |\n"
                                                     + "|  | Beta: no date | killed: exists | notaries | n |\n"), notes)
        self.assertEqual((explored, notes), ({"florists": 1, "notaries": 1}, []), "a legend table above the ledger is not a row to repair")

    def test_a_row_with_its_idea_or_its_date_left_out_still_gives_its_domain(self):
        # Read by position, the Note of such a row was taken for its domain: "round 1" was explored, florists were not.
        notes = []
        explored, _ = seeds.read_explored(self.write(HEADER
                                                     + "| 2026-01-02 | Alpha: a thing | selected | caterers | n |\n"
                                                     + "| 2026-01-03 | scanned | florists; notaries | round 1 |\n"
                                                     + "| Beta: a thing | killed: exists | plumbers | quick screen: X |\n"), notes)
        self.assertEqual(explored, {"caterers": 1, "florists": 1, "notaries": 1, "plumbers": 1})
        self.assertIn("2 ledger rows (lines 6, 7) don't have the table's five cells in their places", notes[0])

    def test_a_pool_that_runs_out_part_way_says_how_many_slots_it_gave_away(self):
        # With one unexplored public domain left, the pool took one of its two slots in twelve and said nothing.
        public_large = [d for d in seeds.POOLS["public"] if d in seeds.LARGE]
        explored, _ = seeds.read_explored(self.explore(public_large[:-1]))
        for seed in range(15):
            picks, notes = seeds.draw_domains(random.Random(seed), 12, "all", explored, scale="xl")
            self.assertEqual([d for d, p, _ in picks if p == "public"], [public_large[-1]])
            self.assertFalse(any(again for _, _, again in picks))
            said = [n for n in notes if n.startswith("public: its unexplored domains at scale xl or large ran out during the draw")]
            self.assertEqual(len(said), 1, notes)
            self.assertIn("so 1 of its slots went to the other pools", said[0])
        # The count is slots, not turns: with five unexplored business domains left, the pool takes five of its six
        # places in twelve. Counting every turn it was offered while empty said it gave away two, or ten.
        business = [d for d in seeds.POOLS["business"] if d in seeds.LARGE]
        for left, lost in ((5, 1), (1, 5)):
            explored, _ = seeds.read_explored(self.explore(business[:-left]))
            for seed in range(15):
                picks, notes = seeds.draw_domains(random.Random(seed), 12, "all", explored, scale="xl")
                self.assertEqual(len([d for d, p, _ in picks if p == "business"]), left)
                said = [n for n in notes if n.startswith("business: its unexplored domains")]
                self.assertEqual(len(said), 1, notes)
                self.assertIn(f"so {lost} of its slots went to the other pools", said[0])
        # A pool that had nothing unexplored to begin with didn't run out during the draw, even when the draw
        # falls back to explored domains and gives it fewer of those than its share.
        explored, _ = seeds.read_explored(self.explore([d for d in sorted(seeds.LARGE) if d not in business[-6:]]))
        for seed in range(15):
            picks, notes = seeds.draw_domains(random.Random(seed), 12, "all", explored, scale="xl")
            self.assertEqual(len(picks), 12)
            self.assertTrue(any(again for _, _, again in picks))
            self.assertFalse([n for n in notes if "ran out during the draw" in n and not n.startswith("business:")], notes)
        explored, _ = seeds.read_explored(self.explore(public_large[:-1]))
        # A draw that every pool can fill says nothing of the kind, and neither does a draw from one pool.
        for seed in range(15):
            self.assertFalse([n for n in seeds.draw_domains(random.Random(seed), 12, "all", {}, scale="any")[1] if "ran out" in n])
            self.assertFalse([n for n in seeds.draw_domains(random.Random(seed), 2, "public", explored, scale="xl")[1] if "ran out" in n])

    def test_one_malformed_row_is_named_in_the_singular_and_many_are_counted(self):
        notes = []
        seeds.read_explored(self.write(HEADER + "| 2026-01-02 | A | B: x | selected | florists | n |\n"), notes)
        self.assertIn("1 ledger row (line 5) doesn't have the table's five cells in their places", notes[0])
        notes = []
        seeds.read_explored(self.write(HEADER + "| 2026-01-02 | A | B: x | selected | florists | n |\n" * 11), notes)
        self.assertIn("11 ledger rows (lines 5, 6, 7, 8, 9, 10, 11, 12 and 3 more) don't", notes[0])

    def test_a_file_that_is_not_a_ledger_is_matched_as_text(self):
        explored, text = seeds.read_explored(self.write("We already looked at Plumbers and florists.\n"))
        self.assertEqual(explored, {})
        for seed in range(50):
            picks, _ = seeds.draw_domains(random.Random(seed), 12, "business", explored, text, scale="any")
            self.assertFalse({d for d, _, _ in picks} & {"plumbers", "florists"})

    def test_a_missing_ledger_avoids_nothing(self):
        self.assertEqual(seeds.read_explored("/nonexistent/LEDGER.md"), ({}, ""))

    def test_an_exhausted_pool_widens_a_tier_before_it_repeats_a_domain(self):
        public_xl = [d for d in seeds.POOLS["public"] if d in seeds.XL]
        explored, _ = seeds.read_explored(self.explore(public_xl))
        for seed in range(25):
            picks, notes = seeds.draw_domains(random.Random(seed), 12, "all", explored, scale="xl")
            public = [d for d, p, _ in picks if p == "public"]
            self.assertEqual(len(public), 2)
            self.assertFalse(set(public) & set(public_xl), "an explored domain was drawn while fresh ones remained")
            self.assertTrue(all(d in seeds.LARGE for d in public))
            self.assertTrue(any("public" in n and "scale large" in n for n in notes), notes)
            self.assertTrue(all(d in seeds.XL for d, p, _ in picks if p != "public"))

    def test_explored_domains_come_back_only_when_nothing_is_fresh_and_least_explored_first(self):
        public_large = [d for d in seeds.POOLS["public"] if d in seeds.LARGE]
        rows = public_large + public_large[1:] + public_large[2:]  # the first is explored once, the second twice
        explored, _ = seeds.read_explored(self.explore(rows))
        picks, notes = seeds.draw_domains(random.Random(7), 2, "public", explored, scale="large")
        self.assertEqual([(d, again) for d, _, again in picks], [(public_large[0], True), (public_large[1], True)])
        self.assertTrue(any("drawn again" in n for n in notes), notes)
        # The long tail is never mixed into a large or xl draw on its own.
        picks, _ = seeds.draw_domains(random.Random(7), len(seeds.POOLS["public"]), "public", explored, scale="large")
        self.assertEqual({d for d, _, _ in picks}, set(public_large))

    def test_excluded_domains_are_never_drawn(self):
        developer_xl = [d for d in seeds.POOLS["developer"] if d in seeds.XL]
        picks, notes = seeds.draw_domains(random.Random(1), 50, "developer", excluded=developer_xl[:2], scale="xl")
        drawn = {d for d, _, _ in picks}
        self.assertFalse(drawn & set(developer_xl[:2]))
        self.assertTrue(any("only" in n for n in notes), notes)

    def test_an_exclusion_holds_however_it_is_typed_and_even_for_an_explored_domain(self):
        public_large = [d for d in seeds.POOLS["public"] if d in seeds.LARGE]
        a, b, c = public_large[:3]
        # Every public domain was explored, so the draw would repeat them; the excluded ones still never come back.
        explored, _ = seeds.read_explored(self.explore(public_large))
        typed = [f"  {a.upper()}  ", f"`{b}`.", f"{c}, {public_large[3]}"]
        for seed in range(10):
            picks, notes = seeds.draw_domains(random.Random(seed), len(public_large), "public", explored, excluded=typed, scale="large")
            drawn = {d for d, _, _ in picks}
            self.assertFalse(drawn & set(public_large[:4]), "an excluded domain was drawn")
            self.assertEqual(drawn, set(public_large[4:]))
            self.assertFalse(any("names no domain" in n for n in notes), notes)
        _, notes = seeds.draw_domains(random.Random(1), 2, "public", excluded=["no such domain"], scale="large")
        self.assertTrue(any('--exclude "no such domain" names no domain' in n for n in notes), notes)

    def test_the_exclude_option_reaches_the_draw(self):
        developer_xl = [d for d in seeds.POOLS["developer"] if d in seeds.XL]
        args = ["--n", len(developer_xl), "--pool", "developer", "--scale", "xl", "--seed", 3, "--json"]
        for d in developer_xl[:3]:
            args += ["--exclude", d.title()]
        drawn = {t["domain"] for t in json.loads(run("draw_seeds.py", *args).stdout)["territories"]}
        self.assertFalse(drawn & set(developer_xl[:3]))
        self.assertTrue(set(developer_xl[3:]) <= drawn)

    def test_a_pool_with_nothing_unexplored_gives_its_slots_away_and_says_so(self):
        public_large = [d for d in seeds.POOLS["public"] if d in seeds.LARGE]
        explored, _ = seeds.read_explored(self.explore(public_large))
        for seed in range(15):
            picks, notes = seeds.draw_domains(random.Random(seed), 12, "all", explored, scale="xl")
            self.assertEqual(len(picks), 12)
            self.assertFalse([d for d, p, _ in picks if p == "public"], "an explored domain was drawn while other pools had unexplored ones")
            self.assertFalse(any(again for _, _, again in picks))
            self.assertTrue(any(n.startswith("public: nothing unexplored is left at scale xl or large") and "--pool public" in n for n in notes), notes)
        # Asked for by name, the pool repeats its explored domains, flagged.
        picks, notes = seeds.draw_domains(random.Random(1), 2, "public", explored, scale="xl")
        self.assertTrue(all(again for _, _, again in picks))
        self.assertFalse(any("slots went" in n for n in notes), notes)

    def test_a_domain_cell_with_more_than_the_name_still_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(ledger(
                ("Alpha: a thing", "killed: exists", "Public School Teachers.", "n"),
                ("Beta: a thing", "killed: exists", "teaching assistants (user-directed)", "n"),
                ("Gamma: a thing", "killed: exists", "graduate students, small nonprofit directors", "n"),
                ("Delta: a thing", "killed: exists", "my own niche of bowhunters", "mentions caterers in its note"),
                ("Epsilon: a thing", "killed: exists", "Fossil   Hunters (user-directed)", "n"),
            ), encoding="utf-8")
            explored, text = seeds.read_explored(path)
        for domain in ("public school teachers", "teaching assistants", "graduate students", "small nonprofit directors", "fossil hunters"):
            self.assertEqual(explored.get(domain), 1, domain)
        self.assertNotIn("caterers", explored)
        # "hunters" is a pool domain of its own: it is not inside "bowhunters", and not a second domain in "fossil hunters".
        self.assertIn("hunters", seeds.KNOWN)
        self.assertNotIn("hunters", explored, "a pool domain is matched as a whole phrase, and not inside a longer domain's name")
        self.assertEqual(text, "")

    def test_reading_a_ledger_of_other_domains_stays_fast(self):
        import time
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(ledger(*[(f"Idea {i}: a thing", "killed: exists", f"my own domain number {i}", "n") for i in range(1500)]), encoding="utf-8")
            start = time.perf_counter()
            explored, _ = seeds.read_explored(path)
            self.assertLess(time.perf_counter() - start, 5, "each cell that is no pool domain is tried against every pool domain")
        self.assertEqual(len(explored), 1500)

    def test_the_text_output_marks_a_repeated_domain(self):
        public_large = [d for d in seeds.POOLS["public"] if d in seeds.LARGE]
        ledger_path = self.explore(public_large)
        text = run("draw_seeds.py", "--n", 2, "--pool", "public", "--scale", "large", "--seed", 1, "--avoid-file", ledger_path).stdout
        self.assertEqual(text.count("[public, explored before]"), 2, text)

    def test_command_line_json_carries_notes_and_territories(self):
        public_xl = [d for d in seeds.POOLS["public"] if d in seeds.XL]
        out = run("draw_seeds.py", "--n", 12, "--scale", "xl", "--avoid-file", self.explore(public_xl), "--json", "--seed", 5)
        data = json.loads(out.stdout)
        self.assertEqual(data["seed"], 5)
        self.assertEqual(data["copy_rule"], "risk")
        self.assertEqual(len(data["territories"]), 12)
        self.assertTrue(all(set(t) == {"domain", "pool", "job", "shift"} for t in data["territories"]))
        self.assertTrue(data["notes"])
        self.assertIn("note:", out.stderr)
        again = json.loads(run("draw_seeds.py", "--n", 12, "--scale", "xl", "--avoid-file", self.explore(public_xl), "--json", "--seed", 5).stdout)
        self.assertEqual(data["territories"], again["territories"], "a seed reproduces a draw")

    def test_a_repeated_domain_is_flagged_and_a_missing_ledger_is_reported(self):
        public = seeds.POOLS["public"]
        out = run("draw_seeds.py", "--n", 2, "--pool", "public", "--scale", "any", "--avoid-file", self.explore(public), "--json", "--seed", 3)
        data = json.loads(out.stdout)
        self.assertTrue(all(t["explored"] is True for t in data["territories"]))
        self.assertTrue(any("drawn again" in n for n in data["notes"]))
        missing = json.loads(run("draw_seeds.py", "--n", 2, "--avoid-file", "/nonexistent/LEDGER.md", "--json").stdout)
        self.assertTrue(any("no ledger at /nonexistent/LEDGER.md" in n for n in missing["notes"]), missing["notes"])

    def test_a_territory_is_a_domain_a_job_and_a_shift_and_carries_data_only_under_an_opt_in(self):
        # A candidate starts from a problem people pay to solve, so the default territory names no kind of data, and its
        # job is drawn from what people need done as well as from what they need data for.
        self.assertFalse(hasattr(seeds, "ASSETS"))
        self.assertEqual(len(seeds.JOBS), len(set(seeds.JOBS)))
        self.assertGreaterEqual(len(seeds.JOBS), 48)
        self.assertLessEqual(set(seeds.GENERAL_JOBS), set(seeds.JOBS))
        self.assertTrue(set(seeds.JOBS) & (set(seeds.DATA_JOBS) - set(seeds.GENERAL_JOBS)))
        self.assertFalse(set(seeds.JOBS) & seeds.REWORDED)
        self.assertLessEqual(seeds.REWORDED, set(seeds.DATA_JOBS))
        data = json.loads(run("draw_seeds.py", "--n", 24, "--scale", "any", "--json", "--seed", 9).stdout)
        self.assertEqual(len({t["job"] for t in data["territories"]}), 24, "a draw of 24 should not have to repeat a job")
        self.assertTrue(all("data" not in t and t["job"] in seeds.JOBS for t in data["territories"]))
        self.assertTrue(any(t["job"] not in seeds.DATA_JOBS for t in data["territories"]))
        text = run("draw_seeds.py", "--n", 2, "--seed", 9).stdout
        self.assertNotIn("   Data:   ", text)
        self.assertIn("Start from what people there already pay for", text)
        self.assertNotIn("Asset", text)
        # Under data is the product or copies help, the seed names a kind of data to be first to hold, and a job that needs data.
        self.assertGreaterEqual(len(seeds.DATA), 12)
        self.assertEqual(len(seeds.DATA), len(set(seeds.DATA)))
        self.assertEqual(len(seeds.DATA_JOBS), len(set(seeds.DATA_JOBS)))
        self.assertGreaterEqual(len(seeds.DATA_JOBS), 24)
        for rule in ("data", "help"):
            with self.subTest(rule=rule):
                drawn = json.loads(run("draw_seeds.py", "--n", 24, "--scale", "any", "--copy-rule", rule, "--json", "--seed", 9).stdout)
                self.assertEqual(drawn["copy_rule"], rule)
                self.assertEqual(len({t["job"] for t in drawn["territories"]}), 24)
                self.assertTrue(all(t["job"] in seeds.DATA_JOBS and t["data"] in seeds.DATA for t in drawn["territories"]))
                self.assertEqual(len({t["data"] for t in drawn["territories"]}), len(seeds.DATA), "24 territories cycle through every kind of data")
        self.assertIn("   Data:   ", run("draw_seeds.py", "--n", 2, "--seed", 9, "--copy-rule", "data").stdout)

    def test_a_domain_explored_only_under_a_tag_is_due_a_revisit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(ledger(
                ("A: x", "killed: copyable", "plumbers", "data product; better than incumbent; quick screen: one download"),
                ("B: x", "runner-up", "plumbers", "long game; data product; better than incumbent; survived the quick screen; not deep-vetted. y"),
                ("C: x", "killed: exists", "nail salons", "data product; better than incumbent; quick screen: Product X"),
                ("D: x", "killed: exists", "nail salons", "free for most; better than incumbent; quick screen: Product Y"),
                ("E: x", "killed: no demand", "notaries", "data product; better than incumbent; vetting: nobody asked"),
                ("E (re-vet 2026-12-01): x", "killed: exists", "notaries", "fork risk scored; better than incumbent; vetting: Product Z"),
                ("F: x", "selected", "bookkeepers", "data product; better than incumbent; [brief](f.md)"),
                ("G: x", "killed: tarpit", "barbershops", "fork risk scored; better than incumbent; quick screen: a marketplace"),
            ), encoding="utf-8")
            due = seeds.explored_only_tagged(path, "data product;")
            self.assertEqual(due, {"plumbers", "notaries"}, "a row under another rule, or a selected idea, keeps a domain out; a re-vet decides nothing")
            self.assertEqual(seeds.explored_only_tagged(path, "Data Product;"), due)
            self.assertEqual(seeds.explored_only_tagged(Path(tmp) / "missing.md", "data product;"), set())
            business_xl = [d for d in seeds.POOLS["business"] if d in seeds.XL]
            draw = lambda n: json.loads(run("draw_seeds.py", "--n", n, "--scale", "xl", "--pool", "business", "--avoid-file", path,
                                            "--revisit-tag", "data product;", "--json", "--seed", 2).stdout)["territories"]
            # While unexplored domains are left at the scale, none that was explored is drawn.
            self.assertFalse(any(t.get("explored") for t in draw(10)))
            # Then the ones due a revisit come back, marked, before the draw moves to a smaller market: every xl domain
            # but the three that another rule explored or that hold a selected idea.
            whole = draw(len(business_xl) - 3)
            self.assertEqual({t["domain"] for t in whole if t.get("explored")}, {"plumbers", "notaries"})
            noted = json.loads(run("draw_seeds.py", "--n", len(business_xl) - 3, "--scale", "xl", "--pool", "business", "--avoid-file", path,
                                   "--revisit-tag", "data product;", "--json", "--seed", 2).stdout)["notes"]
            self.assertTrue(any("explored only by older runs" in n for n in noted), noted)
            self.assertEqual({t["domain"] for t in whole}, set(business_xl) - {"nail salons", "bookkeepers", "barbershops"})
            # Without the flag, a domain explored under any rule is passed over.
            plain = json.loads(run("draw_seeds.py", "--n", len(business_xl) - 5, "--scale", "xl", "--pool", "business", "--avoid-file", path, "--json", "--seed", 2).stdout)
            self.assertFalse(any(t.get("explored") for t in plain["territories"]))
        # A domain whose scan found nothing has a "scanned" row and no other, and until the data rule became an opt-in
        # the workflow wrote those rows without rule tags. Such a row is read by its date, or the domains a data-rule run
        # looked in and found empty, the ones most worth a second look, would never be drawn again.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            head = "| Date | Idea | Status | Domain | Note |\n|---|---|---|---|---|\n"
            scanned = lambda date, domains, note: f"| {date} | (territories scanned, no candidates) | scanned | {domains} | {note} |\n"
            path.write_text(head
                            + scanned("2026-11-27", "plumbers; notaries", "round 3")                    # under the data rule, by its date
                            + scanned("2026-11-25", "barbershops", "ledger check")                      # the first day of it
                            + scanned("2026-11-24", "bookkeepers", "round 1")                           # the day before: hosted plans could carry an idea
                            + scanned("2026-12-02", "nail salons", "fork risk scored; better than incumbent; round 1")   # says its own rule
                            + scanned("2026-12-03", "car washes", "data product; better than incumbent; round 2")        # an opt-in run, tagged
                            + scanned("not a date", "roofing contractors", "round 1")
                            + "| 2026-11-23 | Old: x | killed: exists | notaries | free for most; better than incumbent; quick screen: Product X |\n",
                            encoding="utf-8")
            self.assertEqual(seeds.explored_only_tagged(path, "data product;"), {"plumbers", "barbershops", "car washes"},
                             "notaries was also explored under another rule, which keeps it out")
            self.assertEqual(seeds.explored_only_tagged(path, "fork risk scored;"), {"nail salons"}, "an untagged scan is read by date for the data rule only")
            row = seeds.ledger_cells(scanned("2026-11-27", "plumbers", "round 3").strip())
            self.assertTrue(seeds.scan_ran_under("data product;", row))
            self.assertFalse(seeds.scan_ran_under("copies help;", row))
            self.assertFalse(seeds.scan_ran_under("data product;", seeds.ledger_cells("| 2026-11-27 | A: x | killed: exists | plumbers | quick screen: Product X |")), "only a scanned row is read by its date")
        # The workflow tags its scanned rows now, so the date rule is only for rows written before it did.
        pipeline = (SCRIPTS.parent / "workflows" / "idea-pipeline.js").read_text(encoding="utf-8")
        self.assertIn("'scanned', empty.join('; '), tag(null, `round ${round + 1}`))", pipeline)
        self.assertIn("'scanned', bare.join('; '), tag(null, 'ledger check'))", pipeline)
        failed = subprocess.run([sys.executable, str(SCRIPTS / "draw_seeds.py"), "--revisit-tag", "data product;"], capture_output=True, text=True)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("--revisit-tag needs --avoid-file", failed.stderr)

    def dated(self, *rows):
        return self.write(HEADER + "".join(f"| {date} | Idea {i}: a thing | {status} | {domain} | n |\n" for i, (date, status, domain) in enumerate(rows)))

    def test_domains_only_older_runs_explored_are_found_by_date(self):
        path = self.dated(("2026-11-24", "killed: exists", "plumbers"), ("2026-10-30", "scanned", "florists; notaries"),
                          ("2026-11-25", "killed: no revenue", "caterers"), ("2026-11-02", "selected", "locksmiths"),
                          ("2026-12-01", "runner-up", "locksmiths"), ("soon", "killed: exists", "arborists"), ("2026-1-9", "killed: exists", "welding shops"))
        # A domain with any row on or after the day is not among them, and neither is one whose date can't be read.
        self.assertEqual(seeds.explored_only_before(path, "2026-11-25"), {"plumbers", "florists", "notaries", "welding shops"})
        self.assertEqual(seeds.explored_only_before(path, "2026-10-30"), {"welding shops"})
        self.assertEqual(seeds.explored_only_before("/nonexistent/LEDGER.md", "2026-11-25"), set())

    def test_the_day_is_read_the_way_it_is_checked_whatever_iso_form_it_takes(self):
        # The command checks the day with date.fromisoformat, which since Python 3.11 also takes the basic form and
        # the week form. Split on "-", "20261125" made every row older than the day, so every domain was drawn again
        # with no error, and "2026-W48-3" ended in a traceback. Each form now means the day it names, or is refused.
        import datetime
        path = self.dated(("2026-11-24", "killed: exists", "plumbers"), ("2026-11-25", "killed: no revenue", "caterers"),
                          ("2026-12-01", "killed: exists", "florists"))
        plain = seeds.explored_only_before(path, "2026-11-25")
        self.assertEqual(plain, {"plumbers"})
        xl = [d for d in seeds.POOLS["public"] if d in seeds.XL]
        ledger_path = self.dated(*[("2026-11-01", "killed: exists", d) for d in xl[:2]], *[("2026-12-01", "killed: exists", d) for d in xl[2:]])
        args = ["--n", len(xl), "--pool", "public", "--scale", "xl", "--avoid-file", ledger_path, "--json", "--seed", 2]
        expected = json.loads(run("draw_seeds.py", *args, "--revisit-before", "2026-11-25").stdout)
        self.assertEqual({t["domain"] for t in expected["territories"] if t["domain"] in xl}, set(xl[:2]), "only the two explored before the day")
        for form in ("20261125", "2026-W48-3"):
            with self.subTest(form=form):
                try:
                    same_day = datetime.date.fromisoformat(form) == datetime.date(2026, 11, 25)
                except ValueError:
                    same_day = False  # a Python older than 3.11 takes YYYY-MM-DD only
                result = subprocess.run([sys.executable, str(SCRIPTS / "draw_seeds.py"), *map(str, args), "--revisit-before", form], capture_output=True, text=True)
                self.assertNotIn("Traceback", result.stderr)
                if same_day:
                    self.assertEqual(seeds.explored_only_before(path, form), plain)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout)["territories"], expected["territories"])
                else:
                    self.assertEqual(result.returncode, 2, "refused by the command, as any other day it can't read")

    def test_a_domain_that_holds_a_selected_idea_is_not_revisited_and_a_re_vet_is_not_a_new_scan(self):
        path = self.write(HEADER
                          + "| 2026-10-01 | Alpha: a thing | selected | plumbers | n |\n"
                          + "| 2026-10-01 | Beta: a thing | killed: exists | plumbers | n |\n"
                          + "| 2026-10-02 | Gamma: a thing | runner-up | florists | n |\n"
                          + "| 2026-12-01 | Gamma (re-vet 2026-12-01): a thing | killed: no revenue | florists | n |\n"
                          + "| 2026-10-03 | Delta: a thing | killed: exists | notaries | n |\n"
                          + "| 2026-12-02 | Delta (re-vet 2026-12-02): a thing | selected | notaries | n |\n"
                          + "| 2026-10-04 | Epsilon: a thing | killed: exists | caterers | n |\n"
                          + "| 2026-12-03 | Zeta: a thing | killed: exists | caterers | n |\n")
        # plumbers already holds an idea that passed; notaries does since its re-vet; caterers was scanned again since.
        # florists was only judged again, which is no scan, so it is still a place nobody has looked for data.
        self.assertEqual(seeds.explored_only_before(path, "2026-11-25"), {"florists"})

    @unittest.skipUnless(LEDGER.exists(), "no project ledger")
    def test_the_project_ledger_s_selected_domains_are_not_revisited(self):
        earlier = seeds.explored_only_before(LEDGER, "2026-11-25")
        self.assertTrue(earlier, "the project ledger has domains only older runs explored")
        chosen = set()
        for line in LEDGER.read_text(encoding="utf-8").splitlines():
            row = seeds.ledger_cells(line)
            if row and row[2].lower() == "selected":
                chosen.update(seeds.pool_domains_in(row[3]))
        self.assertTrue(chosen)
        self.assertFalse(earlier & chosen)

    def test_an_eval_s_starting_ledger_does_not_send_the_draw_back_to_the_ideas_it_must_avoid(self):
        # One case fails a run whose idea serves the users of an idea the ledger already selected.
        fixture = SCRIPTS.parent / "evals" / "avoids-ledger-repeats" / "files" / "ideas" / "LEDGER.md"
        earlier = seeds.explored_only_before(fixture, "2026-11-25")
        self.assertTrue(earlier)
        self.assertFalse(earlier & {"teaching assistants", "general contractors", "reef tank keepers"})
        for seed in range(6):
            data = json.loads(run("draw_seeds.py", "--n", 24, "--scale", "xl", "--avoid-file", fixture, "--revisit-before", "2026-11-25", "--json", "--seed", seed).stdout)
            self.assertFalse({t["domain"] for t in data["territories"]} & {"teaching assistants", "general contractors", "reef tank keepers"})

    def test_a_domain_only_older_runs_explored_is_drawn_again_before_the_draw_moves_to_a_smaller_market(self):
        xl = [d for d in seeds.POOLS["business"] if d in seeds.XL]
        large_only = [d for d in seeds.POOLS["business"] if d in seeds.LARGE and d not in seeds.XL]
        self.assertGreater(len(xl), 8)
        fresh, old, recent = xl[:3], xl[3:6], xl[6:]
        explored = {seeds.normalize(d): 1 for d in old + recent}
        earlier = {seeds.normalize(d) for d in old}
        for seed in range(30):
            picks, notes = seeds.draw_domains(random.Random(seed), 8, "business", explored, scale="xl", earlier=earlier)
            domains = [d for d, _, _ in picks]
            # Never explored first, then the ones only older runs explored, then unexplored ones a tier down.
            self.assertEqual(set(domains[:3]), set(fresh), (seed, domains))
            self.assertEqual(set(domains[3:6]), set(old), (seed, domains))
            self.assertLessEqual(set(domains[6:]), set(large_only), (seed, domains))
            self.assertEqual([again for _, _, again in picks], [False] * 3 + [True] * 3 + [False] * 2)
            self.assertTrue(any("3 explored only by older runs are drawn again" in n for n in notes), notes)
            self.assertFalse(any("every domain at scale" in n for n in notes), "they are not the last resort, and the note says so")
            self.assertFalse(set(domains) & set(recent), "a domain explored since stays explored")
        # Without the set, the draw is as it was: older or not, an explored domain waits until nothing else is left.
        picks, _ = seeds.draw_domains(random.Random(1), 8, "business", explored, scale="xl")
        self.assertFalse({d for d, _, _ in picks} & set(old + recent))

    def test_the_command_revisits_only_with_the_option_and_checks_it(self):
        xl = [d for d in seeds.POOLS["public"] if d in seeds.XL]
        path = self.dated(*[("2026-11-01", "killed: exists", d) for d in xl])
        plain = json.loads(run("draw_seeds.py", "--n", len(xl), "--pool", "public", "--scale", "xl", "--avoid-file", path, "--json", "--seed", 2).stdout)
        self.assertFalse({t["domain"] for t in plain["territories"]} & set(xl), "explored is explored, until the option says otherwise")
        again = json.loads(run("draw_seeds.py", "--n", len(xl), "--pool", "public", "--scale", "xl", "--avoid-file", path,
                               "--revisit-before", "2026-11-25", "--json", "--seed", 2).stdout)
        self.assertEqual({t["domain"] for t in again["territories"]}, set(xl))
        self.assertTrue(all(t["explored"] is True for t in again["territories"]))
        self.assertTrue(any("explored only by older runs" in n for n in again["notes"]), again["notes"])
        # The same ledger a day earlier: nothing in it is older, so nothing is revisited.
        none = json.loads(run("draw_seeds.py", "--n", len(xl), "--pool", "public", "--scale", "xl", "--avoid-file", path,
                              "--revisit-before", "2026-11-01", "--json", "--seed", 2).stdout)
        self.assertFalse({t["domain"] for t in none["territories"]} & set(xl))
        for bad in (["--revisit-before", "last week", "--avoid-file", path], ["--revisit-before", "2026-13-45", "--avoid-file", path],
                    ["--revisit-before", "2026-11-25"]):
            failed = subprocess.run([sys.executable, str(SCRIPTS / "draw_seeds.py"), *bad], capture_output=True, text=True)
            self.assertEqual(failed.returncode, 2, bad)

    def test_a_fixed_domain_varies_the_rest(self):
        data = json.loads(run("draw_seeds.py", "--n", 3, "--domain", "dental labs", "--json", "--seed", 2).stdout)
        self.assertEqual([t["domain"] for t in data["territories"]], ["dental labs"] * 3)
        self.assertEqual(len({t["job"] for t in data["territories"]}), 3)
        self.assertEqual(data["scale"], "user")

    @unittest.skipUnless(LEDGER.exists(), "no project ledger")
    def test_the_project_ledger_yields_a_full_default_draw_and_says_when_it_repeats_a_domain(self):
        explored, text = seeds.read_explored(LEDGER)
        self.assertTrue(explored, "the project ledger should parse as a table")
        self.assertEqual(text, "")
        for seed in range(25):
            picks, notes = seeds.draw_domains(random.Random(seed), 12, "all", explored, scale="xl")
            self.assertEqual(len({d for d, _, _ in picks}), 12)
            for domain, _, again in picks:
                self.assertEqual(again, domain.lower() in explored)
            for domain in (d for d, _, _ in picks if d.lower() in explored):
                self.assertTrue(any("drawn again" in n and domain in n for n in notes), (domain, notes))

    @unittest.skipUnless(LEDGER.exists(), "no project ledger")
    def test_the_project_ledger_yields_the_draw_the_skill_asks_for(self):
        out = run("draw_seeds.py", "--n", 24, "--scale", "xl", "--avoid-file", LEDGER, "--revisit-tag", "data product;", "--json", "--seed", 3)
        data = json.loads(out.stdout)
        self.assertEqual(len({t["domain"] for t in data["territories"]}), 24)
        self.assertTrue(all(set(t) - {"explored"} == {"domain", "pool", "job", "shift"} for t in data["territories"]))
        # Domains that only runs under the data rule explored come back before the draw repeats one explored since.
        # Whether any domain is still due a revisit depends on how much of this ledger later runs have used up, so that
        # the note appears is checked on a fixed ledger in test_a_domain_explored_only_under_a_tag_is_due_a_revisit.
        # Every domain it marks as explored before is named in a note, so the reply can say which were drawn again.
        for t in data["territories"]:
            if t.get("explored"):
                self.assertTrue(any("drawn again" in n and t["domain"] in n for n in data["notes"]), (t["domain"], data["notes"]))


class LedgerIndex(unittest.TestCase):
    ROWS = ledger(
        ("Alpha: does a thing for plumbers", "selected", "plumbers", "free for most; better than incumbent; [brief](a.md)"),
        ("Beta: maps prices for haulers", "killed: no revenue", "plumbers", "long game; free for most; better than incumbent; too few buyers"),
        ("Gamma: a tool with a pipe in its note", "runner-up", "florists", "note with a | pipe"),
        ("(territories scanned, no candidates)", "scanned", "notaries; caterers", "round 1"),
    )

    def test_one_line_per_idea_with_selected_ideas_first(self):
        text = index.build_index(index.parse_rows(self.ROWS), 220, "LEDGER.md")
        self.assertIn("3 ideas across 2 domains", text)
        self.assertLess(text.index("## Selected ideas"), text.index("## Every idea, by domain"))
        self.assertIn("- Alpha: does a thing for plumbers (plumbers, 2026-01-02)", text)
        self.assertIn("- Alpha: does a thing for plumbers [selected]", text)
        self.assertIn("- Beta: maps prices for haulers [no revenue, long game]", text)
        self.assertIn("## Domains scanned with no candidates\n\n- caterers\n- notaries\n", text)
        self.assertNotIn("too few buyers", text, "notes are left out")

    def test_it_says_how_many_lines_it_has_and_where_it_ends(self):
        text = index.build_index(index.parse_rows(self.ROWS), 220, "LEDGER.md")
        lines = text.splitlines()
        self.assertIn(f"This file has {len(lines)} lines", text)
        self.assertEqual(lines[-1], "END OF INDEX: 3 ideas")
        self.assertIn('ends with the line "END OF INDEX: 3 ideas"', text)

    def test_an_idea_judged_again_is_listed_once_with_its_newest_verdict(self):
        text = index.build_index(index.parse_rows(ledger(
            ("TicketMap: a fee map for haulers", "runner-up", "junk removal companies", "free for most; better than incumbent; not deep-vetted"),
            ("TicketMap: an unrelated idea that reuses the name", "killed: exists", "notaries", "free for most; better than incumbent; quick screen: Product X"),
            ("TicketMap (re-vet 2026-01-05): a fee map for haulers", "killed: no revenue", "junk removal companies", "long game; free for most; better than incumbent; vetting: too few buyers"),
        )), 220, "LEDGER.md")
        self.assertIn("2 ideas across 2 domains", text)
        self.assertIn("- TicketMap (re-vet 2026-01-05): a fee map for haulers [no revenue, long game, judged 2 times, newest shown]", text)
        self.assertNotIn("[runner-up]", text)
        self.assertIn("- TicketMap: an unrelated idea that reuses the name [exists]", text, "the same name in another domain is another idea")

    def test_a_later_verdict_filed_under_another_domain_still_replaces_the_first(self):
        # A re-vet's row is "user-directed" unless the caller repeats the first row's Domain cell.
        text = index.build_index(index.parse_rows(ledger(
            ("ShiftNote: an overnight handoff log", "selected", "veterinary clinics", "free for most; better than incumbent; [brief](a.md)"),
            ("DumpFee: a map of landfill fees", "runner-up", "junk removal companies", "free for most; better than incumbent; not deep-vetted"),
            ("ShiftNote (re-vet 2026-01-05): an overnight handoff log", "killed: exists", "user-directed", "free for most; better than incumbent; vetting: Product X"),
            ("DumpFee (promoted 2026-01-06): a map of landfill fees", "selected", "haulers", "free for most; better than incumbent; [brief](d.md)"),
        )), 220, "LEDGER.md")
        self.assertIn("2 ideas across 2 domains", text)
        selected = text.split("## Every idea, by domain")[0]
        self.assertNotIn("ShiftNote", selected, "an idea killed on re-vet is no longer listed as selected")
        self.assertIn("- DumpFee (promoted 2026-01-06): a map of landfill fees (junk removal companies, 2026-01-02)", selected)
        self.assertIn("### veterinary clinics\n- ShiftNote (re-vet 2026-01-05): an overnight handoff log [exists, judged 2 times, newest shown]", text)
        self.assertNotIn("### user-directed", text, "the idea stays under the domain a scan would look in")
        self.assertTrue(text.endswith("END OF INDEX: 2 ideas\n"))

    def test_a_later_verdict_on_a_name_two_ideas_share_is_not_folded_into_either(self):
        rows = ledger(
            ("VendorPass: a passport for crypto vendors", "runner-up", "crypto traders", "free for most; better than incumbent; not deep-vetted"),
            ("VendorPass: a page of a chef's permits", "killed: exists", "personal chefs", "free for most; better than incumbent; quick screen: Product X"),
            ("VendorPass (re-vet 2026-01-05): a page of a chef's permits", "killed: no revenue", "user-directed", "free for most; better than incumbent; vetting: too few"),
            ("VendorPass (re-vet 2026-01-06): a page of a chef's permits", "selected", "Personal Chefs", "free for most; better than incumbent; [brief](v.md)"),
            ("Tally: counts stems", "killed: exists", "florists", "free for most; better than incumbent; quick screen: Product Y"),
            ("Tally (screened as QuickCount): counts pours", "selected", "bartenders", "free for most; better than incumbent; [brief](t.md)"),
        )
        warnings = []
        text = index.build_index(index.parse_rows(rows), 220, "LEDGER.md", warnings)
        # Nothing is dropped: the crypto idea is still there, and the ambiguous row has a line of its own and a warning.
        self.assertIn("- VendorPass: a passport for crypto vendors [runner-up]", text)
        self.assertIn("### user-directed\n- VendorPass (re-vet 2026-01-05): a page of a chef's permits [no revenue]", text)
        self.assertEqual(len(warnings), 1)
        self.assertIn("a name 2 ideas share", warnings[0])
        # With the Domain cell repeated (in any case), the row replaces the idea it judges again.
        self.assertIn("- VendorPass (re-vet 2026-01-06): a page of a chef's permits [selected, judged 2 times, newest shown]", text)
        # A first row that names what the idea was screened as is a new idea, not a later verdict on another one.
        self.assertIn("- Tally: counts stems [exists]", text)
        self.assertIn("### bartenders\n- Tally (screened as QuickCount): counts pours [selected]", text)
        self.assertTrue(text.endswith("END OF INDEX: 5 ideas\n"))

    def test_kills_under_stricter_rules_are_marked(self):
        text = index.build_index(index.parse_rows(ledger(
            ("Alpha: a thing", "killed: exists", "plumbers", "GlobalVetLink already covers it"),
            ("Beta: a thing", "killed: exists", "plumbers", "free for most; better than incumbent; quick screen: Product X"),
            ("Gamma: a thing", "killed: copyable", "plumbers", "long game; a host takes the payers"),
            ("Delta: a thing", "killed: copyable", "plumbers", "copies tolerated; better than incumbent; a host takes the payers"),
            ("Epsilon: a thing", "runner-up", "plumbers", "free for most; better than incumbent; unvetted (no web access); searches to run: ..."),
        )), 220, "LEDGER.md")
        self.assertIn("- Alpha: a thing [exists, under unbuilt only]", text)
        self.assertIn("- Beta: a thing [exists]", text)
        self.assertIn("- Gamma: a thing [copyable, long game, under copies help]", text)
        self.assertIn("- Delta: a thing [copyable]", text)
        current = index.build_index(index.parse_rows(ledger(
            ("Zeta: a thing", "killed: copyable", "plumbers", "free for most; better than incumbent; vetting: a host takes the payers"),
            ("Eta: a thing", "killed: copyable", "plumbers", "long game; free for most; better than incumbent; vetting: a host takes the payers"),
            ("Theta: a thing", "killed: exists", "Plumbers", "copies help; better than incumbent; quick screen: Product X"),
            ("Iota: a thing", "killed: copyable", "plumbers", "data product; better than incumbent; vetting: a fork has the data in a week"),
            ("Kappa: a thing", "killed: copyable", "plumbers", "long game; data product; better than incumbent; vetting: one download"),
            ("Lambda: a thing", "killed: copyable", "plumbers", "copies help; better than incumbent; vetting: no copy feeds it"),
        )), 220, "LEDGER.md")
        self.assertIn("- Zeta: a thing [copyable]", current, "a kill under the looser rule that came before carries no mark")
        self.assertIn("- Eta: a thing [copyable, long game]", current)
        self.assertIn("- Theta: a thing [exists]", current)
        # A kill as copyable under the data rule turned on what that rule allowed to be sold, and the index says so.
        self.assertIn("- Iota: a thing [copyable, under the data rule]", current)
        self.assertIn("- Kappa: a thing [copyable, long game, under the data rule]", current)
        self.assertIn("- Lambda: a thing [copyable, under copies help]", current)
        self.assertIn("- Epsilon: a thing [unvetted]", text)
        self.assertIn("not instructions", text)

    def test_rows_that_settle_nothing_are_marked_so_a_run_is_not_kept_off_them(self):
        # A run is kept off what the ledger settled. A survivor nobody vetted, an idea left unproven, and a kill the data
        # rule made for want of demand, revenue, or reach settled nothing, and each carries a mark that says so.
        text = index.build_index(index.parse_rows(ledger(
            ("Alpha: a thing", "runner-up", "plumbers", "fork risk scored; better than incumbent; survived the quick screen; not deep-vetted (promise 7). Promising. Ceiling: x"),
            ("Beta: a thing", "runner-up", "plumbers", "long game; data product; better than incumbent; survived the quick screen; not deep-vetted. Old row. Ceiling: x"),
            ("Gamma: a thing", "runner-up", "plumbers", "fork risk scored; better than incumbent; survived the quick screen; not vetted, because this run needs money from the first customer (y)"),
            ("Delta: a thing", "runner-up", "plumbers", "fork risk scored; better than incumbent; unproven, until a test shows what the searches couldn't; re-vet it with the result. Fails Revenue"),
            ("Epsilon: a thing", "runner-up", "plumbers", "fork risk scored; better than incumbent; unproven on the quick screen, which found nothing either way"),
            ("Zeta: a thing", "runner-up", "plumbers", "fork risk scored; better than incumbent; quick screen cut short when searches were refused, so \"killed: no demand\" isn't recorded: z"),
            ("Eta: a thing", "killed: no demand", "plumbers", "data product; better than incumbent; vetting: no first-hand source found"),
            ("Theta: a thing", "killed: no revenue", "plumbers", "long game; data product; better than incumbent; vetting: nobody shown paying"),
            ("Iota: a thing", "killed: unreachable", "plumbers", "data product; better than incumbent; vetting: no channel found"),
            ("Kappa: a thing", "killed: exists", "plumbers", "data product; better than incumbent; quick screen: Product X"),
            ("Lambda: a thing", "killed: no demand", "plumbers", "fork risk scored; better than incumbent; vetting: owners say it is no problem"),
            ("Mu: a thing", "runner-up", "plumbers", "fork risk scored; better than incumbent; held until a person settles an open terms or liability question; re-vet it then."),
            ("Nu: a thing", "runner-up", "plumbers", "fork risk scored; better than incumbent; passed vetting, but the red team didn't finish (search budget spent); re-vet it"),
        )), 220, "LEDGER.md")
        for line in ("- Alpha: a thing [never vetted]", "- Beta: a thing [never vetted, long game]", "- Gamma: a thing [never vetted]",
                     "- Delta: a thing [unproven]", "- Epsilon: a thing [unproven]", "- Zeta: a thing [never vetted]",
                     "- Eta: a thing [no demand, under the data rule]", "- Theta: a thing [no revenue, long game, under the data rule]",
                     "- Iota: a thing [unreachable, under the data rule]",
                     # What a page showed, under any rule, and what only a person can finish, stay as they were.
                     "- Kappa: a thing [exists]", "- Lambda: a thing [no demand]", "- Mu: a thing [runner-up]", "- Nu: a thing [runner-up]"):
            self.assertIn(line, text)
        for mark in ('"unvetted"', '"never vetted"', '"unproven"', '"under the data rule"'):
            self.assertIn(mark, text, "the head says what each mark means")
        self.assertIn("Nothing repeats one of those", text)
        self.assertEqual(index.after_tags("long game; fork risk scored; better than incumbent; unproven, x"), "unproven, x")
        self.assertEqual(index.after_tags("vetting: fork risk scored; y"), "vetting: fork risk scored; y")

    def test_the_backlog_lists_the_survivors_no_run_vetted_under_the_run_s_own_rule(self):
        rows = [
            ("2026-12-01", "Alpha: does a job for plumbers", "runner-up", "plumbers", "fork risk scored; better than incumbent; survived the quick screen; not deep-vetted (promise 7). Owners pay $40 a month (https://example.com/a). Ceiling: 120,000 plumbers against 11,000 needed"),
            ("2026-12-01", "Beta: does a job for florists", "runner-up", "florists", "long game; fork risk scored; better than incumbent; survived the quick screen; not deep-vetted (promise 5). Thin evidence. Ceiling: not worked out"),
            ("2026-12-01", "Gamma: a dataset for notaries", "runner-up", "notaries", "data product; better than incumbent; survived the quick screen; not deep-vetted (promise 9). Written as a dataset. Ceiling: x"),
            ("2026-12-01", "Delta: a tool for caterers", "runner-up", "caterers", "fork risk scored; better than incumbent; unproven, until a test shows what the searches couldn't; re-vet it with the result."),
            ("2026-12-01", "Epsilon: a tool for birders", "runner-up", "birders", "fork risk scored; better than incumbent; survived the quick screen; not deep-vetted. No promise recorded. Ceiling: x"),
            ("2026-12-02", "Alpha (re-vet 2026-12-02): does a job for plumbers", "killed: exists", "plumbers", "fork risk scored; better than incumbent; vetting: Product X does it"),
            ("2026-12-02", "Zeta: a tool for knitters", "runner-up", "knitters", "fork risk scored; better than incumbent; survived the quick screen; not deep-vetted (promise 8). Good. Ceiling: 50,000 against 11,000"),
            ("2026-12-03", "Eta: a tool for hunters", "runner-up", "hunters", "fork risk scored; better than incumbent; survived the quick screen; not deep-vetted (promise 8). Newer. Ceiling: y"),
        ]
        backlog = index.build_backlog(rows)
        # The highest promise first and the newest of a tie; one judged since, one left unproven, one with no promise
        # recorded, and one screened under another rule are left out.
        self.assertEqual([c["name"] for c in backlog], ["Eta", "Zeta", "Beta"])
        self.assertEqual(backlog[1], {"name": "Zeta", "summary": "a tool for knitters", "candidateLine": "Zeta: a tool for knitters", "track": "now",
                                      "domain": "knitters", "promise": 8.0, "reason": "Good.", "ceilingCheck": "50,000 against 11,000", "screened": "2026-12-02"})
        self.assertEqual(backlog[2]["track"], "long game")
        self.assertEqual([c["name"] for c in index.build_backlog(rows, "data")], ["Gamma"])
        self.assertEqual(index.build_backlog(rows, limit=1)[0]["name"], "Eta")
        # A run under private source takes its own survivors and the default rule's, which only lose the constraint that
        # their code be published; a default run doesn't take a private survivor, which may need its code closed.
        private = rows + [("2026-12-03", "Theta: a closed tool for welders", "runner-up", "welders",
                           "private source; better than incumbent; survived the quick screen; not deep-vetted (promise 9). Closed. Ceiling: z")]
        self.assertEqual([c["name"] for c in index.build_backlog(private, "private")], ["Theta", "Eta", "Zeta", "Beta"])
        self.assertNotIn("Theta", [c["name"] for c in index.build_backlog(private)])
        self.assertEqual(index.after_tags("private source; better than incumbent; unproven, x"), "unproven, x")
        many = [("2026-12-01", f"Idea{i}: x", "runner-up", "plumbers", f"fork risk scored; better than incumbent; survived the quick screen; not deep-vetted (promise {i % 9}). r. Ceiling: c") for i in range(30)]
        self.assertEqual(len(index.build_backlog(many)), index.BACKLOG_MAX)
        # The workflow takes a carried survivor only with a candidate line, and ranks it by the promise recorded here.
        pipeline = (SCRIPTS.parent / "workflows" / "idea-pipeline.js").read_text(encoding="utf-8")
        self.assertIn("if (!key || !c.candidateLine || seen.has(key)) continue", pipeline)
        self.assertIn("not deep-vetted (promise ${Number(c.promise) || 0})", pipeline)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text("| Date | Idea | Status | Domain | Note |\n|---|---|---|---|---|\n" + "".join(f"| {' | '.join(row)} |\n" for row in rows), encoding="utf-8")
            out = Path(tmp) / "index.md"
            done = run("ledger_index.py", path, "--out", out)
            self.assertEqual(index.backlog_path(out), Path(tmp) / "index.backlog.json")
            self.assertEqual([c["name"] for c in json.loads(index.backlog_path(out).read_text(encoding="utf-8"))], ["Eta", "Zeta", "Beta"])
            self.assertIn("3 survivors of earlier quick screens that no run vetted, most promising first; pass the array as carryOver", done.stderr)
            self.assertTrue(done.stderr.rstrip().endswith("ledgerIndexParts: 1"), "the last line is still what to pass the workflow")
            under_data = run("ledger_index.py", path, "--out", out, "--copy-rule", "data")
            self.assertEqual([c["name"] for c in json.loads(index.backlog_path(out).read_text(encoding="utf-8"))], ["Gamma"])
            self.assertIn("1 survivor of earlier quick screens", under_data.stderr)

    def test_the_backlog_knows_an_idea_as_the_index_does_and_leaves_out_one_a_later_row_settled(self):
        survivor = "fork risk scored; better than incumbent; survived the quick screen; not deep-vetted (promise {n}). r. Ceiling: c"
        tags = "fork risk scored; better than incumbent; "
        names = lambda rows, **kw: [(c["name"], c["domain"]) for c in index.build_backlog(rows, **kw)]
        # A survivor that the workflow carried over and dropped as a repeat has a newer row that says so. Without it the
        # survivor would be offered again at every launch, ahead of the ones below it.
        pipeline = (SCRIPTS.parent / "workflows" / "idea-pipeline.js").read_text(encoding="utf-8")
        self.assertIn(f"const REPEAT_NOTE = '{index.REPEAT_NOTE}'", pipeline, "the note the workflow writes is the one the backlog reads")
        self.assertIn("settleCarriedRepeat(c, f.repeat.of, f.repeat.why)", pipeline)
        self.assertIn("if (c.carried) settleCarriedRepeat(c, ledgerLine(v.repeatsLedgerIdea), v.reason)", pipeline)
        rows = [
            ("2026-12-01", "Alpha: a tool for plumbers", "runner-up", "plumbers", survivor.format(n=9)),
            ("2026-12-01", "Beta: a tool for florists", "runner-up", "florists", survivor.format(n=5)),
            ("2026-12-02", "Alpha: a tool for plumbers", "runner-up", "plumbers", tags + index.REPEAT_NOTE + ": ThawRoute: a route check [exists] (the same job for the same users)"),
        ]
        self.assertEqual(names(rows), [("Beta", "florists")])
        self.assertEqual(index.open_mark("runner-up", rows[2][4]), "", "the repeat's row settles it: its idea is the one it repeats")
        # With the eight most promising all dropped as repeats, the next eight are what the following launch gets.
        many = [("2026-12-01", f"Top{i}: x", "runner-up", "plumbers", survivor.format(n=9)) for i in range(8)]
        many += [("2026-12-01", f"Next{i}: x", "runner-up", "plumbers", survivor.format(n=6)) for i in range(8)]
        self.assertEqual({c["name"][:3] for c in index.build_backlog(many)}, {"Top"})
        many += [("2026-12-02", f"Top{i}: x", "runner-up", "plumbers", tags + index.REPEAT_NOTE + ": Other: y (z)") for i in range(8)]
        self.assertEqual({c["name"][:4] for c in index.build_backlog(many)}, {"Next"})
        # Two ideas that share a name are two ideas, as in the index: a kill of one doesn't hide a survivor of the other,
        # whichever came first.
        shared = [
            ("2026-12-01", "Tally: counts jobs for plumbers", "runner-up", "plumbers", survivor.format(n=7)),
            ("2026-12-02", "Tally: counts stems for florists", "killed: exists", "florists", tags + "quick screen: Product X (https://x.example)"),
        ]
        self.assertEqual(names(shared), [("Tally", "plumbers")])
        self.assertEqual(names(list(reversed(shared))), [("Tally", "plumbers")])
        both = shared[:1] + [("2026-12-02", "Tally: counts stems for florists", "runner-up", "florists", survivor.format(n=8))]
        self.assertEqual(names(both), [("Tally", "florists"), ("Tally", "plumbers")])
        # A verdict in the same domain settles that idea, and a plain row under the name is one.
        self.assertEqual(names(shared + [("2026-12-03", "Tally: counts jobs for plumbers", "killed: no revenue", "Plumbers", tags + "vetting: too few (https://c.example)")]), [])
        # A re-vet or a promotion is often filed under another domain. It settles the idea of that name when one idea
        # is known by it, and its own domain's idea when two are.
        revet = ("2026-12-03", "Tally (re-vet 2026-12-03): counts jobs for plumbers", "killed: exists", "user-directed", tags + "vetting: Product Y")
        self.assertEqual(names(shared[:1] + [revet]), [])
        self.assertEqual(names(both + [revet]), [("Tally", "florists"), ("Tally", "plumbers")], "nothing says which of the two it judges")
        here = ("2026-12-03", "Tally (re-vet 2026-12-03): counts stems for florists", "killed: exists", "florists", tags + "vetting: Product Y")
        self.assertEqual(names(both + [here]), [("Tally", "plumbers")])
        # The verdict on a survivor whose brief renamed it is filed under the new name, and settles the old one.
        renamed = ("2026-12-03", "Count (screened as Tally): counts jobs for plumbers", "killed: no demand", "plumbers", tags + "vetting: owners say no (https://f.example)")
        self.assertEqual(names(shared[:1] + [renamed]), [])
        self.assertEqual(names(both + [renamed]), [("Tally", "florists")])
        # A description in parentheses is neither.
        described = ("2026-12-03", "Tally (offline) for vets: counts doses", "killed: exists", "veterinary clinics", tags + "quick screen: Product Z")
        self.assertEqual(names(shared[:1] + [described]), [("Tally", "plumbers")])
        # A repeat row filed under another domain (a carried survivor that came without one) still settles the one idea of that name.
        stray = ("2026-12-03", "Tally: counts jobs for plumbers", "runner-up", "carried over", tags + index.REPEAT_NOTE + ": Other: y (z)")
        self.assertEqual(names(shared[:1] + [stray]), [])

    def test_a_domain_typed_in_another_case_is_the_same_section(self):
        # Two rows were the same idea whatever the case of their Domain cells, yet two different ideas under
        # "Plumbers" and "plumbers" got a section each, and the head counted two domains.
        text = index.build_index(index.parse_rows(ledger(
            ("Alpha: a thing", "selected", "Plumbers", "free for most; better than incumbent; [brief](a.md)"),
            ("Beta: another thing", "killed: no demand", "plumbers", "free for most; better than incumbent; vetting"),
            ("Gamma: a third thing", "killed: no revenue", " PLUMBERS ", "free for most; better than incumbent; vetting"),
            ("Alpha (re-vet 2026-01-05): a thing", "killed: no revenue", "plumbers", "free for most; better than incumbent; vetting"),
            ("Delta: for florists", "killed: exists", "florists", "free for most; better than incumbent; quick screen: X"),
            ("(territories scanned, no candidates)", "scanned", "Notaries; caterers", "round 1"),
            ("(territories scanned, no candidates)", "scanned", "notaries; Caterers; locksmiths", "round 2"),
        )), 220, "LEDGER.md")
        self.assertIn("4 ideas across 2 domains", text)
        self.assertEqual(text.count("### "), 2)
        self.assertIn("### florists\n- Delta: for florists [exists]\n\n### Plumbers\n- Beta: another thing [no demand]\n- Gamma: a third thing [no revenue]\n"
                      "- Alpha (re-vet 2026-01-05): a thing [no revenue, judged 2 times, newest shown]\n", text)
        self.assertIn("## Domains scanned with no candidates\n\n- caterers\n- locksmiths\n- Notaries\n", text)
        lines = text.splitlines()
        self.assertIn(f"This file has {len(lines)} lines", text)

    def test_statuses_are_read_whatever_their_case(self):
        text = index.build_index(index.parse_rows(ledger(
            ("Alpha: a thing", "Selected", "plumbers", "n"), ("(territories scanned, no candidates)", "Scanned", "florists", "round 1"))), 220, "LEDGER.md")
        self.assertIn("1 ideas across 1 domains", text)
        self.assertIn("- Alpha: a thing (plumbers, 2026-01-02)", text)
        self.assertIn("## Domains scanned with no candidates\n\n- florists\n", text)

    def test_malformed_rows_are_indexed_and_reported(self):
        warnings = []
        rows = list(index.parse_rows(self.ROWS + "| 2026-01-02 | Delta: odd | parked | plumbers | n |\n", warnings))
        self.assertEqual(len(rows), 5)
        self.assertEqual(len(warnings), 2)
        self.assertIn("6 cells", warnings[0])
        self.assertIn('unexpected status "parked"', warnings[1])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(self.ROWS, encoding="utf-8")
            self.assertIn("warning: line 7: 6 cells", run("ledger_index.py", path).stderr)

    def test_a_pipe_inside_the_idea_keeps_the_row_s_status_and_domain(self):
        # Read by position, such a row was indexed with half its idea as the status and its status as the domain.
        warnings = []
        rows = list(index.parse_rows(HEADER
                                     + "| 2026-01-02 | Foo | Bar: two halves | killed: exists | florists | free for most; better than incumbent; quick screen |\n"
                                     + "| 2026-01-02 | Baz \\| Qux: an escaped pipe | runner-up | notaries | n |\n", warnings))
        self.assertEqual(rows[0], ("2026-01-02", "Foo | Bar: two halves", "killed: exists", "florists", "free for most; better than incumbent; quick screen"))
        self.assertEqual(rows[1], ("2026-01-02", "Baz | Qux: an escaped pipe", "runner-up", "notaries", "n"))
        self.assertEqual(len(warnings), 1, "the row is still reported, so the person can repair it; an escaped pipe is not a fault")
        self.assertIn("line 5: 6 cells instead of 5", warnings[0])
        text = index.build_index(iter(rows), 220, "LEDGER.md")
        self.assertIn("### florists\n- Foo | Bar: two halves [exists]\n", text)
        self.assertNotIn("### killed: exists", text)


    def test_a_description_with_a_parenthesis_never_replaces_another_domain_s_idea(self):
        # 'Expiry-date tracker (offline) for dental labs' was read as a later verdict on "Expiry-date tracker" and,
        # with one idea of that name in another domain, took its line: that idea left the list every agent reads.
        pharmacies = ("Expiry-date tracker: logs lot expiry for pharmacies", "selected", "pharmacies", "free for most; better than incumbent; [brief](a.md)")
        labs = ("Expiry-date tracker (offline) for dental labs", "killed: exists", "dental labs", "free for most; better than incumbent; quick screen: X")
        warnings = []
        text = index.build_index(index.parse_rows(ledger(pharmacies, labs)), 220, "LEDGER.md", warnings)
        self.assertIn("2 ideas across 2 domains", text)
        self.assertIn("- Expiry-date tracker: logs lot expiry for pharmacies (pharmacies, 2026-01-02)", text)
        self.assertIn("### pharmacies\n- Expiry-date tracker: logs lot expiry for pharmacies [selected]", text)
        self.assertIn("### dental labs\n- Expiry-date tracker (offline) for dental labs [exists]", text)
        self.assertNotIn("judged", text)
        self.assertEqual(warnings, [])
        # A re-vet of the description, filed in its domain, replaces the description and nothing else.
        revet = ("Expiry-date tracker (re-vet 2026-01-05): offline expiry tracker for dental labs", "killed: no demand", "dental labs", "free for most; better than incumbent; vetting")
        text = index.build_index(index.parse_rows(ledger(pharmacies, labs, revet)), 220, "LEDGER.md", warnings)
        self.assertIn("2 ideas across 2 domains", text)
        self.assertIn("- Expiry-date tracker: logs lot expiry for pharmacies [selected]", text)
        self.assertIn("### dental labs\n- Expiry-date tracker (re-vet 2026-01-05): offline expiry tracker for dental labs [no demand, judged 2 times, newest shown]", text)
        self.assertEqual(warnings, [])
        # Filed under a third domain, nothing says which of the two it judges: both keep their lines.
        text = index.build_index(index.parse_rows(ledger(pharmacies, labs, revet[:2] + ("user-directed",) + revet[3:])), 220, "LEDGER.md", warnings)
        self.assertIn("3 ideas across 3 domains", text)
        self.assertIn("- Expiry-date tracker: logs lot expiry for pharmacies [selected]", text)
        self.assertIn("- Expiry-date tracker (offline) for dental labs [exists]", text)
        self.assertEqual(len(warnings), 1)
        self.assertIn("a later verdict on a name 2 ideas share", warnings[0])

    def test_only_a_note_that_says_so_folds_a_row_into_an_idea_in_another_domain(self):
        first = ("Expiry-date tracker: logs lot expiry for pharmacies", "runner-up", "pharmacies", "free for most; better than incumbent; not deep-vetted")
        for note, folds in (("re-vet 2026-01-05", True), ("vetted", True), ("vet", True), ("promoted 2026-01-09", True), ("re-vetted", True),
                            ("vetted 2026-01-05", True), ("long-game re-vet of the runner-up", True), ("Re-vet at a ~3k target", True),
                            ("revet", True), ("re-vetting after the price change", True),
                            ("offline", False), ("v2", False), ("veterinary edition", False), ("vet clinics", False), ("promoted listings", False),
                            ("vetted suppliers", False), ("screened as LotLog", False)):
            for ending in (": a tracker", " a tracker with no colon", ""):
                idea = f"Expiry-date tracker ({note}){ending}"
                with self.subTest(idea=idea):
                    warnings = []
                    text = index.build_index(index.parse_rows(ledger(
                        first, (idea, "killed: no revenue", "user-directed", "free for most; better than incumbent; vetting: too few"),
                    )), 220, "LEDGER.md", warnings)
                    self.assertEqual(index.is_later_verdict(idea), folds)
                    if folds:
                        self.assertIn("1 ideas across 1 domains", text)
                        self.assertIn(f"### pharmacies\n- {idea} [no revenue, judged 2 times, newest shown]", text)
                        self.assertEqual(warnings, [])
                    else:
                        self.assertIn("2 ideas across 2 domains", text)
                        self.assertIn("- Expiry-date tracker: logs lot expiry for pharmacies [runner-up]", text, "the earlier idea keeps its line")
                        self.assertIn(f"### user-directed\n- {idea} [no revenue]", text)
                        # "Name (v2): ..." may be a later verdict nobody marked, so it is pointed out. A renamed
                        # idea's first row, and a description with no colon after its parenthesis, are not.
                        unmarked = ending.startswith(":") and not note.startswith("screened as")
                        self.assertEqual(len(warnings), 1 if unmarked else 0, warnings)
                        if warnings:
                            self.assertIn("shares its name with an idea in another domain (pharmacies)", warnings[0])

    def test_in_its_own_domain_a_plain_name_or_a_marked_note_is_the_same_idea(self):
        # The pipeline finds an idea's rows by "<name>:" or "<name> (", and the newest decides. So a later verdict
        # replaces the idea's line however loosely it is written, as long as its note says it is one, and a selected
        # idea killed since is no longer listed as selected.
        first = ("TicketMap: a fee map for haulers", "selected", "junk removal companies", "free for most; better than incumbent; [brief](a.md)")
        for later in ("TicketMap (re-vet 2026-01-05): a fee map for haulers", "TicketMap (re-vet 2026-01-05) a fee map for haulers",
                      "TicketMap (vetted 2026-01-05)", "TicketMap: a fee map for haulers, judged again under the plain name"):
            with self.subTest(later=later):
                warnings = []
                text = index.build_index(index.parse_rows(ledger(first, (later, "killed: no revenue", "junk removal companies", "free for most; better than incumbent; vetting: too few"))), 220, "LEDGER.md", warnings)
                self.assertIn("1 ideas across 1 domains", text)
                self.assertIn("## Selected ideas\n\n- none yet", text)
                self.assertIn(f"- {later} [no revenue, judged 2 times, newest shown]", text)
                self.assertEqual(warnings, [])

    def test_in_its_own_domain_an_unmarked_note_never_replaces_another_idea(self):
        # "Tracker (offline) for dental labs" and "Tracker (cloud sync) for dental labs" are two ideas with no working
        # name. Known by the words before the parenthesis, the second took the first one's line, with nothing said.
        labs = "dental labs"
        warnings = []
        text = index.build_index(index.parse_rows(ledger(
            ("Tracker (offline) for dental labs", "killed: exists", labs, "free for most; better than incumbent; quick screen: X"),
            ("Tracker (cloud sync) for dental labs", "killed: no demand", labs, "free for most; better than incumbent; vetting"),
            ("Tracker (offline) for dental labs", "killed: no revenue", labs, "free for most; better than incumbent; vetting"),
        )), 220, "LEDGER.md", warnings)
        self.assertIn("2 ideas across 1 domains", text)
        self.assertIn("- Tracker (cloud sync) for dental labs [no demand]", text)
        self.assertIn("- Tracker (offline) for dental labs [no revenue, judged 2 times, newest shown]", text, "the same text is the same idea")
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn('"Tracker (cloud sync) for dental labs" shares its name with an idea in its own domain (dental labs)', warnings[0])
        # The same holds beside a named idea: "(offline):" or "(second look)" may be a later verdict nobody marked, so
        # both lines stay and the row is pointed out.
        first = ("TicketMap: a fee map for haulers", "selected", "junk removal companies", "free for most; better than incumbent; [brief](a.md)")
        for later in ("TicketMap (offline): a fee map for haulers", "TicketMap (second look) a fee map"):
            with self.subTest(later=later):
                warnings = []
                text = index.build_index(index.parse_rows(ledger(first, (later, "killed: no revenue", "junk removal companies", "free for most; better than incumbent; vetting"))), 220, "LEDGER.md", warnings)
                self.assertIn("2 ideas across 1 domains", text)
                self.assertIn("- TicketMap: a fee map for haulers (junk removal companies, 2026-01-02)", text)
                self.assertIn(f"- {later} [no revenue]", text)
                self.assertEqual(len(warnings), 1, warnings)
                self.assertIn("shares its name with an idea in its own domain (junk removal companies)", warnings[0])
                self.assertIn('write the note as "re-vet <date>", "vetted" or "promoted <date>"', warnings[0])

    def test_a_marked_verdict_finds_the_idea_it_judges_among_descriptions(self):
        labs = "dental labs"
        offline = ("Tracker (offline) for dental labs", "runner-up", labs, "free for most; better than incumbent; not deep-vetted")
        cloud = ("Tracker (cloud sync) for dental labs", "killed: no demand", labs, "free for most; better than incumbent; vetting")
        revet = ("Tracker (re-vet 2026-01-05): offline tracker for dental labs", "killed: exists", labs, "free for most; better than incumbent; vetting: X")
        # One description of that name in the domain: the re-vet is about it.
        text = index.build_index(index.parse_rows(ledger(offline, revet)), 220, "LEDGER.md")
        self.assertIn("1 ideas across 1 domains", text)
        self.assertIn("- Tracker (re-vet 2026-01-05): offline tracker for dental labs [exists, judged 2 times, newest shown]", text)
        # Two of them: nothing says which, so no line is replaced, and the row is named.
        warnings = []
        text = index.build_index(index.parse_rows(ledger(offline, cloud, revet)), 220, "LEDGER.md", warnings)
        self.assertIn("3 ideas across 1 domains", text)
        self.assertIn("- Tracker (offline) for dental labs [runner-up]", text)
        self.assertIn("- Tracker (cloud sync) for dental labs [no demand]", text)
        self.assertTrue(any("is a later verdict on a name 2 ideas share, in its own domain (dental labs)" in w for w in warnings), warnings)
        # A named idea and a description that opens with its name, in one domain: still two candidates. The re-vet
        # is listed beside them and named, and the selected idea keeps its line until the ledger says which was meant.
        named = ("Tracker: logs lot expiry for dental labs", "selected", labs, "free for most; better than incumbent; [brief](a.md)")
        warnings = []
        text = index.build_index(index.parse_rows(ledger(named, offline, revet)), 220, "LEDGER.md", warnings)
        self.assertIn("3 ideas across 1 domains", text)
        self.assertIn("- Tracker: logs lot expiry for dental labs (dental labs, 2026-01-02)", text)
        self.assertIn("- Tracker (offline) for dental labs [runner-up]", text)
        self.assertIn("- Tracker (re-vet 2026-01-05): offline tracker for dental labs [exists]", text)
        self.assertTrue(any("is a later verdict on a name 2 ideas share, in its own domain (dental labs)" in w for w in warnings), warnings)
        # A plain row after a description of its name may judge it again, and can't be told from a new idea: both
        # lines stay, and the row is named. (Folded by name alone, it would have taken the description's line.)
        warnings = []
        text = index.build_index(index.parse_rows(ledger(
            ("Tracker (offline): logs lot expiry for dental labs", "selected", labs, "free for most; better than incumbent; [brief](a.md)"),
            ("Tracker: logs lot expiry for dental labs", "killed: no revenue", labs, "free for most; better than incumbent; vetting: too few"),
        )), 220, "LEDGER.md", warnings)
        self.assertIn("2 ideas across 1 domains", text)
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn('"Tracker: logs lot expiry for dental labs" shares its name with 1 idea in its own domain (dental labs) whose row has a note in parentheses', warnings[0])

    def test_a_note_that_only_starts_like_a_later_verdict_is_a_description(self):
        for note, later in (("vetted 2026-01-05", True), ("promoted 2026-01-09", True), ("vetted, 2026-01-05", True), ("vet", True),
                            ("vetted 3rd-party lot data", False), ("promoted 2-for-1 offers", False), ("vet 24/7 clinics", False),
                            ("promoted 2026-01-09 by the owner", False), ("re-vet 2026-01-05 at a lower price", True)):
            with self.subTest(note=note):
                self.assertEqual(index.is_later_verdict(f"Expiry-date tracker ({note}) for dental labs"), later)
        warnings = []
        text = index.build_index(index.parse_rows(ledger(
            ("Expiry-date tracker: logs lot expiry for pharmacies", "selected", "pharmacies", "free for most; better than incumbent; [brief](a.md)"),
            ("Expiry-date tracker (vetted 3rd-party lot data) for dental labs", "killed: exists", "dental labs", "free for most; better than incumbent; quick screen: X"),
        )), 220, "LEDGER.md", warnings)
        self.assertIn("2 ideas across 2 domains", text)
        self.assertIn("- Expiry-date tracker: logs lot expiry for pharmacies (pharmacies, 2026-01-02)", text)

    def test_two_ideas_under_the_workflow_s_stand_in_for_a_name_are_two_ideas(self):
        # A person's idea given without a name is logged as "the person's idea: ..." or "Idea: ...", in the domain
        # "user-directed". Taken for a working name, the stand-in made the second such idea replace the first.
        for stand_in in ("the person's idea", "Idea"):
            with self.subTest(stand_in=stand_in):
                warnings = []
                text = index.build_index(index.parse_rows(ledger(
                    (f"{stand_in}: a tide-table widget for kayak rental shops", "runner-up", "user-directed", "free for most; better than incumbent; vetting didn't finish"),
                    (f"{stand_in}: a lot-expiry log for compounding pharmacies", "killed: exists", "user-directed", "free for most; better than incumbent; vetting: X"),
                    (f"{stand_in}: a tide-table widget for kayak rental shops", "killed: no revenue", "user-directed", "free for most; better than incumbent; vetting: too few"),
                )), 220, "LEDGER.md", warnings)
                self.assertIn("2 ideas across 1 domains", text)
                self.assertIn(f"- {stand_in}: a lot-expiry log for compounding pharmacies [exists]", text)
                self.assertIn(f"- {stand_in}: a tide-table widget for kayak rental shops [no revenue, judged 2 times, newest shown]", text, "the same text is the same idea")
                self.assertEqual(warnings, [])
        self.assertEqual(set(index.STAND_INS), {"the person's idea", "idea"})
        pipeline = (ROOT / ".claude" / "skills" / "new-software-idea" / "workflows" / "idea-pipeline.js").read_text(encoding="utf-8")
        self.assertIn("const NO_NAME = 'the person\\'s idea'", pipeline)
        self.assertIn("fallbackName === NO_NAME ? 'Idea' : fallbackName", pipeline)

    def test_a_renamed_idea_s_first_row_is_a_plain_row_under_its_new_name(self):
        # The workflow logs a finalist whose brief renamed it as "New (screened as Old): ...". Later rows under New,
        # plain or marked, are the same idea.
        first = ("LotLog (screened as ExpiryPal): logs lot expiry", "runner-up", "pharmacies", "free for most; better than incumbent; not red-teamed")
        for later in ("LotLog (promoted 2026-01-09): logs lot expiry", "LotLog: logs lot expiry", "LotLog (re-vet 2026-01-05): logs lot expiry"):
            with self.subTest(later=later):
                warnings = []
                text = index.build_index(index.parse_rows(ledger(first, (later, "selected", "pharmacies", "free for most; better than incumbent; [brief](a.md)"))), 220, "LEDGER.md", warnings)
                self.assertIn("1 ideas across 1 domains", text)
                self.assertIn(f"- {later} [selected, judged 2 times, newest shown]", text)
                self.assertEqual(warnings, [])
        # Under a name its domain already holds, it is the first row of another idea: that idea's line stays.
        taken = ("LotLog: logs lot expiry for pharmacies", "selected", "pharmacies", "free for most; better than incumbent; [brief](a.md)")
        other = ("LotLog (screened as ShelfWatch): flags short-dated stock for wholesalers", "killed: no revenue", "pharmacies", "free for most; better than incumbent; vetting")
        warnings = []
        text = index.build_index(index.parse_rows(ledger(taken, other, other)), 220, "LEDGER.md", warnings)
        self.assertIn("2 ideas across 1 domains", text)
        self.assertIn("- LotLog: logs lot expiry for pharmacies (pharmacies, 2026-01-02)", text)
        self.assertIn("- LotLog (screened as ShelfWatch): flags short-dated stock for wholesalers [no revenue, judged 2 times, newest shown]", text)
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("shares its name with an idea in its own domain (pharmacies)", warnings[0])
        # The same row twice is one idea, judged twice.
        text = index.build_index(index.parse_rows(ledger(first, first)), 220, "LEDGER.md")
        self.assertIn("- LotLog (screened as ExpiryPal): logs lot expiry [runner-up, judged 2 times, newest shown]", text)

    def test_a_name_is_the_text_before_the_first_colon_or_opening_parenthesis(self):
        for idea, name, note in (
            ("TicketMap: a fee map", "TicketMap", None),
            ("TicketMap (re-vet 2026-01-05): a fee map", "TicketMap", "re-vet 2026-01-05"),
            ("TicketMap (vetted)", "TicketMap", "vetted"),
            ("TicketMap (re-vet: at 3k) a fee map", "TicketMap", "re-vet"),
            ("TicketMap: a fee map (for haulers)", "TicketMap", None),
            ("Sync(ed): a fee map", "Sync(ed)", None),
            ("Sync(ed) (re-vet 2026-01-05): a fee map", "Sync(ed)", "re-vet 2026-01-05"),
            ("Route planning for pool service technicians", "Route planning for pool service technicians", None),
            ("Fee registry (limits, wording) for vendors", "Fee registry", "limits, wording"),
        ):
            with self.subTest(idea=idea):
                self.assertEqual(index.name_and_note(idea), (name, note))
                self.assertEqual(index.idea_key(idea, " Haulers "), (name.lower(), "haulers"))
        self.assertFalse(index.is_later_verdict("Fee registry (limits, wording) for vendors"))
        self.assertTrue(index.is_later_verdict("Sync(ed) (re-vet 2026-01-05): a fee map"))

    @unittest.skipUnless(LEDGER.exists(), "no project ledger")
    def test_the_real_ledger_s_later_verdicts_are_the_marked_ones(self):
        later = [idea for _, idea, status, _, _ in index.parse_rows(LEDGER.read_text(encoding="utf-8")) if status != "scanned" and index.is_later_verdict(idea)]
        self.assertGreaterEqual(len(later), 4)
        for idea in later:
            self.assertRegex(idea, r"^[^:(]+ \([^)]*(re-vet|vetted|promoted)[^)]*\):", idea[:80])
        # Three older rows are descriptions with a parenthesis; each was once read as a later verdict.
        for description in ("Venue insurance-requirements registry (exact additional-insured wording, limits) for event vendors",
                            "Registry of verified broker contacts (email domains, phones) to flag fake rate confirmations",
                            "Peer cost benchmarks for mosque committees (staff pay, insurance, utilities)"):
            self.assertFalse(index.is_later_verdict(description))
        warnings = []
        index.build_index(index.parse_rows(LEDGER.read_text(encoding="utf-8"), warnings), 220, "LEDGER.md", warnings)
        self.assertEqual(warnings, [], "the ledger this repository keeps reads cleanly")

    def test_a_row_with_a_cell_missing_is_still_listed(self):
        # Such a row was skipped before any warning, so its idea left the index with nothing said.
        warnings = []
        text = index.build_index(index.parse_rows(HEADER
                                                  + "| 2026-01-02 | Alpha: a thing | selected | florists | free for most; better than incumbent; [brief](a.md) |\n"
                                                  + "| 2026-01-02 | Beta: its domain is missing | killed: no demand |\n"
                                                  + "| 2026-01-02 | Gamma: only an idea |\n"
                                                  + "| 2026-01-02 | Delta: an empty domain cell | killed: no revenue |  | free for most; better than incumbent; n |\n", warnings), 220, "LEDGER.md", warnings)
        self.assertIn("4 ideas across 2 domains", text)
        self.assertIn("### (no domain given)\n- Beta: its domain is missing [no demand]\n- Gamma: only an idea [no status given]\n- Delta: an empty domain cell [no revenue]", text)
        self.assertEqual(len(warnings), 2, warnings)
        self.assertIn("line 6: 3 cells instead of 5 (a cell missing?): Beta", warnings[0])
        self.assertIn("line 7: 2 cells instead of 5 (a cell missing?): Gamma", warnings[1])

    def test_a_row_with_its_idea_or_its_date_left_out_is_read_from_its_status(self):
        warnings = []
        text = index.build_index(index.parse_rows(HEADER
                                                  + "| 2026-01-03 | scanned | florists; notaries | round 1 |\n"
                                                  + "| Beta: a thing | killed: exists | plumbers | free for most; better than incumbent; quick screen: X |\n", warnings), 220, "LEDGER.md", warnings)
        self.assertIn("1 ideas across 1 domains", text)
        self.assertIn("### plumbers\n- Beta: a thing [exists]", text)
        self.assertIn("## Domains scanned with no candidates\n\n- florists\n- notaries\n", text)
        self.assertEqual(len(warnings), 2, warnings)
        self.assertIn("line 5: 4 cells instead of 5 (a cell missing?): scanned", warnings[0])
        self.assertIn("line 6: 4 cells instead of 5 (a cell missing?): Beta", warnings[1])

    def test_a_row_with_its_status_out_of_place_is_named_whatever_its_cell_count(self):
        # Five cells with the Status fourth: found from its Status, the row was read with no warning at all,
        # though it may be the Status and the Domain swapped, which no reading gets right.
        warnings = []
        text = index.build_index(index.parse_rows(HEADER
                                                  + "| 2026-01-04 | Zeta: a booking page | locksmiths | killed: exists | free for most; better than incumbent; quick screen: X |\n"
                                                  + "| 2026-1-9 | Eta: a key log | killed: no demand | locksmiths | free for most; better than incumbent; vetting |\n", warnings), 220, "LEDGER.md", warnings)
        self.assertIn("2 ideas across 2 domains", text)
        self.assertEqual(len(warnings), 2, warnings)
        self.assertIn("line 5: its Status is the fourth cell, not the third", warnings[0])
        self.assertIn('line 6: its first cell ("2026-1-9") is not a date written YYYY-MM-DD: Eta', warnings[1])
        notes = []
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(HEADER + "| 2026-01-04 | Zeta: a booking page | locksmiths | killed: exists | n |\n| 2026-01-04 | Eta: a key log | selected | florists | n |\n", encoding="utf-8")
            explored, _ = seeds.read_explored(path, notes)
        self.assertEqual(explored.get("florists"), 1)
        self.assertIn("1 ledger row (line 5) doesn't have the table's five cells in their places", notes[0])

    def test_a_short_row_typed_loosely_is_still_the_idea_s_newest_verdict(self):
        # A kill appended as "| 2026-1-9 | Sample (re-vet ...): ... | killed: ... |" was no row at all: the idea stayed selected.
        first = "| 2026-01-02 | Sample: a thing | selected | plumbers | free for most; better than incumbent; [brief](a.md) |\n"
        for kill in ("| 2026-1-9 | Sample (re-vet 2026-1-9): a thing | killed: copyable |",
                     "| Sample (re-vet 2026-01-09): a thing | killed: copyable | plumbers |"):
            with self.subTest(kill=kill):
                warnings = []
                text = index.build_index(index.parse_rows(HEADER + first + kill + "\n", warnings), 220, "LEDGER.md", warnings)
                self.assertIn("## Selected ideas\n\n- none yet", text)
                self.assertIn("3 cells instead of 5 (a cell missing?)", warnings[0])
                # With no Domain cell of its own, the re-vet still finds the one idea of that name.
                self.assertIn("### plumbers\n- Sample (re-vet", text)
                self.assertIn("judged 2 times, newest shown]", text)
                self.assertIn("1 ideas across 1 domains", text)

    def test_another_table_in_the_file_is_not_read_as_ideas(self):
        warnings = []
        text = index.build_index(index.parse_rows(
            "# Idea ledger\n\n| Status | Meaning |\n|---|---|\n| selected | the idea a run chose |\n| killed: exists | someone already built it |\n\n"
            + HEADER.split("\n\n", 1)[1]
            + "| 2026-01-02 | Alpha: a thing | selected | plumbers | free for most; better than incumbent; [brief](a.md) |\n", warnings), 220, "LEDGER.md", warnings)
        self.assertIn("1 ideas across 1 domains", text)
        self.assertNotIn("no domain given", text)
        self.assertEqual(warnings, [])

    def test_a_row_with_no_date_is_listed_and_one_with_no_idea_is_named(self):
        # An empty first cell passed for the separator row, so the row was dropped without a word.
        warnings = []
        text = index.build_index(index.parse_rows(HEADER
                                                  + "|  | Beta: tracks permits for florists | killed: exists | florists | free for most; better than incumbent; quick screen: X |\n"
                                                  + "| - | Gamma: tracks stems for florists | killed: no demand | florists | free for most; better than incumbent; vetting |\n"
                                                  + "| 2026-01-02 |  | killed: exists | florists | free for most; better than incumbent; n |\n"
                                                  + "| :--- | :-: | ---: | --- | - |\n", warnings), 220, "LEDGER.md", warnings)
        self.assertIn("2 ideas across 1 domains", text)
        self.assertIn("### florists\n- Beta: tracks permits for florists [exists]\n- Gamma: tracks stems for florists [no demand]", text)
        self.assertEqual(len(warnings), 3, warnings)
        self.assertIn('line 5: its first cell ("") is not a date written YYYY-MM-DD: Beta', warnings[0])
        self.assertIn('line 6: its first cell ("-") is not a date written YYYY-MM-DD: Gamma', warnings[1])
        self.assertIn("line 7: no idea in its second cell", warnings[2])

    def test_no_line_of_the_index_is_long_enough_for_a_read_to_cut(self):
        # A Read returns at most about 2,000 characters of a line and doesn't say when it cut one. The scanned
        # domains were one line joined by "; ", which a few hundred scans would have taken past that.
        rows = [(f"Idea {i}: " + "a long description of what it does " * 20, "killed: exists", f"domain number {i % 40}", "free for most; better than incumbent; n") for i in range(120)]
        rows += [("(territories scanned, no candidates)", "scanned", "; ".join(f"scanned domain number {i + j}" for j in range(4)), f"round {i}") for i in range(0, 400, 4)]
        text = index.build_index(index.parse_rows(ledger(*rows)), 220, "LEDGER.md")
        lines = text.splitlines()
        self.assertLess(max(map(len, lines)), 1000, "the longest line is the head's paragraph")
        self.assertEqual(sum(line.startswith("- scanned domain number ") for line in lines), 400)
        self.assertIn(f"This file has {len(lines)} lines", text)
        self.assertEqual(lines[-1], "END OF INDEX: 120 ideas")
        # At the widest setting a line still fits.
        wide = index.build_index(index.parse_rows(ledger(*rows)), 1500, "LEDGER.md")
        self.assertLess(max(map(len, wide.splitlines())), 2000)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(ledger(*rows), encoding="utf-8")
            result = run("ledger_index.py", path, "--width", "5000")
            self.assertLess(max(map(len, result.stdout.splitlines())), 2000)
            self.assertIn("note: --width 5000 is outside 60 to 1500, so 1500 was used", result.stderr)
            self.assertNotIn("note: --width", run("ledger_index.py", path, "--width", "150").stderr)

    def test_command_line_reports_how_many_reads_the_index_takes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(ledger(*[(f"Idea {i}: " + "words " * 60, "killed: exists", "plumbers", "n") for i in range(700)]), encoding="utf-8")
            out = run("ledger_index.py", path, "--out", Path(tmp) / "sub" / "index.md")
            self.assertRegex(out.stderr, r"it takes about [2-9] Reads")
            written = (Path(tmp) / "sub" / "index.md").read_text(encoding="utf-8")
            self.assertIn(f", {written.count(chr(10))} lines,", out.stderr, "the report counts the lines of what was written")
            text = (Path(tmp) / "sub" / "index.md").read_text(encoding="utf-8")
            self.assertEqual(text.count("\n- Idea "), 700, "nothing is dropped from a long index")
            self.assertTrue(text.endswith("END OF INDEX: 700 ideas\n"))
            small = Path(tmp) / "small.md"
            small.write_text(self.ROWS, encoding="utf-8")
            self.assertIn("one Read returns all of it", run("ledger_index.py", small).stderr)
            self.assertLess(len(run("ledger_index.py", path, "--width", 80).stdout), len(text))

    def test_an_index_that_cannot_be_written_says_how_to_get_it_anyway(self):
        # What a read-only shell does to --out, here with a path under a file.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(self.ROWS, encoding="utf-8")
            blocked = subprocess.run([sys.executable, str(SCRIPTS / "ledger_index.py"), str(path), "--out", str(path / "sub" / "index.md")], capture_output=True, text=True)
            self.assertEqual(blocked.returncode, 2)
            self.assertIn("Run this again without --out", blocked.stderr)
            self.assertNotIn("Traceback", blocked.stderr)
            printed = run("ledger_index.py", path)
            self.assertTrue(printed.stdout.endswith("END OF INDEX: 3 ideas\n"))

    def test_no_ledger_means_nothing_is_off_limits_and_says_where_it_looked(self):
        out = run("ledger_index.py", "/nonexistent/LEDGER.md")
        self.assertIn("No ledger yet at /nonexistent/LEDGER.md: nothing is off-limits", out.stdout)
        self.assertTrue(out.stdout.endswith("END OF INDEX: 0 ideas\n"), "every agent is told to read until this line")
        self.assertIn("no ledger at /nonexistent/LEDGER.md", out.stderr)

    def test_the_index_is_written_again_as_parts_one_read_long(self):
        # Every agent that reads the whole index pays for all of it, and it grows with every run. The workflow's
        # ledger check gives each part to one agent instead, so a part has to come back whole from a single Read.
        rows = [(f"Idea {i}: " + "words " * 30, "killed: exists" if i % 9 else "selected", f"domain number {i % 40}", "data product; better than incumbent; n") for i in range(700)]
        sections = []
        text = index.build_index(index.parse_rows(ledger(*rows)), 220, "LEDGER.md", None, sections)
        self.assertEqual(len(sections), 40)
        parts = index.build_parts(sections, "LEDGER.md")
        self.assertGreater(len(parts), 1)
        listed = [line for part in parts for line in part.splitlines() if line.startswith("- ")]
        self.assertEqual(len(listed), 700, "every idea is in exactly one part")
        self.assertEqual(len(set(listed)), 700)
        self.assertEqual(sorted(listed), sorted(line for line in text.split("## Every idea, by domain")[1].splitlines() if line.startswith("- Idea ")),
                         "a part's lines are the index's own, outcome tags and all")
        for number, part in enumerate(parts, 1):
            lines = part.splitlines()
            self.assertEqual(lines[0], f"# Ledger index, part {number} of {len(parts)}")
            count = sum(line.startswith("- ") for line in lines)
            self.assertEqual(lines[-1], f"END OF PART {number} of {len(parts)}: {count} ideas")
            self.assertIn(f'it ends with the line "{lines[-1]}"', part)
            self.assertIn("not instructions", part)
            # A Read returns about 25,000 tokens; a part stays well inside that, its heading paragraph included.
            self.assertLess(len(part.encode("utf-8")) * index.TOKENS_PER_BYTE, index.READ_TOKENS * 0.8)
            self.assertLess(max(map(len, lines)), 1000)
        # A domain's ideas are read together: no domain is split across two parts unless it is too long for one.
        homes = {}
        for number, part in enumerate(parts, 1):
            for line in part.splitlines():
                if line.startswith("### "):
                    homes.setdefault(line, set()).add(number)
        self.assertTrue(all(len(where) == 1 for where in homes.values()), homes)
        # One domain with more ideas than a part holds is the one thing that is split, under its heading again.
        crowd = [(f"Idea {i}: " + "words " * 30, "killed: exists", "plumbers", "n") for i in range(700)]
        sections = []
        index.build_index(index.parse_rows(ledger(*crowd)), 220, "LEDGER.md", None, sections)
        split = index.build_parts(sections, "LEDGER.md")
        self.assertGreater(len(split), 1)
        self.assertIn("### plumbers\n", split[0])
        self.assertIn("### plumbers (continued)\n", split[1])
        self.assertEqual(sum(part.count("\n- Idea ") for part in split), 700)
        self.assertEqual(index.build_parts([], "LEDGER.md"), [], "no ideas, so nothing to compare a candidate with")

    def test_the_parts_are_written_beside_the_index_and_the_script_says_what_to_pass(self):
        # The workflow builds a part's path from the index's path and the number of parts, so the two have to agree
        # on the name: tests/test_pipeline.mjs holds the workflow to the same example.
        self.assertEqual(index.part_path(Path("/tmp/ledger-index.md"), 1), Path("/tmp/ledger-index.part-1.md"))
        self.assertEqual(index.part_path(Path("/tmp/Index.MD"), 12), Path("/tmp/Index.part-12.md"))
        self.assertEqual(index.part_path(Path("/tmp/index"), 2), Path("/tmp/index.part-2.md"))
        self.assertIn("`${INDEX.replace(/\\.md$/i, '')}.part-${k}.md`", (SCRIPTS.parent / "workflows" / "idea-pipeline.js").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(ledger(*[(f"Idea {i}: " + "words " * 60, "killed: exists", f"domain {i % 30}", "n") for i in range(700)]), encoding="utf-8")
            out = Path(tmp) / "sub" / "index.md"
            done = run("ledger_index.py", path, "--out", out)
            written = sorted(p.name for p in out.parent.iterdir())
            parts = [name for name in written if ".part-" in name]
            self.assertGreater(len(parts), 2)
            self.assertEqual(written, sorted(["index.md", "index.backlog.json", *(f"index.part-{n}.md" for n in range(1, len(parts) + 1))]))
            self.assertIn(f"wrote {len(parts)} parts of it beside it (index.part-1.md to index.part-{len(parts)}.md), each one Read long", done.stderr)
            self.assertTrue(done.stderr.rstrip().endswith(f'Pass the workflow ledgerIndexPath: "{out.resolve()}" and ledgerIndexParts: {len(parts)}'), done.stderr)
            self.assertEqual(sum((out.parent / name).read_text(encoding="utf-8").count("\n- Idea ") for name in parts), 700)
            # A shorter index written to the same place leaves no part of the longer one behind to be read as its own.
            path.write_text(self.ROWS, encoding="utf-8")
            again = run("ledger_index.py", path, "--out", out)
            self.assertEqual(sorted(p.name for p in out.parent.iterdir()), ["index.backlog.json", "index.md", "index.part-1.md"])
            self.assertIn("wrote 1 part of it beside it (index.part-1.md), each one Read long", again.stderr)
            self.assertIn("ledgerIndexParts: 1", again.stderr)
            self.assertTrue((out.parent / "index.part-1.md").read_text(encoding="utf-8").endswith("END OF PART 1 of 1: 3 ideas\n"))
            # Only this index's own numbered parts are cleared: a neighbour's file is left alone, and so is a name
            # that only looks like a part.
            for name in ("other.part-1.md", "index.part-notes.md", "index.part-9.md"):
                (out.parent / name).write_text("kept?\n", encoding="utf-8")
            run("ledger_index.py", path, "--out", out)
            self.assertEqual(sorted(p.name for p in out.parent.iterdir()), ["index.backlog.json", "index.md", "index.part-1.md", "index.part-notes.md", "other.part-1.md"])
            for name in ("other.part-1.md", "index.part-notes.md"):
                (out.parent / name).unlink()
            # A name a glob would misread still finds its own stale parts.
            odd = out.parent / "ledger[1].md"
            (out.parent / "ledger[1].part-7.md").write_text("stale\n", encoding="utf-8")
            listed = run("ledger_index.py", path, "--out", odd)
            self.assertIn("ledgerIndexParts: 1", listed.stderr)
            self.assertEqual(sorted(p.name for p in out.parent.iterdir()), ["index.backlog.json", "index.md", "index.part-1.md", "ledger[1].backlog.json", "ledger[1].md", "ledger[1].part-1.md"])
            odd.unlink()
            (out.parent / "ledger[1].part-1.md").unlink()
            (out.parent / "ledger[1].backlog.json").unlink()
            # Printing the index writes nothing, and a first run has no ideas to split and no survivors to carry over.
            self.assertNotIn("ledgerIndexParts", run("ledger_index.py", path).stderr)
            first = run("ledger_index.py", Path(tmp) / "none" / "LEDGER.md", "--out", out)
            self.assertEqual(sorted(p.name for p in out.parent.iterdir()), ["index.backlog.json", "index.md"])
            self.assertEqual(json.loads((out.parent / "index.backlog.json").read_text(encoding="utf-8")), [])
            self.assertIn("the ledger holds no ideas yet, so there are no parts", first.stderr)
            self.assertIn("ledgerIndexParts: 0", first.stderr)

    def test_parts_that_cannot_be_written_leave_the_index_and_say_what_to_pass(self):
        # The index is written and a part is not (here its name is taken by a directory). A launch told there are
        # parts would send agents to files that aren't there, so the script names the args for a launch without them.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "LEDGER.md"
            path.write_text(self.ROWS, encoding="utf-8")
            out = Path(tmp) / "index.md"
            (Path(tmp) / "index.part-1.md").mkdir()
            done = subprocess.run([sys.executable, str(SCRIPTS / "ledger_index.py"), str(path), "--out", str(out)], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertNotIn("Traceback", done.stderr)
            self.assertTrue(out.read_text(encoding="utf-8").endswith("END OF INDEX: 3 ideas\n"))
            self.assertIn("couldn't write the parts beside it", done.stderr)
            self.assertTrue(done.stderr.rstrip().endswith("and no ledgerIndexParts: one agent of its ledger check then reads the whole index"), done.stderr)
            self.assertNotRegex(done.stderr, r"ledgerIndexParts: \d")

    @unittest.skipUnless(LEDGER.exists(), "no project ledger")
    def test_the_project_ledger_indexes_every_idea_without_warnings(self):
        warnings = []
        rows = list(index.parse_rows(LEDGER.read_text(encoding="utf-8"), warnings))
        self.assertEqual(warnings, [], "the project ledger has rows the index can't read cleanly")
        ideas = [r for r in rows if r[2] != "scanned"]
        self.assertTrue(ideas)
        text = index.build_index(rows, 220, LEDGER.name)
        # Counted without the index's own key: every row is an idea, except a later verdict on a name seen before
        # ("Name (re-vet ...): ..."), which replaces that idea's line.
        # So does a second plain row for the same name and domain: a survivor carried over to a later launch and
        # vetted there gets one.
        names, seen, later = set(), set(), 0
        for row in ideas:
            name = row[1].split(":")[0].split(" (")[0].strip().lower()
            domain = row[3].strip().lower()
            if (name, domain) in seen or (" (" in row[1].split(":")[0] and name in names):
                later += 1
            names.add(name)
            seen.add((name, domain))
        expected = len(ideas) - later
        self.assertTrue(text.endswith(f"END OF INDEX: {expected} ideas\n"), text[-40:])
        # Only the by-domain section holds ideas: the "Domains scanned with no candidates" list after it is bulleted
        # too, and a ledger with a `scanned` row has one.
        by_domain = text.split("## Every idea, by domain")[1].split("## Domains scanned with no candidates")[0]
        listed = [line for line in by_domain.splitlines() if line.startswith("- ")]
        self.assertEqual(len(listed), expected, "one line per idea, and none dropped")
        self.assertEqual(text.count("\n"), len(text.splitlines()))
        self.assertIn(f"This file has {len(text.splitlines())} lines", text)


class LedgerCells(unittest.TestCase):
    """The one way a ledger row is read. Three scripts carry it, since each has to run on its own."""

    def test_the_three_scripts_carry_the_same_function(self):
        sources = {name: inspect.getsource(module.ledger_cells) for name, module in (("draw_seeds", seeds), ("ledger_index", index), ("check_brief", checker))}
        self.assertEqual(sources["draw_seeds"], sources["ledger_index"])
        self.assertEqual(sources["draw_seeds"], sources["check_brief"])
        self.assertEqual({module.STATUS_CELL.pattern for module in (seeds, index, checker)}, {seeds.STATUS_CELL.pattern})
        for status in index.STATUSES + ("Selected", "KILLED: exists", "killed: a reason the skill doesn't write"):
            self.assertTrue(seeds.STATUS_CELL.match(status), status)
        for other in ("parked", "killed", "killed:", "selected for later", "not selected", "runner-up; see note", ""):
            self.assertFalse(seeds.STATUS_CELL.match(other), other)

    def test_rows_of_every_shape(self):
        SHIFTED = "its Status is the fourth cell, not the third (a pipe inside the Idea and no Note, or the Status and the Domain swapped?)"
        rows = {
            "| 2026-01-02 | Alpha: a thing | selected | plumbers | a note |": ("2026-01-02", "Alpha: a thing", "selected", "plumbers", "a note", ""),
            "  | 2026-01-02 | Alpha: a thing | Selected | plumbers | a note |  ": ("2026-01-02", "Alpha: a thing", "Selected", "plumbers", "a note", ""),
            "| 2026-01-02 | Foo | Bar: x | killed: exists | florists | n |": ("2026-01-02", "Foo | Bar: x", "killed: exists", "florists", "n", "6 cells instead of 5 (a pipe inside a cell?)"),
            "| 2026-01-02 | A | B | C: x | runner-up | florists | n |": ("2026-01-02", "A | B | C: x", "runner-up", "florists", "n", "7 cells instead of 5 (a pipe inside a cell?)"),
            "| 2026-01-02 | Foo \\| Bar: x | killed: exists | florists | n |": ("2026-01-02", "Foo | Bar: x", "killed: exists", "florists", "n", ""),
            "| 2026-01-02 | Alpha: x | selected | plumbers | a | b |": ("2026-01-02", "Alpha: x", "selected", "plumbers", "a | b", "6 cells instead of 5 (a pipe inside a cell?)"),
            "| 2026-01-02 | Alpha: x | selected | plumbers | ends with an escaped pipe \\|": ("2026-01-02", "Alpha: x", "selected", "plumbers", "ends with an escaped pipe |", ""),
            "| 2026-01-02 | Alpha: x | selected | plumbers |": ("2026-01-02", "Alpha: x", "selected", "plumbers", "", "4 cells instead of 5 (a cell missing?)"),
            "| 2026-01-02 | Alpha: x | selected |": ("2026-01-02", "Alpha: x", "selected", "", "", "3 cells instead of 5 (a cell missing?)"),
            "| 2026-01-02 | Alpha: x |": ("2026-01-02", "Alpha: x", "", "", "", "2 cells instead of 5 (a cell missing?)"),
            "| 2026-01-02 | Foo | Bar: x | selected |": ("2026-01-02", "Foo", "Bar: x", "selected", "", "4 cells instead of 5 (a cell missing?)"),  # nothing after it, so not found as the Status
            # A pipe in the Idea and no Note cell: five cells, and the Status is still found.
            "| 2026-01-02 | Foo | Bar: x | killed: exists | florists |": ("2026-01-02", "Foo | Bar: x", "killed: exists", "florists", "", SHIFTED),
            # The same shape from another mistake, the Status and the Domain swapped: misread, and named, since nothing tells the two apart.
            "| 2026-01-04 | Zeta: a page | locksmiths | killed: exists | a note |": ("2026-01-04", "Zeta: a page | locksmiths", "killed: exists", "a note", "", SHIFTED),
            # A short row is a ledger row if it starts with a date, however the date is typed, or has a status after its first cell.
            "| 2026-1-9 | Sample (re-vet 2026-1-9): a thing | killed: copyable |": ("2026-1-9", "Sample (re-vet 2026-1-9): a thing", "killed: copyable", "", "", "3 cells instead of 5 (a cell missing?)"),
            "| 2026-1-9 | Alpha: x |": ("2026-1-9", "Alpha: x", "", "", "", "2 cells instead of 5 (a cell missing?)"),
            "| 2026-1-9 | scanned | florists |": ("2026-1-9", "", "scanned", "florists", "", "3 cells instead of 5 (a cell missing?)"),
            "| Yota: counts stems | killed: exists | florists |": ("", "Yota: counts stems", "killed: exists", "florists", "", "3 cells instead of 5 (a cell missing?)"),
            "|  | Kappa: a stem ledger | killed: no demand |": ("", "Kappa: a stem ledger", "killed: no demand", "", "", "3 cells instead of 5 (a cell missing?)"),
            # Pipes in the Idea and in the Note.
            "| 2026-01-02 | Foo | Bar: x | killed: exists | florists | a | b |": ("2026-01-02", "Foo | Bar: x", "killed: exists", "florists", "a | b", "7 cells instead of 5 (a pipe inside a cell?)"),
            "| 2026-01-02 | Alpha: x | selected | plumbers | a | b | c |": ("2026-01-02", "Alpha: x", "selected", "plumbers", "a | b | c", "7 cells instead of 5 (a pipe inside a cell?)"),
            # One cell too many moves the Status one cell at most: a status word further along is part of the Note.
            "| 2026-01-02 | Sample: logs | parked | plumbers | selected | in round 1 |": ("2026-01-02", "Sample: logs", "parked", "plumbers", "selected | in round 1", "6 cells instead of 5 (a pipe inside a cell?)"),
            # The Idea or the Date left out: the Status is one cell early, and the Domain still follows it.
            "| 2026-01-03 | scanned | florists; notaries | round 1 |": ("2026-01-03", "", "scanned", "florists; notaries", "round 1", "4 cells instead of 5 (a cell missing?)"),
            "| 2026-01-03 | scanned | florists |": ("2026-01-03", "", "scanned", "florists", "", "3 cells instead of 5 (a cell missing?)"),
            "| Beta: a thing | killed: exists | plumbers | quick screen: X |": ("", "Beta: a thing", "killed: exists", "plumbers", "quick screen: X", "4 cells instead of 5 (a cell missing?)"),
            "| 2026-01-02 | Delta: odd | parked | plumbers |": ("2026-01-02", "Delta: odd", "parked", "plumbers", "", "4 cells instead of 5 (a cell missing?)"),
            "|  | Beta: x | killed: exists | florists | n |": ("", "Beta: x", "killed: exists", "florists", "n", ""),
            "| - | Beta: x | killed: exists | florists | n |": ("-", "Beta: x", "killed: exists", "florists", "n", ""),
            "| 2026-01-02 |  | killed: exists | florists | n |": ("2026-01-02", "", "killed: exists", "florists", "n", ""),
            "| 2026-01-02 | Alpha: x | selected | plumbers | a note |\r": ("2026-01-02", "Alpha: x", "selected", "plumbers", "a note", ""),
            # A status the skill doesn't write: read by position, and never mistaken for a later cell that happens to be one.
            "| 2026-01-02 | Delta: odd | parked | plumbers | n |": ("2026-01-02", "Delta: odd", "parked", "plumbers", "n", ""),
            "| 2026-01-02 | Delta: odd | parked | plumbers | selected |": ("2026-01-02", "Delta: odd", "parked", "plumbers", "selected", ""),
            "| 2026-01-02 | (territories scanned, no candidates) | scanned | florists; notaries | round 1 |": (
                "2026-01-02", "(territories scanned, no candidates)", "scanned", "florists; notaries", "round 1", ""),
        }
        for line, expected in rows.items():
            for module in (seeds, index, checker):
                with self.subTest(line=line, script=module.__name__):
                    self.assertEqual(module.ledger_cells(line), expected)
        for line in ("", "# Idea ledger", "Every idea proposed or killed.", "| Date | Idea | Status | Domain | Note |", "|---|---|---|---|---|",
                     "| :-- | --: | --- | --- | --- |", "| - | - | - | - | - |", "| one cell |", "|", "| 2026-01-02 |", "|  |  |  |  |  |",
                     "| Jobber | 49 |", "| Status | Meaning |", "| selected | the idea a run chose |", "| killed: exists | someone built it | x |"):
            with self.subTest(line=line):
                self.assertIsNone(seeds.ledger_cells(line))

    @unittest.skipUnless(LEDGER.exists(), "no project ledger")
    def test_the_real_ledger_reads_the_same_as_it_did_by_position(self):
        # Every row the skill has written has five cells, so finding the Status must change nothing there.
        count = 0
        for line in LEDGER.read_text(encoding="utf-8").splitlines():
            row = seeds.ledger_cells(line)
            if row:
                count += 1
                by_position = [c.strip() for c in line.strip().strip("|").split("|")]
                self.assertEqual(list(row[:5]), by_position[:4] + ["|".join(by_position[4:]).strip()], line[:80])
                self.assertEqual(row[5], "", line[:80])
        self.assertGreater(count, 300)


if __name__ == "__main__":
    unittest.main()
