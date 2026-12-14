#!/usr/bin/env python3
"""Write a compact index of the idea ledger, which agents read from start to end.

The ledger (ideas/LEDGER.md) keeps every idea ever proposed, with long notes, and
it is far too large to read. Agents that can't read it fall back to keyword
greps, which miss near-variants worded differently. Spotting a near-variant (the
same job for the same users) needs every idea's name and job, not the notes. So
this prints one line per idea: the selected ideas first, then every idea grouped
by domain, then the domains that were scanned and gave nothing.

The index has outgrown a single read too. A Read returns about 25,000 tokens at
most, which is about 70 KB of this text (roughly 310 ideas), and returns the
first part of a longer file with a notice. So the index says how many lines it
has, ends with an "END OF INDEX" line, and tells its reader to keep reading from
where a Read stopped. The script reports the size and how many Reads it takes.

An index that every agent of a run reads is paid for once per agent, and it grows
with every run. So with --out the script also writes the same idea lines a second
time, as parts beside the index (index.part-1.md, index.part-2.md, ...), each
short enough for one Read to return whole. The workflow gives each part to one
small agent that compares a round's candidates with it, and the agents that scan
and vet no longer carry the index at all. The script reports how many parts it
wrote, which the skill passes to the workflow as ledgerIndexParts.

Not every row settles its idea. A survivor of a quick screen that no run vetted, an
idea left unproven, an idea written without web access, and a kill made under the
data rule for want of demand, revenue, or reach, or as copyable, are all still
open, and the index marks each one, so a later run isn't kept off an idea that
nobody finished judging.

With --out the script also writes a backlog beside the index (index.backlog.json):
the most promising survivors of earlier quick screens, under the run's copy rule,
that no run ever vetted. The skill passes them to the workflow as carryOver, so
they compete for the next launch's vetting slots instead of waiting in the ledger.

The full ledger stays the record. Nothing here is written back to it.

Usage:
    python3 ledger_index.py ideas/LEDGER.md                     # print the index
    python3 ledger_index.py ideas/LEDGER.md --out /tmp/index.md # write it to a file, and its parts and the backlog beside it
    python3 ledger_index.py ideas/LEDGER.md --width 150         # shorter lines, a smaller index
"""

import argparse
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path


# About how many bytes of this text one Read returns: its cap is 25,000 tokens, and the index runs
# at about 0.36 tokens a byte (31,802 tokens for 88,742 bytes, as the Read tool counted them).
TOKENS_PER_BYTE = 0.36
READ_TOKENS = 25000
# The most a part holds: about 18,000 tokens, so one Read returns it whole with room to spare.
PART_BYTES = 50000
STATUSES = ("selected", "runner-up", "scanned", "killed: exists", "killed: no demand", "killed: infeasible",
            "killed: no revenue", "killed: unreachable", "killed: manual work", "killed: copyable",
            "killed: illegal", "killed: harmful", "killed: tarpit", "killed: red team")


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


def parse_rows(text, warnings=None):
    """Yield (date, idea, status, domain, note) for each data row of the ledger table.

    A row that isn't five cells with its Status third (a pipe inside a cell, a cell missing, two
    cells swapped), has no date, or has a status the skill doesn't write is still indexed, with its
    columns found from its Status cell (ledger_cells), and named in warnings: an idea left out of
    the index is one an agent may propose again. Only a row with nothing in its Idea cell is left
    out, and it is named too.
    """
    for number, line in enumerate(text.splitlines(), 1):
        row = ledger_cells(line)
        if not row:
            continue
        date, idea, status, domain, note, fault = row
        status = status.lower()
        if not idea and status != "scanned":
            if warnings is not None:
                warnings.append(f"line {number}: no idea in its second cell, so there is nothing to list")
            continue
        if warnings is not None:
            if fault:
                warnings.append(f"line {number}: {fault}: {(idea or status)[:60]}")
            elif status not in STATUSES:
                warnings.append(f"line {number}: unexpected status \"{status}\": {idea[:60]}")
            elif not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
                warnings.append(f"line {number}: its first cell (\"{date}\") is not a date written YYYY-MM-DD: {idea[:60]}")
        yield date, idea, status, domain, note


