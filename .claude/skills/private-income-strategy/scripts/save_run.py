#!/usr/bin/env python3
"""Save what a workflow run returned: each brief exactly as returned, and its ledger rows appended.

The workflow (workflows/strategy-pipeline.js) hands its result to the conversation that launched
it, and the briefs in it are long. Retyping one through a file-writing tool is slow, and whatever
is retyped can drift from what was returned, while the brief's header and the ledger rows are read
by software (later runs of this skill, and the pipeline that builds a strategy that passed). This
script takes the run's output file and writes the files itself:

- each chosen and runner-up brief, or the best remaining brief when nothing passed, the brief of
  every strategy left unproven (somebody tests from it), and the brief of every strategy set aside
  as not for this run (a run with a lower floor, more capital, or more hours takes it up from
  there), to strategies/<date>-<slug>.md, never over a brief that is already there (it adds a
  number to the file name and to the link in that strategy's ledger row);
- the run's ledger rows, appended to strategies/LEDGER.md, which it creates if needed;
- then it prints what the reply needs from the result besides the briefs, so nobody opens the
  output file to find it: the run's size and inputs, the numbers the script computed for each
  chosen strategy, the funnel (how far the candidates got, and which gates the vetted ones
  missed), the outcomes, the survivors that were never vetted, the survivors dropped for
  repeating a ledger strategy, and anything not for this run, unproven, held, or left unfinished;
- then it runs check_brief.py on the briefs it wrote and, header only, on the older ones.

When it has written a brief it says once to keep the project private: a brief holds the
operator's capital, where they live, their venues, and the edge. Private means not public. The
project stays out of public repositories, and nothing in it is kept from a venue or a tax
authority.

Running it twice on the same output changes nothing the second time: a brief whose ledger row is
already there is left alone, even if it was edited since, and the script says when the saved file
differs from the brief in the output. After fixing a brief or a row by hand, run check_brief.py
again, not this script.

Usage:
    python3 save_run.py <the workflow's output file> --project <the directory that holds strategies/>

It exits 0 when everything was saved and checked clean, 1 when check_brief.py reports a problem
(the files are saved all the same), and 2 when nothing could be saved: the output file isn't a
finished run, --project isn't the project directory, the ledger can't be read (a directory of
that name, or a file saved in an encoding other than UTF-8), or the files can't be written.
"""

import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

LEDGER_HEADER = """# Strategy ledger

Every strategy proposed or killed by the private-income-strategy skill. Future runs read this first and don't re-propose anything here, or a near-variant of it.

| Date | Strategy | Status | Family | Note |
|---|---|---|---|---|
"""
LINK = re.compile(r"\]\(([^)\s]+\.md)\)")
# Said once after a brief is written. The words are the skill's own (SKILL.md says the same of the whole project).
KEEP_PRIVATE = "keep this project private: a brief holds the operator's capital, where they live, their venues, and the edge"
# The gates as the workflow keys them in funnel.gateFailures, under the labels the scorecard gives them.
GATE_LABELS = {"evidence": "Evidence", "persistence": "Persistence", "netReturn": "Net return", "access": "Access", "bounded": "Bounded loss",
               "privacy": "Privacy", "handsOff": "Hands-off", "feasibility": "Feasibility"}
# The three factors of the return arithmetic, as numbers.assumed names them and as a reply would say them.
FACTOR_WORDS = {"cyclesYear": "cycles a year", "sizePerCycle": "size per cycle", "netEdge": "net edge"}
# How much of a reason the summary prints. A hold's reason ends with the document that settles it and who issues it,
# and a held strategy that is not the best remaining has no brief, so it gets the room the workflow gives a held
# row's note.
REASON_MAX = 300
HELD_REASON_MAX = 900
# How the note of a row written at a quick screen starts. Such a row is always for a candidate a scan just proposed,
# and the workflow compares only the screen's survivors with the names the ledger holds.
SCREEN_NOTE = re.compile(r"quick screen\b|unproven on the quick screen\b|survived the quick screen\b|not for this run \([^)]*\): at [^:]*: quick screen: ", re.I)


def filed_under(row):
    """(the working name a ledger row files its strategy under, in lower case; its status; its note), or ("", "", "") for any other line.

    Enough to tell that two rows share a name, and no more: the three scripts that read the ledger find a
    row's columns with ledger_cells, and this script still leaves every other reading to them.
    """
    cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
    if len(cells) < 5 or not re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", cells[0]):
        return "", "", ""
    return re.split(r":| \(", cells[1], maxsplit=1)[0].strip().lower(), cells[2], " | ".join(cells[4:])


