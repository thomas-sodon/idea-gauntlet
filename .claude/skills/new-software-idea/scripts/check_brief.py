#!/usr/bin/env python3
"""Check an idea brief before it is published, the way the pipeline that builds it will read it.

A brief that passed goes to claude-code-pipeline, whose /start-product command decides from the
brief's header and the ledger beside it whether to build the idea. This script reads a brief the
same way and reports what would go wrong: a header field that can't be found, a verdict that reads
as passed when the ledger says otherwise (or the reverse), a section the design stages rely on
that is missing, a link that breaks once the brief is copied.

It prints how the brief reads ("passed" or "not passed"), then each problem. Problems make it exit
with status 1; notes don't.

Usage:
    python3 check_brief.py ideas/2026-11-12-example.md
    python3 check_brief.py ideas/2026-11-12-example.md --ledger ideas/LEDGER.md
    python3 check_brief.py ideas/*.md --ledger ideas/LEDGER.md --header-only   # briefs written before the current template
    python3 check_brief.py ideas/2026-11-12-example.md --ledger ideas/LEDGER.md --others   # and that no older brief now disagrees

The ledger itself and its index are skipped when a pattern like ideas/*.md picks them up.
"""

import argparse
import re
import sys
from pathlib import Path

# How a Verdict value may begin. Only the first two read as passed, and only without "runner-up".
OPENINGS = ("Passed vetting", "Passed with caveats", "Killed", "Did not pass", "Not red-teamed", "Not confirmed",
            "Not chosen", "Not vetted", "Unvetted", "Superseded")
HEADER_FIELDS = ("Verdict", "Copy rule", "Open source", "Assumed builder")
SECTIONS = ("What the build must keep", "The problem", "The idea", "The data", "Why now", "Closest alternatives and the gap", "MVP",
            "Customers and revenue", "Risks and kill criteria", "Vetting record")
MUST_KEEP = ("Open source", "The data", "Free and paid", "No person per customer", "Outreach", "Launch scope", "Conditions of the verdict")
LONG = 3600  # words; the template aims for 2,700-3,200
# Since this day the terms of every core dependency are read, and the operator's liability bounded, before an idea passes.
TERMS_READ_SINCE = "2026-11-23"
# The fork section's heading under each copy rule: the default, data is the product, copies help, and private source.
FORK_SECTIONS = ("What a fork would take", "Why copies don't take the revenue", "Why copies help", "What a clone would take")
# The sentences that tell the design stages which part of a brief binds the build and which part doesn't.
BINDING = "the verdict holds only while every line here holds"
NOT_BINDING = "Nothing from here on is a requirement"
# A brief is ideas/<date>-<slug>.md; the ledger and its index sit beside the briefs and aren't briefs.
BRIEF_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}-.+\.md$")
TEMPLATE = Path(__file__).resolve().parent.parent / "references" / "brief-template.md"


def template_placeholders():
    """Every "<...>" the brief template asks its writer to replace, innermost ones where they nest.

    Read from the template itself: a brief may hold a "<slug>" or an "<email>" of its own in prose, and
    only text the template put there is a placeholder left unfilled.
    """
    try:
        text = TEMPLATE.read_text(encoding="utf-8")
        block = text[text.index("```markdown"):].split("```")[1]
    except (OSError, ValueError, IndexError):
        return None
    return set(re.findall(r"<[^<>\n]*>", block))


def placeholders_left(body):
    """The template's placeholders still in a brief, in the order they appear."""
    known = template_placeholders()
    spans = re.findall(r"<[^<>\n]*>", body)
    if known is None:  # the script was copied without the template: fall back to what a placeholder usually looks like
        return [s for s in spans if re.match(r"<[a-z][^<>]*\s[^<>]*>$", s) and not re.match(r"<https?:", s)]
    return [s for s in spans if s in known]


def header(text):
    """The title and the lines after it, up to the first "## " heading."""
    lines = []
    for line in text.splitlines():
        if line.startswith("## "):
            break
        lines.append(line)
    return lines