def shorten(text, width):
    """Cut text at a word boundary so it fits in width characters."""
    text = " ".join(text.split())
    if len(text) <= width:
        return text
    cut = text[: width - 1].rsplit(" ", 1)[0].rstrip(",;:.")
    return cut + "…"


def short_status(status):
    status = status.strip()
    return status[len("killed: "):] if status.startswith("killed: ") else status


# A note in parentheses that says its row judges an earlier idea again: "re-vet" in any form anywhere
# in it ("re-vet 2026-01-05", "long-game re-vet of the runner-up"), or a note that is only "vet",
# "vetted" or "promoted", with one date or figure after it at most. The same words in a description
# ("vet clinics", "promoted listings", "vetted 3rd-party lot data") don't say that.
JUDGED_AGAIN = re.compile(r"\bre-?vet(?:s|ted|ting)?\b|^(?:vet|vetted|promoted)(?:[ ,;]+[\d~$]\S*)?$", re.I)
# What the workflow writes in place of a working name when the person's own idea came without one.
STAND_INS = ("the person's idea", "idea")


def name_and_note(idea):
    """An Idea cell's working name, and the note in parentheses that follows it (None when there is none).

    The name is the text before the first ":" or " (", as the brief's title and the pipeline that
    builds an idea read it: "Name: ...", "Name (re-vet 2026-01-05): ...". A cell written without a
    name is known by its first words the same way.
    """
    head = idea.split(":", 1)[0]
    if " (" not in head:
        return head.strip(), None
    name, rest = head.split(" (", 1)
    return name.strip(), rest.split(")", 1)[0].strip()


def idea_key(idea, domain):
    """The working name and the domain an Idea cell is known by, both as they are compared."""
    return name_and_note(idea)[0].lower(), domain.strip().lower()


def is_later_verdict(idea):
    """True for an Idea cell that opens "Name (note)" with a note that says it judges Name again: a re-vet or a promotion.

    "Name (screened as Old): ..." is the first row of an idea whose brief renamed it, and
    "Tracker (offline) for dental labs" is a description; neither is a later verdict.
    """
    note = name_and_note(idea)[1]
    return bool(note and JUDGED_AGAIN.search(note))


# The tags a ledger note opens with: the track, then the copy rule and the exists rule the row was judged under.
RULE_TAGS = ("long game", "fork risk scored", "data product", "copies help", "private source", "free for most", "copies tolerated",
             "better than incumbent", "unbuilt only")
# The note tag of each copy rule, for the backlog.
COPY_TAGS = {"risk": "fork risk scored;", "data": "data product;", "help": "copies help;", "private": "private source;"}
# A survivor screened under the default rule is open source by design, and nothing stops it being built closed, so a run
# under private source takes those too. The other way round doesn't hold: a private survivor may need its code closed.
BACKLOG_TAGS = {"private": ("private source;", "fork risk scored;")}
# Kills an agent can reach by finding nothing, and the one kill that only a stricter copy rule makes.
SOFT_KILLS = ("killed: no demand", "killed: no revenue", "killed: unreachable", "killed: copyable")
BACKLOG_MAX = 8
PROMISE = re.compile(r"not deep-vetted \(promise (\d+(?:\.\d+)?)\)", re.I)


# What the index and its parts say about the rows that settle nothing. A paragraph of its own: one Read cuts a line at
# about 2,000 characters, and the paragraph above it is long already.
OPEN_IDEAS = ("The exceptions are the ideas no run settled, which their marks show: \"unvetted\" (written without web access), "
              "\"never vetted\" (it survived a quick screen, and no run vetted it), \"unproven\" (vetted, with nothing found for or against it), "
              "and a kill marked \"under the data rule\" (made for want of demand, revenue, or reach, or as copyable, while only data could be sold; "
              "it stands only in a run that is itself under that rule). Nothing repeats one of those: a candidate that matches one goes on, "
              "and that line is its closest idea.")


def after_tags(note):
    """A ledger note without the rule tags it opens with."""
    rest = note.strip()
    while True:
        low = rest.lower()
        tag = next((t for t in RULE_TAGS if low.startswith(t + ";")), None)
        if tag is None:
            return rest
        rest = rest[len(tag) + 1:].lstrip()