class CannotSave(Exception):
    """Nothing was written, and the message says what to pass instead."""


def load_result(path):
    """The workflow's result object, from its output file (the result may sit under "result", as an object or as JSON text)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for _ in range(3):
        if isinstance(data, str):
            data = json.loads(data)
        elif isinstance(data, dict) and "ledgerMarkdown" not in data and "result" in data:
            data = data["result"]
    if not isinstance(data, dict) or "ledgerMarkdown" not in data or "chosen" not in data or "date" not in data:
        raise ValueError("this isn't the result of a finished strategy-pipeline run (it has no chosen, ledgerMarkdown, and date)")
    return data


def briefs_of(result):
    """(kind, strategy) for each brief a run leaves behind: what passed, or the best of what didn't, and what a later run or a test starts from."""
    found = [("chosen", strategy) for strategy in result.get("chosen") or []] + [("runner-up", strategy) for strategy in result.get("runnersUp") or []]
    if not result.get("chosen") and result.get("bestRemaining"):
        found.append(("best remaining", result["bestRemaining"]))
    # An unproven strategy's brief carries the test that would settle it, and a brief that is not for this run carries
    # the arithmetic a run with other inputs starts from. So every one of them is kept, not only the best remaining,
    # and never twice.
    for kind, key in (("unproven", "unproven"), ("not for this run", "notForRun")):
        have = {strategy.get("slug") for _, strategy in found if isinstance(strategy, dict)}
        more = result.get(key)
        for strategy in more if isinstance(more, list) else []:
            if isinstance(strategy, dict) and strategy.get("slug") not in have:
                found.append((kind, strategy))
                have.add(strategy.get("slug"))
    return [(kind, strategy) for kind, strategy in found if isinstance(strategy, dict) and strategy.get("brief") and strategy.get("slug")]


def same_text(path, text):
    """Whether a file holds this brief, whatever its line endings or final newline."""
    plain = lambda s: s.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
    return plain(path.read_bytes().decode("utf-8", "replace")) == plain(text)


def numbered(base):
    """base.md, base-2.md, base-3.md, ..."""
    yield f"{base}.md"
    number = 2
    while True:
        yield f"{base}-{number}.md"
        number += 1


def plan(result, strategies, ledger_lines):
    """Decide each brief's file name before anything is written.

    Returns [(kind, strategy, text, base name, final name, already saved)]. A brief is already saved when
    the run's own ledger row for it is in the ledger, linking a file that exists: a second run then
    leaves it alone, whether or not the file was edited since.
    """
    rows = [line for line in str(result.get("ledgerMarkdown") or "").split("\n") if line.strip()]
    found = briefs_of(result)
    # The workflow keeps slugs to letters, digits and hyphens; anything else in a name here didn't come from it.
    bases = [re.sub(r"[^A-Za-z0-9._-]+", "-", f"{result['date']}-{strategy['slug']}").strip("-.") or "strategy" for _, strategy in found]
    taken, planned = set(), []
    for (kind, strategy), base in zip(found, bases):
        text = strategy["brief"] if strategy["brief"].endswith("\n") else strategy["brief"] + "\n"
        mine = [row for row in rows if f"]({base}.md)" in row]
        saved = None
        for name, _ in zip(numbered(base), range(20)):
            if (strategies / name).exists() and any(row.replace(f"]({base}.md)", f"]({name})") in ledger_lines for row in mine):
                saved = name
                break
        if saved is None:
            others = {f"{b}.md" for b in bases if b != base}
            for name in numbered(base):
                path = strategies / name
                # Free: not another brief's name in this run, and not a different brief on disk.
                if name not in taken and name not in others and (not path.exists() or same_text(path, text)):
                    break
        else:
            name = saved
        taken.add(name)
        planned.append((kind, strategy, text, f"{base}.md", name, saved is not None or (strategies / name).exists()))
    final = {base: name for _, _, _, base, name, _ in planned}
    rows = [LINK.sub(lambda m: f"]({final.get(m.group(1), m.group(1))})", row) for row in rows]
    return planned, rows


