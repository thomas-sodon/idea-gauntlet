#!/usr/bin/env python3
"""Check a strategy brief before it is saved, the way the people and the software after it will read it.

A brief is read by the person, by later runs of this skill (through the ledger beside it), and, when
the person hands a brief that passed to claude-code-pipeline, by that pipeline's /start-product
command, which decides from the brief's header and the ledger whether to build. This script reads a
brief the same way and reports what would go wrong: a header field that can't be found, a verdict
that reads as passed when the ledger says otherwise (or the reverse), a header that would let a
private strategy be built in public, a section the design stages rely on that is missing, a link
that breaks once the brief is copied, a return the brief calls "guaranteed".

In its messages "the pipeline" is that build pipeline, never this skill's own workflow.

It prints how the brief reads ("passed" or "not passed"), then each problem. Problems make it exit
with status 1; notes don't. A brief that isn't there or can't be read (a directory, or a file saved
in an encoding other than UTF-8) gets one line that says so and counts as a problem, whether it was
named or --others picked it up, and the other briefs are still checked. A ledger that isn't there or
can't be read the same way ends the check with status 2 and one line that says what to pass.

Usage:
    python3 check_brief.py strategies/2026-11-12-example.md
    python3 check_brief.py strategies/2026-11-12-example.md --ledger strategies/LEDGER.md
    python3 check_brief.py strategies/*.md --ledger strategies/LEDGER.md --header-only   # only what /start-product reads
    python3 check_brief.py strategies/2026-11-12-example.md --ledger strategies/LEDGER.md --others   # and that no older brief now disagrees

The ledger, its index, and the operator's profile (operator.md) are skipped when a pattern like
strategies/*.md picks them up.
"""

import argparse
import re
import sys
from pathlib import Path

# How a Verdict value may begin. Only the first two read as passed, and only without "runner-up".
OPENINGS = ("Passed vetting", "Passed with caveats", "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Unvetted", "Superseded")
HEADER_FIELDS = ("Verdict", "Repository", "Copy rule", "Open source", "Assumed builder", "For", "Form", "Model", "Venue", "Edge", "Capital",
                 "Money at risk", "Exposure", "Tax")
# How three header fields begin on every brief, whatever its outcome. The pipeline reads the first two by name and
# then recommends a private repository and no open-source license; the third is where a reader looks before publishing.
PRIVATE_WORDING = (("Copy rule", "Private source"), ("Open source", "No: private repository"), ("Repository", "Private"))
# Fields whose absence is a problem even under --header-only: the pipeline decides from them, or the build stays private by them.
ALWAYS = ("Verdict", "Assumed builder", "Repository", "Copy rule", "Open source")
# Fields /start-product reads by name.
READ_BY_NAME = ("Copy rule", "Open source", "Assumed builder", "For", "Form", "Model")
SECTIONS = ("What the build must keep", "The opportunity", "The strategy", "Why it persists", "Why now", "What a clone would take", "MVP",
            "Customers and revenue", "Money at risk", "Where the operator's name appears", "Tax and records", "Risks and kill criteria",
            "Vetting record")
MUST_KEEP = ("Private", "Own account and identity", "Venue terms", "Market conduct", "Own information", "Capital limit", "Stops", "Keys", "Records",
             "Launch scope", "Conditions of the verdict")
# Bullets a build, a test, or the person's decision is read from.
REQUIRED = ("Payer", "Return arithmetic", "When it loses", "Hands-off path", "First experiment", "Maximum loss", "Worst realistic case",
            "What the operator owes", "Public trace", "Tax treatment", "What this makes the operator", "Ask a tax professional", "Depends on",
            "Stack sketch", "Out of scope for v1", "Before publishing anything", "Decay risk", "Legal", "Before any code", "Red team", "Stop if")
# The five of them /start-product reads by name under one heading, so each has to stand under that heading.
READ_UNDER = {"Stack sketch": "MVP", "Out of scope for v1": "MVP", "First experiment": "Customers and revenue",
              "Stop if": "Risks and kill criteria", "Legal": "Risks and kill criteria"}