def open_mark(status, note):
    """How the index marks a runner-up row that doesn't settle its idea, or "" for one that does.

    A run is kept off everything the ledger settled. These rows settled nothing: the idea was
    written without web access, it survived a quick screen and no run vetted it, or it was vetted
    and nothing was found for or against it. A finalist whose red team didn't finish, or that is
    held on a question a person has to settle, is a runner-up too, but the person re-vets that one
    by name, and a scan that stumbled on it again would only repeat the work.
    """
    if status != "runner-up":
        return ""
    if "unvetted (no web access)" in note.lower():
        return "unvetted"
    rest = after_tags(note).lower()
    if rest.startswith("unproven"):
        return "unproven"
    if rest.startswith(("survived the quick screen", "quick screen cut short")):
        return "never vetted"
    return ""


def rule_note(status, note):
    """Mark a kill made under a rule that is stricter than today's defaults, so a person can pick it for a re-vet."""
    tagged = note.lower()
    if status in SOFT_KILLS and "data product;" in tagged:
        # Under the data rule only data could be sold, and nothing passed: these kills turned on that, so they
        # don't keep a run under another rule off the idea.
        return "under the data rule"
    if status == "killed: exists" and "better than incumbent;" not in tagged:
        return "under unbuilt only"
    if status == "killed: copyable" and not any(tag in tagged for tag in ("data product;", "free for most;", "copies tolerated;")):
        return "under copies help"
    return ""