def save(result, project, say=print):
    """Write the briefs and append the rows, saying each thing as it is done. Returns (brief paths, ledger path, rows appended)."""
    project = Path(project)
    if not project.is_dir():
        raise CannotSave(f"{project.resolve()} is not a directory: --project is the directory that holds strategies/")
    strategies = project / "strategies"
    if not (strategies / "LEDGER.md").exists() and (project / "LEDGER.md").exists():
        raise CannotSave(f"{project.resolve()} holds LEDGER.md itself: --project is the directory that holds strategies/, here {project.resolve().parent}")
    strategies.mkdir(exist_ok=True)
    ledger = strategies / "LEDGER.md"
    if ledger.is_dir():
        raise CannotSave(f"{ledger} is a directory, and the ledger is a file of that name: move the directory aside, or pass the "
                         "--project whose strategies/ holds the ledger, and run this again")
    try:
        have = ledger.read_text(encoding="utf-8") if ledger.exists() else None
    except UnicodeDecodeError:
        # Rows appended by hand to a ledger in another encoding would leave a file none of the scripts can read.
        raise CannotSave(f"{ledger} is not UTF-8 text (saved in another encoding?): re-save it as UTF-8 and run this again") from None
    planned, rows = plan(result, strategies, set((have or "").split("\n")))

    written, new_briefs = [], 0
    for kind, strategy, text, base, name, there in planned:
        path = strategies / name
        if name != base:
            say(f"{base} was already there, so this brief is {name}, and its ledger row links that name")
        if there:
            # A saved brief is left alone even when it differs. Only a reader can tell a brief fixed by hand from
            # another launch's brief that came back with the same ledger row, so say that the two differ.
            differs = "" if same_text(path, text) else (
                "; it differs from the brief in this output, which is expected if it was fixed by hand since. If this output is "
                "another launch's, its brief was not written: write it to a file of its own by hand and append a row that links it")
            say(f"{path} was already saved ({kind}){differs}")
        else:
            path.write_text(text, encoding="utf-8")
            new_briefs += 1
            say(f"wrote {path} ({kind}: {strategy.get('name', '')}, {len(text.split()):,} words)")
        written.append(path)
    if new_briefs:
        say(KEEP_PRIVATE)

    if have is None or not have.strip():
        # A ledger that is there and empty gets the header too: without it the rows are no table to a person.
        started = f"created {ledger}" if have is None else f"{ledger} was empty, so it was started with the ledger's header"
        ledger.write_text(LEDGER_HEADER, encoding="utf-8")
        have = LEDGER_HEADER
        say(started)
    lines = set(have.split("\n"))
    new = [row for row in rows if row not in lines]
    if new:
        with ledger.open("a", encoding="utf-8") as f:
            f.write(("" if have.endswith("\n") else "\n") + "\n".join(new) + "\n")
    say(f"appended {len(new)} row{'' if len(new) == 1 else 's'} to {ledger}"
        + (f" ({len(rows) - len(new)} were already there)" if len(new) < len(rows) else ""))
    # A row under a name is read as the newest verdict on the strategy of that name. The workflow renames a survivor
    # whose name the ledger holds, and a candidate its quick screen killed or set aside is never compared with the
    # ledger's names, so say when one of those took a name.
    taken = {}
    for number, line in enumerate(have.split("\n"), 1):
        name, status, _ = filed_under(line)
        if name:
            taken[name] = (number, status)
    for row in new:
        name, status, note = filed_under(row)
        if name in taken and SCREEN_NOTE.match(note):
            say(f"note: the quick screen's row for \"{row.split('|')[2].strip()[:60]}\" ({status}) reuses a working name the ledger already holds "
                f"(line {taken[name][0]}, {taken[name][1]}), so it reads as the newest verdict on that strategy. Read both rows: if they are "
                "different strategies, rename the newer one in the row just appended, with a number after the name")
    if not written:
        say("no brief to write: no finalist finished vetting" + (
            "; a re-vet reached no verdict and recorded nothing" if result.get("unfinished") else ""))
    return written, ledger, len(new)