# What somebody tests from in an unproven brief, so these lines matter before any re-vet.
TEST_LINES = ("First experiment", "Before any code", "Stop if")
# The scorecard's rows, in the template's order.
DIMENSIONS = ("Evidence", "Persistence", "Net return", "Access", "Bounded loss", "Privacy", "Hands-off", "Copy-safe", "Feasibility", "Why now")
# The two rows that only rank. Every other row is a gate: a strategy passes with 3 or more on each of them.
RANK_ONLY = ("Copy-safe", "Why now")
GATE = 3
# How a Red team line begins when no red team ran, or none finished, in the workflow's words ("pending", "not run",
# "not finished") and in the plain ones a brief written by hand may use ("No red team ran", "None ran", "Not
# red-teamed", "The red team did not run", "Was not run", "Didn't run"). "None of the brief's sources failed" is not
# that: "none" alone counts only where the line or its clause ends with it. "The red team did not run into a failed
# source" is not that either, since it opens with what a red team found: "did not run" and "was not run" count
# however the line goes on (why, when, where, by whom, or nothing), except where "run" takes an object or belongs
# to a phrase of its own ("did not run a search that ...", "did not run into", "did not run out of").
NO_RED_TEAM = re.compile(r"\(?(?:(?:pending|not finished|not (?:yet )?run|not red-?teamed|skipped|n/a|(?:no red team|none) (?:ran|was run|has run))\b"
                         r"|(?:the )?(?:red[- ]?team )?(?:did not|didn\W?t|was not) run\b"
                         r"(?!\s+(?:into|out|across|up|short|afoul|down|over|through|again|a|an|any|the|its|every|all|more|further|new|no)\b)"
                         r"|none\s*(?:[.;:,(]|$))", re.I)
# The template's fixed texts, word for word as the template and the workflow hold them: the section each stands in,
# whether it opens or closes that section, the text, and what it is there to tell the reader.
FIXED = (
    ("What the build must keep", "open",
     "Requirements, not descriptions: the verdict holds only while every line here holds.",
     "which is what tells the design stages its lines are rules"),
    ("Customers and revenue", "open",
     "Nothing is sold and there are no customers; the heading is the one the build pipeline reads the first experiment from.",
     "which is what tells a reader of that heading that nothing is sold"),
    ("Where the operator's name appears", "open",
     "Private here means not public. The venue sees every order and payout, reports to its regulators and the tax authority, and a court can order its records produced; a private repository changes none of that.",
     "which is what keeps private from being read as hidden"),
    ("Tax and records", "close",
     "The income is reported; nothing here depends on it going unreported. These lines say what public sources say; they are questions for a tax professional, not advice.",
     "which is what says the income is reported and the lines are not advice"),
    ("Vetting record", "open",
     "How the strategy was judged. Nothing from here on is a requirement.",
     "which is what tells the design stages the rest binds nothing"),
)
# The research line stands under the header of every brief: these words, the date the sources were read, then the rest.
RESEARCH_OPENS = "Research from public sources read on "
RESEARCH_REST = ". Not investment, legal, or tax advice. A pass means these checks found no block; it does not mean the strategy is lawful or suitable for you, or that it will make money."
# Two words a brief may quote or deny and never say for itself, and what counts as denying. A word ends where its
# letters and digits end. An underscore joins it to a name only with a letter or digit on its far side (guaranteed_rate,
# min_guaranteed), and a name is not the word: the underscores of an emphasis ("_guaranteed_", "__risk-free__") hide nothing.
OPENS = r"(?<![^\W_])(?<![^\W_]_)"  # no letter or digit before the word, or before an underscore in front of it
CLOSES = r"(?![^\W_])(?!_[^\W_])"  # and none after it, or after an underscore behind it
PROMISES = (("guaranteed", re.compile(OPENS + r"guaranteed" + CLOSES, re.I)), ("risk-free", re.compile(OPENS + r"risk[-\u2010\u2011 ]free" + CLOSES, re.I)))
NEGATIONS = ("no", "not", "never", "nothing", "isn't", "aren't", "cannot", "can't", "without")
NEGATED = re.compile(r"(?<![\w'])(?:" + "|".join(re.escape(word) for word in NEGATIONS) + r")(?![\w'])", re.I)
LINKED = re.compile(r"https?://|\]\(")
# One use of "guaranteed" is no promise of a return: "guaranteed delivery", the name of a way to tender shares into an
# offer (a "notice of guaranteed delivery", the "guaranteed delivery procedures"). A brief on a tender offer has to be
# able to say it plainly, so the word is left alone when "delivery" follows it at once, in any case, with spaces, one
# hyphen, or one line break between the two, and "of" does not follow "delivery". The term names a procedure and takes
# no object. "Guaranteed delivery of profits" says that something will be delivered for certain, which is the promise
# this check is for, and what stands after "of" is not read, because no list of things that may be delivered would
# keep every return out. So a document's title such as "Notice of Guaranteed Delivery of Shares" goes in double
# quotes, like any other source's words. The "of" is found on the next line too, and behind the mark that closes an
# emphasis ("**guaranteed delivery** of income"). Nothing else is spared: "guaranteed deliveries", "guaranteed,
# delivery", "guaranteed fast delivery", and the two words with a blank line or a list marker between them are all
# still reported.
GAP = r"(?:[ \t]+|[ \t]*\n[ \t]*)"  # spaces, or one line break with the spaces around it: a wrapped sentence, never a new paragraph
TERM_OF_ART = re.compile(r"guaranteed(?:" + GAP + r"|[-\u2010\u2011])delivery(?![^\W_])(?![*_`]*" + GAP + r"of\b)", re.I)
LONG = 3400  # words; the template aims for about 3,000 at most
# A brief is strategies/<date>-<slug>.md. The ledger, its index and the index's parts, and the operator's profile sit beside the briefs and aren't briefs.
BRIEF_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}-.+\.md$")
NOT_A_BRIEF = re.compile(r"^(?:LEDGER|operator|ledger-index(?:\.part-\d+)?)\.md$")
TEMPLATE = Path(__file__).resolve().parent.parent / "references" / "brief-template.md"


