#!/usr/bin/env python3
"""Draw random territories (family x mechanism x shift) to explore for a private income strategy.

Language models asked for a way to earn with software drift toward the same handful of
strategies, most of them ones the record says lose money. Drawing territories with real
randomness pushes exploration into combinations of venue, reason, and recent change that a
model wouldn't reach for first, which is where a payout that is still there is most likely to
be found.

A territory is a place to look for a payout that someone already makes under published terms,
so it is a family, a mechanism, and a shift. A family is a class of venue (a kind of market, a
kind of program, something the operator owns), never a named strategy: a family that names its
strategy fixes its own mechanism, and every run then writes the same textbook answer for it. A
mechanism is one of the reasons an edge persists, phrased as a place to look. A shift is a kind
of recent change. What the strategy turns out to be comes after: what pays there, who collects
it today, and what the software would do.

Families come in three pools. Markets are venues where the payout is a price. Programs pay a
published term to whoever qualifies. Assets put to work something the operator already owns
(hardware, a home, holdings), so a mixed draw takes them only with --assets: the default
operator has stated nothing they own, and a territory they can't use still costs a scan's
searches. For the same reason the program families that pay for a person's work (bug and audit
bounties, competitions, issue bounties) are drawn only with --labor, when the operator has
stated the skill and five or more hours a week.

The pools are small on purpose, about thirty-five families in all. They leave out every family whose
only route crosses one of the skill's hard lines (selling to the public, other people's money,
a second identity, a way around a venue's checks), every space where the record says small
accounts lose, and everything whose loss the instrument doesn't bound. So running out of
unexplored families is the normal case, not an edge case: after a run or two the ledger has
been everywhere. The draw is then the full --n from explored families, least explored first,
each marked as explored before, because one scan covers one mechanism and one shift in a family
and leaves the rest of it unexplored.

Usage:
    python3 draw_seeds.py                                    # 24 territories, from markets and programs
    python3 draw_seeds.py --assets                           # the operator owns hardware, a home, or holdings: asset families too
    python3 draw_seeds.py --labor                            # the operator has the skill and the hours: programs that pay for work too
    python3 draw_seeds.py --n 8 --pool markets
    python3 draw_seeds.py --family "regulated event-contract exchanges"    # fixed family; the mechanism and shift vary
    python3 draw_seeds.py --avoid-file strategies/LEDGER.md                # unexplored families first, then explored ones, marked
    python3 draw_seeds.py --avoid-file strategies/LEDGER.md --revisit-before YYYY-MM-DD   # families only runs before that day explored come back first
    python3 draw_seeds.py --exclude crypto --exclude "forecasting tournaments"   # never these: a word in a family's name, or the name
    python3 draw_seeds.py --seed 42 --json
"""

import argparse
import datetime
import json
import functools
import random
import re
import sys
from pathlib import Path