def amount(value):
    """A number as a reply would write it: 1,240 or 4.3, never with a dollar sign. None for anything that isn't a finite number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    text = f"{value:,.0f}" if abs(value) >= 100 or float(value).is_integer() else f"{value:,.2f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def computed(strategy, floor=None):
    """One line with the numbers the workflow's script computed for a chosen strategy, or None when it returned none.

    The script does the arithmetic from the figures in the vetter's answers, so these are the ones the
    reply quotes: the net income after every cost, the hurdle the same capital would have earned
    anyway, and the excess over it, which is what the floor is compared with.
    """
    numbers = strategy.get("numbers") if isinstance(strategy, dict) else None
    if not isinstance(numbers, dict):
        return None
    net, hurdle, pct, month, scaled = (amount(numbers.get(key)) for key in ("netYear", "hurdleYear", "hurdlePct", "excessMonth", "scaledYear"))
    said = []
    if net is not None:
        said.append(f"net income of {net} dollars after every cost")
    if hurdle is not None:
        said.append(f"a hurdle of {hurdle} dollars" + (f" ({pct} percent a year on the capital for the time it is tied up)" if pct is not None else ""))
    if month is not None:
        over = amount(numbers["excessMonth"] * 12)
        said.append(f"an excess over the hurdle of {over} dollars, or {month} a month" + (
            f", against this run's floor of {floor} a month" if floor is not None else ""))
    if scaled is not None:
        said.append(f"{scaled} dollars over the hurdle before the costs that don't grow with size")
    # What the reply's percents are taken on: the excess and the floor, each as a percent of the capital committed.
    capital = amount(numbers.get("capital"))
    if capital is not None:
        said.append(f"{capital} dollars of capital committed")
    if not said:
        return None
    assumed = numbers.get("assumed")
    if isinstance(assumed, list):
        words = [FACTOR_WORDS.get(factor, str(factor)) for factor in assumed]
        said.append("assumed, not linked: " + ", ".join(words) if words else "every factor linked to a source")
    return f"the numbers the script computed for {' '.join(str(strategy.get('name') or '?').split())}, expected in an average year: " + "; ".join(said)


def summary(result):
    """What the reply needs from the result besides the briefs, a line for each thing the run has to report."""
    def one(text, width=160):
        text = " ".join(str(text or "").split())
        return text if len(text) <= width else text[: width - 1].rstrip() + "…"

    def named(items, limit=12):
        names = [one(item.get("name") or "?", 60) for item in items if isinstance(item, dict)]
        return ", ".join(names[:limit]) + (f", and {len(names) - limit} more" if len(names) > limit else "")

    def listed(key):
        value = result.get(key)
        return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []

    lines = []
    # A launch on the person's own strategy has no territories, used or unused: nothing was scanned and no quick screen
    # ran, though the funnel counts the strategy as one candidate and one survivor so that its steps still add up. A
    # launch that scans always returns at least one territory in one of the two lists.
    own = result.get("territoriesUsed") == [] and result.get("territoriesUnused") == []
    size = [f"{result[key]} {label}" for key, label in (("rounds", "round(s)"), ("candidatesScreened", "candidates screened"))
            if result.get(key) is not None and not (own and key == "candidatesScreened")]
    if own:
        size.insert(0, "a launch on the person's own strategy (no scan and no quick screen)")
    if result.get("searchesUsed") is not None:
        size.append(f"{result['searchesUsed']} of {result.get('searchBudget', '?')} searches and {result.get('venueLookupsUsed', 0)} venue lookups")
    if size:
        lines.append("the run: " + ", ".join(size))
    # What the run was judged at, as the workflow echoes it: the reply says which of these were the person's and which
    # were defaults, and the next ledger index is built with the same three numbers.
    floor = amount(result.get("floorMonthly"))
    inputs = [text.format(value) for value, text in ((amount(result.get("capitalLimit")), "capital up to {} dollars"),
                                                      (floor, "a floor of {} dollars a month over the hurdle"),
                                                      (amount(result.get("hoursWeekly")), "{} hours a week"),
                                                      (amount(result.get("billRate")), "a Treasury bill rate of {} percent a year"))
              if value is not None]
    never = [one(entry, 60) for entry in result.get("exclude") if isinstance(entry, str) and entry.strip()] if isinstance(result.get("exclude"), list) else []
    if never:
        inputs.append("never proposed: " + "; ".join(never))
    if inputs:
        lines.append("the run's inputs: " + ", ".join(inputs))
    for strategy in listed("chosen"):
        line = computed(strategy, floor)
        if line:
            lines.append(line)
    # A summary is a convenience: nothing odd in the result may keep the check below from running.
    counts = {status: count for status, count in (result.get("counts") if isinstance(result.get("counts"), dict) else {}).items() if isinstance(count, int)}
    if counts:
        lines.append("ledger rows by outcome: " + ", ".join(f"{count} {status}" for status, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))))
    funnel = result.get("funnel") if isinstance(result.get("funnel"), dict) else {}
    # Survivors carried over from earlier launches are shown only when there were some: they explain a launch that vetted
    # more than its own scans left standing.
    steps = [f"{funnel[key]} {label}" for key, label in (("screened", "screened"), ("survivors", "survived the quick screen"),
                                                         ("carriedOver", "carried over from earlier launches"), ("vetted", "vetted"),
                                                         ("clearedVetting", "cleared vetting"), ("redTeamed", "red-teamed"), ("passed", "passed"))
             if isinstance(funnel.get(key), int) and (key != "carriedOver" or funnel[key]) and not (own and key in ("screened", "survivors"))]
    if steps:
        aside = [f"{funnel[key]} {label}" for key, label in (("notForRun", "not for this run"), ("unproven", "left unproven"), ("held", "held"),
                                                             ("notConfirmed", "not confirmed"), ("killed", "killed"))
                 if isinstance(funnel.get(key), int) and funnel[key]]
        lines.append("the funnel: " + ", ".join(steps) + (f" (of the vetted: {', '.join(aside)})" if aside else ""))
    missed = {gate: count for gate, count in (funnel.get("gateFailures") if isinstance(funnel.get("gateFailures"), dict) else {}).items() if isinstance(count, int)}
    if missed:
        lines.append("gates the vetted finalists missed: " + ", ".join(
            f"{GATE_LABELS.get(gate, gate)} {count}" for gate, count in sorted(missed.items(), key=lambda kv: (-kv[1], kv[0]))))
    if isinstance(funnel.get("vetted"), int) and funnel["vetted"] and funnel.get("clearedVetting") == 0:
        # clearedVetting counts every finalist that cleared its gates, whatever the run did with it next, so zero means
        # each one was killed, held, left unproven, or set aside in vetting.
        lines.append("no finalist cleared vetting: after two such launches in a row, stop and report "
                     + ("these gates" if missed else "what killed or held them") + " rather than launch again")
    if result.get("searchRefused"):
        lines.append("searches were refused: the search tool's own budget is gone, so another launch now would meet the same wall")
    repeats = listed("ledgerRepeats")
    if repeats:
        lines.append(f"dropped for repeating a ledger strategy ({len(repeats)}; the ledger has the strategy, so only one carried over from an earlier launch gets a row, which says so): " + "; ".join(
            f"{one(r.get('name') or '?', 60)} = {one(r.get('repeats'), 70)} (found by the {r.get('foundBy') or 'ledger check'})" for r in repeats))
    unvetted = listed("unvetted")
    if unvetted:
        lines.append(f"survived the quick screen and were never vetted ({len(unvetted)} returned in unvetted, for a relaunch to pass as carryOver): {named(unvetted)}")
    for key, label, why in (("notForRun", "sound, but not for this run (its brief is saved; a run with a lower floor, more capital, or more hours than the reason names may take it up)", "reason"),
                            ("unproven", "unproven, for a test to settle (its brief has the first experiment)", "reason"),
                            ("held", "held on a question a person has to settle", "reason"), ("unfinished", "re-vets that reached no verdict, and recorded nothing", "why")):
        for item in listed(key):
            lines.append(f"{label}: {one(item.get('name') or '?', 60)}: {one(item.get(why), HELD_REASON_MAX if key == 'held' else REASON_MAX)}")
    unused = result.get("territoriesUnused")
    if isinstance(unused, list) and unused:
        lines.append(f"territories drawn and never scanned: {len(unused)} (in territoriesUnused, for a relaunch to use first)")
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output", help="the workflow's output file: the one its completion notification names")
    parser.add_argument("--project", default=".", help="the directory that holds strategies/ (default: the current directory)")
    args = parser.parse_args()

    try:
        result = load_result(args.output)
    except (OSError, ValueError) as error:
        print(f"{args.output}: {error}", file=sys.stderr)
        return 2
    done = []

    def say(line):
        done.append(line)
        print(line)

    try:
        written, ledger, appended = save(result, args.project, say)
    except CannotSave as error:
        print(f"nothing was saved: {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as error:
        # A sandbox that keeps the shell from writing. What was written before the failure is listed above; the rest
        # is for the conversation to write with its own tool.
        print(f"stopped at: {error}. " + ("Everything listed above was saved; " if done else "Nothing was saved; ")
              + "write what is missing with your file-writing tool: each brief character for character as the workflow returned it, "
              "and its ledgerMarkdown appended to strategies/LEDGER.md as returned.", file=sys.stderr)
        return 2
    told = summary(result)
    if told:
        print("For the reply:")
        for line in told:
            print(f"- {line}")
    if not written and not appended:
        return 0
    # With no brief written, the rows just appended can still change what the pipeline makes of an older brief.
    check = subprocess.run([sys.executable, str(Path(__file__).with_name("check_brief.py")), *map(str, written), "--ledger", str(ledger), "--others"],
                           capture_output=True, text=True)
    print(check.stdout, end="")
    print(check.stderr, end="", file=sys.stderr)
    return 1 if check.returncode else 0


if __name__ == "__main__":
    sys.exit(main())