def template_placeholders():
    """Every "<...>" the brief template asks its writer to replace, innermost ones where they nest.

    Read from the template itself: a brief may hold a "<ticker>" or an "<email>" of its own in prose, and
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
    """The strategy's rows, oldest first: those whose Strategy cell starts with the name followed by ":" or " (".

    Rows are read as the skill's other scripts read them (ledger_cells), so a row typed with an
    indent, tabs, or a date like 2026-1-9 is still one of the strategy's rows.
    """
    opening = re.compile(re.escape(name) + r"(:| \()", re.I)
    return [line for line in ledger_text.splitlines() if (cells := ledger_cells(line)) and opening.match(cells[1])]


def pipeline_finds(row, name):
    """Whether the pipeline that builds a strategy would find this row: it greps for lines that start "| YYYY-MM-DD | Name:" or "... | Name (". """
    return bool(re.match(r"\| *[0-9]{4}-[0-9]{2}-[0-9]{2} *\| *" + re.escape(name) + r"(:| \()", row, re.I))


# The next two definitions are the new-software-idea skill's, word for word, and draw_seeds.py and ledger_index.py
# beside this file carry the same copy (a test compares them). Their wording is that skill's too: where it says Idea
# and Domain, this ledger's columns are Strategy and Family.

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


def sections(text):
    """The brief's "## " sections in order, each as (heading, the text under it up to the next "## " heading).

    A curly apostrophe in a heading is read as a straight one, so "Where the operator’s name appears" is still that section.
    """
    parts = re.split(r"^## (.+?)[ \t]*$", text, flags=re.M)
    return [(parts[i].replace("\u2019", "'").strip(), parts[i + 1]) for i in range(1, len(parts) - 1, 2)]


def place(parts, section):
    """Where a section stands among the brief's sections, or None. A heading may carry a note after the name ("## MVP (replay only)")."""
    return next((i for i, (heading, _) in enumerate(parts) if heading == section or heading.startswith(section + " ")), None)


