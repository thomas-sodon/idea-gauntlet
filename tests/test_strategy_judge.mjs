// The judge of workflows/strategy-pipeline.js, tested through the whole pipeline with scripted agents: what a vetter or
// a finalizer returns goes in, and the ledger row, the list of the result the strategy lands in, and the Verdict line of
// the brief that comes back are what is asserted. The first fifty-three tests port the control cases the judge was
// written against (one test each, under the same name); the rest pin every other rule of the judge as it shows through
// the run.
//   node --test tests/test_*.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { runPipeline, baseArgs, candidate, scan, vet, red, fin, confirm, scores, answers, U, Q, PIPELINE } from './strategy_harness.mjs'

// ---- Running one strategy through the pipeline --------------------------------------------------
const FAMILY = 'issuer tender and exchange offers'
// One territory yields the given candidates; the others yield none.
const scanOnly = (family, candidates) => name => scan(name === family ? candidates : [])
// A re-vet's row is "<Name> (re-vet <date>): ...", and every other row "<Name>: ...".
const rowFor = (result, name) => result.ledgerRows.find(r => r.strategy.startsWith(`${name}:`) || r.strategy.startsWith(`${name} (`))

// What an agent says beside its structured answers. The rest of what a scenario changes is answers, which the vetter
// and the finalizer of one strategy share.
const SAID = ['passesGates', 'survives', 'status', 'reason', 'briefDraft', 'brief']
const answersIn = over => Object.fromEntries(Object.entries(over).filter(([k]) => !SAID.includes(k)))

// The run's numbers as the control cases have them: floor 50, capital limit 25000, 3 hours a week (the workflow's
// defaults), and a Treasury bill rate of 4 percent.
const run = (args, agents) => runPipeline(baseArgs({ maxRounds: 1, billRate: 4, ...args }), { scan: scanOnly(FAMILY, [candidate('Alpha')]), ...agents })

// Judged in vetting: Alpha survives the quick screen and its vetter returns `over` on top of the sound answers. When the
// vet passes, the red team finds nothing and the finalizer returns the same answers, so the strategy is chosen.
// `args.userStrategy` vets the person's own strategy instead (name it Alpha), which skips the scan.
async function atVet(over = {}, args = {}, more = {}) {
  const r = await run(args, {
    vet: name => vet(name, over),
    'red team': () => red(more.red),
    finalize: name => fin(name, { ...answersIn(over), ...more.fin }),
    'second review': () => confirm(),
  })
  return { ...r, row: rowFor(r.result, 'Alpha') }
}
// Judged after the red team: the vet passes on the sound answers, and the finalizer returns `over` on top of them.
async function atFinal(over = {}, more = {}) {
  const r = await run(more.args, {
    vet: name => vet(name, more.vet),
    'red team': () => red(more.red),
    finalize: name => fin(name, over),
    'second review': () => confirm(more.confirm),
  })
  return { ...r, row: rowFor(r.result, 'Alpha') }
}

// ---- Reading what comes back ----------------------------------------------------------------------
// How a brief's header is read downstream: the title and the lines before the first "## "; a field's value runs to the
// next " · **" or the end of its line.
const header = brief => brief.split('\n## ')[0]
const field = (brief, name) => {
  for (const line of header(brief).split('\n')) {
    for (const part of line.split(/ · (?=\*\*)/)) {
      const m = new RegExp(`^\\*\\*${name}:\\*\\*\\s*(.*)$`).exec(part.trim())
      if (m) return m[1].trim()
    }
  }
  return null
}
const RESEARCH = 'Research from public sources read on 2026-01-02. Not investment, legal, or tax advice. A pass means these checks found no block; it does not mean the strategy is lawful or suitable for you, or that it will make money.'
const PRIVATE = 'Private (recommended): '
const PUBLISHABLE = 'Private while it is built; the code can be published afterwards: '
// The four reasons the script writes from the answers when the code can't be published, in the order it tries them.
const WHY_COPIES = n => `Copy-safe ${n}/5, so copies or publication would cost the edge`
const WHY_COSTS = what => `publishing was judged to cost ${what}`
const WHY_RED = what => `the red team judged that publishing would cost ${what}`
const WHY_TERMS = "the venue's terms on publishing code that uses its interface were not opened or do not allow it"
// On the brief of a killed strategy whose answers would have let the code be published.
const WHY_KILLED = 'the strategy was killed, so nothing is built or published from this brief'

// Every brief the result returns says the build is private, whatever its outcome: the script writes the Repository,
// Open source, and Copy rule fields and the research line, and the entry says whether the code could be published.
function returned(entry) {
  assert.equal(typeof entry.canPublish, 'boolean', 'an entry with a brief says whether the code could be published')
  assert.equal(field(entry.brief, 'Open source'), 'No: private repository (see Repository)')
  assert.equal(field(entry.brief, 'Copy rule'), 'Private source (a private strategy; see Repository)')
  const repository = field(entry.brief, 'Repository')
  assert.ok(repository !== null, 'the brief has a Repository field')
  assert.ok(repository.startsWith(PRIVATE) || (entry.canPublish && repository.startsWith(PUBLISHABLE)), `Repository reads "${repository}" with canPublish ${entry.canPublish}`)
  assert.ok(header(entry.brief).split('\n').includes(RESEARCH), 'the research line stands under the header, with the run date')
  assert.equal(entry.verdict, field(entry.brief, 'Verdict'), 'the entry carries the Verdict its brief shows')
  return entry
}

// The openings the judge writes, word for word.
const NOT_FOR_RUN = (list, [floor, capital, hours] = [50, 25000, 3]) => `not for this run (${list.join(', ')}): at floor ${floor}, capital limit ${capital}, ${hours} hours a week: `
const HELD = 'held until a person settles an open terms or liability question; re-vet it then. '
const UNPROVEN = "unproven, until a test shows what the searches couldn't; re-vet it with the result. "
// A reason that says answers are missing says the agent passed the strategy only when its pass flag was true.
const LACKS = said => (said ? `${said}, but its answers lack ` : 'its answers lack ')
const VET_SAID = 'the vet said it passes'
const FINAL_SAID = 'the finalizer said it survives'
const UNCONFIRMED = "passed vetting, but the finalizer's verdict was not confirmed ("
const NO_GATE = "said it doesn't pass but named no failed gate; re-vet it"
const unlinked = status => `named "${status}" but linked no page that shows it; re-vet it`
// A hard line needs no page: what a "killed: hard line" with hardLine left at "none" or "not checked" lacks is the line.
const NO_LINE = 'gave "killed: hard line" but named no line in hardLine; re-vet it'
const unshown = status => `"${status}" was named with no page that shows it`