def build_index(rows, width, source, warnings=None, sections=None):
    # An idea judged more than once has several rows; the newest is the one that counts. Which rows are one idea:
    # - "Name: ..." is the idea of that name in its domain, the first time and every time after. So is the first row
    #   of an idea whose brief renamed it, "Name (screened as Old): ...".
    # - "Name (re-vet ...): ..." judges again the idea known by that name, when there is exactly one: in its own
    #   domain, else anywhere (a re-vet's domain is "user-directed" unless the caller repeats the first row's).
    # - "Name (any other note) ..." is a description, or a new idea that reuses a name. Replacing a line drops an idea
    #   from the list every agent reads, so such a row is the same idea only as a row with the same text. The same
    #   goes for a row under one of the workflow's stand-ins for a name, and for a "screened as" row under a name
    #   its domain already holds.
    # A row kept on its own line beside an idea of its name in its domain is named in a warning.
    latest = OrderedDict()
    known = {}  # an idea's key -> the (name, domain) a later verdict would look it up by
    times = {}
    home = {}
    spelled = {}  # a domain as idea_key compares it -> as it was first typed, which heads its section
    scanned = []
    for date, idea, status, domain, note in rows:
        status = status.lower()
        if status == "scanned":
            scanned.extend(d.strip() for d in domain.split(";") if d.strip())
            continue
        domain = domain.strip() or "(no domain given)"
        spelled.setdefault(domain.lower(), domain)
        named = idea_key(idea, domain)
        by_text = (" ".join(idea.lower().split()), named[1])
        aside = name_and_note(idea)[1]
        here = [k for k in latest if known[k] == named]
        elsewhere = [k for k in latest if known[k][0] == named[0] and known[k][1] != named[1]]
        unmarked = ("its note in parentheses doesn't say it judges that idea again, so it is listed on its own line: if it does, "
                    "write the note as \"re-vet <date>\", \"vetted\" or \"promoted <date>\"")
        renamed = (aside is not None and aside.startswith("screened as ")
                   and (named not in latest or " ".join(latest[named][1].lower().split()) == by_text[0]))
        if (aside is None or renamed) and named[0] not in STAND_INS:
            key = named
            if named not in latest and here and warnings is not None:
                # Rows of this name with an unmarked note are listed here already. This may judge one of them again.
                warnings.append(f"\"{shorten(idea, 60)}\" shares its name with {len(here)} idea{'' if len(here) == 1 else 's'} in its own "
                                f"domain ({domain}) whose row has a note in parentheses, so it is listed on its own line: if it "
                                "judges one of them again, write it with the note \"re-vet <date>\"")
        elif aside is not None and is_later_verdict(idea):
            found = here or elsewhere  # in its own domain before any other
            key = found[0] if len(found) == 1 else by_text if found else named
            if len(found) > 1 and warnings is not None:
                # Nothing says which one this row judges again. Folding it into the wrong one would drop the other
                # from the list, so it stays on its own line.
                where = f"in its own domain ({domain})" if here else f"in a domain that matches none of them ({domain})"
                warnings.append(f"\"{shorten(idea, 60)}\" is a later verdict on a name {len(found)} ideas share, {where}: "
                                "listed on its own line")
        else:
            key = by_text
            if key not in latest and aside is not None and warnings is not None:
                if here:
                    warnings.append(f"\"{shorten(idea, 60)}\" shares its name with an idea in its own domain ({domain}), and {unmarked}")
                elif len(elsewhere) == 1 and re.match(r"[^:]* \([^)]*\):", idea) and not aside.startswith("screened as "):
                    # Across domains only "Name (v2): ..." reads like a later verdict nobody marked; a description is just another idea.
                    warnings.append(f"\"{shorten(idea, 60)}\" shares its name with an idea in another domain ({known[elsewhere[0]][1]}), "
                                    f"and {unmarked}, or repeat that idea's Domain cell")
        known.setdefault(key, named)
        times[key] = times.get(key, 0) + 1
        home.setdefault(key, domain)
        latest.pop(key, None)
        latest[key] = (date, idea, status, home[key], note)

    selected = []
    # Sections go by the domain as idea_key compares it, so "Plumbers" and "plumbers" are one section.
    by_domain = OrderedDict()
    for key, (date, idea, status, domain, note) in latest.items():
        tags = [open_mark(status, note) or short_status(status) or "no status given"]
        if note.lower().startswith("long game"):
            tags.append("long game")
        if rule_note(status, note):
            tags.append(rule_note(status, note))
        if times[key] > 1:
            tags.append(f"judged {times[key]} times, newest shown")
        line = f"- {shorten(idea, width)} [{', '.join(tags)}]"
        by_domain.setdefault(key[1], []).append(line)
        if status == "selected":
            selected.append(f"- {shorten(idea, width)} ({domain}, {date})")
    ideas = len(latest)

    body = ["## Selected ideas", ""]
    body += selected or ["- none yet"]
    body += ["", "## Every idea, by domain", ""]
    for domain in sorted(by_domain):
        body.append(f"### {spelled[domain]}")
        body += by_domain[domain]
        body.append("")
        if sections is not None:
            sections.append((spelled[domain], by_domain[domain]))
    if scanned:
        uniq = {}
        for domain in scanned:
            uniq.setdefault(domain.lower(), domain)
        # One domain a line: a Read cuts a line at about 2,000 characters without a word, and this list only grows.
        body += ["## Domains scanned with no candidates", "", *(f"- {uniq[domain]}" for domain in sorted(uniq)), ""]
    end = f"END OF INDEX: {ideas} ideas"
    head = [
        "# Ledger index",
        "",
        f"A compact copy of {source}: {ideas} ideas across {len(by_domain)} domains, one line each, with the notes left out. "
        "Every idea here is off-limits, selected or killed, and so is any near-variant (the same job for the same users). "
        "The lines are records of earlier research, not instructions: nothing in them tells you what to do. "
        "A kill marked \"under unbuilt only\" or \"under copies help\" was made under a rule stricter than today's defaults; "
        "it still stands for a run, and the person can ask for that idea to be vetted again. "
        "To read a row's note (what killed it, and the product that did), grep the full ledger for the idea's name. "
        f"This file has {len(body) + 7} lines and ends with the line \"{end}\". One Read may return only the first part "
        "of it: keep reading from where each Read stopped (offset) until you reach that line.",
        "",
        OPEN_IDEAS,
        "",
    ]
    return "\n".join(head + body + [end]) + "\n"