def flat(text):
    """Text with its line breaks and runs of spaces made single spaces, in lower case: a sentence wrapped over two lines is still that sentence."""
    return " ".join(text.split()).lower()


def has_research_line(text):
    """Whether the brief carries the research line: its opening words, the date the sources were read, and the fixed text after the date."""
    return bool(re.search(re.escape(flat(RESEARCH_OPENS)) + r" \S.{0,40}?" + re.escape(flat(RESEARCH_REST)), flat(text)))


def scorecard(text):
    """The scorecard's rows, as [(dimension, score cell)] in the order they stand: table rows whose first cell is a dimension's label.

    The label may be in bold or carry a note in parentheses. A row counts only with a score out of five in its second
    cell ("4/5"; the template's own "x/5" counts as a row, and is reported as a score not filled in).
    """
    rows = []
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip().strip("*_").strip() for c in line.strip().strip("|").split("|")]
        label = next((d for d in DIMENSIONS if cells[0] == d or cells[0].startswith(d + " (")), None)
        if label and len(cells) > 1 and re.match(r"\S+ ?/ ?5\b", cells[1]):
            rows.append((label, cells[1]))
    return rows


def plain_promises(text):
    """Each "guaranteed" or "risk-free" the brief says for itself, as (word, the sentence it stands in), in the order they appear.

    A source's word is left alone: one inside double quotes, straight or curly, or in a sentence that links its
    source. So is a denial: one of NEGATIONS standing before the word in its sentence ("no return is guaranteed";
    "guaranteed returns with no risk" denies nothing). So is the tender-offer term "guaranteed
    delivery" (TERM_OF_ART), which may wrap onto the next line and is not followed by "of". A sentence ends at a
    full stop, question mark, or exclamation mark before a capital, a digit, or an opening quote (so "e.g. in" ends
    nothing, and a link in parentheses after the stop still belongs to its sentence); a header field and a table
    cell are each their own.
    """
    found = []
    lines = text.replace("\u2019", "'").splitlines()
    for number, line in enumerate(lines):
        quoted = [m.span() for m in re.finditer(r'"[^"]*"|\u201c[^\u201d]*\u201d', line)]
        ends = [m.end() for m in re.finditer(r"[.!?][\"\u201d')\]*_]*\s+(?=[A-Z0-9\"\u201c*_`])| · (?=\*\*)", line)]
        if line.lstrip().startswith("|"):
            ends += [m.end() for m in re.finditer(r"\|", line)]
        cuts = sorted({0, len(line), *ends})
        hits = sorted((hit.start(), word) for word, pattern in PROMISES for hit in pattern.finditer(line))
        for at, word in hits:
            if any(start < at < end for start, end in quoted):
                continue
            # The term may run over a line break, and so may the "of" that undoes it, so it is read from the word
            # through the two lines after it.
            if word == "guaranteed" and TERM_OF_ART.match("\n".join([line[at:], *lines[number + 1:number + 3]])):
                continue
            start = max(c for c in cuts if c <= at)
            sentence = line[start:min(c for c in cuts if c > at)].strip()
            # A denial stands before the word it denies: "with no risk" after "guaranteed returns" denies nothing.
            if not NEGATED.search(line[start:at]) and not LINKED.search(sentence):
                found.append((word, sentence))
    return found