def fields(head):
    """Header fields: "**Name:** value", joined by " · "; a value runs to the next " · **" or the end of its line."""
    found = {}
    for line in head[1:]:
        for part in re.split(r" · (?=\*\*)", line):
            match = re.match(r"\*\*([^*]+):\*\*\s*(.*)", part.strip())
            if match:
                found.setdefault(match.group(1), match.group(2).strip())
    return found


def reads_as(verdict):
    """How /start-product classifies a Verdict value."""
    if verdict is None:
        return "no verdict"
    passed = verdict.lower().startswith("passed") and not re.search(r"runner[- ]up", verdict, re.I)
    return "passed" if passed else "not passed"


def working_name(title):
    """The title up to its first ":" or " (", or None when it has neither."""
    text = title[2:] if title.startswith("# ") else title
    cut = re.search(r":| \(", text)
    return text[: cut.start()].strip() if cut else None


def ledger_rows(ledger_text, name):
    """The idea's rows, oldest first: those whose Idea cell starts with the name followed by ":" or " (".

    Rows are read as the skill's other scripts read them (ledger_cells), so a row typed with an
    indent, tabs, or a date like 2026-1-9 is still one of the idea's rows.
    """
    opening = re.compile(re.escape(name) + r"(:| \()", re.I)
    return [line for line in ledger_text.splitlines() if (cells := ledger_cells(line)) and opening.match(cells[1])]


def pipeline_finds(row, name):
    """Whether the pipeline that builds an idea would find this row: it greps for lines that start "| YYYY-MM-DD | Name:" or "... | Name (". """
    return bool(re.match(r"\| *[0-9]{4}-[0-9]{2}-[0-9]{2} *\| *" + re.escape(name) + r"(:| \()", row, re.I))


# What a ledger row's Status cell holds. The three scripts that read the ledger find the row's columns from it.
STATUS_CELL = re.compile(r"(?:selected|runner-up|scanned|killed: \S.*)$", re.I)