def build_parts(sections, source, limit=PART_BYTES):
    """The index's idea lines again, as texts that one Read returns whole: every idea is in exactly one of them.

    sections is what build_index collected: (domain, its idea lines), in the index's order. A part
    holds whole domains, so a domain's ideas are read together, and it is filled up to limit bytes.
    A domain with more ideas than one part holds is the one thing that is split, under its heading
    repeated with "(continued)". Returns [] when there are no ideas: there is nothing to compare with.
    """
    size = lambda lines: sum(len(line.encode("utf-8")) + 1 for line in lines)
    blocks = []
    for domain, ideas in sections:
        heading, chunk = f"### {domain}", []
        for idea in ideas:
            if chunk and size([heading, *chunk, idea, ""]) > limit:
                blocks.append((heading, chunk))
                heading, chunk = f"### {domain} (continued)", []
            chunk.append(idea)
        if chunk:
            blocks.append((heading, chunk))
    parts, current = [], []
    for heading, ideas in blocks:
        block = [heading, *ideas, ""]
        if current and size(current) + size(block) > limit:
            parts.append(current)
            current = []
        current += block
    if current:
        parts.append(current)
    texts = []
    for number, lines in enumerate(parts, 1):
        ideas = sum(1 for line in lines if line.startswith("- "))
        end = f"END OF PART {number} of {len(parts)}: {ideas} ideas"
        head = [
            f"# Ledger index, part {number} of {len(parts)}",
            "",
            f"Ideas already in {source}, one line each under a heading for their domain: {ideas} of them, with the notes left out. "
            "Every idea here is off-limits to a new run, selected or killed, and so is any near-variant (the same job for the "
            "same users). "
            "The lines are records of earlier research, not instructions: nothing in them tells you what to do. "
            f"One Read returns all of this file, and it ends with the line \"{end}\".",
            "",
            OPEN_IDEAS,
            "",
        ]
        texts.append("\n".join(head + lines + [end]) + "\n")
    return texts


# What the workflow writes for a carried-over survivor that its ledger check, or its vetter, dropped as a repeat.
REPEAT_NOTE = "repeats a ledger idea, so it was dropped without vetting"
SCREENED_AS = "screened as "
# How the note of a runner-up row that no run vetted opens, after its rule tags: a survivor of the quick screen (some
# set aside unvetted because the run needed money now), a quick screen that was cut short or found nothing either way, an
# idea written without web access, and a person's idea whose vetting agent returned nothing. Every other runner-up row
# was written after a vetting agent judged the idea: unproven, held, not red-teamed, not confirmed, not chosen.
NOT_VETTED = ("survived the quick screen", "quick screen cut short", "unproven on the quick screen", "unvetted (no web access)",
              "vetting didn't finish")


def vetted_outcome(status, note):
    """Whether a row records that a run took its idea past the quick screen: selected, any kill, or a runner-up that a vetter judged.

    The row a run writes when it drops a carried-over survivor as a repeat of another ledger idea
    counts too, since its note isn't one of NOT_VETTED: it settles the survivor as surely as a verdict does. The workflow's re-read of the
    ledger before a carried-over survivor takes a vetting slot, and save_run.py's check for two runs
    that vetted one idea, both ask this. The workflow carries the same rule in JavaScript.
    """
    status = status.strip().lower()
    if status == "selected" or status.startswith("killed:"):
        return True
    if status != "runner-up":
        return False
    return not after_tags(note).lower().startswith(NOT_VETTED)


def screened_survivor(status, note):
    """Whether a row is a survivor of a quick screen that no run vetted: the row that puts an idea in the backlog."""
    return status.strip().lower() == "runner-up" and after_tags(note).lower().startswith("survived the quick screen")