# Each family is a place where the skill's constraints can hold: the operator's own money on an account in their own
# name, a payout under published terms, a loss the instrument or the venue's terms bound, and nothing sold to anyone.
# What that leaves out, and why, so that nobody adds it back:
#   - futures, margin, and uncovered short options: the loss can pass the account;
#   - everything on the Tarpits list in references/stages.md: chart-pattern and speed strategies, option selling for
#     "income", leveraged carry, passive provision to a liquidity pool, copy trading, bought bots, betting systems, surveys and
#     microtasks, sweepstakes, and rewards paid in the token being issued, which takes native staking with it;
#   - reselling, tickets, domains, surplus and storage auctions, and licensing made assets: the operator becomes a
#     seller, which is a hard line, as are lending to people and anything run with someone else's money;
#   - whistleblower awards: income from an enforcement action against someone sits too close to the hard line on
#     income from suits;
#   - tax liens and deeds, royalties, loan notes, daily fantasy contests, and bounties that publish the winner's legal
#     name: each crosses a hard line or misses a gate by its nature, and the skill has no opt-in that would let it by.
# --family still takes any family a person names, and the workflow's rules judge what a scan finds there.
POOLS = {
    # Venues where the payout is a price: the operator buys, holds, or quotes something that trades.
    "markets": [
        # corporate events that run on published terms and a calendar
        "issuer tender and exchange offers", "trust-backed shares before a vote",
        "announced cash mergers of listed companies", "rights offerings and subscription rights",
        "funds and trusts with an announced liquidation",
        # prices away from a stated value, in sizes too small for a fund
        "closed-end fund and trust discounts", "listed microcap shares too small for funds",
        "odd-lot municipal and corporate bonds",
        # options, in shapes whose loss is defined when they are opened
        "listed options with defined risk", "financing rates implied by index option prices",
        # government and bank paper
        "government securities auctions", "brokered certificates of deposit",
        # event contracts on exchanges a regulator supervises
        "regulated event-contract exchanges", "event contracts that settle on public data releases",
        "events listed on more than one regulated exchange", "event markets with mutually exclusive outcomes",
        # what a venue itself pays or charges, and crypto only where the venue is licensed for the operator
        "exchange fee, rebate, and incentive schedules", "crypto exchanges licensed where the operator lives",
    ],
    # Programs that pay a published term to whoever qualifies, once per person where the terms say so.
    "programs": [
        # offers and terms open to any one person
        "bank and brokerage account offers", "card and account reward programs",
        "merchant rebate and price protection programs", "broker cash sweep and uninvested cash programs",
        "savings bonds with a per-person purchase cap", "mutual-to-stock conversions open to depositors",
        "class action and unclaimed property the operator is owed",
        # tournaments where a bot is the entrant
        "forecasting tournaments",
        # paid work under published rules (the LABOR set below)
        "bug bounty and audit contest programs", "data science competitions and staked tournaments",
        "open-source issue and pull request bounties",
    ],
    # Something the operator already owns, put to work. Buying it for the purpose is a different arithmetic: the
    # thing wears out, and bills return the principal.
    "assets": [
        # hardware
        "compute the operator already owns", "storage capacity the operator already owns",
        # a home
        "utility demand response programs for home devices", "solar credit and net metering programs for an owned home",
        "utility dispatch programs for a home battery",
        # holdings
        "securities lending on shares already held",
    ],
}

# Program families whose payout is pay for a person's work: a program's rules make a person validate, write, and
# submit, and the hours run well past the three a week the default operator has. They are drawn only with --labor.
LABOR = {
    "bug bounty and audit contest programs", "data science competitions and staked tournaments",
    "open-source issue and pull request bounties",
}

# Slots per pool in each rotation of a mixed draw: of every nine families, six are markets and three are programs.
# Markets are where software can do the whole cycle, and where the operator's capital is what earns. Programs pay
# small amounts capped per person. Assets get no slot until the operator says they own something (--assets), then three.
POOL_WEIGHTS = {"markets": 6, "programs": 3, "assets": 0}
ASSETS_WEIGHT = 3

# The reasons an edge persists, each phrased as a place to look. A strategy has to name one of them, who is on the
# other side, and why they keep paying, so a scan starts from the reason. None is "nobody has noticed", a speed the
# operator doesn't have, or another participant's mistake or pending order: the first two are not reasons, and the
# last is a hard line.
MECHANISMS = [
    "a risk someone pays to shed: who carries it today, what they are paid for it, and the state of the world in which it costs them",
    "a forced or scheduled flow: someone who has to buy, sell, redeem, or roll under a published rule or calendar, whatever the price",
    "a per-person or structural cap that keeps professionals out: a limit, a priority, or an allotment one person can use once and a fund can't use at all",
    "capacity too small for professionals: a book, an issue, or a payout that can't absorb enough money to be worth a desk's time",
    "capital that is slow or costly to bring: money that has to sit locked, wait for settlement, or stay at one venue, so few bring it",
    "terms scattered across pages nobody compiles: schedules, filings, offer documents, or rules that pay whoever reads all of them",
    "a tedious step most people skip: an election, a form, a deadline, or a record that software can track and a person finishes in minutes",
    "a program that pays for work software can do most of: finding, checking, or drafting, with a person only where the program's rules require one",
    "an access the operator already has in their own name: an account type, an approval, a place of residence, or something they own that most others lack",
    "a standing term paid to everyone who qualifies: a published rebate, incentive, or priority, and what qualifying takes",
]

