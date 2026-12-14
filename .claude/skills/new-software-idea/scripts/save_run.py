#!/usr/bin/env python3
"""Save what a workflow run returned: each brief exactly as returned, and its ledger rows appended.

The workflow (workflows/idea-pipeline.js) hands its result to the conversation that launched it,
and the briefs in it are long. Retyping one through a file-writing tool is slow, and whatever is
retyped can drift from what was returned, while the brief's header and the ledger rows are read by
software (the pipeline that builds a passed idea). This script takes the run's output file and
writes the files itself:

- each chosen and runner-up brief, or the best remaining brief when nothing passed, and the brief
  of every idea left unproven (somebody tests from it), to ideas/<date>-<slug>.md, never over a brief that is already there (it adds a number to the file
  name and to the link in that idea's ledger row);
- the run's ledger rows, appended to ideas/LEDGER.md, which it creates if needed;
- before appending, it looks for another run that vetted the same idea: a row already in the ledger
  (or in a ledger passed with --also-ledger, such as another branch's) that records a vetted outcome
  for an idea this run also vetted, dated on the run's own date or on or after the day that idea was
  last screened. Sessions started from the same snapshot of the ledger take the same carried-over
  survivors, and whichever row is appended last becomes the idea's newest verdict. So this run's row
  is written in the re-vet form, "Name (re-vet <date>): ...", which says that it judges again an idea
  another run judged, and the script warns about each one, with both verdicts, for the reply;
- then it prints what the reply needs from the result besides the briefs, so nobody opens the
  output file to find it: the run's size, the funnel (how far the candidates got, and which
  gates the vetted ones missed), the outcomes, the survivors that were never vetted, the survivors
  dropped for repeating a ledger idea, and anything unproven, held, or left unfinished;
- then it runs check_brief.py on the briefs it wrote and, header only, on the older ones.

Running it twice on the same output changes nothing the second time: a brief whose ledger row is
already there is left alone, even if it was edited since. After fixing a brief or a row by hand,
run check_brief.py again, not this script.

Usage:
    python3 save_run.py <the workflow's output file> --project <the directory that holds ideas/>
    python3 save_run.py <output> --project <dir> --also-ledger <another copy of the ledger, e.g. the default branch's>

It exits 0 when everything was saved and checked clean, 1 when check_brief.py reports a problem
(the files are saved all the same), and 2 when nothing could be saved: the output file isn't a
finished run, --project isn't the project directory, or the files can't be written.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

# The ledger's rows are read as the index reads them: by the script beside this one.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ledger_index import REPEAT_NOTE, after_tags, is_later_verdict, ledger_cells, name_and_note, screened_survivor, vetted_outcome  # noqa: E402

LEDGER_HEADER = """# Idea ledger

Every idea proposed or killed by the new-software-idea skill. Future runs read this first and don't re-propose anything here, or a near-variant of it.

| Date | Idea | Status | Domain | Note |
|---|---|---|---|---|
"""
LINK = re.compile(r"\]\(([^)\s]+\.md)\)")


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
        raise ValueError("this isn't the result of a finished idea-pipeline run (it has no chosen, ledgerMarkdown, and date)")
    return data


def briefs_of(result):
    """(kind, idea) for each brief a run leaves behind: what passed, or the best of what didn't."""
    found = [("chosen", idea) for idea in result.get("chosen") or []] + [("runner-up", idea) for idea in result.get("runnersUp") or []]
    if not result.get("chosen") and result.get("bestRemaining"):
        found.append(("best remaining", result["bestRemaining"]))
    # An unproven idea's brief carries the test that would settle it, so every one is kept, not only the best remaining.
    have = {idea.get("slug") for _, idea in found if isinstance(idea, dict)}
    unproven = result.get("unproven")
    found += [("unproven", idea) for idea in (unproven if isinstance(unproven, list) else []) if isinstance(idea, dict) and idea.get("slug") not in have]
    return [(kind, idea) for kind, idea in found if idea.get("brief") and idea.get("slug")]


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


def cells_of(line):
    """(date, idea, status, domain, note) of a ledger row, or None for any other line."""
    found = ledger_cells(line)
    return found[:5] if found else None


def unlinked(line):
    """A row with its brief links emptied: the same row whatever number its brief's file name was given."""
    return LINK.sub("]()", line.strip())


def revet_row(line, date):
    """The row with its Idea cell in the re-vet form, "Name (re-vet <date>): ...", or None when its Idea cell isn't "Name: ..."."""
    cells = cells_of(line)
    if not cells or name_and_note(cells[1])[1] is not None or ":" not in cells[1]:
        return None
    name = name_and_note(cells[1])[0]
    changed = re.sub(r"^(\s*\|[^|]*\|\s*)" + re.escape(name) + r"\s*:", lambda m: f"{m.group(1)}{name} (re-vet {date}):", line, count=1)
    return changed if changed != line else None