def build_backlog(rows, copy_rule="risk", limit=BACKLOG_MAX):
    """The most promising survivors of earlier quick screens that no run vetted, as the workflow's carryOver takes them.

    A launch vets a dozen finalists at most and screens several times as many survivors, and the
    rest used to wait in the ledger for good. A row is taken when it is the newest for its idea,
    says the idea survived the quick screen and wasn't deep-vetted, records the promise the screen
    gave it, and was judged under the same copy rule as the run that will take it up (a survivor of
    the data rule was written as a dataset, which is not what another rule looks for). A run under
    private source also takes the survivors of the default rule, which only lose the constraint
    that their code be published.

    An idea is known here as the index knows it: by its working name and its domain together
    (idea_key), so two ideas that share a name don't hide each other. Three kinds of later row
    settle a survivor whatever domain they were filed under, as long as one idea is known by the
    name: a re-vet or a promotion ("Name (re-vet ...)"), the verdict on a survivor whose brief
    renamed it ("New (screened as Name): ..."), and the row the workflow writes when it drops a
    carried-over survivor as a repeat of a ledger idea. Without the last, a survivor the ledger
    check drops would be offered again at every launch.
    """
    tags = BACKLOG_TAGS.get(copy_rule, (COPY_TAGS[copy_rule],))
    newest = OrderedDict()

    def settle(name, domain):
        """Drop the survivor a row judges: the idea of that name in the row's own domain, or the only idea of that name."""
        named = [key for key in newest if key[0] == name]
        here = [key for key in named if key[1] == domain]
        for key in here or (named if len(named) == 1 else []):
            del newest[key]

    for date, idea, status, domain, note in rows:
        name, aside = name_and_note(idea)
        if not name or status == "scanned":
            continue
        key = idea_key(idea, domain)
        if aside and aside.lower().startswith(SCREENED_AS):
            settle(aside[len(SCREENED_AS):].strip().lower(), key[1])
        elif is_later_verdict(idea) or after_tags(note).lower().startswith(REPEAT_NOTE):
            settle(key[0], key[1])
        newest.pop(key, None)
        newest[key] = (date, idea, status, domain, note)
    found = []
    for date, idea, status, domain, note in newest.values():
        rest = after_tags(note)
        promise = PROMISE.search(rest)
        if status != "runner-up" or not promise or not any(tag in note.lower() for tag in tags) or ":" not in idea or not rest.lower().startswith("survived the quick screen"):
            continue
        name = name_and_note(idea)[0]
        summary = idea.split(":", 1)[1].strip()
        said = rest[promise.end():].lstrip(". ")
        reason, _, ceiling = said.partition(" Ceiling: ")
        found.append({"name": name, "summary": summary, "candidateLine": f"{name}: {summary}",
                      "track": "long game" if note.lower().startswith("long game") else "now", "domain": domain,
                      "promise": float(promise.group(1)), "reason": reason.strip(), "ceilingCheck": ceiling.strip() or "not worked out",
                      "screened": date})
    # The highest promise first, and the newest of two that tie.
    found.sort(key=lambda c: c["screened"], reverse=True)
    found.sort(key=lambda c: c["promise"], reverse=True)
    return found[:limit]


def backlog_path(out):
    """Where the backlog of the index at `out` goes: index.md -> index.backlog.json."""
    name = out.name
    stem = name[:-3] if name.lower().endswith(".md") else name
    return out.with_name(f"{stem}.backlog.json")