# Kinds of recent change. An edge that has been there for years has usually been competed down to nothing, so a scan
# asks first what moved. Each is a kind of change, never a particular one: which fee, rule, or venue changed, and on
# what day, is for the scan to find and link.
SHIFTS = [
    "a fee schedule that changed: a fee, rebate, or tier added, cut, or moved",
    "a new venue, or one newly open to individuals where the operator lives",
    "a new contract type, product, or listing on a venue that already exists",
    "a newly opened interface: an API, a data feed, or a test environment for account holders",
    "a rule or reporting change at a venue or regulator: who may take part, in what size, and what gets reported",
    "a program that raised or cut its payouts, widened or narrowed its scope, or changed who qualifies",
    "a tool that made a tedious step cheap: reading filings, parsing terms, drafting reports, checking code",
    "data that became public, free, or machine-readable: filings, auction results, trade history, settled records",
    "a venue that changed its terms on automated access, in either direction",
    "a venue, program, or interface that closed, merged, or stopped serving individuals, moving what ran there elsewhere",
    "a move in short-term interest rates that reset the hurdle and every spread measured against it",
    "a surge or a drought in the events the family depends on: offers, deals, listings, auctions, contests",
    "a per-person limit, minimum, or lot size that was raised, lowered, or removed",
    "a court or regulator decision that opened, closed, or clouded a venue for people where the operator lives",
    "settlement, funding, or withdrawal that became faster, cheaper, or available in smaller amounts",
]

# The ledger's Family cell holds a family's name, and a "scanned" row holds several, so a name has to survive the
# ledger's readers: ";" separates the families in that cell, "|" closes the cell, ":" is where a reader cuts a name
# from what follows it, and a "scanned" row starts a new row before the cell would pass 200 characters.
FAMILY_MAX = 60
FAMILY_BANNED = ";|:"


def normalize(family):
    """A family as it is compared: lower case, single spaces, no quotes, backticks, or punctuation around it."""
    return " ".join(str(family).lower().split()).strip(" `'\"*_.,;:!?")


def family_fault(name):
    """What keeps a name out of the ledger's Family cell, or "" when it fits there."""
    if not normalize(name):
        return "it is blank"
    if len(name) > FAMILY_MAX:
        return f"it is {len(name)} characters long, and the ledger's Family cell takes at most {FAMILY_MAX}"
    banned = " and ".join(f'"{c}"' for c in FAMILY_BANNED if c in name)
    if banned:
        return f"it holds {banned}, which the ledger's readers split a Family cell on"
    return ""


_every = [f for names in POOLS.values() for f in names]
_unfit = {f: family_fault(f) for f in _every if family_fault(f)}
assert not _unfit, f"family names that don't fit the ledger's Family cell: {_unfit}"
assert len({normalize(f) for f in _every}) == len(_every), "a family is listed twice"
assert set(POOL_WEIGHTS) == set(POOLS), "POOL_WEIGHTS and POOLS name different pools"
assert LABOR <= set(POOLS["programs"]), f"LABOR names families missing from the programs pool: {sorted(LABOR - set(POOLS['programs']))}"
# A figure in a pool string is a rate, a cap, a threshold, or a date, and those change: a scan reads them from a page
# it links, and a string here would be repeated as fact long after it stopped being true.
_figures = [s for s in _every + MECHANISMS + SHIFTS if re.search(r"\d", s)]
assert not _figures, f"pool strings that carry a figure: {_figures}"
# The tarpit lists in references/stages.md name ways that lose money or cross a hard line. A family that names one
# would send a scan straight at it, so no family may hold one of these words.
TARPIT_WORDS = (
    "triangular", "martingale", "grid bot", "signal", "copy trading", "funded", "betting", "survey", "microtask",
    "sweepstake", "giveaway", "liquidity pool", "airdrop", "ticket", "affiliate", "resell",
)
_tarpits = {f: [w for w in TARPIT_WORDS if w in f.lower()] for f in _every}
_tarpits = {f: words for f, words in _tarpits.items() if words}
assert not _tarpits, f"families that name a tarpit: {_tarpits}"