def check(text, ledger_text=None, header_only=False, file_name=None):
    """Return (how the brief reads, problems, notes). With the brief's file name, an earlier brief of a strategy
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
    # Only a brief that passed (chosen, or a runner-up that can be promoted) is built from. For a strategy that was
    # killed or set aside, what the design stages need is worth a note, not a failure: nobody builds from it, and
    # its vetter had no reason to design the build.
    buildable = (verdict or "").lower().startswith("passed")
    for field in HEADER_FIELDS:
        if field not in found:
            # Every brief keeps the header's fields under their own names, whatever its outcome: the person, the
            # ledger, the index, and the next vetter of the strategy read them.
            serious = field in ALWAYS or not header_only
            (problems if serious else notes).append(
                f"the header has no **{field}:** field" + (" (the pipeline reads it by name)" if field in READ_BY_NAME else ""))
    # A strategy is private whatever its outcome, so these hold on every brief, under --header-only too: a brief
    # whose Copy rule begins any other way is taken by the pipeline for a product that may be built in public.
    for field, opening in PRIVATE_WORDING:
        value = found.get(field)
        if value is not None and not value.startswith(opening):
            problems.append(f'the **{field}:** value begins "{value[:40]}"; it has to begin "{opening}"' + (
                ": the build is private whatever is published later" if field == "Repository"
                else ", which is what makes the pipeline recommend a private repository"))
    if not has_research_line(text):
        problems.append(f'the research line is missing under the header ("{RESEARCH_OPENS}<YYYY-MM-DD>{RESEARCH_REST}")')
    if verdict is not None:
        if not verdict.startswith(OPENINGS) and not header_only:
            problems.append(f'the Verdict value begins "{verdict[:40]}"; it has to begin with one of: {", ".join(OPENINGS)}')
        if "**" in verdict:
            problems.append("the Verdict value holds bold text, which ends the field early for the pipeline")
        if verdict.lower().startswith("passed") and reading == "not passed" and not re.match(r"passed with caveats, as the runner-up", verdict, re.I):
            problems.append('the Verdict value starts with "Passed" but mentions a runner-up, so it reads as not passed; '
                            'a chosen strategy\'s verdict never mentions one')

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
            notes.append(f'the ledger has no row whose strategy starts with "{name}:" or "{name} (" yet')
        else:
            newest = status_of(rows[-1])
            linked = brief_linked(rows[-1])
            later = bool(file_name and linked and linked != file_name)
            superseded = (verdict or "").startswith("Superseded")
            mark = f'put "Superseded <date> by {linked}: " in front of its Verdict value' if later else ""
            if reading == "passed" and newest != "selected":
                # A later kill or runner-up row overrides a brief that says it passed, and the brief can travel without its ledger.
                problems.append(f'the verdict reads as passed, but the newest ledger row for {name} says "{newest}"' + (
                    f": the strategy was judged again in {linked}, so {mark}" if later else ""))
            elif reading != "passed" and newest == "selected" and not superseded:
                if later:
                    notes.append(f"this is an earlier brief of {name}: the newest ledger row is selected and links {linked}; {mark}")
                else:
                    problems.append(f'the verdict reads as {reading}, but the newest ledger row for {name} says "selected"')
            elif reading == "passed" and later:
                notes.append(f"the newest ledger row for {name} links a later brief ({linked}); if that brief replaces this one, {mark}")
    if header_only:
        return reading, problems, notes

    body = text
    found_so_far = len(problems)
    parts = sections(body)

    def under(section):
        """The text under a section's heading, or None when the brief has no such section."""
        at = place(parts, section)
        return None if at is None else parts[at][1]

    def line_of(label):
        """A required bullet's text. One the pipeline reads under a heading is looked for there; without that heading, anywhere."""
        home = under(READ_UNDER[label]) if label in READ_UNDER else None
        return bullet(body if home is None else home, label)

    for section in SECTIONS:
        if place(parts, section) is None:
            problems.append(f'the "## {section}" section is missing')
    stand = [(place(parts, section), section) for section in SECTIONS if place(parts, section) is not None]
    for (before, first), (after, second) in zip(stand, stand[1:]):
        if after < before:
            problems.append(f'the "## {second}" section stands before "## {first}"; the design stages read the sections in the template\'s order')
            break
    for section, side, sentence, why in FIXED:
        if under(section) is not None and flat(sentence) not in flat(under(section)):
            problems.append(f'"{section}" doesn\'t {side} with the template\'s text ("{sentence}"), {why}')
    for label in MUST_KEEP:
        if under("What the build must keep") is not None and not bullet(under("What the build must keep"), label):
            problems.append(f'"What the build must keep" has no **{label}:** line, or the line is empty')
    for label in REQUIRED:
        if not line_of(label):
            home = READ_UNDER.get(label)
            problems.append(f"there is no **{label}:** line" + (f' under "## {home}", where the pipeline reads it' if home and under(home) is not None else "")
                            + ", or the line is empty")
    if under("Vetting record") is not None:
        scored = scorecard(under("Vetting record"))
        order = list(dict.fromkeys(label for label, _ in scored))
        for dimension in DIMENSIONS:
            if dimension not in order:
                problems.append(f'the scorecard has no "{dimension}" row with a score out of 5 ("| {dimension} | 3/5 | the reason |")')
        if len(order) == len(DIMENSIONS) and order != list(DIMENSIONS):
            notes.append(f"the scorecard's rows are not in the template's order ({', '.join(DIMENSIONS)})")
        unscored = [label for label, score in scored if not re.match(r"[1-5] ?/ ?5\b", score)]
        if unscored and reading == "passed":
            notes.append(f"{len(unscored)} scorecard score{'s are' if len(unscored) > 1 else ' is'} not a number from 1 to 5, such as the one for {unscored[0]}")
        # A pass clears every gate, so a gated row the brief itself scores under the gate contradicts its verdict. The
        # workflow's script gates on the scores an agent returns and never reads this table, and an inline run has no
        # script. A runner-up that passed cleared the same gates, so it is held to this too. A score not filled in
        # stays the note above.
        if buildable:
            says = "reads as passed" if reading == "passed" else "says the strategy passed"
            for label, score in scored:
                low = re.match(r"([1-5]) ?/ ?5\b", score)
                if low and int(low.group(1)) < GATE and label not in RANK_ONLY:
                    problems.append(f"the verdict {says}, but the scorecard has {label} at {low.group(1)}/5, under its gate of {GATE}")
        # The workflow's script only ever moves the Repository line toward private. An inline run has no script, so
        # the one way that line can be wrong against the brief's own scorecard is caught here.
        copy_safe = re.match(r"([1-5]) ?/ ?5\b", next((score for label, score in scored if label == "Copy-safe"), ""))
        if copy_safe and int(copy_safe.group(1)) < 3 and (found.get("Repository") or "").startswith("Private while it is built"):
            problems.append(f"the Repository line says the code can be published afterwards, but the scorecard has Copy-safe at {copy_safe.group(1)}/5: "
                            'under 3, copies or publication would cost the edge, so the line has to begin "Private (recommended):"')
    left = placeholders_left(body)
    if left:
        (problems if reading == "passed" else notes).append(
            f"{len(left)} template placeholder{'s are' if len(left) > 1 else ' is'} left in the text, such as {left[0][:60]}")
    for link in sorted(set(re.findall(r"\]\((?!https?://|#|mailto:)([^)\s]+)\)", body))):
        problems.append(f'the link "{link}" is relative: it breaks when the brief is copied into another repository')

    if reading == "passed":
        red = bullet(body, "Red team") or ""
        if NO_RED_TEAM.match(red):
            problems.append(f'the verdict reads as passed, but the Red team line says "{red[:40]}"')
        stop = line_of("Stop if") or ""
        if stop and not placeholders_left(stop) and not re.search(r"\d", stop):
            problems.append('the "Stop if" line has no number: each stop needs a threshold, a denominator, and a day')
        worst = bullet(body, "Worst realistic case") or ""
        if worst and not placeholders_left(worst) and not re.search(r"\d", worst):
            problems.append('the "Worst realistic case" line has no number: it is a dollar figure, with the state of the world that produces it')
        before = bullet(body, "Before any code")
        if before is not None and before.lower().rstrip(".") != "none" and not re.search(r"\d+ checks? open before any code", verdict or "", re.I):
            notes.append('checks are open under "Before any code"; say how many at the start of the verdict\'s caveats ("N checks open before any code")')
    words = len(body.split())
    if words > LONG:
        notes.append(f"the brief is {words:,} words; the template aims for about 3,000 at most, and fewer for a strategy that didn't pass")
    if not buildable and len(problems) > found_so_far:
        missing = problems[found_so_far:]
        del problems[found_so_far:]
        # Somebody tests from an unproven brief, so the lines its test is read from are named whatever else is missing.
        untested = [label for label in TEST_LINES if not line_of(label)] if re.match(r"did not pass: unproven", verdict or "", re.I) else []
        notes.append(f"{len(missing)} part{'s' if len(missing) > 1 else ''} of the template that a build needs "
                     f"{'are' if len(missing) > 1 else 'is'} missing or unfilled, which matters only if the strategy is vetted again and passes: "
                     + "; ".join(missing[:3]) + ("; ..." if len(missing) > 3 else "")
                     + (f". The test of an unproven strategy is read from this brief, so write in full: {', '.join(untested)}" if untested else ""))
    # On every brief, whatever its outcome and after the folding above: no return is certain, so a brief that reads
    # as passed may not say one is, and any other brief that does is worth a note.
    promises = plain_promises(body)
    for word, _ in PROMISES:
        said = [sentence for said_word, sentence in promises if said_word == word]
        if said:
            (problems if reading == "passed" else notes).append(
                f'"{word}" stands in {len(said)} sentence{"s" if len(said) > 1 else ""} as the brief\'s own claim, such as: {said[0][:120]} '
                '(write "expected, in an average year"; a source\'s own word goes in double quotes, or in a sentence that links the source)')
    return reading, problems, notes