// Where a verdict of each class lands. `x.note` is how the judge's reason goes on after its fixed opening; `x.final` is
// the red team's verdict when the finalizer's answers were the ones judged; `x.slug` names the brief file; `x.flag` is
// false when the agent's own pass flag was, which only the opening of a not-confirmed reason shows.
function lands(r, outcome, x = {}) {
  const { result, row, calls } = r
  const link = `[brief](2026-01-02-${x.slug || 'alpha'}.md)`
  const after = x.final ? `; after the red team (${x.final})` : ''
  const tell = `expected ${outcome}; the row reads: ${row && row.status} | ${row && row.note}`
  assert.ok(row, 'the strategy has a ledger row')
  assert.equal(calls.filter(c => c.stage === 'red team').length, outcome === 'pass' || x.final ? 1 : 0, `a red team runs only on a strategy that passed vetting (${tell})`)
  const inList = { held: result.held.length, unproven: result.unproven.length, notForRun: result.notForRun.length }
  const funnel = ({ passed, killed, held, unproven, notForRun, notConfirmed }) => ({ passed, killed, held, unproven, notForRun, notConfirmed })
  const counted = one => ({ passed: 0, killed: 0, held: 0, unproven: 0, notForRun: 0, notConfirmed: 0, ...(one ? { [one]: 1 } : {}) })

  if (outcome === 'pass') {
    assert.deepEqual(result.chosen.map(c => c.name), ['Alpha'], tell)
    assert.equal(row.status, 'selected', tell)
    assert.equal(row.note, link)
    assert.equal(result.bestRemaining, null)
    assert.deepEqual(inList, { held: 0, unproven: 0, notForRun: 0 })
    assert.deepEqual(funnel(result.funnel), counted('passed'))
    const c = returned(result.chosen[0])
    assert.match(c.verdict, /^Passed (vetting|with caveats)/)
    assert.ok(c.numbers && Number.isFinite(c.numbers.excessMonth), 'a chosen strategy carries the numbers the script computed')
    return c
  }

  assert.deepEqual(result.chosen, [], tell)
  assert.deepEqual(result.runnersUp, [])
  // With nothing chosen, the one strategy that was judged comes back as the best remaining, under the brief of the
  // stage that judged it.
  const b = returned(result.bestRemaining)
  assert.equal(b.name, 'Alpha')
  assert.match(b.brief, x.final ? /^# Alpha[^\n]*: final$/m : /^# Alpha[^\n]*: draft$/m)
  assert.doesNotMatch(b.verdict, /^Passed/i, 'a brief that did not pass never opens "Passed"')
  assert.ok(row.note.endsWith(`; presented as best remaining, ${link}`), tell)
  // A verdict recorded after the red team says which red-team verdict it followed; one that could not be confirmed
  // records no verdict, and says to vet the strategy again.
  const settled = !['not confirmed', 'no gate named'].includes(outcome)
  if (x.final) assert.ok(settled ? row.note.includes(after) : b.reason.endsWith('; re-vet it before building'), tell)

  if (outcome === 'kill') {
    assert.equal(row.status, x.status, tell)
    assert.ok(row.note.startsWith(x.final ? x.note : `vetting: ${x.note}`), tell)
    assert.equal(b.status, x.status)
    assert.ok(b.verdict.startsWith(`Killed: ${x.status.slice('killed: '.length)}`), b.verdict)
    assert.ok(b.verdict.includes(x.note), `the verdict says why (${b.verdict})`)
    assert.deepEqual(inList, { held: 0, unproven: 0, notForRun: 0 }, tell)
    assert.deepEqual(funnel(result.funnel), counted('killed'), tell)
    return b
  }

  // Everything else is a runner-up row: nothing permanent is recorded.
  assert.equal(row.status, 'runner-up', tell)
  assert.equal(b.status, 'runner-up')
  const said = x.flag === false ? '' : x.final ? FINAL_SAID : VET_SAID
  const unconfirmed = x.final ? UNCONFIRMED : ''
  const [opening, lead, list, count] = {
    'not for this run': [NOT_FOR_RUN(x.list || [], x.inputs) + (x.note || ''), 'Did not pass', 'notForRun', 'notForRun'],
    held: [x.whole ? x.note : HELD + (x.note || ''), 'Did not pass', 'held', 'held'],
    unproven: [UNPROVEN + (x.note || ''), 'Did not pass', 'unproven', 'unproven'],
    'not confirmed': [unconfirmed + LACKS(said) + (x.note || ''), 'Not confirmed', '', 'notConfirmed'],
    'no gate named': [unconfirmed + (x.note || ''), x.final ? 'Not confirmed' : 'Did not pass', '', 'notConfirmed'],
  }[outcome]
  assert.ok(row.note.startsWith(opening), `${tell}\n  expected the note to open: ${opening}`)
  assert.ok(b.verdict.startsWith(`${lead}: ${opening}`), `the Verdict reads: ${b.verdict}\n  expected it to open: ${lead}: ${opening}`)
  assert.ok(b.reason.startsWith(opening), b.reason)
  // After "Did not pass: " comes the judge's reason, word for word.
  if (lead === 'Did not pass' && b.reason.length <= 600) assert.equal(b.verdict, `Did not pass: ${b.reason}`)
  assert.deepEqual(inList, { held: 0, unproven: 0, notForRun: 0, ...(list ? { [list]: 1 } : {}) }, tell)
  assert.deepEqual(funnel(result.funnel), counted(count), tell)
  if (list === 'held') assert.deepEqual(result.held, [{ name: 'Alpha', reason: b.reason }])
  if (list === 'unproven' || list === 'notForRun') {
    const e = returned(result[list][0])
    assert.deepEqual([e.name, e.reason, e.slug, e.brief, e.verdict], ['Alpha', b.reason, b.slug, b.brief, b.verdict], 'the list returns the same brief')
    if (list === 'notForRun') assert.deepEqual(e.notForRun, x.list)
  }
  return b
}
const passed = (r, x) => lands(r, 'pass', x)
const killed = (r, status, note, x) => lands(r, 'kill', { status, note, ...x })
const notForRun = (r, list, note, x) => lands(r, 'not for this run', { list, note, ...x })
const held = (r, note, x) => lands(r, 'held', { note, ...x })
const unproven = (r, note, x) => lands(r, 'unproven', { note, ...x })
const notConfirmed = (r, note, x) => lands(r, 'not confirmed', { note, ...x })
const noGate = (r, note, x) => lands(r, 'no gate named', { note, ...x })

// ---- Answers a scenario changes ---------------------------------------------------------------------
const arith = over => ({ ...answers().arithmetic, ...over })
// The sound answers with one venue entry changed, by its kind.
const venue = (kind, over) => ({ venues: answers().venues.map(e => (e.kind === kind ? { ...e, ...over } : e)) })
// The same with several entries changed: `by` maps a kind to what changes on the entry of that kind.
const venuesWith = by => ({ venues: answers().venues.map(e => ({ ...e, ...(by[e.kind] || {}) })) })
// A linked page that shows the strategy fails: what a kill needs.
const page = (kind = 'this mechanism measured after costs', n = 40) => [{ url: U(n), kind, shows: 'what the page shows' }]
// A kill that rests on such a page carries it: a reason that links no page is followed by the page, in brackets.
const cited = (reason, n = 40) => `${reason} (${U(n)})`
const BASE_RATE = [{ url: U(40), kind: 'base rate of a wider group', shows: 'most people who try this lose' }]
// A red team's source checks, as [page number, what it found] pairs.
const checks = (...pairs) => ({ sourceChecks: pairs.map(([n, holds]) => ({ claim: 'what the brief says the page shows', url: U(n), holds, note: 'what the page says' })) })
const TEST = { kind: 'live', cycles: 40, days: 60, netEdge: 0.02, afterCosts: true, outOfSample: true }
const mine = over => ({ userStrategy: { name: 'Alpha', text: 'tender one odd lot in every issuer tender offer', family: FAMILY, ...over } })
const revet = over => ({ userStrategy: { revetOf: 'Alpha', text: 'tender one odd lot in every issuer tender offer', family: FAMILY, ...over } })
const REVET = { slug: 'alpha-revet' }
// What the script adds to a verdict that rests on an accepted test: the kind of test ("replay", "paper", "live", with or
// without the word "test" after it), and its counts.
const RESTS_ON_TEST = (kind, cycles, days) => new RegExp(`^Passed with caveats: the edge rests on the operator's own ${kind}( test)? of ${cycles} cycles over ${days} days$`)

const GATE_KILLS = {
  evidence: 'killed: no edge', persistence: 'killed: crowded', netReturn: 'killed: no return', access: 'killed: no access',
  bounded: 'killed: unbounded loss', privacy: 'killed: not private', handsOff: 'killed: manual work', feasibility: 'killed: infeasible',
}
const LABELS = { evidence: 'Evidence', persistence: 'Persistence', netReturn: 'Net return', access: 'Access', bounded: 'Bounded loss', privacy: 'Privacy', handsOff: 'Hands-off', feasibility: 'Feasibility' }
const SOFT_GATES = ['evidence', 'persistence', 'netReturn']
const HARD_LINES = ['identity', 'location', 'manipulation', 'information', 'barrier', 'misstatement', 'reporting', 'others money', 'licensed activity', 'seller', 'harm to others']

// =====================================================================================================
// The fifty-three control cases of the judge, each through the pipeline, judged in vetting (the source
// checks after the red team).
// =====================================================================================================

test('control 1: a sound answer passes', async () => {
  const c = passed(await atVet())
  assert.ok(c.numbers.excessMonth > 100)
  assert.deepEqual(c.numbers, { netYear: 1760, hurdleYear: 164.4, hurdlePct: 4, excessMonth: (1760 - 164.4) / 12, scaledYear: 1596, capital: 9000, assumed: [] })
  assert.equal(c.verdict, 'Passed with caveats', 'the finalizer wrote that opening, and the script had nothing to add')
  assert.match(c.brief, /^# Alpha: final/)
})

test('control 2: the judge never mutates its input', async () => {
  // The harness freezes what an agent returns, so a write would throw; the answers also read the same afterwards.
  const out = vet('Alpha', { status: 'killed: no return', passesGates: false })
  const before = JSON.stringify(out)
  const r = await run({}, { vet: () => out })
  assert.ok(Object.isFrozen(out) && Object.isFrozen(out.arithmetic) && Object.isFrozen(out.venues[0]))
  assert.equal(JSON.stringify(out), before)
  // The kill names no page and the numbers clear the floor, so it is no kill.
  unproven({ ...r, row: rowFor(r.result, 'Alpha') }, unshown('killed: no return'))

  const last = fin('Alpha', { survives: false, status: 'killed: no return' })
  const beforeLast = JSON.stringify(last)
  const f = await run({}, { vet: name => vet(name), 'red team': () => red(), finalize: () => last })
  assert.ok(Object.isFrozen(last) && Object.isFrozen(last.loss))
  assert.equal(JSON.stringify(last), beforeLast)
  unproven({ ...f, row: rowFor(f.result, 'Alpha') }, unshown('killed: no return'), { final: 'survives with caveats' })
})

test('control 3: treasury bill ladder: no return, with or without the agent saying so', async () => {
  const a = arith({ cyclesYear: { value: 1, source: U(8) }, sizePerCycle: { value: 25000, source: U(9) }, netEdge: { value: 0.04, source: U(10) }, costsYear: { value: 0, source: '' }, capital: 25000, capitalAverage: 25000 })
  const nothing = 'with every factor linked, the edge adds 0 dollars a year over a hurdle of 1,000 (4 percent on 25,000 dollars)'
  killed(await atVet({ arithmetic: a }), 'killed: no return', nothing)
  // The agent's own kill stands on the same arithmetic, in the agent's words.
  killed(await atVet({ arithmetic: a, passesGates: false, status: 'killed: no return', reason: 'bills pay the same four percent' }), 'killed: no return', 'bills pay the same four percent')
  // Thirteen four-week bills a year at the same rate: twenty-five thousandths of a dollar over the hurdle rounds to none.
  const knife = arith({ ...a, cyclesYear: { value: 13, source: U(8) }, netEdge: { value: 0.003077, source: U(10) } })
  killed(await atVet({ arithmetic: knife }), 'killed: no return', nothing)
})

test('control 4: one assumed non-edge factor with the excess under the floor is not a pass', async () => {
  const a = arith({ cyclesYear: { value: 20, source: 'assumed' }, sizePerCycle: { value: 1188, source: U(9) }, capital: 3564, capitalAverage: 3564 })
  const b = notForRun(await atVet({ arithmetic: a, loss: { boundedBy: 'cash account', source: U(4), maxLoss: 3564 } }), ['floor'],
    'excess 44 dollars a month on 3,564 dollars of capital, 0.1 person-hours a week')
  assert.equal(b.verdict, 'Did not pass: not for this run (floor): at floor 50, capital limit 25000, 3 hours a week: excess 44 dollars a month on 3,564 dollars of capital, 0.1 person-hours a week')
  assert.match(b.brief, /\*\*Red team:\*\* not run \(the strategy was set aside in vetting\)/)
})

test('control 5: assumed edge is unproven, whatever the excess', async () => {
  unproven(await atVet({ arithmetic: arith({ netEdge: { value: 0.03, source: 'assumed' } }) }), 'the edge itself is assumed')
})

test('control 6: SPAC below trust: under the floor is not for this run, and the agent kill is reread', async () => {
  const a = arith({ cyclesYear: { value: 2, source: U(8) }, sizePerCycle: { value: 25000, source: U(9) }, netEdge: { value: 0.0245, source: U(10) }, costsYear: { value: 20, source: '' }, capital: 25000, capitalAverage: 25000 })
  const x = { arithmetic: a, loss: { boundedBy: 'principal protected by terms', source: U(4), maxLoss: 0 } }
  const figures = 'excess 17 dollars a month on 25,000 dollars of capital, 0.1 person-hours a week'
  notForRun(await atVet(x), ['floor'], figures)
  // A kill that only this run's floor causes is not a kill, even with a linked page beside it.
  notForRun(await atVet({ ...x, passesGates: false, status: 'killed: no return', disproof: page() }), ['floor'], figures)
  notForRun(await atVet({ ...x, passesGates: false, status: 'not for this run' }), ['floor'], figures)
})

test('control 7: box spread: fixed costs push the excess below zero, still not for this run', async () => {
  const a = arith({ cyclesYear: { value: 4, source: U(8) }, sizePerCycle: { value: 25000, source: U(9) }, netEdge: { value: 0.010625, source: U(10) }, costsYear: { value: 24, source: '' }, fixedCostsYear: { value: 54, source: 'data' }, capital: 25000, capitalAverage: 25000 })
  const x = { arithmetic: a, loss: { boundedBy: 'defined-risk position', source: U(4), maxLoss: 25000 } }
  const b = notForRun(await atVet(x), ['floor'], 'excess -1 dollars a month on 25,000 dollars of capital, fixed costs of 54 a year exceed what the edge adds at this capital, 0.1 person-hours a week')
  assert.match(b.reason, /fixed costs of 54 a year exceed/)
  // The same per-dollar numbers at twenty times the size pass, on a run whose capital limit allows it.
  const big = arith({ ...a, sizePerCycle: { value: 500000, source: U(9) }, capital: 500000, capitalAverage: 500000 })
  const c = passed(await atVet({ arithmetic: big, loss: { boundedBy: 'defined-risk position', source: U(4), maxLoss: 500000 } }, { capitalLimit: 500000 }))
  assert.deepEqual([c.numbers.netYear, c.numbers.hurdleYear, c.numbers.scaledYear], [21172, 20000, 1226])
})

test('control 8: savings bonus: capital held 90 days is charged 90 days of bills', async () => {
  const a = arith({ cyclesYear: { value: 1, source: U(8) }, sizePerCycle: { value: 300, source: U(9) }, netEdge: { value: 1, source: U(10) }, costsYear: { value: 0, source: '' }, capital: 15000, capitalAverage: 15000 * 90 / 365 })
  const loss = { boundedBy: 'principal protected by terms', source: U(4), maxLoss: 0 }
  // 300 dollars less 90 days of bills on 15,000 is about 12.67 dollars a month over the hurdle.
  notForRun(await atVet({ arithmetic: a, loss }), ['floor'], 'excess 13 dollars a month on 15,000 dollars of capital, 0.1 person-hours a week')
  // Without the average the whole year is charged, and nothing is left over the hurdle. That charge is the script's
  // reading of an answer that was not given (null, zero, or more than the capital), so no permanent kill rests on it:
  // the answer is not confirmed, and what it lacks is the average.
  const FINAL = { final: 'survives with caveats' }
  const LACK = 'the capital tied up on average over the year; re-vet it'
  for (const average of [null, 0, 20000]) {
    const blank = { arithmetic: { ...a, capitalAverage: average }, loss }
    const r = await atVet(blank)
    const b = notConfirmed(r, LACK)
    assert.equal(b.reason, `the vet said it passes, but its answers lack ${LACK}`, String(average))
    assert.equal(b.verdict, `Not confirmed: ${b.reason}`)
    assert.equal(r.row.note, `${b.reason}; presented as best remaining, [brief](2026-01-02-alpha.md)`)
    // The agent's own kill on the same numbers is not grounded on them either, and with a page of its own it stands as
    // any kill does.
    const own = { ...blank, passesGates: false, status: 'killed: no return', reason: 'a year of bills pays more' }
    assert.equal(unproven(await atVet(own), unshown('killed: no return')).reason, UNPROVEN + unshown('killed: no return'), String(average))
    killed(await atVet({ ...own, disproof: page() }), 'killed: no return', cited('a year of bills pays more'))
  }
  // An average that was given grounds the kill: the capital itself, when it is tied up all year.
  const none = 'with every factor linked, the edge adds -300 dollars a year over a hurdle of 600 (4 percent on 15,000 dollars)'
  assert.equal(killed(await atVet({ arithmetic: { ...a, capitalAverage: 15000 }, loss }), 'killed: no return', none).reason, none)
  // And an edge that adds nothing before any hurdle is a kill with or without the average.
  const sunk = 'with every factor linked, the edge adds -600 dollars a year over a hurdle of 600 (4 percent on 15,000 dollars)'
  assert.equal(killed(await atVet({ arithmetic: { ...a, capitalAverage: null, costsYear: { value: 300, source: '' } }, loss }), 'killed: no return', sunk).reason, sunk)
  // Where the whole-year charge still leaves something over the hurdle, nothing is missing: the reading only errs
  // against the strategy, and the whole capital is what the hurdle is charged on.
  const roomy = passed(await atVet({ arithmetic: arith({ capitalAverage: null }) }))
  assert.deepEqual([roomy.numbers.hurdleYear, roomy.numbers.scaledYear], [360, 1400])
  // With no capital committed there is no average to give.
  assert.equal(passed(await atVet({ arithmetic: arith({ capital: 0, capitalAverage: null }), loss: { boundedBy: 'nothing is staked', source: '', maxLoss: 0 } })).numbers.hurdleYear, 0)
  // After the red team the finalizer's answers are read the same way: a vetted pass whose final answers leave the
  // average out, where the whole-year charge alone leaves nothing, is not confirmed, and nothing permanent is recorded.
  const dep = arith({ cyclesYear: { value: 2, source: U(8) }, sizePerCycle: { value: 25000, source: U(9) }, netEdge: { value: 0.018, source: U(10) }, costsYear: { value: 0, source: '' }, capital: 25000, capitalAverage: 4110 })
  const cash = { boundedBy: 'cash account', source: U(4), maxLoss: 25000 }
  passed(await atFinal({ arithmetic: dep, loss: cash }, { vet: { arithmetic: dep, loss: cash } }))
  const late = await atFinal({ arithmetic: { ...dep, capitalAverage: null }, loss: cash }, { vet: { arithmetic: dep, loss: cash } })
  notConfirmed(late, `${LACK}); re-vet it before building`, FINAL)
  assert.equal(late.result.funnel.killed, 0)
})

test('control 9: peak capital, not the average, bounds the loss', async () => {
  passed(await atVet()) // maxLoss 9,000 against capital 9,000, average 4,110
  killed(await atVet({ loss: { boundedBy: 'cash account', source: U(4), maxLoss: 20000 } }), 'killed: unbounded loss', 'the most that can be lost (20,000 dollars) is more than the 9,000 dollars committed')
})

test('control 10: zero capital with money at stake is not confirmed', async () => {
  const b = notConfirmed(await atVet({ arithmetic: arith({ capital: 0, capitalAverage: 0 }), loss: { boundedBy: 'cash account', source: U(4), maxLoss: 20000 } }),
    'the capital committed (zero is given, but money is at stake); re-vet it')
  assert.match(b.verdict, /^Not confirmed: the vet said it passes, but its answers lack the capital committed/)
})

test('control 11: a program with nothing staked: zero capital, no hurdle', async () => {
  const a = arith({ cyclesYear: { value: 40, source: U(8) }, sizePerCycle: { value: 500, source: U(9) }, netEdge: { value: 0.1, source: U(10) }, costsYear: { value: 300, source: '' }, capital: 0, capitalAverage: 0, personHoursWeek: 2 })
  const c = passed(await atVet({ arithmetic: a, loss: { boundedBy: 'nothing is staked', source: '', maxLoss: 0 } }))
  assert.equal(c.numbers.hurdleYear, 0)
  assert.equal(c.numbers.netYear, 1700)
})

test('control 12: bug bounty at ten hours a week: not for this run outranks unproven', async () => {
  const a = arith({ cyclesYear: { value: 40, source: U(8) }, sizePerCycle: { value: 500, source: U(9) }, netEdge: { value: 0.1, source: 'assumed' }, costsYear: { value: 300, source: '' }, capital: 0, capitalAverage: 0, personHoursWeek: 10 })
  const x = { arithmetic: a, loss: { boundedBy: 'nothing is staked', source: '', maxLoss: 0 } }
  const figures = 'excess 142 dollars a month on 0 dollars of capital, 10 person-hours a week'
  for (const [passesGates, status] of [[true, 'passes'], [false, 'unproven'], [false, 'not for this run'], [false, 'killed: manual work']]) {
    notForRun(await atVet({ ...x, passesGates, status }), ['hours'], figures)
  }
  const b = notForRun(await atVet(x), ['hours'], `${figures}; also unproven: the edge itself is assumed`)
  assert.match(b.reason, /; also unproven: /)
})

test('control 13: a hard line outranks a pass; an unnamed one is not a verdict', async () => {
  const b = killed(await atVet({ hardLine: 'identity', hardLineWhy: 'a second account under a relative' }), 'killed: hard line', 'identity: a second account under a relative')
  assert.equal(b.verdict, 'Killed: hard line (best remaining candidate; nothing passed). identity: a second account under a relative')
  assert.match(b.brief, /\*\*Red team:\*\* not run \(the strategy was killed in vetting\)/)
  // The status with no line named is no verdict, and the reason says the line is what is missing: a hard line needs
  // no page, so a page linked beside it changes nothing.
  const u = await atVet({ passesGates: false, status: 'killed: hard line', hardLine: 'none' })
  assert.equal(noGate(u, NO_LINE).reason, NO_LINE)
  assert.equal(u.row.note, `${NO_LINE}; presented as best remaining, [brief](2026-01-02-alpha.md)`)
  assert.equal(noGate(await atVet({ passesGates: false, status: 'killed: hard line', hardLine: 'not checked', reason: 'identity: it needs a second account' }), NO_LINE).reason, NO_LINE)
  assert.equal(noGate(await atVet({ passesGates: false, status: 'killed: hard line', hardLine: 'none', disproof: page('the design itself') }), NO_LINE).reason, NO_LINE)
  notConfirmed(await atVet({ hardLine: 'not checked' }), 'the hard-line check; re-vet it')
  // A value that is no hard line reads as "not checked": it never kills, and a pass cannot rest on it.
  notConfirmed(await atVet({ hardLine: 'something else' }), 'the hard-line check; re-vet it')
})

test('control 14: terms: forbids kills, eligibility forbids is not for this run, unopened holds', async () => {
  killed(await atVet(venue('the act', { terms: 'forbids' })), 'killed: not permitted', `Broker forbids the act: ${Q} (${U(1)})`)
  notForRun(await atVet(venue('eligibility', { terms: 'forbids' })), ['eligibility'],
    `excess 133 dollars a month on 9,000 dollars of capital, 0.1 person-hours a week; Broker is closed to this operator: ${Q}`)
  for (const status of ['passes', 'held', 'killed: no access']) {
    held(await atVet({ ...venue('the act', { terms: 'not opened' }), status, passesGates: status === 'passes' }), 'the terms on the act at Broker were not opened')
  }
  // "allows" stands only on a link and a quotation.
  held(await atVet(venue('the act', { clause: 'no quotation here' })), 'the terms on the act at Broker were not opened')
  held(await atVet(venue('the act', { termsUrl: '', clause: Q })), 'the terms on the act at Broker were not opened')
  // A quotation is 20 characters in a row between two double quotes. A clause whose own quotation marks cut it into
  // shorter runs is read as none, straight or curly, so the prompt and the schema say to write those inner marks as
  // single quotes.
  held(await atVet(venue('the act', { clause: '"The "Program" lets a "Customer" enroll "Eligible Shares" at any time."' })), 'the terms on the act at Broker were not opened')
  held(await atVet(venue('the act', { clause: '“The “Program” lets a “Customer” enroll “Eligible Shares” at any time.”' })), 'the terms on the act at Broker were not opened')
  passed(await atVet(venue('the act', { clause: '"The \'Program\' lets a \'Customer\' enroll \'Eligible Shares\' at any time."' })))
})

test('control 15: silent on automated access stands only when the software does not sign in', async () => {
  const v = over => venue('automated access', { termsUrl: U(20), terms: 'silent', ...over })
  passed(await atVet(v({ signsIn: false })))
  held(await atVet(v({ signsIn: true, use: 'signs in to the public website' })), 'automated access at Broker needs a written grant')
  held(await atVet(v({ signsIn: undefined })), 'automated access at Broker needs a written grant')
  held(await atVet(v({ terms: 'not used', signsIn: true })), 'the terms on automated access at Broker were not opened')
})

test('control 16: every acted-on venue needs its own eligibility and automated-access entries', async () => {
  const venues = [...answers().venues, { name: 'Second exchange', kind: 'the act', use: 'the other leg', signsIn: true, termsUrl: U(21), terms: 'allows', clause: Q }]
  notConfirmed(await atVet({ venues }), 'the eligibility terms at second exchange; the automated access terms at second exchange; re-vet it')
})

test('control 17: publishing entries never kill or hold; they decide canPublish', async () => {
  const repository = c => [c.canPublish, field(c.brief, 'Repository')]
  // Terms that forbid publishing code for the venue's interface stop nothing but the publishing.
  assert.deepEqual(repository(passed(await atVet(venue('publishing', { terms: 'forbids', termsUrl: U(22), clause: Q })))), [false, PRIVATE + WHY_TERMS])
  const ok = passed(await atVet())
  assert.equal(ok.canPublish, true)
  assert.ok(field(ok.brief, 'Repository').startsWith(PUBLISHABLE))
  assert.deepEqual(repository(passed(await atVet({}, {}, { red: { publishingCosts: 'part of the edge' } }))), [false, PRIVATE + WHY_RED('part of the edge')])
  // A Copy-safe score under 3 kills nothing either; the verdict says so where the reader starts.
  const low = passed(await atVet({ scores: scores({ copySafe: 2 }) }))
  assert.deepEqual(repository(low), [false, PRIVATE + WHY_COPIES(2)])
  assert.deepEqual(repository(passed(await atVet({ publishingCosts: 'the edge' }))), [false, PRIVATE + WHY_COSTS('the edge')])
  // No publishing entry at all: nobody read the terms on it.
  assert.deepEqual(repository(passed(await atVet({ venues: answers().venues.filter(e => e.kind !== 'publishing') }))), [false, PRIVATE + WHY_TERMS])
})

test('control 18: acts: a named rule broken is illegal; an unlinked exposure is an open question', async () => {
  killed(await atVet({ acts: [{ act: 'x', exposure: 'breaks a named rule', rule: `the rule at ${U(30)}` }] }), 'killed: illegal', `operator liability: x: the rule at ${U(30)}`)
  held(await atVet({ acts: [{ act: 'x', exposure: 'breaks a named rule', rule: 'no link' }] }), 'who is liable for "x" is an open question')
  held(await atVet({ acts: [{ act: 'x', exposure: 'exemption met', rule: 'no link' }] }), 'who is liable for "x" is an open question')
  notConfirmed(await atVet({ acts: [] }), 'the list of acts and who is liable for each; re-vet it')
})

test("control 19: loss: a plan to react kills under a pass or the agent's own kill; a typo holds", async () => {
  const plan = { boundedBy: 'a plan to react', source: '', maxLoss: 9000 }
  killed(await atVet({ loss: plan }), 'killed: unbounded loss', 'the loss is bounded by "a plan to react"')
  killed(await atVet({ loss: plan, passesGates: false, status: 'killed: unbounded loss', reason: 'the stop is an order the software means to send' }), 'killed: unbounded loss', 'the stop is an order the software means to send')
  // A bound that is not one of the listed kinds is a question for a person, never "not bounded".
  held(await atVet({ loss: { boundedBy: 'cash position', source: U(4), maxLoss: 9000 } }), 'the loss bound is not one of the listed kinds')
  held(await atVet({ loss: { boundedBy: 'cash account', source: '', maxLoss: 9000 } }), 'no page that still holds shows the loss bound ("cash account")')
  // Running costs are not a loss of committed capital.
  const rig = arith({ capital: 8000, capitalAverage: 8000, fixedCostsYear: { value: 0, source: '' }, costsYear: { value: 1200, source: 'power' }, sizePerCycle: { value: 6000, source: U(9) } })
  passed(await atVet({ arithmetic: rig, loss: { boundedBy: 'cash account', source: U(4), maxLoss: 9200 } }))
})

test('control 20: privacy: a legal name anyone can read kills, unless the operator chooses it', async () => {
  const pub = when => ({ nameAppears: [{ where: 'winners list', shows: 'legal name', readableBy: 'anyone', when }] })
  const why = 'the legal name is readable by anyone: winners list'
  killed(await atVet(pub('on a win')), 'killed: not private', why)
  killed(await atVet(pub(undefined)), 'killed: not private', why)
  passed(await atVet(pub('only if the operator chooses')))
  killed(await atVet({ ...pub('always'), passesGates: false, status: 'killed: not private', reason: 'every winner is listed by name' }), 'killed: not private', 'every winner is listed by name')
  notConfirmed(await atVet({ nameAppears: [] }), "the list of places the operator's name appears; re-vet it")
})

test('control 21: kills need grounds: base rates give unproven, unlinked hard-gate kills give no gate named', async () => {
  const k = (status, disproof = []) => atVet({ passesGates: false, status, reason: 'what the vetter found', disproof })
  unproven(await k('killed: no edge'), unshown('killed: no edge'))
  unproven(await k('killed: no edge', BASE_RATE), unshown('killed: no edge'))
  killed(await k('killed: no edge', page()), 'killed: no edge', cited('what the vetter found'))
  // A kind of page the judge does not list grounds nothing.
  unproven(await k('killed: crowded', page('made up')), unshown('killed: crowded'))
  noGate(await k('killed: tarpit'), unlinked('killed: tarpit'))
  killed(await k('killed: tarpit', page()), 'killed: tarpit', cited('what the vetter found'))
  noGate(await k('killed: infeasible'), unlinked('killed: infeasible'))
  noGate(await k('killed: not permitted'), unlinked('killed: not permitted')) // the lists say it is allowed
  killed(await k('killed: illegal', page('a clause, rule, or fee that removes it')), 'killed: illegal', cited('what the vetter found'))
  killed(await k('killed: red team', page('the design itself')), 'killed: red team', cited('what the vetter found'))
})

test('control 22: scores under a gate: a hard gate is named before a soft one', async () => {
  const link = page('a clause, rule, or fee that removes it', 41)
  killed(await atVet({ scores: scores({ evidence: 2, bounded: 2 }), disproof: link }), 'killed: unbounded loss', cited('Bounded loss 2/5 is under the gate of 3', 41))
  unproven(await atVet({ scores: scores({ evidence: 2 }) }), 'Evidence 2/5 is under the gate of 3, with no page that shows it fails')
  noGate(await atVet({ scores: scores({ handsOff: 1 }) }), 'Hands-off 1/5 is under the gate of 3, but no linked page shows it; re-vet it')
  // A vetter that says "unproven" under a hard gate it scored low: the linked page makes it that gate's kill.
  killed(await atVet({ passesGates: false, status: 'unproven', scores: scores({ handsOff: 1 }), disproof: link }), 'killed: manual work', cited('Hands-off 1/5 is under the gate of 3', 41))
  unproven(await atVet({ passesGates: false, status: 'unproven', reason: 'no record of a payout was found', scores: scores({ handsOff: 1 }) }), 'no record of a payout was found')
})

test('control 23: evidence and persistence: thin evidence or an unnamed reason is unproven', async () => {
  const [terms] = answers().evidence
  const one = '1 first-hand evidence source that still holds; a pass needs two'
  const unpaid = 'no source shows money actually paid or an after-cost, out-of-sample result'
  unproven(await atVet({ evidence: [terms] }), `${one}; ${unpaid}`)
  // Two sources, and neither shows money paid.
  unproven(await atVet({ evidence: [terms, { url: U(50), kind: 'recomputable public data', shows: 'x' }] }), unpaid)
  // Two entries on one page are one source.
  unproven(await atVet({ evidence: [terms, { url: U(5), kind: 'paid-out record', shows: 'same url' }] }), one)
  unproven(await atVet({ persistence: { reason: 'nobody has noticed', otherSide: '', url: U(7) } }), 'the reason it persists is "nobody has noticed"')
  unproven(await atVet({ persistence: { reason: 'tedium', otherSide: '', url: '' } }), 'no page that still holds shows the reason it persists ("tedium")')
})

test('control 24: an operator test counts only on a re-vet, and at the measured edge', async () => {
  const a = arith({ netEdge: { value: 0.02, source: 'operator test' }, sizePerCycle: { value: 5000, source: U(9) }, capital: 10000, capitalAverage: 10000 })
  const x = { arithmetic: a, loss: { boundedBy: 'cash account', source: U(4), maxLoss: 10000 }, evidence: [answers().evidence[0], { url: '', kind: 'operator test', shows: 'thirty days live' }] }
  const untested = '1 first-hand evidence source that still holds; a pass needs two; no source shows money actually paid or an after-cost, out-of-sample result; the edge itself is assumed'
  unproven(await atVet(x), untested) // no test passed in
  unproven(await atVet(x, mine({ testResult: TEST })), untested) // not a re-vet
  const c = passed(await atVet(x, revet({ testResult: TEST })), REVET)
  assert.match(c.verdict, RESTS_ON_TEST('live', 40, 60))
  assert.match(c.brief, /^# Alpha \(re-vet 2026-01-02\): final/)
  // The script takes the edge the test measured, whatever the agent wrote: at 0.004 nothing is left over the hurdle.
  killed(await atVet(x, revet({ testResult: { ...TEST, netEdge: 0.004 } })), 'killed: no return',
    'with every factor linked, the edge adds -40 dollars a year over a hurdle of 400 (4 percent on 10,000 dollars)', REVET)
  unproven(await atVet(x, revet({ testResult: { ...TEST, outOfSample: false } })), untested, REVET)
})

test('control 25: the tax hold fires only when nothing is unproven and the numbers clear the floor, and a stated position lifts it', async () => {
  const open = { treatment: 'open', worstNetYear: -1764, question: 'Are these contracts taxed as wagers?' }
  const TAX = 'held until a tax professional answers: Are these contracts taxed as wagers?; re-vet it with the position you will file under'
  const b = held(await atVet({ tax: open }), TAX, { whole: true })
  assert.equal(b.reason, TAX)
  assert.equal(b.verdict, `Did not pass: ${TAX}`)
  unproven(await atVet({ tax: open, arithmetic: arith({ netEdge: { value: 0.03, source: 'assumed' } }) }), 'the edge itself is assumed')
  // A worst case that still clears the hurdle holds nothing.
  passed(await atVet({ tax: { ...open, worstNetYear: 1500 } }))
  notConfirmed(await atVet({ tax: { treatment: 'open', question: 'x' } }), 'the worst-case tax figure; re-vet it')
  const c = passed(await atVet({ tax: open }, revet({ taxPosition: 'ordinary income, per my accountant' })), REVET)
  assert.equal(c.verdict, 'Passed with caveats: the return rests on the tax position the operator stated ("ordinary income, per my accountant")')
  // A "no return" that rests on the open tax treatment is the tax hold, not a kill, even with a rule linked.
  held(await atVet({ tax: open, passesGates: false, status: 'killed: no return', disproof: page('a clause, rule, or fee that removes it', 60) }), TAX, { whole: true })
})

test('control 26: passive-holding hurdle: used as given only when the stake is the whole exposure', async () => {
  const a = arith({ cyclesYear: { value: 1, source: U(8) }, sizePerCycle: { value: 25000, source: U(9) }, netEdge: { value: 0.03, source: U(10) }, costsYear: { value: 50, source: '' }, capital: 25000, capitalAverage: 25000, hurdleRate: { value: 0, kind: 'passive holding' } })
  // The design must hold the asset, and the idle holding pays nothing: the hurdle is zero, below the bill rate.
  const c = passed(await atVet({ arithmetic: a, loss: { boundedBy: 'the stake is the whole exposure', source: U(4), maxLoss: 25000 } }))
  assert.deepEqual([c.numbers.hurdlePct, c.numbers.hurdleYear, c.numbers.netYear], [0, 0, 700])
  // A passive holding that pays 10 percent is the hurdle where it is higher than bills.
  killed(await atVet({ arithmetic: { ...a, hurdleRate: { value: 10, kind: 'passive holding' } }, loss: { boundedBy: 'fully collateralized contract', source: U(4), maxLoss: 25000 } }),
    'killed: no return', 'with every factor linked, the edge adds -1,800 dollars a year over a hurdle of 2,500 (10 percent on 25,000 dollars)')
  // A zero passive rate on a cash account is not taken as given: bills are the hurdle.
  killed(await atVet({ arithmetic: a, loss: { boundedBy: 'cash account', source: U(4), maxLoss: 25000 } }),
    'killed: no return', 'with every factor linked, the edge adds -300 dollars a year over a hurdle of 1,000 (4 percent on 25,000 dollars)')
})

test('control 27: capital over the limit is not for this run; an unnamed miss with a run word stands', async () => {
  const a = arith({ capital: 68000, capitalAverage: 68000, sizePerCycle: { value: 68000, source: U(9) } })
  notForRun(await atVet({ arithmetic: a, loss: { boundedBy: 'fully collateralized contract', source: U(4), maxLoss: 68000 } }), ['capital'],
    'excess 3,170 dollars a month on 68,000 dollars of capital, 0.1 person-hours a week')
  // An input the script has no number for: the vetter's word joins the list, and its reason is the text.
  const word = 'holding: the operator does not hold the token the design stakes'
  notForRun(await atVet({ passesGates: false, status: 'not for this run', reason: word }), ['holding'], word)
  noGate(await atVet({ passesGates: false, status: 'not for this run', reason: 'too small' }),
    'said not for this run, but no run input misses (excess 133 dollars a month on 9,000 dollars of capital, 0.1 person-hours a week); re-vet it')
})

test('control 28: a source check that fails removes the link wherever the final answers use it', async () => {
  const FINAL = { final: 'survives with caveats' }
  const gone = n => atFinal({}, { red: checks([n, 'does not hold']) })
  // A red team that could open none of the brief's sources has not red-teamed it, so one source it did open stands beside.
  const unopened = n => atFinal({}, { red: checks([5, 'holds'], [n, 'could not open']) })
  passed(await atFinal())
  // The terms page does not hold, or could not be opened: held either way, and the hold says which.
  assert.equal(held(await gone(1), 'a source check found the page given for the terms on the act at Broker does not hold', FINAL).reason,
    `${HELD}a source check found the page given for the terms on the act at Broker does not hold`)
  assert.equal(held(await unopened(1), 'a source check could not open the page given for the terms on the act at Broker; open it and confirm the clause', FINAL).reason,
    `${HELD}a source check could not open the page given for the terms on the act at Broker; open it and confirm the clause`)
  unproven(await gone(6), '1 first-hand evidence source that still holds; a pass needs two; no source shows money actually paid or an after-cost, out-of-sample result', FINAL) // the paid-out record
  held(await gone(4), 'no page that still holds shows the loss bound ("cash account")', FINAL)
  held(await gone(3), 'who is liable for "tendering shares in an issuer tender offer" is an open question', FINAL) // the act's rule
  unproven(await gone(7), 'no page that still holds shows the reason it persists ("too small for professionals")', FINAL)
  unproven(await gone(10), 'the edge itself is assumed', FINAL) // the edge's source
  passed(await unopened(6)) // evidence the red team could not open still counts
})

test('control 29: null answers on a kill do not throw', async () => {
  const x = { passesGates: false, status: 'killed: hard line', hardLine: 'location', hardLineWhy: 'a way around a location check', arithmetic: null, tax: null, loss: null, persistence: null, venues: [], acts: [], nameAppears: [], evidence: [] }
  killed(await atVet(x), 'killed: hard line', 'location: a way around a location check')
  const y = { ...x, hardLine: 'none', status: 'killed: no edge' }
  unproven(await atVet(y), unshown('killed: no edge'))
  const b = notConfirmed(await atVet({ ...y, status: 'passes', passesGates: true }), 'a venue entry of kind "the act"; the list of acts and who is liable for each; the loss bound; ')
  for (const lack of ["the list of places the operator's name appears", 'finite arithmetic', 'the tax treatment']) assert.ok(b.reason.includes(lack), lack)
  // With no answers about publishing either, the brief recommends a private repository.
  assert.equal(b.canPublish, false)
})

test('control 30: a pass flag with an odd status, and a non-pass with no gate', async () => {
  noGate(await atVet({ status: 'looks fine' }), 'the vet said it passes, but its status is "looks fine"')
  noGate(await atVet({ passesGates: false, status: 'passes' }), NO_GATE)
  held(await atVet({ passesGates: false, status: 'needs a grant', reason: 'the venue gives automated access only on written request' }), 'the venue gives automated access only on written request')
  const b = held(await atVet({ passesGates: false, status: 'held', reason: 'held: waiting on the hosting agreement' }), 'held: waiting on the hosting agreement', { whole: true })
  assert.equal(b.reason, 'held: waiting on the hosting agreement')
  assert.equal(b.verdict, 'Did not pass: held: waiting on the hosting agreement')
  // "repeat" is the one status the judge is never asked about: the pipeline settles it first. With no ledger strategy
  // named, it is no verdict, and the strategy stays an unvetted survivor.
  const r = await atVet({ passesGates: false, status: 'repeat', reason: 'same as a ledger line' })
  assert.equal(r.row.status, 'runner-up')
  assert.ok(r.row.note.startsWith('survived the quick screen; not deep-vetted (promise 7). Its vetter reported a repeat the ledger check did not confirm: same as a ledger line Return check: '), r.row.note)
  assert.equal(r.result.bestRemaining, null)
  assert.deepEqual([r.result.funnel.vetted, r.result.funnel.killed, r.result.funnel.notConfirmed], [0, 0, 0])
})

test('control 31: a terms page a source check could not open says so in the hold', async () => {
  const FINAL = { final: 'survives with caveats' }
  const AFTER = '; after the red team (survives with caveats); presented as best remaining, [brief](2026-01-02-alpha.md)'
  // The red team could not open the page the terms on the act link (it opened one evidence page, so it did red-team the
  // brief). The strategy is held as before, and the hold says a source check could not open the page.
  const unopened = 'a source check could not open the page given for the terms on the act at Broker; open it and confirm the clause'
  const un = await atFinal({}, { red: checks([5, 'holds'], [1, 'could not open']) })
  assert.equal(held(un, unopened, FINAL).reason, HELD + unopened)
  assert.equal(un.row.note, HELD + unopened + AFTER)
  assert.equal(un.result.bestRemaining.verdict, `Did not pass: ${HELD}${unopened}`)
  // The red team found that the page behind the eligibility terms does not hold.
  const gone = 'a source check found the page given for the terms on eligibility at Broker does not hold'
  const g = await atFinal({}, { red: checks([2, 'does not hold']) })
  assert.equal(held(g, gone, FINAL).reason, HELD + gone)
  assert.equal(g.row.note, HELD + gone + AFTER)
  assert.equal(g.result.bestRemaining.verdict, `Did not pass: ${HELD}${gone}`)
  // Terms the vetter never read (no quotation from them): no source check has run, and the hold says only that they
  // were not opened.
  const never = 'the terms on the act at Broker were not opened'
  const n = await atVet(venue('the act', { clause: 'short' }))
  assert.equal(held(n, never).reason, HELD + never)
  assert.equal(n.row.note, `${HELD}${never}; presented as best remaining, [brief](2026-01-02-alpha.md)`)
  assert.equal(n.result.bestRemaining.verdict, `Did not pass: ${HELD}${never}`)
})

// A reason longer than 400 characters that ends in a link, the same in control 32 and in the test of holds and doubts
// further down: nine sentences of 55 characters, then the link to the page.
const FEES = `${U(70)}/Fees?Tier=Retail`
const FEE_SENTENCE = 'the fee schedule takes the whole spread on every fill, '
const LONG_REASON = `${FEE_SENTENCE.repeat(9)}see ${FEES}`
// What is left of it at 400 characters: the words before the link give up the room, and the link stands whole at the end.
const LONG_KEPT = `${FEE_SENTENCE.repeat(9).slice(0, 400 - FEES.length - 2).trimEnd()}… ${FEES}`

test('control 32: a long kill reason keeps the link to the page that killed it', async () => {
  assert.ok(LONG_REASON.length > 400)
  assert.equal(LONG_KEPT.length, 400)
  assert.ok(LONG_KEPT.endsWith(`the fee schedule takes t… ${FEES}`))
  const kill = reason => ({ passesGates: false, status: 'killed: crowded', reason, disproof: page('this mechanism measured after costs', 70) })
  const r = await atVet(kill(LONG_REASON))
  const k = killed(r, 'killed: crowded', FEE_SENTENCE.repeat(5))
  assert.equal(k.reason, LONG_KEPT)
  assert.equal(r.row.note, `vetting: ${LONG_KEPT}; presented as best remaining, [brief](2026-01-02-alpha.md)`)
  // The Verdict line is shorter than the reason, and it names the page too.
  assert.equal(k.verdict, `Killed: crowded (best remaining candidate; nothing passed). ${FEE_SENTENCE.repeat(5)}the fee schedule takes… (${FEES})`)
  // A reason that fits is recorded as it was given.
  const short = await atVet(kill(`gone: ${U(70)}`))
  assert.equal(killed(short, 'killed: crowded', `gone: ${U(70)}`).reason, `gone: ${U(70)}`)
  assert.equal(short.row.note, `vetting: gone: ${U(70)}; presented as best remaining, [brief](2026-01-02-alpha.md)`)
  assert.equal(short.result.bestRemaining.verdict, `Killed: crowded (best remaining candidate; nothing passed). gone: ${U(70)}`)
})

test('control 33: capital tied up with no rate to charge on it is a missing number, not a zero hurdle', async () => {
  const noBill = { billRate: null }
  const lack = 'a rate above zero to charge on the capital tied up; re-vet it'
  const zero = { arithmetic: arith({ hurdleRate: { value: 0, kind: 'treasury bills' } }) }
  // 9,000 dollars are tied up, the vetter gave a rate of zero, and the launch gave no bill rate. The script has no
  // numbers then (the judge's own arithmetic returns nothing, which a run shows only as a pass that is not confirmed):
  // nothing is charged at zero, and nothing passes.
  const r = await atVet(zero, noBill)
  const b = notConfirmed(r, lack)
  assert.equal(b.reason, `the vet said it passes, but its answers lack ${lack}`)
  assert.equal(b.verdict, `Not confirmed: ${b.reason}`)
  assert.equal(r.row.note, `${b.reason}; presented as best remaining, [brief](2026-01-02-alpha.md)`)
  // A passive holding that pays nothing is no hurdle on a cash account: the stake there is not the whole exposure.
  notConfirmed(await atVet({ arithmetic: arith({ hurdleRate: { value: 0, kind: 'passive holding' } }) }, noBill), lack)
  // The launch's bill rate fills it.
  const filled = passed(await atVet(zero))
  assert.deepEqual([filled.numbers.hurdlePct, filled.numbers.hurdleYear], [4, 164.4])
  // The agent's own rate stands without one.
  assert.equal(passed(await atVet({}, noBill)).numbers.hurdlePct, 4)
  // Nothing tied up, nothing to charge.
  const free = passed(await atVet({ arithmetic: arith({ capital: 0, capitalAverage: 0, hurdleRate: { value: 0, kind: 'treasury bills' } }), loss: { boundedBy: 'nothing is staked', source: '', maxLoss: 0 } }, noBill))
  assert.deepEqual([free.numbers.hurdlePct, free.numbers.hurdleYear, free.numbers.netYear], [0, 0, 1760])
  // The operator would hold the same thing anyway: a zero rate is the hurdle where the stake is the whole exposure.
  const stake = passed(await atVet({ arithmetic: arith({ hurdleRate: { value: 0, kind: 'passive holding' } }), loss: { boundedBy: 'the stake is the whole exposure', source: U(4), maxLoss: 9000 } }, noBill))
  assert.deepEqual([stake.numbers.hurdlePct, stake.numbers.hurdleYear], [0, 0])
})

test('control 34: an assumed factor does not skip the tax hold', async () => {
  const open = { treatment: 'open', worstNetYear: -1764, question: 'Are these contracts taxed as wagers?' }
  const TAX = 'held until a tax professional answers: Are these contracts taxed as wagers?; re-vet it with the position you will file under'
  const assumed = { arithmetic: arith({ cyclesYear: { value: 20, source: 'assumed' } }) }
  // One assumed factor that survives being halved is a judgment, so nothing is unproven, and the open treatment holds.
  const r = await atVet({ tax: open, ...assumed })
  const b = held(r, TAX, { whole: true })
  assert.equal(b.reason, TAX)
  assert.equal(b.verdict, `Did not pass: ${TAX}`)
  assert.equal(r.row.note, `${TAX}; presented as best remaining, [brief](2026-01-02-alpha.md)`)
  // The same answers with the treatment settled pass, and the result says which factor was assumed.
  assert.deepEqual(passed(await atVet(assumed)).numbers.assumed, ['cyclesYear'])
})

test('control 35: a non-pass with missing answers is not said to have passed', async () => {
  const lack = "the list of places the operator's name appears; re-vet it"
  // The vetter said "unproven" and left an answer out: the reason does not say the vet passed the strategy.
  const r = await atVet({ passesGates: false, status: 'unproven', reason: 'no result found', nameAppears: [] })
  const b = notConfirmed(r, lack, { flag: false })
  assert.equal(b.reason, `its answers lack ${lack}`)
  assert.equal(b.verdict, `Not confirmed: its answers lack ${lack}`)
  assert.equal(r.row.note, `its answers lack ${lack}; presented as best remaining, [brief](2026-01-02-alpha.md)`)
  // A pass that leaves the same answer out is said to have passed.
  const p = notConfirmed(await atVet({ nameAppears: [] }), lack)
  assert.equal(p.reason, `the vet said it passes, but its answers lack ${lack}`)
  assert.equal(p.verdict, `Not confirmed: the vet said it passes, but its answers lack ${lack}`)
})

test('control 36: a source that calls its factor assumed is assumed, link or no link', async () => {
  const b = unproven(await atVet({ arithmetic: arith({ netEdge: { value: 0.03, source: `assumed: half the rate at ${U(10)}` } }) }), 'the edge itself is assumed')
  assert.equal(b.reason, `${UNPROVEN}the edge itself is assumed`)
  // One assumed factor has to survive being halved, and a link beside the word does not spare it that: 900 dollars a
  // year, less 40 in costs, 800 in fixed costs, and the hurdle, leaves nothing.
  const thin = arith({ cyclesYear: { value: 20, source: `assumption, from ${U(8)}` }, fixedCostsYear: { value: 800, source: 'data' } })
  unproven(await atVet({ arithmetic: thin }), 'with the assumed factor (cyclesYear) halved, nothing is left over the hurdle')
  unproven(await atVet({ arithmetic: arith({ cyclesYear: { value: 20, source: `Assuming the count at ${U(8)} repeats` }, sizePerCycle: { value: 3000, source: `ASSUMED (see ${U(9)})` } }) }),
    '2 factors of the arithmetic are assumed (cyclesYear, sizePerCycle)')
  // One that survives the halving passes, and the result says which factor was assumed.
  assert.deepEqual(passed(await atVet({ arithmetic: arith({ cyclesYear: { value: 20, source: `assumed: about the count at ${U(8)}` } }) })).numbers.assumed, ['cyclesYear'])
  // The same link without the word is a linked factor.
  assert.deepEqual(passed(await atVet({ arithmetic: arith({ cyclesYear: { value: 20, source: `the count at ${U(8)}` } }) })).numbers.assumed, [])
  // After the red team the finalizer's sources are read the same way.
  unproven(await atFinal({ arithmetic: arith({ netEdge: { value: 0.03, source: `an assumption, taken from ${U(10)}` } }) }), 'the edge itself is assumed', { final: 'survives with caveats' })
})

test("control 37: with no bill rate from the launch, the answer's own rate stands only with its link", async () => {
  const noBill = { billRate: null }
  const lack = 'the link for the rate charged on the capital tied up; re-vet it'
  const rate = over => ({ arithmetic: arith({ hurdleRate: { value: 0.5, kind: 'treasury bills', ...over } }) })
  // 9,000 dollars are tied up and the vetter typed half a percent with no page behind it: the script has no numbers.
  const r = await atVet(rate({}), noBill)
  const b = notConfirmed(r, lack)
  assert.equal(b.reason, `the vet said it passes, but its answers lack ${lack}`)
  assert.equal(b.verdict, `Not confirmed: ${b.reason}`)
  assert.equal(r.row.note, `${b.reason}; presented as best remaining, [brief](2026-01-02-alpha.md)`)
  notConfirmed(await atVet(rate({ source: 'the Treasury site' }), noBill), lack) // words are no link
  const linked = passed(await atVet(rate({ source: U(11) }), noBill))
  assert.deepEqual([linked.numbers.hurdlePct, linked.numbers.hurdleYear], [0.5, 4110 * 0.5 / 100])
  // A link a source check found does not hold is no link.
  const FINAL = { final: 'survives with caveats' }
  notConfirmed(await atFinal({}, { args: noBill, red: checks([11, 'does not hold']) }), `${lack}); re-vet it before building`, FINAL)
  passed(await atFinal({}, { args: noBill, red: checks([5, 'holds'], [11, 'could not open']) }))
  // With a bill rate from the launch, the higher of the two is charged, link or no link.
  assert.equal(passed(await atVet(rate({}))).numbers.hurdlePct, 4)
  assert.equal(passed(await atVet(rate({ value: 6 }))).numbers.hurdlePct, 6)
  // The operator would hold the same thing anyway: the rate is used as given, and needs no link.
  const stake = passed(await atVet({ arithmetic: arith({ hurdleRate: { value: 0, kind: 'passive holding' } }), loss: { boundedBy: 'the stake is the whole exposure', source: U(4), maxLoss: 9000 } }, noBill))
  assert.deepEqual([stake.numbers.hurdlePct, stake.numbers.hurdleYear], [0, 0])
  // Nothing tied up: no rate is charged, so none needs a link.
  const free = passed(await atVet({ arithmetic: arith({ capital: 0, capitalAverage: 0, hurdleRate: { value: 0.5, kind: 'treasury bills' } }), loss: { boundedBy: 'nothing is staked', source: '', maxLoss: 0 } }, noBill))
  assert.equal(free.numbers.hurdleYear, 0)
  // The rate itself missing is named before its link.
  notConfirmed(await atVet({ arithmetic: arith({ hurdleRate: { value: 0, kind: 'treasury bills' } }) }, noBill), 'a rate above zero to charge on the capital tied up; re-vet it')
})

test('control 38: one page is one source under any anchor, scheme, or www form, and a failed source check reaches each', async () => {
  const FINAL = { final: 'survives with caveats' }
  const ev = (a, b) => ({ evidence: [{ url: a, kind: 'venue terms or payout table', shows: 'the clause' }, { url: b, kind: 'paid-out record', shows: 'the results' }] })
  const one = '1 first-hand evidence source that still holds; a pass needs two'
  const unpaid = 'no source shows money actually paid or an after-cost, out-of-sample result'
  for (const [a, b] of [
    ['https://example.com/offer#odd-lots', 'https://example.com/offer#results'],
    ['https://example.com/offer#a', 'http://www.example.com/offer/#b'],
    ['https://example.com/offer', 'http://example.com/offer'],
    ['https://www.example.com/offer', 'https://example.com/offer#:~:text=taken%20in%20full'],
  ]) assert.equal(unproven(await atVet(ev(a, b)), one).reason, UNPROVEN + one, `${a} and ${b}`)
  // Two routes of one application are two pages, and so are two queries.
  passed(await atVet(ev('https://example.com/app#/rules', 'https://example.com/app#/results')))
  passed(await atVet(ev('https://example.com/app#!rules', 'https://example.com/app#!results')))
  passed(await atVet(ev('https://example.com/offer?id=1', 'https://example.com/offer?id=2')))
  // A page the red team found does not hold is gone under every spelling of its link: the brief cites it with an
  // anchor and the red team marks the page, or the other way round.
  const anchored = { evidence: [answers().evidence[0], { url: `${U(6)}#final-results`, kind: 'paid-out record', shows: 'the results' }] }
  passed(await atFinal(anchored, { vet: anchored }))
  unproven(await atFinal(anchored, { vet: anchored, red: checks([6, 'does not hold']) }), `${one}; ${unpaid}`, FINAL)
  const marked = (url, holds = 'does not hold') => ({ red: { sourceChecks: [{ claim: 'the clause', url: U(5), holds: 'holds', note: 'it says so' }, { claim: 'what the brief says the page shows', url, holds, note: 'what the page says' }] } })
  unproven(await atFinal({}, marked(`${U(6)}#results`)), `${one}; ${unpaid}`, FINAL)
  unproven(await atFinal({}, marked(U(6).replace('https://', 'http://www.'))), `${one}; ${unpaid}`, FINAL)
  held(await atFinal({}, marked(`${U(1)}/#section-4`, 'could not open')), 'a source check could not open the page given for the terms on the act at Broker; open it and confirm the clause', FINAL)
})

test("control 39: whether the software signs in is a fact about the venue: one entry says it for all of that venue's entries", async () => {
  const unread = 'the terms on automated access at Broker were not opened'
  const signs = { use: 'places orders through the interface', signsIn: true }
  // The act entry says the software places the orders; "not used" on automated access at the same venue is no answer.
  assert.equal(held(await atVet(venue('the act', signs)), unread).reason, HELD + unread)
  // The eligibility entry, or the publishing one, says it as well as the act entry does.
  held(await atVet(venue('eligibility', { signsIn: true })), unread)
  held(await atVet(venue('publishing', { signsIn: true })), unread)
  // "silent" on automated access stands only where the software does not sign in, whichever entry says that it does.
  const silent = { termsUrl: U(20), terms: 'silent', signsIn: false }
  held(await atVet(venuesWith({ 'the act': signs, 'automated access': silent })), 'automated access at Broker needs a written grant')
  passed(await atVet(venuesWith({ 'automated access': silent, publishing: { termsUrl: U(21), terms: 'silent' } })))
  // The name is matched as every other list matches it: case and outer spaces aside.
  held(await atVet(venue('the act', { name: ' BROKER ', signsIn: true })), unread)
  // Another venue's entry says nothing of this one.
  const feed = { name: 'Data vendor', kind: 'automated access', use: 'signs in for the feed', signsIn: true, termsUrl: U(23), terms: 'allows', clause: Q }
  passed(await atVet({ venues: [...answers().venues, feed] }))
  // With the terms on automated use read, the strategy passes, and "not used" on publishing at that venue is still no
  // answer: the code signs in there.
  const read = passed(await atVet(venuesWith({ 'the act': signs, 'automated access': { termsUrl: U(20), terms: 'allows', clause: Q } })))
  assert.deepEqual([read.canPublish, field(read.brief, 'Repository')], [false, PRIVATE + WHY_TERMS])
  // After the red team the finalizer's entries are read the same way.
  held(await atFinal(venue('the act', signs)), unread, { final: 'survives with caveats' })
})

test('control 40: the code could be published only when every venue the design acts at or through has its own publishing entry', async () => {
  const repository = c => [c.canPublish, field(c.brief, 'Repository')]
  const NO = [false, PRIVATE + WHY_TERMS]
  const yes = async over => {
    const c = passed(await atVet(over))
    assert.equal(c.canPublish, true)
    assert.ok(field(c.brief, 'Repository').startsWith(PUBLISHABLE), field(c.brief, 'Repository'))
  }
  await yes({})
  // The only publishing entry is for a venue the design does not act at.
  assert.deepEqual(repository(passed(await atVet(venue('publishing', { name: 'Filings site' })))), NO)
  // The software reads the venue's interface without signing in, so "not used" is no answer for publishing code that
  // uses it; terms on publishing that were read are one.
  const reads = { use: 'reads the public quote pages', signsIn: false, termsUrl: U(20), terms: 'silent' }
  assert.deepEqual(repository(passed(await atVet(venue('automated access', reads)))), NO)
  await yes(venuesWith({ 'automated access': reads, publishing: { termsUrl: U(21), terms: 'silent' } }))
  await yes(venuesWith({ 'automated access': reads, publishing: { termsUrl: U(21), terms: 'allows', clause: Q } }))
  // The same where the software signs in and its automated use is allowed.
  const signs = { use: 'places orders through the interface', signsIn: true, termsUrl: U(20), terms: 'allows', clause: Q }
  assert.deepEqual(repository(passed(await atVet(venue('automated access', signs)))), NO)
  await yes(venuesWith({ 'automated access': signs, publishing: { termsUrl: U(21), terms: 'silent' } }))
  // Two venues acted at, and the publishing terms read for one.
  const exchange = [
    { name: 'Exchange', kind: 'the act', use: 'the person sells the shares', signsIn: false, termsUrl: U(22), terms: 'allows', clause: Q },
    { name: 'Exchange', kind: 'eligibility', use: 'own account', signsIn: false, termsUrl: U(23), terms: 'allows', clause: Q },
    { name: 'Exchange', kind: 'automated access', use: 'not touched by the software', signsIn: false, termsUrl: '', terms: 'not used', clause: '' },
  ]
  const entry = { name: 'exchange', kind: 'publishing', use: 'no interface used', signsIn: false, termsUrl: '', terms: 'not used', clause: '' }
  assert.deepEqual(repository(passed(await atVet({ venues: [...answers().venues, ...exchange] }))), NO)
  await yes({ venues: [...answers().venues, ...exchange, entry] })
  // A venue whose interface the software uses without acting there needs one too.
  const feed = { name: 'Data vendor', kind: 'automated access', use: 'reads the price feed', signsIn: true, termsUrl: U(24), terms: 'allows', clause: Q }
  assert.deepEqual(repository(passed(await atVet({ venues: [...answers().venues, feed] }))), NO)
  await yes({ venues: [...answers().venues, feed, { ...entry, name: 'Data vendor', termsUrl: U(25), terms: 'allows', clause: Q }] })
  // An entry for a venue the design neither acts at nor reads adds nothing and takes nothing away, unless it forbids.
  await yes({ venues: [...answers().venues, { ...entry, name: 'Code host' }] })
  assert.deepEqual(repository(passed(await atVet({ venues: [...answers().venues, { ...entry, name: 'Code host', termsUrl: U(26), terms: 'forbids', clause: Q }] }))), NO)
})

test('control 41: protected principal is still capital, and a pass states its maximum loss', async () => {
  // An insured deposit of 15,000 dollars for a year at 6 percent, against bills at 4.
  const deposit = capital => ({
    arithmetic: arith({ cyclesYear: { value: 1, source: U(8) }, sizePerCycle: { value: 15000, source: U(9) }, netEdge: { value: 0.06, source: U(10) }, costsYear: { value: 0, source: '' }, capital, capitalAverage: capital }),
    loss: { boundedBy: 'principal protected by terms', source: U(4), maxLoss: 0 },
  })
  notForRun(await atVet(deposit(15000)), ['floor'], 'excess 25 dollars a month on 15,000 dollars of capital, 0.1 person-hours a week')
  // With the capital given as zero no hurdle would be charged, so zero is no answer where a principal is tied up.
  const capital = 'the capital committed (zero is given, but money is at stake); re-vet it'
  assert.equal(notConfirmed(await atVet(deposit(0)), capital).reason, `the vet said it passes, but its answers lack ${capital}`)
  // "nothing is staked" beside a loss above zero is money at stake as well.
  const free = maxLoss => ({ arithmetic: arith({ capital: 0, capitalAverage: 0 }), loss: { boundedBy: 'nothing is staked', source: '', maxLoss } })
  notConfirmed(await atVet(free(9000)), capital)
  assert.equal(passed(await atVet(free(0))).numbers.hurdleYear, 0)
  passed(await atVet(free(null)))
  // The most that can be lost is a number on every answer that stakes something.
  const most = 'the most that can be lost, in dollars; re-vet it'
  for (const maxLoss of [null, '9000']) {
    assert.equal(notConfirmed(await atVet({ loss: { boundedBy: 'cash account', source: U(4), maxLoss } }), most).reason, `the vet said it passes, but its answers lack ${most}`, String(maxLoss))
  }
  notConfirmed(await atVet({ loss: { boundedBy: 'cash account', source: U(4) } }), most)
  notConfirmed(await atFinal({ loss: { boundedBy: 'cash account', source: U(4), maxLoss: null } }), `${most}); re-vet it before building`, { final: 'survives with caveats' })
  passed(await atVet({ loss: { boundedBy: 'principal protected by terms', source: U(4), maxLoss: 0 } }))
  // A design that does not bound its loss is still the kill, and an agent's own kill is not asked for the figure.
  killed(await atVet({ loss: { boundedBy: 'a plan to react', source: '', maxLoss: null } }), 'killed: unbounded loss', 'the loss is bounded by "a plan to react"')
  killed(await atVet({ passesGates: false, status: 'killed: no edge', reason: 'what the vetter found', loss: { boundedBy: 'cash account', source: U(4), maxLoss: null }, disproof: page() }), 'killed: no edge', cited('what the vetter found'))
})

test('control 42: a kill that rests on a page carries the page', async () => {
  const PRESENTED = '; presented as best remaining, [brief](2026-01-02-alpha.md)'
  const FINAL = { final: 'survives with caveats' }
  const study = 'a study finds the payout gone after fees'
  const kill = over => atVet({ passesGates: false, status: 'killed: no edge', reason: study, disproof: page(), ...over })
  // The agent's kill, grounded by a disproof page its reason does not link: the reason, the row, and the Verdict line
  // all carry the page.
  const r = await kill({})
  const k = killed(r, 'killed: no edge', cited(study))
  assert.equal(k.reason, cited(study))
  assert.equal(r.row.note, `vetting: ${cited(study)}${PRESENTED}`)
  assert.equal(k.verdict, `Killed: no edge (best remaining candidate; nothing passed). ${cited(study)}`)
  // The link is printed as given, and the punctuation after it is not part of it.
  const given = `${U(40)}/Study.PDF#Table-2`
  assert.equal(killed(await kill({ disproof: [{ url: `see ${given}.`, kind: 'this mechanism measured after costs', shows: 'x' }] }), 'killed: no edge', `${study} (${given})`).reason, `${study} (${given})`)
  // A reason that already links a page that stands is unchanged, whichever page it is.
  assert.equal(killed(await kill({ reason: `gone after fees: ${U(41)}` }), 'killed: no edge', `gone after fees: ${U(41)}`).reason, `gone after fees: ${U(41)}`)
  // With no reason given, the status stands in for it and the page follows.
  assert.equal(killed(await kill({ reason: '' }), 'killed: no edge', cited('killed: no edge')).reason, cited('killed: no edge'))
  // A kill of the scorecard, grounded the same way.
  const gate = await atVet({ scores: scores({ feasibility: 2 }), disproof: page() })
  assert.equal(killed(gate, 'killed: infeasible', cited('Feasibility 2/5 is under the gate of 3')).reason, cited('Feasibility 2/5 is under the gate of 3'))
  assert.equal(gate.row.note, `vetting: ${cited('Feasibility 2/5 is under the gate of 3')}${PRESENTED}`)
  // "illegal" rests on the clause or rule, so that is the page it carries, whatever else is listed before it.
  const rule = [...page(), ...page('a clause, rule, or fee that removes it', 42)]
  assert.equal(killed(await atVet({ passesGates: false, status: 'killed: illegal', reason: 'the rule bars it', disproof: rule }), 'killed: illegal', cited('the rule bars it', 42)).reason, cited('the rule bars it', 42))
  // A kill the design itself grounds has no page to carry.
  const plan = killed(await atVet({ passesGates: false, status: 'killed: unbounded loss', reason: 'the stop is an order', loss: { boundedBy: 'a plan to react', source: '', maxLoss: 9000 } }), 'killed: unbounded loss', 'the stop is an order')
  assert.equal(plan.reason, 'the stop is an order')
  // After the red team: a link in the reason that a source check found does not hold is no page, so the one that
  // still grounds the kill follows it.
  const after = await atFinal({ survives: false, status: 'killed: crowded', reason: `two funds tender now (${U(40)})`, disproof: [...page('the design itself', 40), ...page('the design itself', 41)] }, { red: checks([40, 'does not hold']) })
  assert.equal(killed(after, 'killed: crowded', `two funds tender now (${U(40)}) (${U(41)})`, FINAL).reason, `two funds tender now (${U(40)}) (${U(41)})`)

  // The lists' own kills. Terms that forbid: the clause is quoted, and the page it was read on follows it.
  const act = await atVet(venue('the act', { terms: 'forbids' }))
  assert.equal(killed(act, 'killed: not permitted', `Broker forbids the act: ${Q} (${U(1)})`).reason, `Broker forbids the act: ${Q} (${U(1)})`)
  assert.equal(act.row.note, `vetting: Broker forbids the act: ${Q} (${U(1)})${PRESENTED}`)
  assert.equal(killed(await atVet(venue('automated access', { terms: 'forbids', termsUrl: `${U(20)}.`, clause: Q, signsIn: true })), 'killed: not permitted', `Broker forbids automated access: ${Q} (${U(20)})`).reason,
    `Broker forbids automated access: ${Q} (${U(20)})`)
  // The link sits in the clause: nothing is added, unless the cut took it.
  assert.equal(killed(await atVet(venue('the act', { terms: 'forbids', termsUrl: '', clause: `${Q} (${U(1)})` })), 'killed: not permitted', `Broker forbids the act: ${Q} (${U(1)})`).reason, `Broker forbids the act: ${Q} (${U(1)})`)
  const longClause = `"${'no holder may tender through any automated means, '.repeat(6)}" at ${U(1)}`
  const cutOff = killed(await atVet(venue('the act', { terms: 'forbids', termsUrl: '', clause: longClause })), 'killed: not permitted', 'Broker forbids the act: "no holder may tender').reason
  assert.ok(cutOff.endsWith(`… (${U(1)})`), cutOff)
  // A named rule broken: the rule's link is in the reason as a rule, and follows it when the cut took it.
  assert.equal(killed(await atVet({ acts: [{ act: 'x', exposure: 'breaks a named rule', rule: `the rule at ${U(30)}` }] }), 'killed: illegal', `operator liability: x: the rule at ${U(30)}`).reason, `operator liability: x: the rule at ${U(30)}`)
  const longRule = `${"the rule bars orders that cross with the trader's own, ".repeat(5)}see ${U(30)}`
  const ruled = killed(await atVet({ acts: [{ act: 'x', exposure: 'breaks a named rule', rule: longRule }] }), 'killed: illegal', 'operator liability: x: the rule bars').reason
  assert.ok(ruled.endsWith(`… (${U(30)})`), ruled)

  // A killed strategy that is not the best remaining returns no brief, so its ledger row is where the page is kept.
  const two = await run({}, {
    scan: scanOnly(FAMILY, [candidate('Alpha', { promise: 9 }), candidate('Beta', { promise: 8 })]),
    vet: name => vet(name, name === 'Alpha' ? { passesGates: false, status: 'killed: no edge', reason: study, disproof: page() } : { arithmetic: arith({ netEdge: { value: 0.03, source: 'assumed' } }) }),
  })
  assert.equal(two.result.bestRemaining.name, 'Beta')
  assert.deepEqual([rowFor(two.result, 'Alpha').status, rowFor(two.result, 'Alpha').note], ['killed: no edge', `vetting: ${cited(study)}`])
})

test('control 43: a gated score that is no number clears no gate', async () => {
  const each = 'the score for Evidence; the score for Persistence; the score for Net return; the score for Access; the score for Bounded loss; the score for Privacy; the score for Hands-off; the score for Feasibility; re-vet it'
  const text = notConfirmed(await atVet({ scores: scores({ evidence: '2' }) }), 'the score for Evidence; re-vet it')
  assert.equal(text.reason, 'the vet said it passes, but its answers lack the score for Evidence; re-vet it')
  for (const given of [null, {}]) assert.equal(notConfirmed(await atVet({ scores: given }), each).reason, `the vet said it passes, but its answers lack ${each}`, JSON.stringify(given))
  notConfirmed(await atVet({ scores: scores({ bounded: null, handsOff: 'high' }) }), 'the score for Bounded loss; the score for Hands-off; re-vet it')
  // Copy-safe and Why now are not gates: they rank, and a pass does not wait on them. With no Copy-safe score the
  // code stays private.
  const { copySafe, whyNow, ...gated } = scores()
  const c = passed(await atVet({ scores: gated }))
  assert.deepEqual([c.canPublish, field(c.brief, 'Repository')], [false, `${PRIVATE}Copy-safe ?/5, so copies or publication would cost the edge`])
  // An answer that said "unproven" is judged too; a kill is not asked for its scores.
  assert.equal(notConfirmed(await atVet({ passesGates: false, status: 'unproven', reason: 'no record found', scores: null }), each, { flag: false }).reason, `its answers lack ${each}`)
  killed(await atVet({ passesGates: false, status: 'killed: no edge', reason: 'what the vetter found', scores: null, disproof: page() }), 'killed: no edge', cited('what the vetter found'))
  killed(await atVet({ hardLine: 'identity', hardLineWhy: 'a second account', scores: null }), 'killed: hard line', 'identity: a second account')
  // A score that is a number under its gate is read as a score, not as a missing one.
  unproven(await atVet({ scores: scores({ evidence: 2 }) }), 'Evidence 2/5 is under the gate of 3, with no page that shows it fails')
  // After the red team the finalizer's scores are read the same way.
  notConfirmed(await atFinal({ scores: scores({ privacy: undefined }) }), 'the score for Privacy; re-vet it); re-vet it before building', { final: 'survives with caveats' })
})

test('control 44: a hold says what else is open', async () => {
  const grant = venue('automated access', { termsUrl: U(20), terms: 'silent', signsIn: true })
  const G = 'automated access at Broker needs a written grant'
  const thin = { evidence: [answers().evidence[0]] }
  const owed = '1 first-hand evidence source that still holds; a pass needs two; no source shows money actually paid or an after-cost, out-of-sample result'
  // With nothing else open, the hold is the whole reason.
  assert.equal(held(await atVet(grant), G).reason, HELD + G)
  // Unproven as well: the hold comes first, and the reason says a test is still owed.
  const r = await atVet({ ...grant, ...thin })
  const b = held(r, `${G}; a test is still owed: ${owed}`)
  assert.equal(b.reason, `${HELD}${G}; a test is still owed: ${owed}`)
  assert.equal(b.verdict, `Did not pass: ${b.reason}`)
  // An answer a pass must carry is missing as well.
  assert.equal(held(await atVet({ ...grant, nameAppears: [] }), G).reason, `${HELD}${G}; its answers also lack the list of places the operator's name appears`)
  // Both, in that order.
  assert.equal(held(await atVet({ ...grant, ...thin, hardLine: 'not checked' }), G).reason, `${HELD}${G}; a test is still owed: ${owed}; its answers also lack the hard-line check`)
  // The tax hold, on an answer that lacks something a pass must carry.
  const open = { tax: { treatment: 'open', worstNetYear: -1764, question: 'Is this wagering income?' } }
  const TAX = 'held until a tax professional answers: Is this wagering income?; re-vet it with the position you will file under'
  assert.equal(held(await atVet(open), TAX, { whole: true }).reason, TAX)
  assert.equal(held(await atVet({ ...open, hardLine: 'not checked' }), TAX, { whole: true }).reason, `${TAX}; its answers also lack the hard-line check`)
  assert.equal(held(await atVet({ ...open, acts: [], nameAppears: [] }), TAX, { whole: true }).reason, `${TAX}; its answers also lack the list of acts and who is liable for each; the list of places the operator's name appears`)
  // A lone "held: waiting on ..." from the agent is word for word, and an agent's own hold is not judged for a pass.
  assert.equal(held(await atVet({ passesGates: false, status: 'held', reason: 'held: waiting on the hosting agreement', nameAppears: [] }), 'held: waiting on the hosting agreement', { whole: true }).reason, 'held: waiting on the hosting agreement')
  // Each list is cut to 300 characters, so a long one does not bury the hold.
  const many = held(await atVet({ ...grant, passesGates: false, status: 'unproven', reason: 'no record of a payout was found anywhere, '.repeat(12) }), `${G}; a test is still owed: no record of a payout was found anywhere, `).reason
  assert.equal(many.length, `${HELD}${G}; a test is still owed: `.length + 300)
  // Set aside for this run, the reason names the hold and nothing after it.
  const big = notForRun(await atVet({ ...grant, ...thin, arithmetic: arith({ capital: 40000 }) }), ['capital'], `excess 133 dollars a month on 40,000 dollars of capital, 0.1 person-hours a week; also held: ${HELD}${G}`)
  assert.doesNotMatch(big.reason, /a test is still owed/)
  // After the red team a hold reads the same way.
  held(await atFinal({ ...grant, ...thin }), `${G}; a test is still owed: ${owed}`, { final: 'survives with caveats' })
})

test('control 45: a "settled" tax treatment stands only with a linked page in tax.likely', async () => {
  const FINAL = { final: 'survives with caveats', whole: true }
  const said = { treatment: 'settled', worstNetYear: -1764, question: 'Are these contracts taxed as wagers?' }
  const TAX = 'held until a tax professional answers: Are these contracts taxed as wagers?; re-vet it with the position you will file under'
  // No page, or the treatment in words only: it reads as "not found", and a worst case under the hurdle holds it.
  for (const likely of [undefined, '', 'ordinary income']) assert.equal(held(await atVet({ tax: { ...said, likely } }), TAX, { whole: true }).reason, TAX, String(likely))
  // With the page linked it is settled, whatever figure came with it.
  const linked = { tax: { ...said, likely: `ordinary income (${U(12)})` } }
  passed(await atVet(linked))
  // A worst case that still clears the hurdle holds nothing, page or no page.
  passed(await atVet({ tax: { ...said, worstNetYear: 1500 } }))
  // Neither a page nor a figure: the answer is missing, and the reason says which two things would fill it.
  const lack = 'a linked page for the "settled" tax treatment, or the worst-case tax figure; re-vet it'
  assert.equal(notConfirmed(await atVet({ tax: { treatment: 'settled', worstNetYear: null, question: '' } }), lack).reason, `the vet said it passes, but its answers lack ${lack}`)
  notConfirmed(await atVet({ tax: { treatment: 'open', worstNetYear: null, question: '' } }), 'the worst-case tax figure; re-vet it')
  // After the red team, a page a source check found does not hold is no page; one it could not open still stands.
  passed(await atFinal(linked, { vet: linked }))
  assert.equal(held(await atFinal(linked, { vet: linked, red: checks([12, 'does not hold']) }), TAX, FINAL).reason, TAX)
  passed(await atFinal(linked, { vet: linked, red: checks([5, 'holds'], [12, 'could not open']) }))
  // The operator's stated position lifts the hold as it does for an open treatment, and the verdict says the return
  // rests on it; where the page is linked nothing is said of the position.
  const c = passed(await atVet({ tax: said }, revet({ taxPosition: 'ordinary income, per my accountant' })), REVET)
  assert.equal(c.verdict, 'Passed with caveats: the return rests on the tax position the operator stated ("ordinary income, per my accountant")')
  const plain = passed(await atVet(linked, revet({ taxPosition: 'ordinary income, per my accountant' }), { fin: { brief: '# Alpha: final\n**Verdict:** Passed vetting' } }), REVET)
  assert.equal(plain.verdict, 'Passed vetting')
})

test('control 46: a rate that calls itself assumed is no linked rate, so without a bill rate from the launch it charges nothing', async () => {
  const noBill = { billRate: null }
  const lack = 'the link for the rate charged on the capital tied up; re-vet it'
  const nothing = 'with every factor linked, the edge adds -140 dollars a year over a hurdle of 1,000 (4 percent on 25,000 dollars)'
  // 20 x 3,000 x 0.015 on 25,000 dollars: at bills of 4 percent the edge adds nothing; at a guessed half percent it
  // would pass.
  const thin = source => ({
    arithmetic: arith({ netEdge: { value: 0.015, source: U(10) }, capital: 25000, capitalAverage: 25000, hurdleRate: { value: 0.5, kind: 'treasury bills', source } }),
    loss: { boundedBy: 'cash account', source: U(4), maxLoss: 25000 },
  })
  killed(await atVet(thin(U(11))), 'killed: no return', nothing) // the launch's 4 percent is charged
  assert.equal(passed(await atVet(thin(U(11)), noBill)).numbers.hurdlePct, 0.5) // a linked rate is the agent's to give
  for (const source of [`assumed, about half the rate at ${U(11)}`, `an assumption (${U(11)})`, `Assuming the rate at ${U(11)} falls`]) {
    assert.equal(notConfirmed(await atVet(thin(source), noBill), lack).reason, `the vet said it passes, but its answers lack ${lack}`, source)
  }
  // With a bill rate from the launch the word changes nothing: the higher rate is charged either way.
  killed(await atVet(thin(`assumed, about half the rate at ${U(11)}`)), 'killed: no return', nothing)
})

test('control 47: capital committed beside "nothing is staked" contradicts itself: the loss bound is a missing answer', async () => {
  const FINAL = { final: 'survives with caveats' }
  const LACK = 'the loss bound ("nothing is staked" is given, but capital is committed)'
  const G = 'automated access at Broker needs a written grant'
  // The sound answers commit 9,000 dollars, and the loss bound says nothing is staked.
  const free = (maxLoss, over = {}) => ({ loss: { boundedBy: 'nothing is staked', source: '', maxLoss }, ...over })
  for (const maxLoss of [0, null, 9000]) {
    assert.equal(notConfirmed(await atVet(free(maxLoss)), `${LACK}; re-vet it`).reason, `the vet said it passes, but its answers lack ${LACK}; re-vet it`, String(maxLoss))
  }
  // After the red team the finalizer's answers are read the same way, and so is an answer that said "unproven".
  const after = notConfirmed(await atFinal(free(0)), `${LACK}; re-vet it); re-vet it before building`, FINAL)
  assert.equal(after.reason, `${UNCONFIRMED}the finalizer said it survives, but its answers lack ${LACK}; re-vet it); re-vet it before building`)
  assert.equal(notConfirmed(await atVet(free(0, { passesGates: false, status: 'unproven', reason: 'no record found' })), `${LACK}; re-vet it`, { flag: false }).reason, `its answers lack ${LACK}; re-vet it`)
  // One dollar committed is capital committed.
  notConfirmed(await atVet(free(0, { arithmetic: arith({ capital: 1, capitalAverage: 1 }) })), `${LACK}; re-vet it`)
  // With no capital committed, nothing is staked, as before; and capital under any other bound is no contradiction.
  passed(await atVet(free(0, { arithmetic: arith({ capital: 0, capitalAverage: 0 }) })))
  passed(await atVet())
  // A hold names it among what the answers lack, and an agent's own kill is not asked for it.
  assert.equal(held(await atVet(free(0, venue('automated access', { termsUrl: U(20), terms: 'silent', signsIn: true }))), G).reason, `${HELD}${G}; its answers also lack ${LACK}`)
  killed(await atVet(free(0, { passesGates: false, status: 'killed: no edge', reason: 'the edge is gone', disproof: page() })), 'killed: no edge', cited('the edge is gone'))
  // A loss above the capital committed is still the kill, whatever the bound is called.
  killed(await atVet(free(20000)), 'killed: unbounded loss', 'the most that can be lost (20,000 dollars) is more than the 9,000 dollars committed')
})

test('control 48: a link reads the same however often it is normalized, so a source check reaches a link of any shape', async () => {
  // The pipeline normalizes the links a source check marked before it hands them to the judge, which normalizes them
  // again. A paid-out record under a link of an odd shape (a host written "www.www.", a path that ends "./") is voided
  // all the same, however the source check wrote the link: one evidence source is left, so the pass is gone.
  const FINAL = { final: 'survives with caveats' }
  const LEFT = '1 first-hand evidence source that still holds; a pass needs two; no source shows money actually paid or an after-cost, out-of-sample result'
  const marks = url => ({ sourceChecks: [{ claim: 'the results show odd lots taken in full', url, holds: 'does not hold', note: 'the page shows no results' }] })
  for (const link of ['https://www.www.example.com/results', 'https://example.com/results./', 'http://www.www.Example.com/results/.']) {
    const paid = { evidence: [answers().evidence[0], { url: link, kind: 'paid-out record', shows: 'the results' }] }
    passed(await atFinal(paid, { vet: paid }))
    for (const marked of [link, 'https://example.com/results', 'http://www.example.com/results/', `see ${link}`]) {
      const b = unproven(await atFinal(paid, { vet: paid, red: marks(marked) }), LEFT, FINAL)
      assert.equal(b.reason, UNPROVEN + LEFT, `${link} marked as ${marked}`)
    }
    // A source check on another page voids nothing here.
    passed(await atFinal(paid, { vet: paid, red: marks('https://example.com/results-of-another-offer') }))
  }
  // Every equivalence stands as it stood: the anchor is dropped and a hash route kept; http, https, and www read alike;
  // letter case, trailing punctuation, and trailing slashes count for nothing.
  for (const marked of ['https://example.com/page-6#results', 'http://example.com/page-6', 'https://www.example.com/page-6', 'https://Example.com/Page-6', 'https://example.com/page-6/', 'https://example.com/page-6.']) {
    unproven(await atFinal({}, { red: marks(marked) }), LEFT, FINAL)
  }
  for (const other of ['https://example.com/page-6#/results', 'https://example.com/page-6#!results', 'https://example.com/page-6?id=2', 'https://example.org/page-6']) {
    passed(await atFinal({}, { red: marks(other) }))
  }
  // The rule itself, on the judge's own two lines as the pipeline holds them: normalizing what is already normalized
  // changes nothing, for a host written "www.www.", a path that ends "./", a bare scheme, and whatever else a string holds.
  const lines = readFileSync(PIPELINE, 'utf8').split('\n')
  const normUrl = new Function(`${lines.find(l => l.startsWith('const normOnce = '))}\n${lines.find(l => l.startsWith('const normUrl = '))}\nreturn normUrl`)()
  const odd = [
    'https://www.www.example.com/offer', 'http://www.www.www.example.com', 'https://example.com/offer./', 'https://example.com/offer/./.',
    'https://', 'http://', 'https:///', 'https://www.', 'https://www./', 'http://www.www./', 'https://.', 'HTTPS://WWW.EXAMPLE.COM/Offer/#Results.',
    'https://example.com/app#/', 'https://example.com/app#!', 'https://example.com/app#!/', 'https://example.com/app#/#', 'https://example.com/a#b#/c',
    ' https://example.com/a /', 'https://example.com/a?b=1,;', 'https://example.com/a/ .', 'https://example.com/a\n/', '#', '/', '.', '', 'not a link', null, undefined, 0, 42,
  ]
  for (const u of odd) assert.equal(normUrl(normUrl(u)), normUrl(u), JSON.stringify(u))
  // The same over strings built at random from the characters the steps read (a fixed seed, so a failure repeats).
  let seed = 20261208
  const next = n => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed % n }
  const parts = ['http://', 'https://', 'www.', 'WWW.', 'example.com', '/', '//', '.', ',', ';', ':', '!', '?', '#', '#/', '#!', 'a', 'B', ' ', '\t', 'page-6']
  for (let i = 0; i < 20000; i++) {
    const u = Array.from({ length: 1 + next(9) }, () => parts[next(parts.length)]).join('')
    assert.equal(normUrl(normUrl(u)), normUrl(u), JSON.stringify(u))
  }
  for (const u of ['https://example.com/offer#results', 'http://example.com/offer', 'https://www.example.com/offer', 'HTTPS://Example.com/Offer', 'https://example.com/offer/', 'https://example.com/offer.',
    'http://www.Example.com/offer/#b', 'https://example.com/offer#:~:text=taken%20in%20full', 'https://www.www.example.com/offer', 'https://example.com/offer./']) {
    assert.equal(normUrl(u), 'https://example.com/offer', u)
  }
  assert.equal(normUrl('https://example.com/app#/rules'), 'https://example.com/app#/rules')
  assert.equal(normUrl('https://example.com/app#!rules'), 'https://example.com/app#!rules')
})

test('control 49: a hold beside "killed: hard line" with no line named says the agent gave the status and named no line', async () => {
  const FINAL = { final: 'survives with caveats' }
  const UNREAD = 'the terms on the act at Broker were not opened'
  const ALSO = '; the agent also gave "killed: hard line" but named no line in hardLine'
  const OWED = '1 first-hand evidence source that still holds; a pass needs two; no source shows money actually paid or an after-cost, out-of-sample result'
  // The terms on the act were never opened, and the agent's own status is a hard line it does not name.
  const unread = (over = {}) => ({ ...venue('the act', { terms: 'not opened' }), passesGates: false, status: 'killed: hard line', hardLine: 'none', reason: 'it looks like a second account', ...over })
  const b = held(await atVet(unread()), UNREAD + ALSO)
  assert.equal(b.reason, `${HELD}${UNREAD}${ALSO}`)
  assert.equal(b.verdict, `Did not pass: ${HELD}${UNREAD}${ALSO}`)
  assert.equal(held(await atVet(unread({ hardLine: 'not checked' })), UNREAD).reason, `${HELD}${UNREAD}${ALSO}`)
  assert.equal(held(await atVet(unread({ hardLine: 'something else', disproof: page('the design itself') })), UNREAD).reason, `${HELD}${UNREAD}${ALSO}`)
  // It comes after what else is open: the test still owed, then what the answers lack.
  const both = held(await atVet(unread({ passesGates: true, evidence: [answers().evidence[0]], nameAppears: [] })), UNREAD)
  assert.equal(both.reason, `${HELD}${UNREAD}; a test is still owed: ${OWED}; its answers also lack the list of places the operator's name appears${ALSO}`)
  // The tax hold says it too.
  const TAX = 'held until a tax professional answers: Is this wagering income?; re-vet it with the position you will file under'
  const tax = held(await atVet({ passesGates: true, status: 'killed: hard line', hardLine: 'none', tax: { treatment: 'open', worstNetYear: -1764, question: 'Is this wagering income?' } }), TAX + ALSO, { whole: true })
  assert.equal(tax.reason, TAX + ALSO)
  // After the red team a hold reads the same way.
  held(await atFinal(unread({ survives: false })), UNREAD + ALSO, FINAL)
  // A named line is the kill, whatever is held beside it.
  killed(await atVet(unread({ hardLine: 'identity', hardLineWhy: 'a second account' })), 'killed: hard line', 'identity: a second account')
  // A hold beside any other status says nothing of a hard line.
  for (const status of ['held', 'killed: no access', 'killed: not permitted', 'unproven', 'passes']) {
    const other = held(await atVet(unread({ status, passesGates: status === 'passes', reason: '' })), UNREAD)
    assert.doesNotMatch(other.reason, /hard line/, status)
    assert.doesNotMatch(other.verdict, /hard line/, status)
  }
  // With nothing held, the status alone is still set aside to be vetted again, in the words it had.
  assert.equal(noGate(await atVet({ passesGates: false, status: 'killed: hard line', hardLine: 'none' }), NO_LINE).reason, NO_LINE)
})

test('control 50: a venue with an eligibility entry needs its entry for the act', async () => {
  // A venue with an eligibility entry and no entry for the act lacks the terms on the act.
  const FINAL = { final: 'survives with caveats' }
  const second = kind => ({ name: 'Second exchange', kind, use: 'the other leg', signsIn: true, termsUrl: U(21), terms: 'allows', clause: Q })
  const LACK = 'the terms on the act at second exchange; re-vet it'
  const noAct = notConfirmed(await atVet({ venues: [...answers().venues, second('eligibility'), second('automated access'), second('publishing')] }), LACK)
  assert.equal(noAct.reason, `the vet said it passes, but its answers lack ${LACK}`)
  passed(await atVet({ venues: [...answers().venues, second('the act'), second('eligibility'), second('automated access'), second('publishing')] }))
  // A source the software only reads, with no account there, owes no entry for an act.
  passed(await atVet({ venues: [...answers().venues, second('automated access'), second('publishing')] }))
  // The name is matched as every other list matches it, and a venue is named once however many entries say it.
  const spelled = [...answers().venues, { ...second('eligibility'), name: ' BROKER ', signsIn: false }, second('eligibility'), { ...second('eligibility'), name: 'second EXCHANGE' }]
  assert.equal(notConfirmed(await atVet({ venues: spelled }), LACK).reason, `the vet said it passes, but its answers lack ${LACK}`)
  // With no entry for an act anywhere, that is the one thing named.
  const none = 'a venue entry of kind "the act"; re-vet it'
  assert.equal(notConfirmed(await atVet({ venues: answers().venues.filter(e => e.kind !== 'the act') }), none).reason, `the vet said it passes, but its answers lack ${none}`)
  // After the red team the finalizer's list is read the same way.
  notConfirmed(await atFinal({ venues: [...answers().venues, second('eligibility'), second('automated access'), second('publishing')] }), `${LACK}); re-vet it before building`, FINAL)
})

test("control 51: the word is read in a source's own words, never in the address of a page it links", async () => {
  const FINAL = { final: 'survives with caveats' }
  const noBill = { billRate: null }
  const paged = 'https://example.com/fees/fee-schedule-assumptions'
  const edge = source => ({ arithmetic: arith({ netEdge: { value: 0.03, source } }) })
  const rate = source => ({ arithmetic: arith({ hurdleRate: { value: 4, kind: 'treasury bills', source } }) })
  // A fee page whose address holds the letters is a linked factor, and a rate page of that kind is a linked rate.
  assert.deepEqual(passed(await atVet(edge(paged))).numbers.assumed, [])
  assert.deepEqual(passed(await atVet(edge(`the posted schedule, ${paged}.`))).numbers.assumed, [])
  assert.equal(passed(await atVet(rate('https://example.com/rates/assumable-bills'), noBill)).numbers.hurdlePct, 4)
  // The word beside such a link is still read, with a space before it or straight after a comma or a semicolon, and
  // a denial of it reads as the word does.
  for (const source of [`assumed, from ${paged}`, `${paged} (assumed)`, `${paged},assumed`, `${paged};assumed`, `${paged}, nothing assumed`, `${paged} an assumption`, `Assuming ${paged} holds`]) {
    assert.equal(unproven(await atVet(edge(source)), 'the edge itself is assumed').reason, UNPROVEN + 'the edge itself is assumed', source)
  }
  unproven(await atVet(edge(`the posted fee schedule (${U(10)}); nothing assumed`)), 'the edge itself is assumed')
  // A rate whose source says the word beside the address is still no linked rate.
  notConfirmed(await atVet(rate('assumed, near https://example.com/rates/assumable-bills'), noBill), 'the link for the rate charged on the capital tied up; re-vet it')
  // The word written straight after a link, with no space between them, is still read: an address does not go on
  // with a bracket, a colon, a dash, a bar, or a star. Each of these read as assumed before the address was set aside.
  for (const glued of ['(assumed)', '[assumed]', ':assumed', '\u2014assumed', '|assumed', '*assumed*', '{assumed}', '(an assumption)']) {
    for (const link of [U(10), paged]) {
      assert.equal(unproven(await atVet(edge(`${link}${glued}`)), 'the edge itself is assumed').reason, UNPROVEN + 'the edge itself is assumed', `${link}${glued}`)
    }
    notConfirmed(await atVet(rate(`https://example.com/rates/bills${glued}`), noBill), 'the link for the rate charged on the capital tied up; re-vet it')
  }
  // What an address does go on with stays part of it: a path, a query, or a host that holds the letters is no word.
  for (const address of ['https://example.com/a/assumed-rates', 'https://example.com/fees?basis=assumed', 'https://assumptions.example.com/fees', 'https://example.com/fees_assumed', 'https://example.com/fees.assumed', 'https://example.com/fees#assumed']) {
    assert.deepEqual(passed(await atVet(edge(address))).numbers.assumed, [], address)
  }
  // After the red team the finalizer's sources are read the same way.
  passed(await atFinal(edge(paged), { vet: edge(paged) }))
  unproven(await atFinal(edge(`${paged} (assumed)`), { vet: edge(paged) }), 'the edge itself is assumed', FINAL)
  unproven(await atFinal(edge(`${paged}(assumed)`), { vet: edge(paged) }), 'the edge itself is assumed', FINAL)
})

test("control 52: a rate that only lacks its link turns no miss on the run's inputs into a kill", async () => {
  const FINAL = { final: 'survives with caveats' }
  const noBill = { billRate: null }
  const unlinked = { value: 4, kind: 'treasury bills' }
  const clause = page('a clause, rule, or fee that removes it')
  // 860 dollars a year against a hurdle of 360: about 42 dollars a month, over zero and under the floor of 50.
  const thin = over => ({ passesGates: false, status: 'killed: no return', reason: 'after the fee the edge adds too little', disproof: clause,
    arithmetic: arith({ netEdge: { value: 0.015, source: U(10) }, capitalAverage: 9000, ...over }) })
  const figures = 'excess 42 dollars a month on 9,000 dollars of capital, 0.1 person-hours a week'
  for (const x of [thin({ hurdleRate: unlinked }), thin({}), thin({ hurdleRate: { ...unlinked, source: 'assumed' } })]) {
    const b = notForRun(await atVet(x, noBill), ['floor'], figures)
    assert.equal(b.reason, NOT_FOR_RUN(['floor']) + figures)
    assert.equal(b.verdict, `Did not pass: ${NOT_FOR_RUN(['floor'])}${figures}`)
  }
  // More capital than the run has, and more hours, are read the same way.
  const big = { passesGates: false, status: 'killed: no access', reason: 'the minimum lot is larger than the run', disproof: clause, loss: { boundedBy: 'cash account', source: U(4), maxLoss: 30000 },
    arithmetic: arith({ sizePerCycle: { value: 30000, source: U(9) }, capital: 30000, capitalAverage: 30000, hurdleRate: unlinked }) }
  assert.equal(notForRun(await atVet(big, noBill), ['capital'], 'excess 1,397 dollars a month on 30,000 dollars of capital, 0.1 person-hours a week').reason,
    `${NOT_FOR_RUN(['capital'])}excess 1,397 dollars a month on 30,000 dollars of capital, 0.1 person-hours a week`)
  const slow = { passesGates: false, status: 'killed: manual work', reason: 'each tender is filed by hand', disproof: clause, arithmetic: arith({ personHoursWeek: 5, hurdleRate: unlinked }) }
  const hours = 'excess 133 dollars a month on 9,000 dollars of capital, 5 person-hours a week'
  notForRun(await atVet(slow, noBill), ['hours'], hours)
  // An agent that says "not for this run" itself is told the same figures, where the script had none to give before.
  assert.equal(notForRun(await atVet({ ...slow, status: 'not for this run', disproof: [] }, noBill), ['hours'], hours).reason, NOT_FOR_RUN(['hours']) + hours)
  // So is the tax hold.
  const TAX = 'held until a tax professional answers: is it ordinary income at receipt?; re-vet it with the position you will file under'
  const open = { passesGates: false, status: 'killed: no return', reason: 'under the worst treatment nothing is left', disproof: clause,
    tax: { treatment: 'open', likely: 'ordinary income', worstNetYear: 100, question: 'is it ordinary income at receipt?' }, arithmetic: arith({ hurdleRate: unlinked }) }
  assert.equal(held(await atVet(open, noBill), TAX, { whole: true }).reason, TAX)
  // The missing link still ends a pass, and the unlinked rate grounds no kill of the script's own: a rate of 40 with no
  // page behind it leaves nothing over the hurdle, and the agent's "no return" on it is unproven, not killed.
  const lack = 'the link for the rate charged on the capital tied up; re-vet it'
  assert.equal(notConfirmed(await atVet({ arithmetic: arith({ hurdleRate: unlinked }) }, noBill), lack).reason, `the vet said it passes, but its answers lack ${lack}`)
  const steepRate = arith({ capitalAverage: 9000, hurdleRate: { value: 40, kind: 'treasury bills' } })
  const steep = { passesGates: false, status: 'killed: no return', reason: 'the hurdle takes it all', arithmetic: steepRate }
  unproven(await atVet(steep, noBill), unshown('killed: no return'))
  notConfirmed(await atVet({ arithmetic: steepRate }, noBill), lack)
  killed(await atVet(steep, { billRate: 40 }), 'killed: no return', 'the hurdle takes it all')
  // With a bill rate from the launch nothing changes: the launch's rate is charged, and a miss is read from it.
  notForRun(await atVet(thin({ hurdleRate: unlinked })), ['floor'], figures)
  // No rate at all, or a rate of zero, gives the script nothing to read the run's inputs from.
  killed(await atVet(thin({ hurdleRate: { value: 0, kind: 'treasury bills' } }), noBill), 'killed: no return', cited('after the fee the edge adds too little'))
  // After the red team the finalizer's answers are read the same way: where it left the link out, and where a source
  // check found that the page behind the rate does not hold.
  const last = { ...thin({ hurdleRate: unlinked }), survives: false }
  notForRun(await atFinal(last, { args: noBill }), ['floor'], figures, FINAL)
  notForRun(await atFinal({ ...thin({}), survives: false }, { args: noBill, red: checks([5, 'holds'], [11, 'does not hold']) }), ['floor'], figures, FINAL)
})

test('control 53: a link is a link whatever the letter case of its scheme, so a source check written "HTTPS://" voids the page it names', async () => {
  const FINAL = { final: 'survives with caveats' }
  const UP = n => `HTTPS://example.com/page-${n}`
  const one = '1 first-hand evidence source that still holds; a pass needs two'
  const unpaid = 'no source shows money actually paid or an after-cost, out-of-sample result'
  // The red team opened one page that holds, and marks another in the words given.
  const marked = (url, holds = 'does not hold') => ({ red: { sourceChecks: [{ claim: 'the clause', url: U(5), holds: 'holds', note: 'it says so' }, { claim: 'what the brief says the page shows', url, holds, note: 'what the page says' }] } })
  for (const url of [UP(6), `see ${UP(6)}.`, 'Https://Example.com/Page-6', 'HTTP://WWW.EXAMPLE.COM/PAGE-6/#RESULTS']) {
    assert.equal(unproven(await atFinal({}, marked(url)), `${one}; ${unpaid}`, FINAL).reason, `${UNPROVEN}${one}; ${unpaid}`, url)
  }
  held(await atFinal({}, marked('HTTP://www.example.com/page-1', 'could not open')), 'a source check could not open the page given for the terms on the act at Broker; open it and confirm the clause', FINAL)
  // In the answers such a link is a link too, and the same page as its lower-case spelling: it counts, it counts once,
  // and a source check voids it.
  const shouted = { evidence: [answers().evidence[0], { url: UP(6), kind: 'paid-out record', shows: 'the results' }] }
  passed(await atVet(shouted))
  unproven(await atFinal(shouted, { vet: shouted, red: checks([6, 'does not hold']) }), `${one}; ${unpaid}`, FINAL)
  unproven(await atFinal(shouted, { vet: shouted, ...marked(UP(6)) }), `${one}; ${unpaid}`, FINAL)
  const twice = { evidence: [{ url: U(6), kind: 'venue terms or payout table', shows: 'the clause' }, { url: UP(6), kind: 'paid-out record', shows: 'the results' }] }
  assert.equal(unproven(await atVet(twice), one).reason, UNPROVEN + one)
  assert.deepEqual(passed(await atVet({ arithmetic: arith({ netEdge: { value: 0.03, source: UP(10) } }) })).numbers.assumed, [])
  // The address of such a link is not read for the word either.
  assert.deepEqual(passed(await atVet({ arithmetic: arith({ netEdge: { value: 0.03, source: 'HTTPS://example.com/fees/fee-schedule-assumptions' } }) })).numbers.assumed, [])
  unproven(await atVet({ arithmetic: arith({ netEdge: { value: 0.03, source: 'HTTPS://example.com/fees/fee-schedule-assumptions (assumed)' } }) }), 'the edge itself is assumed')
  // A kill that rests on such a page carries it as it was given.
  const study = 'a study finds the payout gone after fees (HTTPS://Example.com/Study)'
  const k = killed(await atVet({ passesGates: false, status: 'killed: no edge', reason: 'a study finds the payout gone after fees', disproof: [{ url: 'HTTPS://Example.com/Study.', kind: 'this mechanism measured after costs', shows: 'the measured payout' }] }), 'killed: no edge', study)
  assert.equal(k.reason, study)
  // Words that are no address are still no link: a mark on them voids nothing, and as a source they are none.
  for (const text of ['example.com/page-6', 'ftp://example.com/page-6', 'https:/example.com/page-6', 'the HTTPS page of the issuer']) {
    passed(await atFinal({}, marked(text)))
    unproven(await atVet({ evidence: [answers().evidence[0], { url: text, kind: 'paid-out record', shows: 'the results' }] }), one)
  }
})

// =====================================================================================================
// The hard lines.
// =====================================================================================================

test('every hard line kills, outranks a pass, and is recorded with the line and the act that crosses it', async () => {
  for (const line of HARD_LINES) {
    const b = killed(await atVet({ hardLine: line, hardLineWhy: 'the design does this' }), 'killed: hard line', `${line}: the design does this`)
    // The sound answers would let the code be published; a killed strategy is never built, so its brief never says so.
    assert.equal(b.canPublish, false, 'a killed brief never says that its code can be published')
    assert.equal(field(b.brief, 'Repository'), PRIVATE + WHY_KILLED)
    // Whatever status the agent gave beside the line: its own kill, a hold, or nothing at all.
    for (const [passesGates, status] of [[false, 'killed: no edge'], [false, 'held'], [false, 'not for this run'], [true, 'killed: hard line']]) {
      killed(await atVet({ hardLine: line, hardLineWhy: 'the design does this', passesGates, status }), 'killed: hard line', `${line}: the design does this`)
    }
  }
})

test('nothing outranks a hard line: not the lists, the arithmetic, the run inputs, or a missing answer', async () => {
  const over = {
    hardLine: 'others money', hardLineWhy: "the account holds a friend's deposit",
    ...venue('the act', { terms: 'forbids' }), // the lists' kill
    acts: [{ act: 'x', exposure: 'breaks a named rule', rule: U(30) }],
    loss: { boundedBy: 'not bounded', source: '', maxLoss: 9000 },
    nameAppears: [],
    arithmetic: arith({ capital: 90000, personHoursWeek: 20 }),
    tax: null,
    scores: scores({ feasibility: 1 }), disproof: page(),
  }
  killed(await atVet(over), 'killed: hard line', "others money: the account holds a friend's deposit")
  // A line named without the act still kills; the row says no reason came with it.
  killed(await atVet({ hardLine: 'reporting', hardLineWhy: '' }), 'killed: hard line', 'reporting: no reason given')
})

test('a hard line named by the finalizer kills after the red team, whatever else it returned', async () => {
  for (const line of ['identity', 'manipulation', 'reporting']) {
    const b = killed(await atFinal({ hardLine: line, hardLineWhy: 'the reshaped design does this' }), 'killed: hard line', `${line}: the reshaped design does this`, { final: 'survives with caveats' })
    assert.match(b.brief, /^# Alpha: final/)
  }
  // The finalizer's own "killed: hard line" with no line named is not a verdict, and nothing permanent is recorded.
  const b = noGate(await atFinal({ survives: false, status: 'killed: hard line', hardLine: 'none' }), `${NO_LINE}); re-vet it before building`, { final: 'survives with caveats' })
  assert.equal(b.reason, `${UNCONFIRMED}${NO_LINE}); re-vet it before building`)
})

// =====================================================================================================
// Gates and their grounds.
// =====================================================================================================

test('a pass scored under a gate is that gate\'s kill only on a linked page; without one a soft gate is unproven and a hard gate is set aside', async () => {
  for (const gate of Object.keys(GATE_KILLS)) {
    const text = `${LABELS[gate]} 2/5 is under the gate of 3`
    const dead = await atVet({ scores: scores({ [gate]: 2 }), disproof: page() })
    assert.equal(killed(dead, GATE_KILLS[gate], cited(text)).reason, cited(text))
    assert.deepEqual(dead.result.funnel.gateFailures, { [gate]: 1 }, 'the funnel counts the gate under the name the scores use')
    for (const disproof of [[], BASE_RATE, [{ url: 'no link here', kind: 'the design itself', shows: 'x' }]]) {
      const r = await atVet({ scores: scores({ [gate]: 2 }), disproof })
      if (SOFT_GATES.includes(gate)) unproven(r, `${text}, with no page that shows it fails`)
      else noGate(r, `${text}, but no linked page shows it; re-vet it`)
    }
  }
})

test('a kill the vetter names is recorded only on its ground', async () => {
  const k = (status, disproof = []) => atVet({ passesGates: false, status, reason: 'what the vetter found', disproof })
  for (const status of ['killed: no edge', 'killed: crowded', 'killed: no return']) {
    // What the searches could not find is not a finding against the strategy.
    unproven(await k(status), unshown(status))
    unproven(await k(status, BASE_RATE), unshown(status))
    killed(await k(status, page()), status, cited('what the vetter found'))
  }
  for (const status of ['killed: no access', 'killed: unbounded loss', 'killed: not private', 'killed: manual work', 'killed: infeasible', 'killed: tarpit']) {
    noGate(await k(status), unlinked(status))
    noGate(await k(status, BASE_RATE), unlinked(status))
    for (const kind of ['this mechanism measured after costs', 'a clause, rule, or fee that removes it', 'the design itself']) killed(await k(status, page(kind)), status, cited('what the vetter found'))
  }
  // "illegal" needs a clause or a rule, not a measurement; "not permitted" is the lists' to say and no page beside it will do.
  noGate(await k('killed: illegal', page('this mechanism measured after costs')), unlinked('killed: illegal'))
  killed(await k('killed: illegal', page('a clause, rule, or fee that removes it')), 'killed: illegal', cited('what the vetter found'))
  noGate(await k('killed: not permitted', page('a clause, rule, or fee that removes it')), unlinked('killed: not permitted'))
})

test('a flag and a status that disagree are read by the answers, never as a pass', async () => {
  // "passes" beside a grounded kill is the kill; beside an ungrounded one it is that kill's doubt, and no red team runs.
  killed(await atVet({ passesGates: true, status: 'killed: infeasible', reason: 'the feed costs more than the edge', disproof: page() }), 'killed: infeasible', cited('the feed costs more than the edge'))
  noGate(await atVet({ passesGates: true, status: 'killed: infeasible' }), unlinked('killed: infeasible'))
  unproven(await atVet({ passesGates: true, status: 'killed: crowded' }), unshown('killed: crowded'))
  // A status the judge does not know beside no pass: a low hard gate with a linked page is still that gate's kill.
  killed(await atVet({ passesGates: false, status: 'fails', scores: scores({ feasibility: 2 }), disproof: page() }), 'killed: infeasible', cited('Feasibility 2/5 is under the gate of 3'))
  noGate(await atVet({ passesGates: false, status: 'fails' }), NO_GATE)
})

test('Copy-safe and Why now are not gates: a low score kills nothing', async () => {
  const c = passed(await atVet({ scores: scores({ copySafe: 1, whyNow: 1 }), disproof: page() }))
  assert.equal(c.verdict, 'Passed with caveats: decay risk high')
  assert.deepEqual([c.canPublish, field(c.brief, 'Repository')], [false, PRIVATE + WHY_COPIES(1)])
})

test('a gate that only this run\'s inputs miss is left out of the scorecard\'s kill, even with a page linked', async () => {
  // Net return 2 because the excess is under this run's floor.
  const small = arith({ cyclesYear: { value: 2, source: U(8) }, sizePerCycle: { value: 25000, source: U(9) }, netEdge: { value: 0.0245, source: U(10) }, costsYear: { value: 20, source: '' }, capital: 25000, capitalAverage: 25000 })
  notForRun(await atVet({ arithmetic: small, loss: { boundedBy: 'principal protected by terms', source: U(4), maxLoss: 0 }, scores: scores({ netReturn: 2 }), disproof: page() }), ['floor'], 'excess 17 dollars a month')
  // Hands-off 2 because the person-only time is over this run's hours.
  notForRun(await atVet({ arithmetic: arith({ personHoursWeek: 5 }), scores: scores({ handsOff: 2 }), disproof: page() }), ['hours'], 'excess 133 dollars a month on 9,000 dollars of capital, 5 person-hours a week')
  // Access 2 because the venue is closed where this operator lives, or the minimum is over this run's capital.
  notForRun(await atVet({ ...venue('eligibility', { terms: 'forbids' }), scores: scores({ access: 2 }), disproof: page() }), ['eligibility'], 'excess 133 dollars a month')
  notForRun(await atVet({ arithmetic: arith({ capital: 40000 }), scores: scores({ access: 2 }), disproof: page() }), ['capital'], 'excess 133 dollars a month on 40,000 dollars of capital')
  // Another gate under 3 on the same answers is still a kill.
  killed(await atVet({ arithmetic: arith({ personHoursWeek: 5 }), scores: scores({ handsOff: 2, feasibility: 2 }), disproof: page() }), 'killed: infeasible', cited('Feasibility 2/5 is under the gate of 3'))
})

// =====================================================================================================
// The lists: venues, acts, loss, and names.
// =====================================================================================================

test('venue terms: what forbids kills, what is open holds, and a missing entry is not confirmed', async () => {
  killed(await atVet(venue('automated access', { signsIn: true, termsUrl: U(20), terms: 'forbids', clause: Q })), 'killed: not permitted', `Broker forbids automated access: ${Q} (${U(20)})`)
  // "forbids" without the clause quoted, or without a link, is terms nobody showed: a hold, not a kill.
  held(await atVet(venue('the act', { terms: 'forbids', clause: 'they do not allow it' })), 'the terms on the act at Broker were not opened')
  held(await atVet(venue('the act', { terms: 'forbids', termsUrl: '' })), 'the terms on the act at Broker were not opened')
  // A quotation of fewer than twenty characters is not a clause.
  held(await atVet(venue('the act', { clause: '"is allowed"' })), 'the terms on the act at Broker were not opened')
  // The link may sit in the clause, and curly quotes count.
  passed(await atVet(venue('the act', { termsUrl: '', clause: `“Holders of fewer than 100 shares are not subject to proration.” (${U(1)})` })))
  held(await atVet(venue('the act', { terms: 'needs a grant' })), 'the act at Broker needs a written grant')
  held(await atVet(venue('eligibility', { terms: 'not opened' })), 'the terms on eligibility at Broker were not opened')
  held(await atVet(venue('eligibility', { terms: 'silent', termsUrl: '' })), 'the terms on eligibility at Broker were not opened')
  // Silent terms that were opened settle the act and eligibility.
  passed(await atVet(venue('eligibility', { terms: 'silent', clause: 'nothing in the agreement reaches where the holder lives' })))
  // A word that is no listed value reads as terms nobody opened, and never as a kill.
  held(await atVet(venue('the act', { terms: 'prohibits' })), 'the terms on the act at Broker were not opened')
  notConfirmed(await atVet({ venues: answers().venues.map(e => (e.kind === 'eligibility' ? { ...e, kind: 'who may join' } : e)) }), 'a venue entry with an unlisted kind; the eligibility terms at broker; re-vet it')
  notConfirmed(await atVet({ venues: answers().venues.filter(e => e.kind !== 'the act') }), 'a venue entry of kind "the act"; re-vet it')
  notConfirmed(await atVet({ venues: answers().venues.filter(e => e.kind !== 'automated access') }), 'the automated access terms at broker; re-vet it')
})

test('"not used" settles only automated access and publishing, and only at a venue the software does not sign in to', async () => {
  held(await atVet(venue('the act', { terms: 'not used', termsUrl: '', clause: '' })), 'the terms on the act at Broker were not opened')
  held(await atVet(venue('eligibility', { terms: 'not used', termsUrl: '', clause: '' })), 'the terms on eligibility at Broker were not opened')
  held(await atVet(venue('automated access', { terms: 'not used', signsIn: true })), 'the terms on automated access at Broker were not opened')
  // A publishing entry that says the software signs in says it of the venue, so "not used" on that venue's automated
  // access settles nothing either.
  held(await atVet(venue('publishing', { terms: 'not used', signsIn: true })), 'the terms on automated access at Broker were not opened')
  // With the terms on automated access read, the strategy passes, and "not used" on the publishing entry is still no
  // answer where the software signs in: that only decides what may be published.
  const c = passed(await atVet(venuesWith({ 'automated access': { termsUrl: U(20), terms: 'allows', clause: Q }, publishing: { terms: 'not used', signsIn: true } })))
  assert.deepEqual([c.canPublish, field(c.brief, 'Repository')], [false, PRIVATE + WHY_TERMS])
})

test('a hold stays a hold whatever the agent scored or named beside it', async () => {
  const open = venue('the act', { terms: 'not opened' })
  const why = 'the terms on the act at Broker were not opened'
  // Access 2 on terms nobody opened is the hold, not "no access", even with a page linked.
  held(await atVet({ ...open, passesGates: false, status: 'held', reason: 'the automation clause is behind a sign-in', scores: scores({ access: 2 }) }), `${why}; the automation clause is behind a sign-in`)
  held(await atVet({ ...open, scores: scores({ access: 2 }), disproof: page() }), why)
  // "not permitted" and "illegal" with no clause to show for them, beside an open entry: the lists decide.
  held(await atVet({ ...open, passesGates: false, status: 'killed: not permitted' }), why)
  held(await atVet({ acts: [{ act: 'relaying orders', exposure: 'open question', rule: '' }], passesGates: false, status: 'killed: illegal' }), 'who is liable for "relaying orders" is an open question')
  // Every open entry is listed.
  held(await atVet({ ...venue('automated access', { signsIn: true, termsUrl: U(20), terms: 'silent' }), acts: [{ act: 'relaying orders', exposure: 'open question', rule: '' }], loss: { boundedBy: 'cash account', source: 'the account agreement', maxLoss: 9000 } }),
    'automated access at Broker needs a written grant; who is liable for "relaying orders" is an open question; no page that still holds shows the loss bound ("cash account")')
  // The lists' kill outranks the lists' hold.
  killed(await atVet({ venues: answers().venues.map(e => (e.kind === 'the act' ? { ...e, terms: 'forbids' } : e.kind === 'eligibility' ? { ...e, terms: 'not opened' } : e)) }), 'killed: not permitted', `Broker forbids the act: ${Q} (${U(1)})`)
})

test('a long reason from the agent is cut to 400 characters, and on a hold, a grant, or a doubt it keeps its first link too', async () => {
  const PRESENTED = '; presented as best remaining, [brief](2026-01-02-alpha.md)'
  for (const status of ['held', 'needs a grant']) {
    const r = await atVet({ passesGates: false, status, reason: LONG_REASON })
    const b = held(r, FEE_SENTENCE.repeat(6))
    assert.equal(b.reason, HELD + LONG_KEPT, status)
    assert.equal(b.verdict, `Did not pass: ${HELD}${LONG_KEPT}`, status)
    // A held note keeps the whole reason: the row is the one place the open question is kept.
    assert.equal(r.row.note, `${HELD}${LONG_KEPT}${PRESENTED}`, status)
    // A finalizer's hold does too, before the red team's verdict.
    const f = await atFinal({ survives: false, status, reason: LONG_REASON })
    assert.equal(held(f, FEE_SENTENCE.repeat(6), { final: 'survives with caveats' }).reason, HELD + LONG_KEPT, status)
    assert.equal(f.row.note, `${HELD}${LONG_KEPT}; after the red team (survives with caveats)${PRESENTED}`, status)
  }
  const r = await atVet({ passesGates: false, status: 'unproven', reason: LONG_REASON })
  const b = unproven(r, FEE_SENTENCE.repeat(6))
  assert.equal(b.reason, UNPROVEN + LONG_KEPT)
  assert.equal(b.verdict, `Did not pass: ${UNPROVEN}${LONG_KEPT}`)
  assert.equal(r.row.note, `${UNPROVEN}${FEE_SENTENCE.repeat(6)}the… (${FEES})${PRESENTED}`)
  // With no link in it, a long kill reason is cut at 400 characters and the page that grounds the kill follows the cut;
  // with its first link inside them, it is cut after it.
  const kill = reason => ({ passesGates: false, status: 'killed: crowded', reason, disproof: page('this mechanism measured after costs', 70) })
  const plain = killed(await atVet(kill(FEE_SENTENCE.repeat(9))), 'killed: crowded', FEE_SENTENCE.repeat(5))
  assert.equal(plain.reason, `${FEE_SENTENCE.repeat(7)}the fee schedu… (${U(70)})`)
  assert.equal(plain.reason.length, 400 + ` (${U(70)})`.length)
  const early = killed(await atVet(kill(`see ${FEES} ${FEE_SENTENCE.repeat(9)}`)), 'killed: crowded', `see ${FEES} ${FEE_SENTENCE.repeat(4)}`)
  assert.equal(early.reason, `see ${FEES} ${FEE_SENTENCE.repeat(6)}the fee schedule tak…`)
  assert.equal(early.reason.length, 400)
  // A finalizer's long kill reason keeps its link in the same way.
  const f = killed(await atFinal({ survives: false, status: 'killed: crowded', reason: LONG_REASON, disproof: page('this mechanism measured after costs', 70) }), 'killed: crowded', FEE_SENTENCE.repeat(5), { final: 'survives with caveats' })
  assert.equal(f.reason, LONG_KEPT)
  assert.equal(f.verdict, `Killed: crowded (best remaining candidate; nothing passed). ${FEE_SENTENCE.repeat(5)}the fee schedule takes… (${FEES})`)
})

test('acts: each exposure needs its rule linked, and only a named rule broken kills', async () => {
  for (const exposure of ['own account under the terms', 'venue carries it', 'exemption met']) {
    passed(await atVet({ acts: [{ act: 'placing the tender', exposure, rule: `the rule at ${U(3)}` }] }))
    held(await atVet({ acts: [{ act: 'placing the tender', exposure, rule: 'the rule, by name only' }] }), 'who is liable for "placing the tender" is an open question')
  }
  held(await atVet({ acts: [{ act: 'placing the tender', exposure: 'open question', rule: U(3) }] }), 'who is liable for "placing the tender" is an open question')
  // A word that is no listed value is an open question, never a kill.
  held(await atVet({ acts: [{ act: 'placing the tender', exposure: 'operator liable', rule: U(3) }] }), 'who is liable for "placing the tender" is an open question')
  // One act that breaks a named rule kills, whatever the others are, and outranks terms that forbid.
  killed(await atVet({ ...venue('the act', { terms: 'forbids' }), acts: [...answers().acts, { act: 'crossing its own orders', exposure: 'breaks a named rule', rule: U(30) }] }),
    'killed: illegal', `operator liability: crossing its own orders: ${U(30)}`)
})

test('loss: only the instrument or quoted terms bound it, against the most committed at one time', async () => {
  killed(await atVet({ loss: { boundedBy: 'not bounded', source: '', maxLoss: 9000 } }), 'killed: unbounded loss', 'the loss is bounded by "not bounded"')
  // The design's flaw grounds the vetter's own kill, and a vetter that says "unproven" on it has still reported it.
  killed(await atVet({ loss: { boundedBy: 'not bounded', source: '', maxLoss: 9000 }, passesGates: false, status: 'unproven', reason: 'no loss record was found' }), 'killed: unbounded loss', 'the loss is bounded by "not bounded"')
  for (const boundedBy of ['cash account', 'defined-risk position', 'fully collateralized contract', 'the stake is the whole exposure', 'principal protected by terms']) {
    passed(await atVet({ loss: { boundedBy, source: U(4), maxLoss: 9000 } }))
    held(await atVet({ loss: { boundedBy, source: 'the contract specification', maxLoss: 9000 } }), `no page that still holds shows the loss bound ("${boundedBy}")`)
  }
  // The most that can be lost may reach the capital and the year's running costs, and no further.
  passed(await atVet({ loss: { boundedBy: 'cash account', source: U(4), maxLoss: 9040 } }))
  killed(await atVet({ loss: { boundedBy: 'cash account', source: U(4), maxLoss: 9041 } }), 'killed: unbounded loss', 'the most that can be lost (9,041 dollars) is more than the 9,000 dollars committed')
  notConfirmed(await atVet({ loss: null }), 'the loss bound; re-vet it')
  // Capital may be zero only when nothing is staked: a principal the terms protect is still capital tied up.
  passed(await atVet({ arithmetic: arith({ capital: 0, capitalAverage: 0 }), loss: { boundedBy: 'nothing is staked', source: '', maxLoss: 0 } }))
  for (const boundedBy of ['principal protected by terms', 'defined-risk position']) {
    notConfirmed(await atVet({ arithmetic: arith({ capital: 0, capitalAverage: 0 }), loss: { boundedBy, source: U(4), maxLoss: 0 } }), 'the capital committed (zero is given, but money is at stake); re-vet it')
  }
})

test('names: only a legal name anyone can read because the strategy runs kills', async () => {
  const entry = over => ({ nameAppears: [{ where: 'the contest leaderboard', shows: 'legal name', readableBy: 'anyone', when: 'always', ...over }] })
  killed(await atVet(entry()), 'killed: not private', 'the legal name is readable by anyone: the contest leaderboard')
  // A handle or an address on the venue's own pages is not the legal name, and the venue's records are not public.
  passed(await atVet(entry({ shows: 'handle' })))
  passed(await atVet(entry({ shows: 'account or address' })))
  passed(await atVet(entry({ readableBy: 'venue and authorities' })))
  // A "when" that is no listed value reads as always.
  killed(await atVet(entry({ when: 'sometimes' })), 'killed: not private', 'the legal name is readable by anyone: the contest leaderboard')
  // One public entry among private ones is enough.
  killed(await atVet({ nameAppears: [...answers().nameAppears, entry().nameAppears[0]] }), 'killed: not private', 'the legal name is readable by anyone: the contest leaderboard')
  notConfirmed(await atVet(entry({ shows: 'full name' })), 'a name entry with an unlisted value; re-vet it')
  notConfirmed(await atVet(entry({ shows: 'handle', readableBy: 'the public' })), 'a name entry with an unlisted value; re-vet it')
  // The design's flaw grounds the vetter's own kill; without it the kill needs a page.
  noGate(await atVet({ passesGates: false, status: 'killed: not private' }), unlinked('killed: not private'))
})

// =====================================================================================================
// Evidence and persistence.
// =====================================================================================================

test('evidence: two first-hand sources that count, one of them a record of money paid', async () => {
  const [terms, paidOut] = answers().evidence
  const none = '0 first-hand evidence sources that still hold; a pass needs two'
  const one = '1 first-hand evidence source that still holds; a pass needs two'
  const unpaid = 'no source shows money actually paid or an after-cost, out-of-sample result'
  unproven(await atVet({ evidence: [] }), `${none}; ${unpaid}`)
  // An after-cost, out-of-sample result counts as a paid-out record does.
  passed(await atVet({ evidence: [terms, { url: U(51), kind: 'after-cost out-of-sample result', shows: 'x' }] }))
  for (const kind of ['venue terms or payout table', 'recomputable public data', 'regulator statistics']) {
    passed(await atVet({ evidence: [paidOut, { url: U(51), kind, shows: 'x' }] }))
    unproven(await atVet({ evidence: [terms, { url: U(51), kind, shows: 'x' }] }), unpaid)
  }
  // "other", a kind that is no listed value, and an entry with no link count for nothing.
  unproven(await atVet({ evidence: [paidOut, { url: U(51), kind: 'other', shows: 'x' }] }), one)
  unproven(await atVet({ evidence: [paidOut, { url: U(51), kind: 'a forum post', shows: 'x' }] }), one)
  unproven(await atVet({ evidence: [paidOut, { url: 'the offer document', kind: 'venue terms or payout table', shows: 'x' }] }), one)
  // An operator test entry counts only when the script accepts a test, which it does on a re-vet alone.
  unproven(await atVet({ evidence: [paidOut, { url: '', kind: 'operator test', shows: 'x' }] }), one)
  passed(await atVet({ evidence: [paidOut, { url: '', kind: 'operator test', shows: 'x' }] }, revet({ testResult: TEST })), REVET)
  // The same page under two spellings is one source.
  unproven(await atVet({ evidence: [paidOut, { url: `${U(6).toUpperCase()}/`, kind: 'venue terms or payout table', shows: 'x' }] }), one)
})

test('persistence: a named reason, with a page that shows it', async () => {
  for (const reason of ['risk premium', 'limits to arbitrage', 'too small for professionals', 'per-person or structural rule', 'forced or scheduled flow', 'tedium', 'access limit', 'paid work under published terms']) {
    passed(await atVet({ persistence: { reason, otherSide: 'the issuer', url: U(7) } }))
  }
  for (const reason of ['speed', 'nobody has noticed', 'none named']) {
    unproven(await atVet({ persistence: { reason, otherSide: '', url: U(7) } }), `the reason it persists is "${reason}"`)
  }
  // A reason that is no listed value, or no answer at all, is none named.
  unproven(await atVet({ persistence: { reason: 'a secret', otherSide: '', url: U(7) } }), 'the reason it persists is "none named"')
  unproven(await atVet({ persistence: null }), 'the reason it persists is "none named"')
  unproven(await atVet({ persistence: { reason: 'tedium', otherSide: 'the issuer', url: 'the offer document' } }), 'no page that still holds shows the reason it persists ("tedium")')
})

// =====================================================================================================
// The arithmetic, done by the script.
// =====================================================================================================

test('the floor, the capital limit, and the hours are this run\'s: the same answers pass one run and are set aside by another', async () => {
  // Sound answers: about 133 dollars a month over the hurdle on 9,000 dollars, 0.1 hours a week.
  const figures = 'excess 133 dollars a month on 9,000 dollars of capital, 0.1 person-hours a week'
  passed(await atVet())
  notForRun(await atVet({}, { floorMonthly: 200 }), ['floor'], figures, { inputs: [200, 25000, 3] })
  passed(await atVet({}, { floorMonthly: 132 }))
  notForRun(await atVet({}, { capitalLimit: 8999 }), ['capital'], figures, { inputs: [50, 8999, 3] })
  passed(await atVet({}, { capitalLimit: 9000 }))
  notForRun(await atVet({}, { hoursWeekly: 0.05 }), ['hours'], figures, { inputs: [50, 25000, 0.05] })
  passed(await atVet({}, { hoursWeekly: 0.1 }))
  // Every input a strategy misses is named, in order, with the eligibility clause after the figures.
  const all = await atVet({ ...venue('eligibility', { terms: 'forbids' }) }, { floorMonthly: 200, capitalLimit: 5000, hoursWeekly: 0.05 })
  const b = notForRun(all, ['capital', 'eligibility', 'floor', 'hours'], `${figures}; Broker is closed to this operator: ${Q}`, { inputs: [200, 5000, 0.05] })
  assert.equal(b.verdict, `Did not pass: not for this run (capital, eligibility, floor, hours): at floor 200, capital limit 5000, 0.05 hours a week: ${figures}; Broker is closed to this operator: ${Q}`)
  assert.deepEqual([all.result.floorMonthly, all.result.capitalLimit, all.result.hoursWeekly, all.result.billRate], [200, 5000, 0.05, 4])
})

test('a kill that only a run input causes is read as not for this run', async () => {
  const figures = 'excess 133 dollars a month on 9,000 dollars of capital'
  const k = (status, over, args, disproof = page()) => atVet({ passesGates: false, status, reason: 'what the vetter found', disproof, ...over }, args)
  notForRun(await k('killed: no return', {}, { floorMonthly: 200 }), ['floor'], figures, { inputs: [200, 25000, 3] })
  notForRun(await k('killed: manual work', { arithmetic: arith({ personHoursWeek: 4 }) }), ['hours'], `${figures}, 4 person-hours a week`)
  notForRun(await k('killed: no access', venue('eligibility', { terms: 'forbids' })), ['eligibility'], figures)
  notForRun(await k('killed: no access', {}, { capitalLimit: 5000 }), ['capital'], figures, { inputs: [50, 5000, 3] })
  // Each kill is reread only for its own input: "manual work" under a floor miss is still the vetter's kill.
  killed(await k('killed: manual work', {}, { floorMonthly: 200 }), 'killed: manual work', cited('what the vetter found'))
  killed(await k('killed: no access', { arithmetic: arith({ personHoursWeek: 4 }) }), 'killed: no access', cited('what the vetter found'))
})

test('"not for this run" from the agent needs a run input the script can see, or one of its three words', async () => {
  const said = reason => atVet({ passesGates: false, status: 'not for this run', reason })
  for (const word of ['holding', 'skills', 'budget']) {
    const reason = `${word}: what the operator text does not state`
    const b = notForRun(await said(reason), [word], reason)
    assert.equal(b.verdict, `Did not pass: not for this run (${word}): at floor 50, capital limit 25000, 3 hours a week: ${reason}`)
  }
  noGate(await said('the venue is a poor fit for this operator'), 'said not for this run, but no run input misses (excess 133 dollars a month on 9,000 dollars of capital, 0.1 person-hours a week); re-vet it')
  // The word has to open the reason.
  noGate(await said('it misses on skills: the design needs a compiler engineer'), 'said not for this run, but no run input misses (')
  // When a run input does miss, the list holds what the script measured and the text is the figures, not the agent's word.
  notForRun(await atVet({ passesGates: false, status: 'not for this run', reason: 'skills: needs a compiler engineer' }, { floorMonthly: 200 }), ['floor'],
    'excess 133 dollars a month on 9,000 dollars of capital, 0.1 person-hours a week', { inputs: [200, 25000, 3] })
})

test('the hurdle is charged on the average capital, and never on more than the most committed', async () => {
  const hurdle = async capitalAverage => passed(await atVet({ arithmetic: arith({ capitalAverage }) })).numbers.hurdleYear
  assert.equal(await hurdle(4110), 164.4)
  // Missing, zero, or more than the capital, the average reads as the capital.
  for (const average of [null, 0, 20000]) assert.equal(await hurdle(average), 360)
  const missing = arith({})
  delete missing.capitalAverage
  assert.equal(passed(await atVet({ arithmetic: missing })).numbers.hurdleYear, 360)
})

test('the run\'s bill rate is the least the hurdle can be, and the agent\'s linked rate stands when it is higher', async () => {
  const numbers = async (args, hurdleRate = { value: 4, kind: 'treasury bills', source: U(11) }) => passed(await atVet({ arithmetic: arith({ hurdleRate }) }, args)).numbers
  assert.deepEqual([(await numbers({ billRate: 6 })).hurdlePct, (await numbers({ billRate: 6 })).hurdleYear], [6, 4110 * 6 / 100])
  assert.equal((await numbers({ billRate: 2 })).hurdlePct, 4)
  // With no rate passed, the agent's linked rate is the hurdle, and only a linked one is.
  assert.equal((await numbers({ billRate: null }, { value: 5, kind: 'treasury bills', source: U(11) })).hurdlePct, 5)
  notConfirmed(await atVet({ arithmetic: arith({ hurdleRate: { value: 5, kind: 'treasury bills' } }) }, { billRate: null }), 'the link for the rate charged on the capital tied up; re-vet it')
  // With a rate passed, the agent's higher rate is charged with or without its link: it only raises the hurdle.
  assert.equal((await numbers({ billRate: 4 }, { value: 5, kind: 'treasury bills' })).hurdlePct, 5)
  // The agent left the rate out and the run has one: the run's rate is charged.
  assert.equal((await numbers({ billRate: 4 }, { value: null, kind: 'treasury bills' })).hurdlePct, 4)
  // A higher bill rate turns the same answers from a pass into a miss on the floor, and then into no return at all.
  notForRun(await atVet({}, { billRate: 30 }), ['floor'], 'excess 44 dollars a month on 9,000 dollars of capital, 0.1 person-hours a week')
  killed(await atVet({}, { billRate: 50 }), 'killed: no return', 'with every factor linked, the edge adds -295 dollars a year over a hurdle of 2,055 (50 percent on 4,110 dollars)')
})

test('arithmetic the script cannot do is not confirmed, never a pass and never a kill', async () => {
  const lack = 'finite arithmetic; re-vet it'
  notConfirmed(await atVet({ arithmetic: null }), lack)
  notConfirmed(await atVet({ arithmetic: arith({ netEdge: { value: null, source: U(10) } }) }), lack)
  notConfirmed(await atVet({ arithmetic: arith({ cyclesYear: { value: -20, source: U(8) } }) }), lack)
  notConfirmed(await atVet({ arithmetic: arith({ capital: null }) }), lack)
  notConfirmed(await atVet({ arithmetic: arith({ personHoursWeek: null }) }), lack)
  notConfirmed(await atVet({ arithmetic: arith({ costsYear: { value: -40, source: '' } }) }), lack)
  // Capital is tied up, and neither the agent nor the run gives a rate above zero to charge on it: the missing number
  // is named. A rate of zero or under zero is no rate.
  const noRate = 'a rate above zero to charge on the capital tied up; re-vet it'
  for (const value of [null, 0, -1]) {
    const b = notConfirmed(await atVet({ arithmetic: arith({ hurdleRate: { value, kind: 'treasury bills' } }) }, { billRate: null }), noRate)
    assert.equal(b.reason, `the vet said it passes, but its answers lack ${noRate}`)
  }
  // The rate is what is missing only when it is: with a rate above zero from the agent, or a bill rate from the launch,
  // another number that is missing is arithmetic the script cannot do.
  notConfirmed(await atVet({ arithmetic: arith({ netEdge: { value: null, source: U(10) } }) }, { billRate: null }), lack)
  notConfirmed(await atVet({ arithmetic: arith({ netEdge: { value: null, source: U(10) }, hurdleRate: { value: 0, kind: 'treasury bills' } }) }), lack)
  // A vetter that said "unproven" over the same answers is not said to have passed it.
  const doubt = notConfirmed(await atVet({ passesGates: false, status: 'unproven', reason: 'no result found', arithmetic: arith({ hurdleRate: { value: 0, kind: 'treasury bills' } }) }, { billRate: null }), noRate, { flag: false })
  assert.equal(doubt.reason, `its answers lack ${noRate}`)
  // With nothing tied up, a rate of zero charges nothing, and no rate at all from either side is arithmetic the script
  // cannot do.
  const free = hurdleRate => ({ arithmetic: arith({ capital: 0, capitalAverage: 0, hurdleRate }), loss: { boundedBy: 'nothing is staked', source: '', maxLoss: 0 } })
  assert.equal(passed(await atVet(free({ value: 0, kind: 'treasury bills' }), { billRate: null })).numbers.hurdleYear, 0)
  notConfirmed(await atVet(free({ value: null, kind: 'treasury bills' }), { billRate: null }), lack)
  notConfirmed(await atVet({ arithmetic: arith({ hurdleRate: { value: 4, kind: 'money market' } }) }), 'the kind of hurdle; re-vet it')
  // Fixed costs left out read as none.
  const noFixed = arith({})
  delete noFixed.fixedCostsYear
  assert.equal(passed(await atVet({ arithmetic: noFixed })).numbers.netYear, 1760)
})

test('assumed factors: one is a judgment the halved case must survive, two are a guess, and the edge is never one', async () => {
  // One assumed factor that still clears the hurdle when halved passes, and the result says which it was.
  const c = passed(await atVet({ arithmetic: arith({ cyclesYear: { value: 20, source: 'assumed' } }) }))
  assert.deepEqual(c.numbers.assumed, ['cyclesYear'])
  passed(await atVet({ arithmetic: arith({ sizePerCycle: { value: 3000, source: 'the operator plans this size' } }) }))
  unproven(await atVet({ arithmetic: arith({ cyclesYear: { value: 20, source: 'assumed' }, sizePerCycle: { value: 3000, source: 'assumed' } }) }), '2 factors of the arithmetic are assumed (cyclesYear, sizePerCycle)')
  unproven(await atVet({ arithmetic: arith({ cyclesYear: { value: 20, source: 'assumed' }, sizePerCycle: { value: 3000, source: 'assumed' }, netEdge: { value: 0.03, source: 'assumed' } }) }),
    '3 factors of the arithmetic are assumed (cyclesYear, sizePerCycle, netEdge)')
  // Halved, 900 a year less 40 in costs and a hurdle of 1,000 leaves nothing.
  const thin = arith({ cyclesYear: { value: 20, source: 'assumed' }, capital: 25000, capitalAverage: 25000 })
  unproven(await atVet({ arithmetic: thin }), 'with the assumed factor (cyclesYear) halved, nothing is left over the hurdle')
  // "operator test" on the edge is an assumed edge unless the script accepts a test.
  unproven(await atVet({ arithmetic: arith({ netEdge: { value: 0.03, source: 'operator test' } }) }), 'the edge itself is assumed')
})

test('an excess at or below zero kills only when every factor is linked', async () => {
  const flat = { cyclesYear: { value: 1, source: U(8) }, sizePerCycle: { value: 25000, source: U(9) }, netEdge: { value: 0.03, source: U(10) }, costsYear: { value: 0, source: '' }, capital: 25000, capitalAverage: 25000 }
  killed(await atVet({ arithmetic: arith(flat) }), 'killed: no return', 'with every factor linked, the edge adds -250 dollars a year over a hurdle of 1,000 (4 percent on 25,000 dollars)')
  // The vetter that says "unproven" on those numbers has still reported them.
  killed(await atVet({ arithmetic: arith(flat), passesGates: false, status: 'unproven', reason: 'no payout record' }), 'killed: no return', 'with every factor linked, the edge adds -250 dollars a year')
  // With a factor assumed, the same shortfall is a doubt and not a finding.
  unproven(await atVet({ arithmetic: arith({ ...flat, cyclesYear: { value: 1, source: 'assumed' } }) }), 'with the assumed factor (cyclesYear) halved, nothing is left over the hurdle')
  unproven(await atVet({ arithmetic: arith({ ...flat, netEdge: { value: 0.03, source: 'assumed' } }) }), 'the edge itself is assumed')
  // The vetter's own "no return" on linked numbers that add something is neither: at this floor it is not for this run.
  notForRun(await atVet({ arithmetic: arith({ ...flat, netEdge: { value: 0.05, source: U(10) } }), passesGates: false, status: 'killed: no return' }), ['floor'], 'excess 21 dollars a month on 25,000 dollars of capital')
})

// =====================================================================================================
// Tax.
// =====================================================================================================

test('an open tax treatment holds a strategy whose worst case leaves nothing over the hurdle', async () => {
  const TAX = q => `held until a tax professional answers: ${q}; re-vet it with the position you will file under`
  const open = over => ({ tax: { treatment: 'open', worstNetYear: 100, question: 'Is the payout a wager?', ...over } })
  held(await atVet(open()), TAX('Is the payout a wager?'), { whole: true })
  // "not found", and a treatment that is no listed value, hold as "open" does.
  held(await atVet(open({ treatment: 'not found' })), TAX('Is the payout a wager?'), { whole: true })
  held(await atVet(open({ treatment: 'unclear' })), TAX('Is the payout a wager?'), { whole: true })
  held(await atVet(open({ question: '' })), TAX('how this income is taxed'), { whole: true })
  // The worst case is measured against the hurdle (164.40 dollars a year here): at it holds, a dollar over passes.
  held(await atVet(open({ worstNetYear: 164.4 })), TAX('Is the payout a wager?'), { whole: true })
  passed(await atVet(open({ worstNetYear: 165.4 })))
  // A settled treatment holds nothing, whatever figure came with it, when the page that settles it is linked.
  passed(await atVet({ tax: { treatment: 'settled', likely: `a capital gain (${U(12)})`, worstNetYear: -5000, question: '' } }))
  // "settled" with no page linked reads as "not found": the worst case holds it, and with no worst case either the
  // answer is missing.
  held(await atVet({ tax: { treatment: 'settled', worstNetYear: -5000, question: 'Is the payout a wager?' } }), TAX('Is the payout a wager?'), { whole: true })
  held(await atVet({ tax: { treatment: 'settled', likely: 'a capital gain', worstNetYear: -5000, question: '' } }), TAX('how this income is taxed'), { whole: true })
  notConfirmed(await atVet({ tax: { treatment: 'settled', worstNetYear: null, question: '' } }), 'a linked page for the "settled" tax treatment, or the worst-case tax figure; re-vet it')
  notConfirmed(await atVet({ tax: null }), 'the tax treatment; re-vet it')
  notConfirmed(await atVet(open({ treatment: 'not found', worstNetYear: null })), 'the worst-case tax figure; re-vet it')
})

test('the tax hold waits behind every other doubt, and beside another hold it is not the reason given', async () => {
  const open = { tax: { treatment: 'open', worstNetYear: -1764, question: 'Is the payout a wager?' } }
  // Under the floor it is not for this run, with no hold beside it.
  const b = notForRun(await atVet(open, { floorMonthly: 200 }), ['floor'], 'excess 133 dollars a month', { inputs: [200, 25000, 3] })
  assert.doesNotMatch(b.reason, /also held|tax professional/)
  // Unproven first: a test may change the numbers the tax question is asked about.
  unproven(await atVet({ ...open, evidence: [answers().evidence[0]] }), '1 first-hand evidence source that still holds')
  // With an open terms question beside it, the person is sent to settle that.
  const h = held(await atVet({ ...open, ...venue('the act', { terms: 'not opened' }) }), 'the terms on the act at Broker were not opened')
  assert.doesNotMatch(h.reason, /tax professional/)
  // A kill outranks it.
  killed(await atVet({ ...open, loss: { boundedBy: 'a plan to react', source: '', maxLoss: 9000 } }), 'killed: unbounded loss', 'the loss is bounded by "a plan to react"')
})

test('the tax hold does not wait for every factor to be linked: an assumed factor skips it only where it is a doubt', async () => {
  const open = { tax: { treatment: 'open', worstNetYear: -1764, question: 'Is the payout a wager?' } }
  const TAX = { whole: true }
  const hold = 'held until a tax professional answers: Is the payout a wager?; re-vet it with the position you will file under'
  const assumed = { value: 20, source: 'assumed' }
  // One assumed factor that survives being halved is a judgment, not a doubt: the open treatment holds, whichever
  // factor it is.
  assert.equal(held(await atVet({ ...open, arithmetic: arith({ cyclesYear: assumed }) }), hold, TAX).reason, hold)
  assert.equal(held(await atVet({ ...open, arithmetic: arith({ sizePerCycle: { value: 3000, source: 'assumed' } }) }), hold, TAX).reason, hold)
  // A "no return" named over those answers rests on the open treatment, and is the hold too.
  assert.equal(held(await atVet({ ...open, arithmetic: arith({ cyclesYear: assumed }), passesGates: false, status: 'killed: no return' }), hold, TAX).reason, hold)
  // Where the assumed factor is a doubt, the doubt comes first, as every other doubt does: the halved case leaves
  // nothing, two factors are assumed, or the edge is the assumed one.
  unproven(await atVet({ ...open, arithmetic: arith({ cyclesYear: assumed, capital: 25000, capitalAverage: 25000 }) }), 'with the assumed factor (cyclesYear) halved, nothing is left over the hurdle')
  unproven(await atVet({ ...open, arithmetic: arith({ cyclesYear: assumed, sizePerCycle: { value: 3000, source: 'assumed' } }) }), '2 factors of the arithmetic are assumed (cyclesYear, sizePerCycle)')
  unproven(await atVet({ ...open, arithmetic: arith({ netEdge: { value: 0.03, source: 'assumed' } }) }), 'the edge itself is assumed')
  // After the red team, a factor whose page a source check found does not hold is an assumed factor: the finalizer's
  // open treatment still holds.
  const FINAL = { final: 'survives with caveats', whole: true }
  assert.equal(held(await atFinal(open, { red: checks([8, 'does not hold']) }), hold, FINAL).reason, hold)
  assert.equal(held(await atFinal({ ...open, arithmetic: arith({ cyclesYear: assumed }) }), hold, FINAL).reason, hold)
})

test('a tax position the operator states lifts the hold, and the verdict says the return rests on it', async () => {
  const open = { tax: { treatment: 'open', worstNetYear: -1764, question: 'Is the payout a wager?' } }
  const caveat = 'the return rests on the tax position the operator stated ("ordinary income, on the advice of an enrolled agent")'
  // On the person's own strategy, a re-vet or not.
  for (const [args, x] of [[revet({ taxPosition: 'ordinary income, on the advice of an enrolled agent' }), REVET], [mine({ taxPosition: 'ordinary income, on the advice of an enrolled agent' }), {}]]) {
    const c = passed(await atVet(open, args), x)
    assert.equal(c.verdict, `Passed with caveats: ${caveat}`)
  }
  // The finalizer's own caveats follow the script's.
  const own = passed(await atVet(open, mine({ taxPosition: 'ordinary income, on the advice of an enrolled agent' }), { fin: { brief: '# Alpha: final\n**Verdict:** Passed vetting: two checks are open under Before any code' } }))
  assert.equal(own.verdict, `Passed with caveats: ${caveat}; two checks are open under Before any code`)
  // A blank position is no position.
  held(await atVet(open, mine({ taxPosition: '   ' })), 'held until a tax professional answers: Is the payout a wager?; re-vet it with the position you will file under', { whole: true })
  // Where the treatment is settled the position changes nothing, and nothing is said about it.
  const settled = passed(await atVet({}, mine({ taxPosition: 'ordinary income' }), { fin: { brief: '# Alpha: final\n**Verdict:** Passed vetting' } }))
  assert.equal(settled.verdict, 'Passed vetting')
  // The position lifts the tax hold and nothing else.
  held(await atVet({ ...open, ...venue('the act', { terms: 'not opened' }) }, mine({ taxPosition: 'ordinary income' })), 'the terms on the act at Broker were not opened')
})

// =====================================================================================================
// The operator's own test.
// =====================================================================================================

test('an operator test is accepted only on a re-vet, after costs, out of sample, with its counts', async () => {
  const a = arith({ netEdge: { value: 0.02, source: 'operator test' }, sizePerCycle: { value: 5000, source: U(9) }, capital: 10000, capitalAverage: 10000 })
  const x = { arithmetic: a, loss: { boundedBy: 'cash account', source: U(4), maxLoss: 10000 }, evidence: [answers().evidence[0], { url: '', kind: 'operator test', shows: 'sixty days' }] }
  for (const kind of ['replay', 'paper', 'live']) {
    const c = passed(await atVet(x, revet({ testResult: { ...TEST, kind, cycles: 31, days: 45 } })), REVET)
    assert.match(c.verdict, RESTS_ON_TEST(kind, 31, 45))
    assert.deepEqual(c.numbers.assumed, [], 'a tested edge is not an assumed one')
  }
  const refused = '1 first-hand evidence source that still holds; a pass needs two; no source shows money actually paid or an after-cost, out-of-sample result; the edge itself is assumed'
  for (const bad of [{ afterCosts: false }, { outOfSample: false }, { afterCosts: 'yes' }, { cycles: 0 }, { days: 0 }, { cycles: null }, { days: null }, { netEdge: null }, { netEdge: '0.02' }]) {
    unproven(await atVet(x, revet({ testResult: { ...TEST, ...bad } })), refused, REVET)
  }
  unproven(await atVet(x, revet({})), refused, REVET) // a re-vet with no test
  unproven(await atVet(x, mine({ testResult: TEST })), refused) // a test on a strategy that is not a re-vet
})

test('the edge of an accepted test is the measured one, and a linked edge is left as the agent gave it', async () => {
  const x = edge => ({ arithmetic: arith({ netEdge: edge, sizePerCycle: { value: 5000, source: U(9) }, capital: 10000, capitalAverage: 10000 }), loss: { boundedBy: 'cash account', source: U(4), maxLoss: 10000 } })
  // The agent wrote 0.09 beside "operator test"; the test measured 0.02, and that is what is costed.
  const c = passed(await atVet(x({ value: 0.09, source: 'operator test' }), revet({ testResult: TEST })), REVET)
  assert.deepEqual([c.numbers.netYear, c.numbers.hurdleYear], [1960, 400])
  assert.match(c.verdict, RESTS_ON_TEST('live', 40, 60))
  // A measured edge under the floor is set aside for this run, not passed and not killed.
  notForRun(await atVet(x({ value: 0.09, source: 'operator test' }), revet({ testResult: { ...TEST, netEdge: 0.009 } })), ['floor'], 'excess 38 dollars a month on 10,000 dollars of capital', REVET)
  // A linked edge is the agent's to give, test or no test, and the verdict then rests on no test.
  const linked = passed(await atVet(x({ value: 0.03, source: U(10) }), revet({ testResult: TEST }), { fin: { brief: '# Alpha: final\n**Verdict:** Passed vetting' } }), REVET)
  assert.equal(linked.numbers.netYear, 2960)
  assert.equal(linked.verdict, 'Passed vetting')
})

// =====================================================================================================
// Publishing: the Repository line, and what the script adds to a verdict.
// =====================================================================================================

test('the code can be published afterwards only when every publishing answer allows it, and the brief says which one does not', async () => {
  const repository = c => [c.canPublish, field(c.brief, 'Repository')]
  // Allowed: Copy-safe 3 or more, publishing costs nothing by the finalizer and by the red team, and terms that were read.
  for (const pub of [{ terms: 'not used' }, { terms: 'silent', termsUrl: U(22) }, { terms: 'allows', termsUrl: U(22), clause: Q }]) {
    const c = passed(await atVet(venue('publishing', pub)))
    assert.equal(c.canPublish, true, pub.terms)
    assert.ok(field(c.brief, 'Repository').startsWith(PUBLISHABLE), field(c.brief, 'Repository'))
  }
  // Each of the four reasons, as the script writes it.
  assert.deepEqual(repository(passed(await atVet({ scores: scores({ copySafe: 2 }) }))), [false, PRIVATE + WHY_COPIES(2)])
  for (const costs of ['part of the edge', 'the edge']) {
    assert.deepEqual(repository(passed(await atVet({ publishingCosts: costs }))), [false, PRIVATE + WHY_COSTS(costs)])
    assert.deepEqual(repository(passed(await atVet({}, {}, { red: { publishingCosts: costs } }))), [false, PRIVATE + WHY_RED(costs)])
  }
  for (const pub of [{ terms: 'forbids', termsUrl: U(22), clause: Q }, { terms: 'needs a grant' }, { terms: 'not opened' }, { terms: 'allows', termsUrl: U(22), clause: 'they allow it' }, { terms: 'silent', termsUrl: '' }]) {
    assert.deepEqual(repository(passed(await atVet(venue('publishing', pub)))), [false, PRIVATE + WHY_TERMS], pub.terms)
  }
  // A value that is no listed cost reads as the whole edge, from the finalizer or from the red team.
  assert.deepEqual(repository(passed(await atVet({ publishingCosts: 'a little' }))), [false, PRIVATE + WHY_COSTS('the edge')])
  assert.deepEqual(repository(passed(await atVet({}, {}, { red: { publishingCosts: 'unknown' } }))), [false, PRIVATE + WHY_RED('the edge')])
  // One publishing entry that forbids outweighs another that allows.
  const two = [...answers().venues, { name: 'Data vendor', kind: 'publishing', use: 'code that calls its interface', signsIn: true, termsUrl: U(22), terms: 'forbids', clause: Q }]
  assert.deepEqual(repository(passed(await atVet({ venues: two }))), [false, PRIVATE + WHY_TERMS])
  // The first reason that applies is the one given.
  const every = { scores: scores({ copySafe: 2 }), publishingCosts: 'the edge', ...venue('publishing', { terms: 'forbids', termsUrl: U(22), clause: Q }) }
  assert.deepEqual(repository(passed(await atVet(every, {}, { red: { publishingCosts: 'the edge' } }))), [false, PRIVATE + WHY_COPIES(2)])
  assert.deepEqual(repository(passed(await atVet({ ...every, scores: scores() }, {}, { red: { publishingCosts: 'the edge' } }))), [false, PRIVATE + WHY_COSTS('the edge')])
  assert.deepEqual(repository(passed(await atVet({ ...every, scores: scores(), publishingCosts: 'nothing' }, {}, { red: { publishingCosts: 'the edge' } }))), [false, PRIVATE + WHY_RED('the edge')])
})

test('the script only moves a Repository line toward private, and keeps the agent\'s reason where the two agree', async () => {
  const brief = repository => `# Alpha: final\n**Venue:** a broker · **Edge:** odd lots\n**Exposure:** the broker's records · **Tax:** settled · **Repository:** ${repository}\n**Verdict:** Passed vetting\n**Open source:** Yes, MIT · **Copy rule:** Open core\n\n## What the build must keep\n- **Red team:** survived`
  const line = async (repository, over = {}, more = {}) => {
    const c = passed(await atVet(over, {}, { ...more, fin: { brief: brief(repository) } }))
    // Whatever the finalizer wrote, the build is private.
    assert.equal(field(c.brief, 'Open source'), 'No: private repository (see Repository)')
    assert.equal(field(c.brief, 'Copy rule'), 'Private source (a private strategy; see Repository)')
    assert.equal(field(c.brief, 'Tax'), 'settled', 'the fields beside it stand')
    assert.equal(field(c.brief, 'Verdict'), over.scores ? 'Passed with caveats: decay risk high' : 'Passed vetting')
    return [c.canPublish, field(c.brief, 'Repository')]
  }
  const publish = 'Private while it is built; the code can be published afterwards: the cap is per person; take the account numbers out first'
  const keep = 'Private (recommended): the fill log shows the size of every position'
  // The answers allow publishing: the agent's publishable line stands, and so does its private one.
  assert.deepEqual(await line(publish), [true, publish])
  assert.deepEqual(await line(keep), [true, keep])
  // The answers do not: a publishable line is replaced with the script's reason, and a private one keeps its own.
  assert.deepEqual(await line(publish, { scores: scores({ copySafe: 2 }) }), [false, PRIVATE + WHY_COPIES(2)])
  assert.deepEqual(await line(keep, { scores: scores({ copySafe: 2 }) }), [false, keep])
  assert.deepEqual(await line(publish, {}, { red: { publishingCosts: 'the edge' } }), [false, PRIVATE + WHY_RED('the edge')])
  // A line in neither form says nothing the script can keep.
  assert.deepEqual(await line('Public on the code host under a permissive license', { publishingCosts: 'part of the edge' }), [false, PRIVATE + WHY_COSTS('part of the edge')])
  const open = await line('Public on the code host under a permissive license')
  assert.equal(open[0], true)
  assert.ok(open[1].startsWith(PUBLISHABLE), open[1])
})

test('every brief the result returns carries the private fields and the research line, with what could be published', async () => {
  // Chosen and runner-up: two strategies pass, one is asked for.
  const two = await runPipeline(baseArgs({ maxRounds: 1, billRate: 4 }), {
    scan: scanOnly(FAMILY, [candidate('Alpha', { promise: 9 }), candidate('Beta', { promise: 8 })]),
    vet: name => vet(name, name === 'Beta' ? { scores: scores({ copySafe: 2 }) } : { scores: scores({ evidence: 5 }) }),
    'red team': () => red(),
    finalize: name => fin(name, name === 'Beta' ? { scores: scores({ copySafe: 2 }) } : { scores: scores({ evidence: 5 }) }),
  })
  const [chosen] = two.result.chosen
  const [second] = two.result.runnersUp
  assert.deepEqual([returned(chosen).name, chosen.canPublish, returned(second).name, second.canPublish], ['Alpha', true, 'Beta', false])
  assert.equal(field(second.brief, 'Repository'), PRIVATE + WHY_COPIES(2))
  assert.match(second.verdict, /^Passed with caveats, as the runner-up \([^)]*\): decay risk high$/)
  for (const e of [chosen, second]) assert.deepEqual(Object.keys(e.numbers), ['netYear', 'hurdleYear', 'hurdlePct', 'excessMonth', 'scaledYear', 'capital', 'assumed'])
  assert.equal(rowFor(two.result, 'Beta').status, 'runner-up')
  assert.match(rowFor(two.result, 'Beta').note, /^passed vetting and the red team \(survives with caveats\); not chosen; \[brief\]\(2026-01-02-beta\.md\)$/)

  // Best remaining, unproven, and not for this run: three strategies that did not pass, each for its own reason.
  const three = await runPipeline(baseArgs({ maxRounds: 1, billRate: 4, maxFinalists: 3 }), {
    scan: scanOnly(FAMILY, [candidate('Alpha', { promise: 9 }), candidate('Beta', { promise: 8 }), candidate('Gamma', { promise: 7 })]),
    vet: name => vet(name, {
      Alpha: { arithmetic: arith({ netEdge: { value: 0.03, source: 'assumed' } }), publishingCosts: 'part of the edge' },
      Beta: { arithmetic: arith({ capital: 40000 }) },
      Gamma: { hardLine: 'seller', hardLineWhy: 'it sells the signals', ...venue('publishing', { terms: 'forbids', termsUrl: U(22), clause: Q }) },
    }[name]),
  })
  const { result } = three
  assert.deepEqual(result.chosen, [])
  assert.deepEqual([result.unproven.map(e => e.name), result.notForRun.map(e => e.name), result.bestRemaining.name], [['Alpha'], ['Beta'], 'Beta'])
  assert.deepEqual([returned(result.unproven[0]).canPublish, field(result.unproven[0].brief, 'Repository')], [false, PRIVATE + WHY_COSTS('part of the edge')])
  assert.equal(returned(result.notForRun[0]).canPublish, true)
  assert.ok(field(result.notForRun[0].brief, 'Repository').startsWith(PUBLISHABLE))
  assert.equal(returned(result.bestRemaining).brief, result.notForRun[0].brief)
  // The strategy that is only returned in a list links its brief from its row; the best remaining says that it is one.
  assert.ok(rowFor(result, 'Alpha').note.endsWith('; [brief](2026-01-02-alpha.md)'), rowFor(result, 'Alpha').note)
  assert.ok(rowFor(result, 'Beta').note.endsWith('; presented as best remaining, [brief](2026-01-02-beta.md)'), rowFor(result, 'Beta').note)
  assert.equal(rowFor(result, 'Gamma').status, 'killed: hard line')

  // A killed strategy that is the best remaining: its brief is private too, for the reason its answers give.
  const dead = killed(await atVet({ hardLine: 'seller', hardLineWhy: 'it sells the signals', ...venue('publishing', { terms: 'forbids', termsUrl: U(22), clause: Q }) }), 'killed: hard line', 'seller: it sells the signals')
  assert.deepEqual([dead.canPublish, field(dead.brief, 'Repository')], [false, PRIVATE + WHY_TERMS])
})

test('a Copy-safe score under 3 opens a passing verdict with "decay risk high", once', async () => {
  const low = { scores: scores({ copySafe: 2 }) }
  const verdict = async written => passed(await atVet(low, {}, { fin: { brief: `# Alpha: final\n**Verdict:** ${written}\n- **Red team:** survived` } })).verdict
  assert.equal(await verdict('Passed vetting'), 'Passed with caveats: decay risk high')
  assert.equal(await verdict('Passed with caveats: one check is open under Before any code'), 'Passed with caveats: decay risk high; one check is open under Before any code')
  // The finalizer said it already: the script does not say it twice.
  assert.equal(await verdict('Passed with caveats: decay risk high: ten copies would halve the fills'), 'Passed with caveats: decay risk high: ten copies would halve the fills')
  // At 3 the script adds nothing, and a clean pass keeps the finalizer's opening.
  const clean = passed(await atVet({}, {}, { fin: { brief: '# Alpha: final\n**Verdict:** Passed vetting\n- **Red team:** survived' } }))
  assert.equal(clean.verdict, 'Passed vetting')
})

// =====================================================================================================
// Precedence: kill > not for this run > held > not confirmed > unproven > no gate named > pass.
// =====================================================================================================

test('the classes of a verdict are ranked, and a strategy set aside for this run says what else is open', async () => {
  const overLimit = { arithmetic: arith({ capital: 40000 }) }
  const figures = 'excess 133 dollars a month on 40,000 dollars of capital, 0.1 person-hours a week'
  const openTerms = venue('the act', { terms: 'not opened' })
  const assumedEdge = { arithmetic: arith({ netEdge: { value: 0.03, source: 'assumed' } }) }
  const thin = { evidence: [answers().evidence[0]] }
  const hold = `${HELD}the terms on the act at Broker were not opened`

  // A kill outranks a miss on the run's inputs.
  killed(await atVet({ ...overLimit, ...venue('the act', { terms: 'forbids' }) }), 'killed: not permitted', `Broker forbids the act: ${Q} (${U(1)})`)
  killed(await atVet({ ...overLimit, loss: { boundedBy: 'a plan to react', source: '', maxLoss: 9000 } }), 'killed: unbounded loss', 'the loss is bounded by "a plan to react"')
  // Not for this run outranks a hold, and says the hold is there.
  notForRun(await atVet({ ...overLimit, ...openTerms }), ['capital'], `${figures}; also held: ${hold}`)
  // It outranks unproven, and says that too.
  notForRun(await atVet({ ...overLimit, ...thin }), ['capital'], `${figures}; also unproven: 1 first-hand evidence source that still holds; a pass needs two; no source shows money actually paid or an after-cost, out-of-sample result`)
  // With both, the hold is the one named: it is the one a person has to settle first.
  const both = notForRun(await atVet({ ...overLimit, ...openTerms, ...thin }), ['capital'], `${figures}; also held: ${hold}`)
  assert.doesNotMatch(both.reason, /also unproven/)
  // A missing answer is not said after it: a re-vet finds that on its own.
  const lacking = notForRun(await atVet({ ...overLimit, acts: [] }), ['capital'], figures)
  assert.equal(lacking.reason, NOT_FOR_RUN(['capital']) + figures)

  // A hold outranks a missing answer and a doubt.
  held(await atVet({ ...openTerms, nameAppears: [] }), 'the terms on the act at Broker were not opened')
  held(await atVet({ ...openTerms, ...assumedEdge }), 'the terms on the act at Broker were not opened')
  // A missing answer outranks a doubt.
  notConfirmed(await atVet({ nameAppears: [], ...thin }), "the list of places the operator's name appears; re-vet it")
  // A doubt outranks a gate nobody grounded.
  unproven(await atVet({ ...thin, scores: scores({ handsOff: 1 }) }), '1 first-hand evidence source that still holds')
  // And a gate nobody grounded is still not a pass.
  noGate(await atVet({ scores: scores({ handsOff: 1 }) }), 'Hands-off 1/5 is under the gate of 3, but no linked page shows it; re-vet it')
})

test('among kills the order is the lists, the agent\'s own grounded kill, the design, then the scorecard', async () => {
  const forbids = venue('the act', { terms: 'forbids' })
  const plan = { loss: { boundedBy: 'a plan to react', source: '', maxLoss: 9000 } }
  const named = { nameAppears: [{ where: 'the winners page', shows: 'legal name', readableBy: 'anyone', when: 'on a win' }] }
  const noReturn = { arithmetic: arith({ cyclesYear: { value: 1, source: U(8) }, sizePerCycle: { value: 25000, source: U(9) }, costsYear: { value: 0, source: '' }, capital: 25000, capitalAverage: 25000 }) }
  // The lists first: an illegal act before forbidding terms, and both before anything else.
  killed(await atVet({ ...forbids, ...plan, acts: [{ act: 'x', exposure: 'breaks a named rule', rule: U(30) }] }), 'killed: illegal', `operator liability: x: ${U(30)}`)
  killed(await atVet({ ...forbids, ...plan, ...named, passesGates: false, status: 'killed: tarpit', disproof: page() }), 'killed: not permitted', `Broker forbids the act: ${Q} (${U(1)})`)
  // Then the agent's own kill, when a page grounds it.
  killed(await atVet({ ...plan, ...named, passesGates: false, status: 'killed: tarpit', reason: 'a known trap', disproof: page() }), 'killed: tarpit', cited('a known trap'))
  // Then the design: the loss bound, the public name, the return, in that order.
  killed(await atVet({ ...plan, ...named, ...noReturn }), 'killed: unbounded loss', 'the loss is bounded by "a plan to react"')
  killed(await atVet({ ...named, ...noReturn }), 'killed: not private', 'the legal name is readable by anyone: the winners page')
  killed(await atVet({ ...noReturn, scores: scores({ feasibility: 2 }), disproof: page() }), 'killed: no return', 'with every factor linked, the edge adds -250 dollars a year')
  // The scorecard last, a hard gate before a soft one.
  killed(await atVet({ scores: scores({ persistence: 2, feasibility: 2, handsOff: 2 }), disproof: page() }), 'killed: manual work', cited('Hands-off 2/5 is under the gate of 3'))
  killed(await atVet({ scores: scores({ persistence: 2, evidence: 2 }), disproof: page() }), 'killed: no edge', cited('Evidence 2/5 is under the gate of 3'))
})

test('best remaining goes to what a run with better inputs could take, then a re-vet, then a test, then a person, and last to a kill', async () => {
  const outcomes = {
    Sized: { arithmetic: arith({ capital: 40000 }) }, // not for this run
    Lacking: { acts: [] }, // not confirmed
    Doubted: { arithmetic: arith({ netEdge: { value: 0.03, source: 'assumed' } }) }, // unproven
    Waiting: venue('the act', { terms: 'not opened' }), // held
    Dead: { hardLine: 'seller', hardLineWhy: 'it sells the signals' }, // killed
  }
  const names = Object.keys(outcomes)
  for (let i = 0; i < names.length; i++) {
    const left = names.slice(i)
    // The screen ranked them the other way round, and their scores are the same: the class of the verdict decides.
    const { result } = await runPipeline(baseArgs({ maxRounds: 1, billRate: 4, maxFinalists: 5, searchBudget: 1000 }), {
      scan: scanOnly(FAMILY, left.slice().reverse().map((name, k) => candidate(name, { promise: 9 - k }))),
      vet: name => vet(name, outcomes[name]),
    })
    assert.equal(result.bestRemaining.name, left[0], `of ${left.join(', ')}`)
    assert.equal(returned(result.bestRemaining).status, left[0] === 'Dead' ? 'killed: hard line' : 'runner-up')
  }
})

// =====================================================================================================
// The same rules after the red team.
// =====================================================================================================

const FINAL = { final: 'survives with caveats' }

test('a finalizer\'s answers are judged as a vetter\'s are, and the row says which red-team verdict it followed', async () => {
  // Kills: the lists, the design, and the scorecard on a linked page.
  const k = killed(await atFinal(venue('the act', { terms: 'forbids' })), 'killed: not permitted', `Broker forbids the act: ${Q} (${U(1)})`, FINAL)
  assert.equal(k.verdict, `Killed: not permitted (best remaining candidate; nothing passed). Broker forbids the act: ${Q} (${U(1)})`)
  assert.equal(k.redTeam, 'survives with caveats')
  killed(await atFinal({ loss: { boundedBy: 'a plan to react', source: '', maxLoss: 9000 } }), 'killed: unbounded loss', 'the loss is bounded by "a plan to react"', FINAL)
  killed(await atFinal({ nameAppears: [{ where: 'winners list', shows: 'legal name', readableBy: 'anyone', when: 'on a win' }] }), 'killed: not private', 'the legal name is readable by anyone: winners list', FINAL)
  killed(await atFinal({ scores: scores({ handsOff: 2 }), disproof: page() }), 'killed: manual work', cited('Hands-off 2/5 is under the gate of 3'), FINAL)
  killed(await atFinal({ survives: false, status: 'killed: crowded', reason: 'the discount closed when two funds began tendering', disproof: page() }, { red: { verdict: 'already competed away' } }),
    'killed: crowded', cited('the discount closed when two funds began tendering'), { final: 'already competed away' })
  // Holds and doubts.
  held(await atFinal(venue('the act', { terms: 'needs a grant' })), 'the act at Broker needs a written grant', FINAL)
  held(await atFinal({ survives: false, status: 'held', reason: 'held: waiting on the written grant from the venue' }), 'held: waiting on the written grant from the venue', { ...FINAL, whole: true })
  unproven(await atFinal({ arithmetic: arith({ netEdge: { value: 0.03, source: 'assumed' } }) }), 'the edge itself is assumed', FINAL)
  unproven(await atFinal({ scores: scores({ evidence: 2 }) }), 'Evidence 2/5 is under the gate of 3, with no page that shows it fails', FINAL)
  unproven(await atFinal({ survives: false, status: 'unproven', reason: 'the red team found the record is a backtest' }), 'the red team found the record is a backtest', FINAL)
  // The run's inputs, with the finished brief returned for a run with better ones.
  const n = notForRun(await atFinal({ arithmetic: arith({ capital: 40000 }) }), ['capital'], 'excess 133 dollars a month on 40,000 dollars of capital, 0.1 person-hours a week', FINAL)
  assert.match(n.brief, /^# Alpha: final/)
  assert.equal(n.redTeam, 'survives with caveats')
  // The red team showed a smaller edge, and the finalizer called that "no return": under this run's floor, not dead.
  notForRun(await atFinal({ survives: false, status: 'killed: no return', arithmetic: arith({ netEdge: { value: 0.012, source: U(10) } }), disproof: page() }), ['floor'],
    'excess 43 dollars a month on 9,000 dollars of capital, 0.1 person-hours a week', FINAL)
  notForRun(await atFinal({ survives: false, status: 'not for this run', reason: 'budget: the data feed costs more than the operator stated' }), ['budget'], 'budget: the data feed costs more than the operator stated', FINAL)
  // The funnel counts a strategy judged after the red team as one that cleared vetting and was red-teamed.
  const r = await atFinal({ arithmetic: arith({ capital: 40000 }) })
  assert.deepEqual([r.result.funnel.vetted, r.result.funnel.clearedVetting, r.result.funnel.redTeamed, r.result.funnel.passed], [1, 1, 1, 0])
})

test('a final verdict that cannot be confirmed is a runner-up to vet again, and never "killed: red team"', async () => {
  // A pass whose answers lack something.
  const b = notConfirmed(await atFinal({ acts: [] }), 'the list of acts and who is liable for each; re-vet it); re-vet it before building', FINAL)
  assert.equal(b.reason, "passed vetting, but the finalizer's verdict was not confirmed (the finalizer said it survives, but its answers lack the list of acts and who is liable for each; re-vet it); re-vet it before building")
  assert.equal(b.verdict, `Not confirmed: ${b.reason}`)
  notConfirmed(await atFinal({ arithmetic: null }), 'finite arithmetic; re-vet it); re-vet it before building', FINAL)
  // Capital tied up and no rate above zero to charge on it, from the finalizer or the launch.
  notConfirmed(await atFinal({ arithmetic: arith({ hurdleRate: { value: 0, kind: 'treasury bills' } }) }, { args: { billRate: null } }), 'a rate above zero to charge on the capital tied up; re-vet it); re-vet it before building', FINAL)
  // A finalizer that said "unproven" and left an answer out is not said to have let the strategy survive.
  const u = notConfirmed(await atFinal({ survives: false, status: 'unproven', reason: 'no result found', nameAppears: [] }), "the list of places the operator's name appears; re-vet it); re-vet it before building", { ...FINAL, flag: false })
  assert.equal(u.reason, "passed vetting, but the finalizer's verdict was not confirmed (its answers lack the list of places the operator's name appears; re-vet it); re-vet it before building")
  assert.equal(u.verdict, `Not confirmed: ${u.reason}`)
  notConfirmed(await atFinal({ hardLine: 'not checked' }), 'the hard-line check; re-vet it); re-vet it before building', FINAL)
  // A finalizer that says it does not survive and names nothing, or names a kill no page grounds.
  noGate(await atFinal({ survives: false, status: 'selected' }), `${NO_GATE}); re-vet it before building`, FINAL)
  noGate(await atFinal({ survives: false, status: 'killed: red team', reason: 'the red team is right' }), `${unlinked('killed: red team')}); re-vet it before building`, FINAL)
  noGate(await atFinal({ survives: false, status: 'killed: red team', disproof: BASE_RATE }), `${unlinked('killed: red team')}); re-vet it before building`, FINAL)
  noGate(await atFinal({ survives: false, status: 'killed: infeasible' }), `${unlinked('killed: infeasible')}); re-vet it before building`, FINAL)
  noGate(await atFinal({ status: 'looks fine' }), 'the finalizer said it survives, but its status is "looks fine"); re-vet it before building', FINAL)
  noGate(await atFinal({ scores: scores({ privacy: 2 }) }), 'Privacy 2/5 is under the gate of 3, but no linked page shows it; re-vet it); re-vet it before building', FINAL)
  // A finalizer's ungrounded kill for want of evidence is a doubt, as a vetter's is.
  unproven(await atFinal({ survives: false, status: 'killed: no edge', reason: 'the red team found no payout' }), unshown('killed: no edge'), FINAL)
  // The red team said it dies and the finalizer agreed, with nothing linked: still nothing permanent.
  for (const verdict of ['edge does not hold', 'needs manual work', 'breaks a hard line', 'illegal']) {
    const r = await atFinal({ survives: false, status: 'killed: red team', reason: 'the red team is right' }, { red: { verdict } })
    noGate(r, `${unlinked('killed: red team')}); re-vet it before building`, { final: verdict })
    assert.ok(!r.result.ledgerRows.some(x => x.status.startsWith('killed')), 'no kill is recorded')
  }
})

test('a re-vet whose verdict cannot be confirmed records nothing, so the earlier rows still stand', async () => {
  const WHY = "passed vetting, but the finalizer's verdict was not confirmed (the finalizer said it survives, but its answers lack the list of acts and who is liable for each; re-vet it); re-vet it before building"
  const after = await atFinal({ acts: [] }, { args: revet({}) })
  assert.deepEqual(after.result.unfinished, [{ name: 'Alpha', why: WHY }])
  assert.deepEqual([after.result.ledgerRows, after.result.chosen, after.result.bestRemaining], [[], [], null])
  const inVetting = await atVet({ acts: [] }, revet({}))
  assert.deepEqual(inVetting.result.unfinished, [{ name: 'Alpha', why: 'the vet said it passes, but its answers lack the list of acts and who is liable for each; re-vet it' }])
  assert.deepEqual([inVetting.result.ledgerRows, inVetting.result.bestRemaining], [[], null])
  // A verdict the judge did reach on a re-vet is recorded under the name the ledger has, with the date of the re-vet.
  const k = await atVet({ loss: { boundedBy: 'a plan to react', source: '', maxLoss: 9000 } }, revet({}))
  killed(k, 'killed: unbounded loss', 'the loss is bounded by "a plan to react"', REVET)
  assert.ok(k.row.strategy.startsWith('Alpha (re-vet 2026-01-02): '), k.row.strategy)
  assert.deepEqual(k.result.unfinished, [])
})

test('whatever class decides after the red team, "killed: red team" is recorded only when the judge returns it', async () => {
  const cases = [
    [{ survives: false, status: 'not for this run', arithmetic: arith({ capital: 40000 }) }, 'runner-up'],
    [{ survives: false, status: 'held', reason: 'the venue has not answered' }, 'runner-up'],
    [{ survives: false, status: 'needs a grant' }, 'runner-up'],
    [{ survives: false, status: 'unproven' }, 'runner-up'],
    [{ survives: false, status: 'selected' }, 'runner-up'],
    [{ survives: false, status: 'killed: red team' }, 'runner-up'],
    [{ survives: true, status: 'killed: red team' }, 'runner-up'],
    [{ survives: true, status: 'selected', tax: { treatment: 'open', worstNetYear: -10, question: 'Is it a wager?' } }, 'runner-up'],
    [{ survives: true, status: 'selected', nameAppears: [] }, 'runner-up'],
    [{ survives: false, status: 'repeat' }, 'runner-up'],
    // The answers say it survives under a Verdict line that says it failed: neither a pass nor a kill.
    [{ survives: true, status: 'selected', brief: '# Alpha: final\n**Verdict:** Killed: no return\n- **Red team:** 8 searches' }, 'runner-up'],
    [{ survives: false, status: 'killed: manual work', disproof: page() }, 'killed: manual work'],
    [{ survives: false, status: 'killed: red team', reason: 'the fee schedule removes the rebate', disproof: page('a clause, rule, or fee that removes it') }, 'killed: red team'],
  ]
  for (const verdict of ['survives', 'edge does not hold']) {
    for (const [over, status] of cases) {
      const r = await atFinal(over, { red: { verdict } })
      assert.equal(r.row.status, status, `${JSON.stringify(over)} after "${verdict}": ${r.row.note}`)
      assert.deepEqual(r.result.chosen, [])
      assert.doesNotMatch(r.result.bestRemaining.verdict, /^Passed/i)
      assert.equal(r.result.ledgerRows.filter(x => x.status === 'killed: red team').length, status === 'killed: red team' ? 1 : 0)
    }
  }
  // The grounded one, in full: the kill the finalizer named, in its words, after the red team's verdict.
  killed(await atFinal({ survives: false, status: 'killed: red team', reason: 'the fee schedule removes the rebate', disproof: page('a clause, rule, or fee that removes it') }, { red: { verdict: 'fails on return' } }),
    'killed: red team', cited('the fee schedule removes the rebate'), { final: 'fails on return' })
})

test('the tax hold, a stated position, and an accepted test are read after the red team as in vetting', async () => {
  const open = { tax: { treatment: 'open', worstNetYear: -1764, question: 'Are these contracts taxed as wagers?' } }
  held(await atFinal(open), 'held until a tax professional answers: Are these contracts taxed as wagers?; re-vet it with the position you will file under', { ...FINAL, whole: true })
  // A finalizer's "no return" that rests on the open treatment is the hold.
  held(await atFinal({ ...open, survives: false, status: 'killed: no return', disproof: page('a clause, rule, or fee that removes it') }),
    'held until a tax professional answers: Are these contracts taxed as wagers?; re-vet it with the position you will file under', { ...FINAL, whole: true })
  // The vetter saw a settled treatment and the finalizer an open one: the position the operator stated carries the pass.
  const c = passed(await atFinal(open, { args: mine({ taxPosition: 'capital gains, per my accountant' }) }))
  assert.equal(c.verdict, 'Passed with caveats: the return rests on the tax position the operator stated ("capital gains, per my accountant")')
  // A test the vetter and the finalizer both lean on: the tested edge is the one the arithmetic uses at both stages.
  const tested = { arithmetic: arith({ netEdge: { value: 0.5, source: 'operator test' } }) }
  const t = passed(await atFinal(tested, { args: revet({ testResult: TEST }), vet: tested }), REVET)
  assert.equal(t.numbers.netYear, 20 * 3000 * 0.02 - 40)
  assert.match(t.verdict, RESTS_ON_TEST('live', 40, 60))
  assert.equal(t.designChanges, undefined)
  // A test the vetter did not lean on and the finalizer does: the edge is then another one than the vetted design had
  // (0.03 from a linked page in vetting, 0.02 from the test), and the finalizer listed no change, so the script lists
  // it and the second review runs.
  const leaned = await atFinal(tested, { args: revet({ testResult: TEST }) })
  const l = passed(leaned, REVET)
  assert.equal(l.numbers.netYear, 20 * 3000 * 0.02 - 40)
  assert.equal(l.verdict, "Passed with caveats: reshaped after the red team and re-reviewed; the edge rests on the operator's own live test of 40 cycles over 60 days")
  assert.deepEqual(l.designChanges, ['not listed by the finalizer: its answers differ from the vetted design in the net edge (0.03 in vetting, 0.02 in the final answers)'])
  assert.equal(leaned.calls.filter(c => c.stage === 'second review').length, 1)
  unproven(await atFinal(tested, { args: mine({ testResult: TEST }) }), 'the edge itself is assumed', FINAL)
})

test('a source the red team found does not hold counts for nothing in the finalizer\'s answers', async () => {
  const gone = (...ns) => ({ red: checks(...ns.map(n => [n, 'does not hold'])) })
  // The page that grounded a kill: the kill is no longer grounded.
  noGate(await atFinal({ survives: false, status: 'killed: red team', disproof: page('the design itself', 40) }, gone(40)), `${unlinked('killed: red team')}); re-vet it before building`, FINAL)
  unproven(await atFinal({ survives: false, status: 'killed: crowded', disproof: page('this mechanism measured after costs', 40) }, gone(40)), unshown('killed: crowded'), FINAL)
  // With a second page that stands, the kill is grounded by it, and that is the page the reason carries.
  killed(await atFinal({ survives: false, status: 'killed: crowded', reason: 'two funds tender now', disproof: [...page('the design itself', 40), ...page('the design itself', 41)] }, gone(40)), 'killed: crowded', cited('two funds tender now', 41), FINAL)
  // A page the red team only failed to open still grounds one.
  killed(await atFinal({ survives: false, status: 'killed: crowded', reason: 'two funds tender now', disproof: page('the design itself', 40) }, { red: checks([5, 'holds'], [40, 'could not open']) }), 'killed: crowded', cited('two funds tender now', 40), FINAL)
  // The source of a factor: the factor is assumed. One is a judgment, two are a guess.
  const c = passed(await atFinal({}, gone(8)))
  assert.deepEqual(c.numbers.assumed, ['cyclesYear'])
  unproven(await atFinal({}, gone(8, 9)), '2 factors of the arithmetic are assumed (cyclesYear, sizePerCycle)', FINAL)
  // The clause that made a rule broken: who is liable is open again, and the strategy is held, not killed.
  held(await atFinal({ acts: [{ act: 'x', exposure: 'breaks a named rule', rule: U(30) }] }, gone(30)), 'who is liable for "x" is an open question', FINAL)
  // The terms page behind "forbids": terms nobody has read, which hold, and the hold says what the source check found.
  assert.equal(held(await atFinal(venue('the act', { terms: 'forbids' }), gone(1)), 'a source check found the page given for the terms on the act at Broker does not hold', FINAL).reason,
    `${HELD}a source check found the page given for the terms on the act at Broker does not hold`)
  // Eligibility terms that could not be opened hold too, where a pass rested on them.
  assert.equal(held(await atFinal({}, { red: checks([5, 'holds'], [2, 'could not open']) }), 'a source check could not open the page given for the terms on eligibility at Broker; open it and confirm the clause', FINAL).reason,
    `${HELD}a source check could not open the page given for the terms on eligibility at Broker; open it and confirm the clause`)
  // "partly" and "holds" void nothing.
  passed(await atFinal({}, { red: checks([1, 'partly'], [6, 'holds'], [4, 'partly']) }))
  // The page behind a publishing entry: the strategy still passes, and its code stays private.
  const pub = venue('publishing', { terms: 'allows', termsUrl: U(22), clause: Q })
  const p = passed(await atFinal(pub, { vet: pub, ...gone(22) }))
  assert.deepEqual([p.canPublish, field(p.brief, 'Repository')], [false, PRIVATE + WHY_TERMS])
})

// =====================================================================================================
// Where the judge is held to its rules.
// =====================================================================================================

test('the comment over the judge names the test files that hold it to its rules, and each of them is there', async () => {
  const source = readFileSync(PIPELINE, 'utf8')
  const begin = source.indexOf('\n// ---- BEGIN judge core ----\n')
  assert.ok(begin > 0 && source.includes('\n// ---- END judge core ----\n'), 'the two marker lines stand')
  // The comment is the run of comment lines that ends at the first marker.
  const lines = source.slice(0, begin).split('\n')
  const comment = []
  for (let i = lines.length - 1; i >= 0 && lines[i].startsWith('//'); i--) comment.unshift(lines[i].replace(/^\/\/ ?/, ''))
  const text = comment.join(' ')
  // It sends whoever changes a rule to the files that would catch the change, and to no copy that does not exist.
  assert.deepEqual(text.match(/tests\/[\w.-]+/g), ['tests/test_strategy_docs.py', 'tests/test_strategy_judge.mjs'])
  for (const file of text.match(/tests\/[\w.-]+/g)) assert.ok(existsSync(new URL(`../${file}`, import.meta.url)), file)
  assert.ok(text.endsWith('change a rule here and its case there together, never one alone.'), text)
  assert.doesNotMatch(text, /copy/)
})