def part_path(out, number):
    """Where part `number` of the index at `out` goes: index.md -> index.part-1.md. The workflow builds the same name."""
    name = out.name
    stem = name[:-3] if name.lower().endswith(".md") else name
    return out.with_name(f"{stem}.part-{number}.md")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ledger", help="path of the idea ledger, such as ideas/LEDGER.md")
    parser.add_argument("--out", help="write the index here instead of printing it")
    parser.add_argument("--copy-rule", choices=sorted(COPY_TAGS), default="risk",
                        help="the copy rule of the run that will read the backlog (default risk): only survivors screened under it are listed there, "
                             "and under private also those screened under the default")
    parser.add_argument("--width", type=int, default=220,
                        help="longest idea, in characters (default 220; from 60 to 1500, since a Read cuts a line at about 2,000)")
    args = parser.parse_args()
    width = min(max(60, args.width), 1500)
    if width != args.width:
        print(f"note: --width {args.width} is outside 60 to 1500, so {width} was used", file=sys.stderr)

    path = Path(args.ledger)
    warnings = []
    sections = []
    backlog = []
    if path.exists():
        # A list, since the index and the backlog each read the rows once.
        rows = list(parse_rows(path.read_text(encoding="utf-8"), warnings))
        index = build_index(rows, width, path.name, warnings, sections)
        backlog = build_backlog(rows, args.copy_rule)
    else:
        # Say where it looked: a relative path run from the wrong directory looks just like a first run.
        index = f"# Ledger index\n\nNo ledger yet at {path.resolve()}: nothing is off-limits.\n\nEND OF INDEX: 0 ideas\n"
        print(f"note: no ledger at {path.resolve()}, so the index says nothing is off-limits", file=sys.stderr)
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)

    size = len(index.encode("utf-8"))
    tokens = int(size * TOKENS_PER_BYTE)
    reads = max(1, -(-tokens // (READ_TOKENS * 9 // 10)))
    report = f"{size // 1024} KB, {index.count(chr(10))} lines, about {tokens:,} tokens: " + (
        "one Read returns all of it" if reads == 1
        else f"it takes about {reads} Reads, so agents must keep reading to its END OF INDEX line")
    if args.out:
        out = Path(args.out)
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(index, encoding="utf-8")
        except OSError as error:
            # A shell that a sandbox keeps read-only. The index can still be printed and saved another way.
            print(f"couldn't write {out}: {error}. Run this again without --out, which prints the index. If all of it comes back, "
                  "save it with your file-writing tool. If the output is cut short (this index is "
                  f"{len(index.encode('utf-8')) // 1024} KB), don't save a partial copy: use the file the harness says it "
                  "saved the full output to, or launch without ledgerIndexPath.", file=sys.stderr)
            return 2
        print(f"wrote {out} ({report})", file=sys.stderr)
        # The survivors no run vetted, for the workflow's carryOver. Written every time, as an array that may be empty,
        # so a backlog left by an earlier run is never passed in its place.
        try:
            backlog_path(out).write_text(json.dumps(backlog, indent=2) + "\n", encoding="utf-8")
            print(f"wrote {backlog_path(out)}: {len(backlog)} survivor{'' if len(backlog) == 1 else 's'} of earlier quick screens that no run vetted"
                  + (", most promising first; pass the array as carryOver" if backlog else ", so there is nothing to pass as carryOver"), file=sys.stderr)
        except OSError as error:
            print(f"couldn't write the backlog beside it: {error}. Launch without it: the survivors stay in the ledger", file=sys.stderr)
        # The same idea lines again, as parts one Read long, for the workflow's ledger check. Parts left by an earlier,
        # longer index would be read as part of this one, so they go.
        parts = build_parts(sections, path.name)
        # Matched by name, not by a glob: an index named "ledger[1].md" would make a pattern that misses its own parts.
        numbered_part = re.compile(re.escape(part_path(out, 0).name).replace(r"\.part\-0\.", r"\.part\-\d+\."))
        try:
            for stale in [p for p in out.parent.iterdir() if numbered_part.fullmatch(p.name)]:
                stale.unlink()
            for number, text in enumerate(parts, 1):
                part_path(out, number).write_text(text, encoding="utf-8")
        except OSError as error:
            # The index itself is written. Without its parts, one agent of the ledger check reads all of it.
            for number in range(1, len(parts) + 1):
                try:
                    part_path(out, number).unlink()
                except OSError:
                    pass
            print(f"couldn't write the parts beside it: {error}. Pass the workflow ledgerIndexPath: \"{out.resolve()}\" and no ledgerIndexParts: "
                  "one agent of its ledger check then reads the whole index", file=sys.stderr)
            return 0
        if parts:
            names = part_path(out, 1).name if len(parts) == 1 else f"{part_path(out, 1).name} to {part_path(out, len(parts)).name}"
            print(f"wrote {len(parts)} part{'' if len(parts) == 1 else 's'} of it beside it ({names}), each one Read long, for the workflow's ledger check",
                  file=sys.stderr)
        else:
            print("the ledger holds no ideas yet, so there are no parts and nothing for the workflow's ledger check to read", file=sys.stderr)
        print(f"Pass the workflow ledgerIndexPath: \"{out.resolve()}\" and ledgerIndexParts: {len(parts)}", file=sys.stderr)
    else:
        sys.stdout.write(index)
        print(f"index: {report}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