def names_judged(idea):
    """The working names a row's verdict is about: its own, and the name it was screened under when its brief renamed it."""
    name, aside = name_and_note(idea)
    names = {name.lower()}
    if aside and aside.lower().startswith("screened as "):
        names.add(aside[len("screened as "):].strip().lower())
    return names


def about_same_idea(mine, other):
    """Whether two rows judge one idea: a name in common, and the same Domain cell unless the other row names the idea it judges again."""
    if not names_judged(mine[1]) & names_judged(other[1]):
        return False
    aside = name_and_note(other[1])[1]
    named = is_later_verdict(other[1]) or bool(aside and aside.lower().startswith("screened as "))
    return named or mine[3].strip().lower() == other[3].strip().lower()


def judged_twice(rows, earlier, date, saved=()):
    """This run's rows, with each row that judges again what another run already vetted put in the re-vet form, and a warning for each.

    rows are this run's table lines; earlier are the lines already recorded (the ledger, and any
    other copy of it passed in), from which this run's own rows, appended by an earlier save, are
    left out. A row of this run that records a vetted outcome for an idea (vetted_outcome) is a
    second verdict when an earlier row of the same idea records one too, dated on the run's date,
    or on or after the newest row that left the idea a survivor of the quick screen: the row that
    made it a carried-over survivor for both runs. Nothing older counts, since a survivor is
    offered only while no vetted row follows its screening. A row that is already a later verdict
    ("Name (re-vet ...)", "Name (promoted ...)") was meant to judge again and is left alone; one
    whose brief renamed it ("New (screened as Old): ...") keeps its form and is only warned about.
    saved are the lines of this checkout's own ledger: a row of this run already among them stays in
    the form it was saved in, plain or re-vet, whatever this save can see, since a row is never
    edited and a second copy in the other form would be one more verdict from the same run.
    """
    saved = {unlinked(line) for line in saved}
    mine_plain = set()
    for row in rows:
        mine_plain.add(unlinked(row))
        again = revet_row(row, date)
        if again:
            mine_plain.add(unlinked(again))
    others = [cells for line in earlier if unlinked(line) not in mine_plain and (cells := cells_of(line)) and cells[1]]
    out, warnings = [], []
    for row in rows:
        mine = cells_of(row)
        # A re-vet the person asked for, or a promotion, is meant to judge again, and a dropped repeat judged nothing.
        if (not mine or not vetted_outcome(mine[2], mine[4]) or is_later_verdict(mine[1])
                or after_tags(mine[4]).lower().startswith(REPEAT_NOTE)):
            out.append(row)
            continue
        revet = revet_row(row, date)
        if revet and unlinked(revet) in saved:
            # An earlier save wrote it in the re-vet form, maybe from a copy of another branch's ledger this save wasn't
            # given. It keeps that form, or a plain copy of it would be appended as the newest row.
            out.append(revet)
            continue
        same = [o for o in others if about_same_idea(mine, o)]
        screened = max((o[0] for o in same if screened_survivor(o[2], o[4]) and o[0] <= mine[0]), default=None)
        since = screened or mine[0]
        before = [o for o in same if vetted_outcome(o[2], o[4]) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", o[0]) and o[0] >= since]
        if not before:
            out.append(row)
            continue
        name = name_and_note(mine[1])[0]
        again = None if unlinked(row) in saved else revet_row(row, date)
        verdicts = "; ".join(f'{o[0]} "{o[2]}"' for o in before)
        differ = any(o[2].strip().lower() != mine[2].strip().lower() for o in before)
        warnings.append(f"{name} was vetted by another run as well ({verdicts}); this run's verdict is \"{mine[2]}\""
                        + (", which differs. " if differ else ", the same. ")
                        + (f"Its row is written as \"{name} (re-vet {date}): ...\", so the newest row, the one that counts, says it judged again. "
                           if again else "Its row was saved before the other verdict could be seen, and stays as it was saved. "
                           if unlinked(row) in saved else "Its row already names the idea it judges, and is written as returned. ")
                        + "The runs started from the same ledger: say so in the reply"
                        + ("; and since the verdicts differ, ask the person which stands, and mark the brief of the other one superseded." if differ else "."))
        out.append(again or row)
    return out, warnings


def plan(result, ideas, ledger_lines, rows=None):
    """Decide each brief's file name before anything is written.

    Returns [(kind, idea, text, base name, final name, already saved)]. A brief is already saved when
    the run's own ledger row for it is in the ledger, linking a file that exists: a second run then
    leaves it alone, whether or not the file was edited since.
    """
    if rows is None:
        rows = run_rows(result)
    found = briefs_of(result)
    # The workflow keeps slugs to letters, digits and hyphens; anything else in a name here didn't come from it.
    bases = [re.sub(r"[^A-Za-z0-9._-]+", "-", f"{result['date']}-{idea['slug']}").strip("-.") or "idea" for _, idea in found]
    taken, planned = set(), []
    for (kind, idea), base in zip(found, bases):
        text = idea["brief"] if idea["brief"].endswith("\n") else idea["brief"] + "\n"
        mine = [row for row in rows if f"]({base}.md)" in row]
        saved = None
        for name, _ in zip(numbered(base), range(20)):
            if (ideas / name).exists() and any(row.replace(f"]({base}.md)", f"]({name})") in ledger_lines for row in mine):
                saved = name
                break
        if saved is None:
            others = {f"{b}.md" for b in bases if b != base}
            for name in numbered(base):
                path = ideas / name
                # Free: not another brief's name in this run, and not a different brief on disk.
                if name not in taken and name not in others and (not path.exists() or same_text(path, text)):
                    break
        else:
            name = saved
        taken.add(name)
        planned.append((kind, idea, text, f"{base}.md", name, saved is not None or (ideas / name).exists()))
    final = {base: name for _, _, _, base, name, _ in planned}
    rows = [LINK.sub(lambda m: f"]({final.get(m.group(1), m.group(1))})", row) for row in rows]
    return planned, rows


def run_rows(result):
    """The run's ledger rows, as table lines."""
    return [line for line in str(result.get("ledgerMarkdown") or "").split("\n") if line.strip()]


def save(result, project, say=print, also=(), warn=None):
    """Write the briefs and append the rows, saying each thing as it is done. Returns (brief paths, ledger path, rows appended).

    also holds the text of other copies of the ledger (another branch's), whose rows count as recorded when this
    run's rows are checked for an idea another run vetted too; nothing is written to them. Each such idea is
    passed to warn as it is found.
    """
    project = Path(project)
    if not project.is_dir():
        raise CannotSave(f"{project} is not a directory: --project is the directory that holds ideas/")
    ideas = project / "ideas"
    if not (ideas / "LEDGER.md").exists() and (project / "LEDGER.md").exists():
        raise CannotSave(f"{project} holds LEDGER.md itself: --project is the directory that holds ideas/, here {project.resolve().parent}")
    ideas.mkdir(exist_ok=True)
    ledger = ideas / "LEDGER.md"
    have = ledger.read_text(encoding="utf-8") if ledger.exists() else None
    # A row in more than one copy (the branch was cut from the default branch) is one verdict, cited once.
    earlier = list(dict.fromkeys(line for text in [have or "", *also] for line in text.split("\n")))
    rows, twice = judged_twice(run_rows(result), earlier, result["date"], (have or "").split("\n"))
    for warning in twice:
        (warn or say)(warning)
    planned, rows = plan(result, ideas, set((have or "").split("\n")), rows)

    written = []
    for kind, idea, text, base, name, there in planned:
        path = ideas / name
        if name != base:
            say(f"{base} was already there, so this brief is {name}, and its ledger row links that name")
        if there:
            say(f"{path} was already saved ({kind})")
        else:
            path.write_text(text, encoding="utf-8")
            say(f"wrote {path} ({kind}: {idea.get('name', '')}, {len(text.split()):,} words)")
        written.append(path)

    if have is None:
        ledger.write_text(LEDGER_HEADER, encoding="utf-8")
        have = LEDGER_HEADER
        say(f"created {ledger}")
    lines = set(have.split("\n"))
    new = [row for row in rows if row not in lines]
    if new:
        with ledger.open("a", encoding="utf-8") as f:
            f.write(("" if have.endswith("\n") else "\n") + "\n".join(new) + "\n")
    say(f"appended {len(new)} row{'' if len(new) == 1 else 's'} to {ledger}"
        + (f" ({len(rows) - len(new)} were already there)" if len(new) < len(rows) else ""))
    if not written:
        say("no brief to write: no finalist finished vetting" + (
            "; a re-vet reached no verdict and recorded nothing" if result.get("unfinished") else ""))
    return written, ledger, len(new)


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
    size = [f"{result[key]} {label}" for key, label in (("rounds", "round(s)"), ("candidatesScreened", "candidates screened")) if result.get(key) is not None]
    if result.get("searchesUsed") is not None:
        size.append(f"{result['searchesUsed']} of {result.get('searchBudget', '?')} searches and {result.get('venueLookupsUsed', 0)} venue lookups")
    if size:
        lines.append("the run: " + ", ".join(size))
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
             if isinstance(funnel.get(key), int) and (key != "carriedOver" or funnel[key])]
    if steps:
        aside = [f"{funnel[key]} {label}" for key, label in (("unproven", "left unproven"), ("held", "held"), ("killed", "killed"))
                 if isinstance(funnel.get(key), int) and funnel[key]]
        lines.append("the funnel: " + ", ".join(steps) + (f" (of the vetted: {', '.join(aside)})" if aside else ""))
    missed = {gate: count for gate, count in (funnel.get("gateFailures") if isinstance(funnel.get("gateFailures"), dict) else {}).items() if isinstance(count, int)}
    if missed:
        lines.append("gates the vetted finalists missed: " + ", ".join(f"{gate} {count}" for gate, count in sorted(missed.items(), key=lambda kv: (-kv[1], kv[0]))))
    if isinstance(funnel.get("vetted"), int) and funnel["vetted"] and funnel.get("clearedVetting") == 0:
        # clearedVetting counts every finalist that cleared its gates, whatever the run did with it next, so zero means
        # each one was killed, held, or left unproven in vetting.
        lines.append("no finalist cleared vetting: after two such launches in a row, stop and report "
                     + ("these gates" if missed else "what killed or held them") + " rather than launch again")
    if result.get("searchRefused"):
        lines.append("searches were refused: the search tool's own budget is gone, so another launch now would meet the same wall")
    repeats = listed("ledgerRepeats")
    if repeats:
        lines.append(f"dropped for repeating a ledger idea ({len(repeats)}; the ledger has the idea, so only one carried over from an earlier launch gets a row, which says so, "
                     "and none when another run's verdict on it is in the ledger already): " + "; ".join(
            f"{one(r.get('name') or '?', 60)} = {one(r.get('repeats'), 70)} (found by the {r.get('foundBy') or 'ledger check'})" for r in repeats))
    unvetted = listed("unvetted")
    if unvetted:
        lines.append(f"survived the quick screen and were never vetted ({len(unvetted)} returned in unvetted, for a relaunch to pass as carryOver): {named(unvetted)}")
    for key, label, why in (("unproven", "unproven, for a test to settle (its brief has the first experiment)", "reason"),
                            ("held", "held on a question a person has to settle", "reason"), ("unfinished", "re-vets that reached no verdict, and recorded nothing", "why")):
        for item in listed(key):
            lines.append(f"{label}: {one(item.get('name') or '?', 60)}: {one(item.get(why), 300)}")
    unused = result.get("territoriesUnused")
    if isinstance(unused, list) and unused:
        lines.append(f"territories drawn and never scanned: {len(unused)} (in territoriesUnused, for a relaunch to use first)")
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output", help="the workflow's output file: the one its completion notification names")
    parser.add_argument("--project", default=".", help="the directory that holds ideas/ (default: the current directory)")
    parser.add_argument("--also-ledger", action="append", default=[], metavar="PATH",
                        help="another copy of the ledger whose rows count as recorded when looking for an idea another run vetted too, "
                             "such as the default branch's (git show origin/main:ideas/LEDGER.md > file); read only, and may be given more than once")
    args = parser.parse_args()

    try:
        result = load_result(args.output)
    except (OSError, ValueError) as error:
        print(f"{args.output}: {error}", file=sys.stderr)
        return 2
    try:
        also = [Path(path).read_text(encoding="utf-8") for path in args.also_ledger]
    except (OSError, ValueError) as error:
        # ValueError: a file that isn't UTF-8, such as one PowerShell's ">" wrote as UTF-16.
        print(f"nothing was saved: --also-ledger: {error}", file=sys.stderr)
        return 2
    done = []
    twice = []

    def say(line):
        done.append(line)
        print(line)

    def warn(line):
        # Loud: on stderr as it is found, and again among what the reply has to say.
        twice.append(line)
        print(f"WARNING: {line}", file=sys.stderr)

    try:
        written, ledger, appended = save(result, args.project, say, also, warn)
    except CannotSave as error:
        print(f"nothing was saved: {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as error:
        # A sandbox that keeps the shell from writing, or a ledger that can't be read. What was written before the
        # failure is listed above; the rest is for the conversation to write with its own tool.
        print(f"stopped at: {error}. " + ("Everything listed above was saved; " if done else "Nothing was saved; ")
              + "write what is missing with your file-writing tool: each brief character for character as the workflow returned it, "
              "and its ledgerMarkdown appended to ideas/LEDGER.md as returned.", file=sys.stderr)
        return 2
    told = [f"vetted by two runs: {line}" for line in twice] + summary(result)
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