def read_brief(path):
    """A brief's text, or None and why it can't be read: (text, "") or (None, the words that go after the file's name).

    A directory that took a brief's name, or a brief an editor saved in another encoding, is one file the check
    can't read. It is said in one line, like a file that isn't there, and the check goes on to the other briefs.
    """
    try:
        return path.read_text(encoding="utf-8"), ""
    except UnicodeDecodeError:
        return None, "not UTF-8 text (saved in another encoding?): re-save it as UTF-8 and check it again"
    except OSError as error:
        return None, f"can't be read as a brief ({error.strerror or error})"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("briefs", nargs="*", help="brief files to check (none is allowed with --others)")
    parser.add_argument("--ledger", help="the ledger beside the briefs; checks that the verdict and the newest row agree")
    parser.add_argument("--header-only", action="store_true",
                        help="check only what /start-product reads (title, header fields, verdict, ledger), and that the header keeps the build private")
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
        # One line and no check: a verdict compared with a ledger that was not read would be reported clean.
        try:
            ledger_text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            print(f"{path} is not UTF-8 text (saved in another encoding?): re-save it as UTF-8 and run this again", file=sys.stderr)
            return 2
        except OSError as error:
            print(f"{path} can't be read as the ledger ({error.strerror or error}): pass the path of strategies/LEDGER.md", file=sys.stderr)
            return 2

    failed = False
    named = set()
    for name in args.briefs:
        path = Path(name)
        if not path.exists():
            print(f"{name}: no such file")
            failed = True
            continue
        if args.ledger and path.resolve() == Path(args.ledger).resolve() or NOT_A_BRIEF.match(path.name):
            continue  # strategies/*.md picks these up; they aren't briefs
        named.add(path.resolve())
        text, why = read_brief(path)
        if text is None:
            print(f"{name}: {why}")
            failed = True
            continue
        reading, problems, notes = check(text, ledger_text, args.header_only, path.name)
        print(f"{name}: reads as {reading}" + ("" if problems else "; no problems"))
        for problem in problems:
            print(f"  problem: {problem}")
        for note in notes:
            print(f"  note: {note}")
        failed = failed or bool(problems)
    if args.others:
        # A row appended for one strategy can change what the pipeline makes of another strategy's brief: a re-vet that
        # overturns an earlier pass, or a new strategy that took a working name the ledger already held.
        others = [p for p in sorted(Path(args.ledger).parent.glob("*.md")) if BRIEF_NAME.match(p.name) and p.resolve() not in named]
        clean = 0
        for path in others:
            text, why = read_brief(path)
            if text is None:
                # Not clean, and no reason to stop: the briefs after it are still read.
                print(f"{path}: {why}")
                failed = True
                continue
            reading, problems, notes = check(text, ledger_text, True, path.name)
            # An older brief of a strategy that was judged again gets a line even when nothing is wrong with it: it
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