def ledger_cells(line):
    """One ledger row as (date, idea, status, domain, note, fault), or None for any other line.

    The table has five cells, split here on the pipes the row doesn't escape ("\\|" stays in its cell).
    A pipe typed inside the Idea adds a cell and shifts every column after it, and a cell left out
    shifts them the other way, so the columns aren't counted off. In a row with n cells too many,
    the Status has moved at most n cells to the right: it is the third cell if that reads as a
    status (the pipes are in the Note), else the cell n to the right of it (they are in the Idea),
    else the first cell between the two that does. In a row with cells missing it is the third cell
    or the one after it, else the second (the Date or the Idea was left out). The Idea is what lies
    between the Date and the Status, the Domain is the cell after the Status, and the Note is the
    rest. A row with no such cell is read by position, and a cell the row lacks comes back empty.

    fault is empty for a row with five cells and its Status in the third; otherwise it says what is
    off, for the caller to pass on, since such a row may still have been misread (five cells with
    the Status fourth is a pipe in the Idea and no Note, or the Status and the Domain swapped). The
    header, the separator, and a line of fewer than four cells with neither a date in front nor a
    status after its first cell (another table's row) are not rows. draw_seeds.py,
    ledger_index.py, and check_brief.py each carry this function, word for word, so that each
    still runs on its own.
    """
    line = line.strip()
    if not line.startswith("|"):
        return None
    cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", re.sub(r"(?<!\\)\|$", "", line[1:]))]
    found = len(cells)
    dated = bool(re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", cells[0]))
    if found < 2 or not any(cells) or cells[0].lower() == "date" or all(re.fullmatch(r":?-+:?", c) for c in cells):
        return None  # not a row, or the header or the separator row
    if found < 4 and not dated and not any(STATUS_CELL.match(c) for c in cells[1:]):
        return None  # another table's row
    cells += [""] * (4 - found)  # a row with a cell missing still has its Date and its Idea
    extra = max(found - 5, 0)
    order = [2, 2 + extra, *range(3, 2 + extra)] if extra else [*range(2, found - 1), *([1] if found < 5 else [])]
    at = next((i for i in order if STATUS_CELL.match(cells[i])), 2)
    date, idea = cells[0], " | ".join(cells[1:at])
    if at == 1 and not dated:
        date, idea = "", cells[0]  # the Date was left out, not the Idea
    fault = ""
    if found != 5:
        fault = f"{found} cells instead of 5 ({'a pipe inside a cell?' if found > 5 else 'a cell missing?'})"
    elif at != 2:
        fault = "its Status is the fourth cell, not the third (a pipe inside the Idea and no Note, or the Status and the Domain swapped?)"
    return date, idea, cells[at], cells[at + 1], " | ".join(cells[at + 2:]), fault


def status_of(row):
    cells = ledger_cells(row)
    return cells[2].lower() if cells else ""


def brief_linked(row):
    """The file name of the brief a ledger row links, or None."""
    link = re.search(r"\[brief\]\(([^)\s]+)\)", row)
    return Path(link.group(1)).name if link else None


def bullet(text, label):
    """The text of a "- **Label:** ..." bullet with the indented lines under it, or None."""
    match = re.search(r"^- \*\*" + re.escape(label) + r":\*\*[ \t]*(.*(?:\n[ \t]+\S.*)*)", text, re.M)
    return match.group(1).strip() if match else None


def check(text, ledger_text=None, header_only=False, file_name=None):
    """Return (how the brief reads, problems, notes). With the brief's file name, an earlier brief of an idea
    that was judged again is told apart from the brief its newest ledger row links."""
    problems, notes = [], []
    head = header(text)
    if not head or not head[0].startswith("# "):
        return "no verdict", ['the first line is not a "# <Working name>: <pitch>" title'], notes
    name = working_name(head[0])
    if not name:
        problems.append('the title has no working name: it needs a ":" or " (" after the name')
    found = fields(head)
    verdict = found.get("Verdict")
    reading = reads_as(verdict)
    # Only a brief that passed (chosen, or a runner-up that can be promoted) is built from. For an idea that was
    # killed or set aside, what the design stages need is worth a note, not a failure: nobody builds from it, and
    # its vetter had no reason to design the build.
    buildable = (verdict or "").lower().startswith("passed")
    for field in HEADER_FIELDS:
        if field not in found:
            # Every brief keeps the header's fields under their own names, whatever its outcome: the ledger, the
            # index, and the next vetter of the idea read them.
            serious = field in ("Verdict", "Assumed builder") or not header_only
            (problems if serious else notes).append(
                f"the header has no **{field}:** field" + ("" if field == "Verdict" else " (the pipeline reads it by name)"))
    if verdict is not None:
        if not verdict.startswith(OPENINGS) and not header_only:
            problems.append(f'the Verdict value begins "{verdict[:40]}"; it has to begin with one of: {", ".join(OPENINGS)}')
        if "**" in verdict:
            problems.append("the Verdict value holds bold text, which ends the field early for the pipeline")
        if verdict.lower().startswith("passed") and reading == "not passed" and not re.match(r"passed with caveats, as the runner-up", verdict, re.I):
            problems.append('the Verdict value starts with "Passed" but mentions a runner-up, so it reads as not passed; '
                            'a chosen idea\'s verdict never mentions one')

    if ledger_text is not None and name:
        rows = ledger_rows(ledger_text, name)
        seen = [row for row in rows if pipeline_finds(row, name)]
        if len(seen) < len(rows):
            unseen = [row for row in rows if row not in seen]
            line = (f"{len(unseen)} of the ledger's rows for {name} would not be found by the pipeline, which reads only lines that start "
                    f'"| YYYY-MM-DD | {name}" with no indent ({unseen[-1].strip()[:60]})')
            decides = status_of(seen[-1]) if seen else None
            if decides != status_of(rows[-1]):
                # The pipeline would decide from the rows it does find: an older verdict, or none at all.
                problems.append(f'{line}: it would go by {f"the row that says {chr(34)}{decides}{chr(34)}" if seen else "no row at all"}, not by the '
                                f'newest, which says "{status_of(rows[-1])}"; retype that row\'s date or indent, and nothing else in it')
            else:
                notes.append(f"{line}; the newest row is one it does find, so its decision is the same")
        if not rows:
            notes.append(f'the ledger has no row whose idea starts with "{name}:" or "{name} (" yet')
        else:
            newest = status_of(rows[-1])
            linked = brief_linked(rows[-1])
            later = bool(file_name and linked and linked != file_name)
            superseded = (verdict or "").startswith("Superseded")
            mark = f'put "Superseded <date> by {linked}: " in front of its Verdict value' if later else ""
            if reading == "passed" and newest != "selected":
                # A later kill or runner-up row overrides a brief that says it passed, and the brief can travel without its ledger.
                problems.append(f'the verdict reads as passed, but the newest ledger row for {name} says "{newest}"' + (
                    f": the idea was judged again in {linked}, so {mark}" if later else ""))
            elif reading != "passed" and newest == "selected" and not superseded:
                if later:
                    notes.append(f"this is an earlier brief of {name}: the newest ledger row is selected and links {linked}; {mark}")
                else:
                    problems.append(f'the verdict reads as {reading}, but the newest ledger row for {name} says "selected"')
            elif reading == "passed" and later:
                notes.append(f"the newest ledger row for {name} links a later brief ({linked}); if that brief replaces this one, {mark}")

    generated = re.match(r"\d{4}-\d{2}-\d{2}", (found.get("Generated") or "").strip())
    if reading == "passed" and generated and generated.group(0) < TERMS_READ_SINCE:
        # The pipeline still builds it. The person should know what wasn't checked before they do.
        notes.append(f"this brief passed before {TERMS_READ_SINCE}, when the terms of an idea's dependencies weren't read and its operator's liability "
                     "wasn't bounded before it passed (two such ideas were blocked mid-build): vet the idea again before building it"
                     + ("" if header_only else '; a brief written to that template has no "The data" section, so check it with --header-only'))
    elif reading == "passed" and (found.get("Copy rule") or "").lower().startswith("free for most") and not header_only:
        notes.append('this brief passed under "free for most", whose fork test was a gate that today\'s default only scores, so its copy rule is no '
                     'reason to vet it again; a brief written to that template has no "The data" section, so check it with --header-only')
    elif reading == "passed" and (found.get("Copy rule") or "").lower().startswith("private source"):
        # /start-product knows this rule: no warning, and it recommends a private repository and no open-source licence.
        notes.append('this brief passed under private source: build it in a private repository (/start-product recommends one, and no '
                     'open-source licence); the verdict assumes the code is never published')
    if header_only:
        return reading, problems, notes

    body = text
    found_so_far = len(problems)
    headings = re.findall(r"^## (.+?)\s*$", body, re.M)
    # A heading may carry a note after the name ("## Why copies don't take the revenue (failed)").
    def has(section):
        return any(h == section or h.startswith(section + " ") for h in headings)

    for section in SECTIONS:
        if not has(section):
            problems.append(f'the "## {section}" section is missing')
    if not any(has(section) for section in FORK_SECTIONS):
        problems.append('the fork section ("## What a fork would take", or under an opt-in copy rule "## Why copies don\'t take the revenue", '
                        '"## Why copies help", or "## What a clone would take") is missing')
    if has("What the build must keep") and BINDING.lower() not in body.lower():
        problems.append(f'"What the build must keep" doesn\'t open with the template\'s sentence ("Requirements, not descriptions: {BINDING}."), '
                        "which is what tells the design stages its lines are rules")
    if has("Vetting record") and NOT_BINDING.lower() not in body.lower():
        problems.append(f'"Vetting record" doesn\'t open with the template\'s sentence ("How the idea was judged. {NOT_BINDING}.")')
    for label in MUST_KEEP:
        if has("What the build must keep") and not bullet(body, label):
            problems.append(f'"What the build must keep" has no **{label}:** line, or the line is empty')
    for label in ("Sources", "What a copy can't collect again", "Depends on", "Before any code", "Stop if", "Red team", "Legal", "First experiment",
                  "Revenue ceiling", "Hands-off path"):
        if not bullet(body, label):
            problems.append(f"there is no **{label}:** line, or the line is empty")
    left = placeholders_left(body)
    if left:
        (problems if reading == "passed" else notes).append(
            f"{len(left)} template placeholder{'s are' if len(left) > 1 else ' is'} left in the text, such as {left[0][:60]}")
    for link in sorted(set(re.findall(r"\]\((?!https?://|#|mailto:)([^)\s]+)\)", body))):
        problems.append(f'the link "{link}" is relative: it breaks when the brief is copied into the product\'s repository')

    if reading == "passed":
        red = bullet(body, "Red team") or ""
        if re.match(r"\(?(pending|not finished|not run)\b", red, re.I):
            problems.append(f'the verdict reads as passed, but the Red team line says "{red[:40]}"')
        stop = bullet(body, "Stop if") or ""
        if stop and not placeholders_left(stop) and not re.search(r"\d", stop):
            problems.append('the "Stop if" line has no number: each stop needs a threshold, a denominator, and a day')
        before = bullet(body, "Before any code")
        if before is not None and before.lower().rstrip(".") != "none" and not re.search(r"\d+ checks? open before any code", verdict or "", re.I):
            notes.append('checks are open under "Before any code"; say how many at the start of the verdict\'s caveats ("N checks open before any code")')
    words = len(body.split())
    if words > LONG:
        notes.append(f"the brief is {words:,} words; the template aims for 2,700-3,200")
    if not buildable and len(problems) > found_so_far:
        missing = problems[found_so_far:]
        del problems[found_so_far:]
        notes.append(f"{len(missing)} part{'s' if len(missing) > 1 else ''} of the template that a build needs "
                     f"{'are' if len(missing) > 1 else 'is'} missing or unfilled, which matters only if the idea is vetted again and passes: "
                     + "; ".join(missing[:3]) + ("; ..." if len(missing) > 3 else ""))
    return reading, problems, notes


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("briefs", nargs="*", help="brief files to check (none is allowed with --others)")
    parser.add_argument("--ledger", help="the ledger beside the briefs; checks that the verdict and the newest row agree")
    parser.add_argument("--header-only", action="store_true",
                        help="check only what /start-product reads (title, header fields, verdict, ledger); for briefs written before the current template")
    parser.add_argument("--others", action="store_true",
                        help="with --ledger: also check, header only, every other brief beside the ledger, in case a row just "
                             "appended overrides an older brief's verdict")
    args = parser.parse_args()
    if args.others and not args.ledger:
        parser.error("--others needs --ledger")
    if not args.briefs and not args.others:
        parser.error("name at least one brief, or pass --ledger with --others")

    ledger_text = None
    if args.ledger:
        path = Path(args.ledger)
        if not path.exists():
            print(f"no ledger at {path.resolve()}", file=sys.stderr)
            return 2
        ledger_text = path.read_text(encoding="utf-8")

    failed = False
    named = set()
    for name in args.briefs:
        path = Path(name)
        if not path.exists():
            print(f"{name}: no such file")
            failed = True
            continue
        if args.ledger and path.resolve() == Path(args.ledger).resolve() or path.name in ("LEDGER.md", "ledger-index.md"):
            continue  # ideas/*.md picks these up; they aren't briefs
        named.add(path.resolve())
        reading, problems, notes = check(path.read_text(encoding="utf-8"), ledger_text, args.header_only, path.name)
        print(f"{name}: reads as {reading}" + ("" if problems else "; no problems"))
        for problem in problems:
            print(f"  problem: {problem}")
        for note in notes:
            print(f"  note: {note}")
        failed = failed or bool(problems)
    if args.others:
        # A row appended for one idea can change what the pipeline makes of another idea's brief: a re-vet that
        # overturns an earlier pass, or a new idea that took a working name the ledger already held.
        others = [p for p in sorted(Path(args.ledger).parent.glob("*.md")) if BRIEF_NAME.match(p.name) and p.resolve() not in named]
        clean = 0
        for path in others:
            reading, problems, notes = check(path.read_text(encoding="utf-8"), ledger_text, True, path.name)
            # An older brief of an idea that was judged again gets a line even when nothing is wrong with it: it
            # still has to be marked superseded.
            earlier = [n for n in notes if "Superseded <date>" in n]
            if not problems:
                clean += 1
                if not earlier:
                    continue
            print(f"{path}: reads as {reading}")
            for problem in problems:
                print(f"  problem: {problem}")
            for note in earlier:
                print(f"  note: {note}")
            failed = failed or bool(problems)
        print(f"{len(others)} other brief{'' if len(others) == 1 else 's'} beside the ledger: {clean} with no problems")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