KNOWN = {normalize(f): f for f in _every}
# Longest first, so a family whose name sits inside a longer one is found after it. Compiled once: a ledger has
# hundreds of cells that are not pool families (the person's own), and each is tried against every pattern.
PATTERNS = [(key, re.compile(r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])")) for key in sorted(KNOWN, key=len, reverse=True)]


@functools.lru_cache(maxsize=None)
def pool_families_in(text):
    """The pool families a piece of text names: the text itself if it is one, else each one it holds as a whole phrase.

    A Family cell written by hand may carry more than the name ("forecasting tournaments (user-directed)",
    "government securities auctions, brokered certificates of deposit"), and one --exclude may list several
    families. A family whose name sits inside a longer one that was found is not counted too.
    """
    text = normalize(text)
    if text in KNOWN:
        return (text,)
    found = []
    for key, pattern in PATTERNS:
        if key in text and pattern.search(text):
            found.append(key)
            text = pattern.sub(" ", text)
    return tuple(found)


def excluded_by(value):
    """The pool families one --exclude value rules out, as the keys read_explored uses.

    A value that names families rules out those (pool_families_in). Any other value is read as a class the
    operator never wants proposed ("crypto", "event contracts", "options"), the way the workflow reads its
    exclude list against a candidate's name: it rules out every family with the word or phrase in its name.
    Whole words only, so "fund" doesn't reach "refund"; a hyphen counts as a space and a final "s" is optional,
    so "event contracts" also reaches "regulated event-contract exchanges". Fewer than three characters match
    nothing, or a stray letter would empty the pools.
    """
    found = set(pool_families_in(value))
    if found:
        return found
    phrase = " ".join(normalize(value).replace("-", " ").split())
    if len(phrase) < 3:
        return set()
    stem = phrase[:-1] if phrase.endswith("s") else phrase
    pattern = re.compile(r"(?<![a-z0-9])" + re.escape(stem) + r"s?(?![a-z0-9])")
    return {key for key in KNOWN if pattern.search(key.replace("-", " "))}


# The next two definitions are the new-software-idea skill's, word for word, and ledger_index.py and check_brief.py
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


def read_explored(path, notes=None):
    """Read which families earlier runs explored, as ({family: ledger rows}, other text).

    A ledger is a markdown table whose fourth column is the family, with several families separated
    by semicolons in a "scanned" row. Matching that column, rather than the whole text, keeps a
    family that a note merely mentions from counting as explored. A row with a pipe inside a cell
    has more than five cells, and one with a cell missing has fewer: its family is taken from the
    cell after its Status (ledger_cells), and notes, when given, gets a line naming every row that
    isn't five cells with the Status third, so the person can repair them. A file with no such
    table is matched as plain text.
    """
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, ""  # no ledger yet: nothing has been explored
    explored, odd = {}, []
    for number, line in enumerate(text.splitlines(), 1):
        row = ledger_cells(line)
        if not row:
            continue
        if row[5]:
            odd.append(number)
        for family in row[3].split(";"):
            # A cell that isn't a pool family (the person's own family) is kept under its own text; it matches nothing.
            for key in pool_families_in(family) or (normalize(family),):
                if key:
                    explored[key] = explored.get(key, 0) + 1
    if odd and notes is not None:
        shown = ", ".join(map(str, odd[:8])) + (f" and {len(odd) - 8} more" if len(odd) > 8 else "")
        notes.append(f"{len(odd)} ledger row{'' if len(odd) == 1 else 's'} (line{'' if len(odd) == 1 else 's'} {shown}) "
                     f"{'does' if len(odd) == 1 else 'do'}n't have the table's five cells in their places (a pipe inside a cell, a cell "
                     "missing, or two cells swapped), so the family was taken from the cell after the Status, where there is one; "
                     "ledger_index.py names each such row")
    return (explored, "") if explored else ({}, text.lower())


# A Strategy cell that judges an earlier strategy again, "Name (re-vet <date>): ...": no scan ran in its family that day.
JUDGED_AGAIN = re.compile(r"^[^:(]* \((?:re-vet|vetted|promoted)\b")


def explored_only_before(path, day):
    """The families that runs explored only before day (YYYY-MM-DD), as the keys read_explored uses.

    What a scan finds in a family rests on things that change: a fee schedule, a terms clause, the
    bill rate, a rule. So a family that runs looked at only before the day is due another look, and
    the draw takes it ahead of the other explored families. Three kinds of row keep a family out of
    the set. A row dated on or after the day means it was explored since, unless the row only judges
    an earlier strategy again (a re-vet or a promotion), since no scan ran for that. A row whose date
    can't be read counts as recent. And a selected row, whatever its date, means the family already
    holds a strategy that passed: the next look belongs to a family that has none.
    """
    # Read the day the way main() checks it. Since Python 3.11 fromisoformat also takes "20261125" and "2026-W48-3":
    # split on "-", the first compared as later than every row and the second was not a number at all.
    limit = datetime.date.fromisoformat(day)
    limit = (limit.year, limit.month, limit.day)
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return set()
    older, kept = set(), set()
    for line in text.splitlines():
        row = ledger_cells(line)
        if not row:
            continue
        dated = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", row[0])
        before = bool(dated) and tuple(map(int, dated.groups())) < limit
        selected = row[2].strip().lower() == "selected"
        again = bool(JUDGED_AGAIN.match(row[1]))
        for family in row[3].split(";"):
            for key in pool_families_in(family) or (normalize(family),):
                if not key:
                    continue
                if selected or not (before or again):
                    kept.add(key)
                elif before:
                    older.add(key)
    return older - kept


def draw_families(rng, n, pool, explored=None, avoid_text="", excluded=(), earlier=(), assets=False, labor=False):
    """Pick n families, rotating through the weighted pools so a mixed draw spans them.

    Returns (picks, notes). Each pick is (family, pool, explored before). Unexplored families come
    first. Then come the ones in earlier (explored_only_before: only older runs looked there), then
    the rest of the explored ones, the least explored first in each pool. Every pick the ledger
    holds is marked as explored before, so a scan reads what was proposed there and looks elsewhere
    in the family. Excluded families are never drawn, labor families only with labor, and in a
    mixed draw the assets pool only with assets.

    With about thirty-five families and two dozen territories a launch, the ledger has been everywhere
    after a run or two. Drawing explored families is therefore the normal case and no reason to draw
    fewer: while any family is open to the draw, it is n long. When n is more than the families
    open, the draw goes round them again, and main() gives each copy another mechanism or shift.
    One note says all of this, however many families it covers: a note for each would bury the
    notes a person has to act on.
    """
    explored = explored or {}
    earlier = set(earlier)
    notes = []
    wanted, excluded = list(excluded), set()
    for value in wanted:
        found = excluded_by(value)
        excluded.update(found)
        if not found and normalize(value):
            notes.append(f'--exclude "{value}" names no family in the pools, so it excluded nothing')
    # A pool asked for by name is drawn whatever its weight: asking for the assets pool is itself the statement that
    # the operator owns something. In a mixed draw a pool with no weight has no turn.
    weights = dict(POOL_WEIGHTS, assets=ASSETS_WEIGHT if assets else POOL_WEIGHTS["assets"]) if pool == "all" else {pool: 1}
    pool_names = [name for name in POOLS if weights.get(name)]

    def times_explored(family):
        key = normalize(family)
        return explored.get(key, 0) or (1 if avoid_text and key in avoid_text else 0)

    fresh, stale, again = {}, {}, {}
    for name in pool_names:
        allowed = [f for f in POOLS[name] if normalize(f) not in excluded and (labor or f not in LABOR)]
        fresh[name] = [f for f in allowed if not times_explored(f)]
        stale[name] = [f for f in allowed if times_explored(f) and normalize(f) in earlier]
        repeat = [f for f in allowed if times_explored(f) and normalize(f) not in earlier]
        for queue in (fresh[name], stale[name], repeat):
            rng.shuffle(queue)
        again[name] = sorted(repeat, key=times_explored)
    unexplored = sum(map(len, fresh.values()))

    # Spread each pool's slots evenly through the rotation, with ties broken at random, so that any
    # prefix of a draw (a round of eight, a quick draw of two) keeps roughly the weighted mix.
    order = [name for _, _, name in sorted(
        ((k + 0.5) / weights[name], rng.random(), name) for name in pool_names for k in range(weights[name]))]
    picks = []
    for queues in (fresh, stale, again):
        while len(picks) < n and any(queues.values()):
            for name in order:
                if queues[name] and len(picks) < n:
                    picks.append((queues[name].pop(0), name))
    # Every family open to the draw is now in it once. A longer draw goes round them again in the same order.
    distinct = len(picks)
    while picks and len(picks) < n:
        picks.append(picks[len(picks) % distinct])

    marked = [f for f, _ in picks if times_explored(f)]
    older = [f for f in marked if normalize(f) in earlier]
    said = []
    if not picks:
        said.append(f"none of the {n} territories asked for could be drawn: --exclude left no family open to this draw")
    if marked:
        lead = ("no family open to this draw is unexplored" if not unexplored else
                f"only {unexplored} famil{'y' if unexplored == 1 else 'ies'} open to this draw {'is' if unexplored == 1 else 'are'} unexplored")
        whom = (f"all {n} territories are" if len(marked) == n else
                f"{len(marked)} of the {n} territories {'is' if len(marked) == 1 else 'are'}")
        first = f" ({len(older)} of them explored only before the --revisit-before day, which come first)" if older else ""
        said.append(f"{lead}, so {whom} in families explored before{first}, least explored first, and marked explored: one scan "
                    "covers one mechanism and one shift, so read what the ledger holds for a family and look elsewhere in it")
    if len(picks) > distinct:
        copies = n - distinct
        said.append(f"only {distinct} famil{'y is' if distinct == 1 else 'ies are'} open to this draw, so {copies} of the {n} "
                    f"territories repeat{'s' if copies == 1 else ''} a family, {'' if copies == 1 else 'each '}with another mechanism or shift")
    if said:
        notes.append("; ".join(said))
    return [(f, p, bool(times_explored(f))) for f, p in picks], notes


def sample_cycling(rng, items, n):
    """Sample n items without repeats until the list runs out, then start over."""
    out = []
    while len(out) < n:
        out.extend(rng.sample(items, min(len(items), n - len(out))))
    return out


def vary(rng, families, mechanisms, shifts):
    """Pair each family in a draw with a mechanism and a shift, changing a pair its family already has.

    The lists are short, and a draw can hold a family more than once (--family, or more territories than
    there are families open). Sampling alone then gives some family the same mechanism and the same shift
    twice, in about every other --family draw of two dozen: a scan paid for twice. Such a copy takes another
    shift, or failing that another mechanism, that its family doesn't have yet in this draw. Only a family
    that has had every combination repeats one.
    """
    seen, pairs = set(), []
    for family, mechanism, shift in zip(families, mechanisms, shifts):
        key = normalize(family)
        if (key, mechanism, shift) in seen:
            free = ([(mechanism, s) for s in SHIFTS if (key, mechanism, s) not in seen]
                    or [(m, s) for m in MECHANISMS for s in SHIFTS if (key, m, s) not in seen])
            if free:
                mechanism, shift = rng.choice(free)
        seen.add((key, mechanism, shift))
        pairs.append((mechanism, shift))
    return pairs


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--n", type=int, default=24, help="number of territories (default 24)")
    parser.add_argument("--pool", choices=["all", *POOLS], default="all",
                        help="where families come from (default all: six markets to three programs, and the assets pool only with --assets)")
    parser.add_argument("--assets", action="store_true",
                        help="the operator has said they own something to put to work (hardware, a home, holdings): a mixed draw takes "
                             "the assets pool too, three slots to the markets' six; --exclude the asset families that don't fit what they own")
    parser.add_argument("--labor", action="store_true",
                        help="the operator has stated the skill and five or more hours a week: also draw the program families that pay "
                             "for a person's work (bug and audit bounties, competitions, issue bounties)")
    parser.add_argument("--family", help="fix the family to this value; the mechanism and shift still vary")
    parser.add_argument("--avoid-file", help="the strategy ledger; families it holds are drawn after the unexplored ones, and marked as explored before")
    parser.add_argument("--revisit-before", metavar="YYYY-MM-DD",
                        help="with --avoid-file: a family that runs explored only before this day, and that holds no selected "
                             "strategy, is drawn right after the unexplored ones, ahead of the other explored families")
    parser.add_argument("--exclude", action="append", default=[], metavar="FAMILY",
                        help="never draw this family (repeatable): a family's name, or a word or phrase, which rules out every "
                             "family with it in its name")
    parser.add_argument("--seed", type=int, help="random seed, to reproduce a draw")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    args = parser.parse_args()

    if args.n < 1:
        parser.error("--n must be at least 1")
    if args.family is not None and family_fault(args.family):
        # Say so here: the workflow writes the family into the ledger as it stands, and such a name breaks the row it lands in.
        parser.error(f"--family takes a short name for a class of venue, and this one won't do: {family_fault(args.family)}")
    if args.revisit_before:
        try:
            datetime.date.fromisoformat(args.revisit_before)
        except ValueError:
            parser.error("--revisit-before takes a day as YYYY-MM-DD")
    if args.revisit_before and not args.avoid_file:
        parser.error("--revisit-before needs --avoid-file")
    if args.avoid_file and Path(args.avoid_file).exists():
        # Read before anything is drawn. A ledger that can't be read ends the draw with one line: a draw made without
        # it would send scans back to families the ledger has explored, with nothing to say so.
        try:
            Path(args.avoid_file).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            print(f"{args.avoid_file} is not UTF-8 text (saved in another encoding?): re-save it as UTF-8 and run this again", file=sys.stderr)
            sys.exit(2)
        except OSError as error:
            print(f"{args.avoid_file} can't be read as the ledger ({error.strerror or error}): pass the path of strategies/LEDGER.md", file=sys.stderr)
            sys.exit(2)

    seed = args.seed if args.seed is not None else random.SystemRandom().randrange(10**9)
    rng = random.Random(seed)
    # What the draw was told about the operator. Asking for the assets pool by name says they own something.
    assets = args.assets or args.pool == "assets"

    notes = []
    explored, avoid_text = read_explored(args.avoid_file, notes) if args.avoid_file else ({}, "")

    if args.avoid_file and not Path(args.avoid_file).exists():
        # Say where it looked: a relative path run from the wrong directory looks just like a first run.
        notes.append(f"no ledger at {Path(args.avoid_file).resolve()}, so every family counts as unexplored")
    if args.family is not None:
        # The family is the person's choice, so nothing is avoided or excluded. The ledger still says whether runs have
        # been there, and a scan that is told so reads what they proposed and looks elsewhere in the family.
        keys = pool_families_in(args.family) or (normalize(args.family),)
        seen = any(explored.get(key) for key in keys) or bool(avoid_text and normalize(args.family) in avoid_text)
        families = [(args.family, "user", seen)] * args.n
    else:
        earlier = explored_only_before(args.avoid_file, args.revisit_before) if args.revisit_before else set()
        families, more = draw_families(rng, args.n, args.pool, explored, avoid_text, args.exclude, earlier, assets, args.labor)
        notes += more
    for note in notes:
        print(f"note: {note}", file=sys.stderr)
    names = [family for family, _, _ in families]
    pairs = vary(rng, names, sample_cycling(rng, MECHANISMS, len(names)), sample_cycling(rng, SHIFTS, len(names)))

    territories = [
        {"family": family, "pool": pool, "mechanism": mechanism, "shift": shift, **({"explored": True} if again else {})}
        for (family, pool, again), (mechanism, shift) in zip(families, pairs)
    ]

    if args.json:
        json.dump({"seed": seed, "assets": assets, "labor": args.labor, "notes": notes, "territories": territories}, sys.stdout, indent=2)
        print()
        return

    print(f"Territories to explore (random seed {seed}):\n")
    for i, t in enumerate(territories, 1):
        print(f"{i}. Family: {t['family']}  [{t['pool']}{', explored before' if t.get('explored') else ''}]")
        print(f"   Mechanism: {t['mechanism']}")
        print(f"   Shift:     {t['shift']}\n")
    print("These are places to look, not requirements. Start from what pays there under published terms and")
    print("who collects it today, and only then say what the software does.")
    if args.family is None and args.pool == "all" and not assets:
        print("Left out: families that put to work something the operator owns (--assets, once they have said what).")
    if args.family is None and args.pool in ("all", "programs") and not args.labor:
        print("Left out: programs that pay for a person's work (--labor, once they have stated the skill and the hours).")
    print("Record each territory's family in the ledger so later draws move on.")
    print(f"Reproduce this draw with --seed {seed}.")


if __name__ == "__main__":
    main()
