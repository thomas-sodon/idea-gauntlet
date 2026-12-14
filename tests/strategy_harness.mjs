// A stand-in for the Workflow tool, so workflows/strategy-pipeline.js can be run with scripted agent
// output. It follows the tool's documented semantics: agent() resolves to the agent's structured
// output or null; parallel() never rejects and turns a failed thunk into null; pipeline() runs each
// item through its stages on its own, calls each stage with (previous, item, index), and drops an
// item to null when a stage throws. It is stricter than the tool in two ways, so the script can't lean on what the tool
// doesn't promise: the script runs in strict mode, and what an agent returns is frozen, as are the args.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
export const SKILL_DIR = join(here, '..', '.claude', 'skills', 'private-income-strategy')
export const PIPELINE = join(SKILL_DIR, 'workflows', 'strategy-pipeline.js')

const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor

export function loadPipeline(path = PIPELINE) {
  const source = readFileSync(path, 'utf8')
  if (!/^export const meta = \{/.test(source)) throw new Error('the script must begin with "export const meta = {"')
  return new AsyncFunction('agent', 'parallel', 'pipeline', 'phase', 'log', 'args', 'budget',
    `'use strict'\n${source.replace(/^export const meta/, 'const meta')}`)
}

const deepFreeze = x => {
  if (x && typeof x === 'object' && !Object.isFrozen(x)) {
    Object.freeze(x)
    // Data properties only: a test may give an output a getter that throws, to make a pipeline stage throw.
    for (const d of Object.values(Object.getOwnPropertyDescriptors(x))) if ('value' in d) deepFreeze(d.value)
  }
  return x
}

// The candidates a ledger-check prompt lists, by name. A prompt that lists none is a broken prompt, not an empty
// check (the workflow starts no check without candidates), so it throws; the workflow logs what a scripted agent throws.
export const checked = prompt => {
  const block = /-----BEGIN CANDIDATES-----\n([\s\S]*?)\n-----END CANDIDATES-----/.exec(prompt)
  const names = block ? block[1].split('\n').map(line => /^- ([^:]+):/.exec(line)).filter(Boolean).map(m => m[1]) : []
  if (!names.length) throw new Error('the ledger-check prompt lists no candidates between its CANDIDATES markers')
  return names
}
// What one agent of the ledger check returns: every candidate is new unless `over` says otherwise for its name.
export const ledgerCheck = (prompt, over = {}, top = {}) => ({
  readAll: true,
  results: checked(prompt).map(name => ({ name, repeats: false, sameVenue: false, ledgerStrategy: 'none', why: 'nothing in this part is that mechanism for that payout', closest: [], nameTaken: false, ...(over[name] || {}) })),
  ...top,
})
// A scenario that doesn't script the ledger check gets one that finds nothing, as on a first run.
const DEFAULT_AGENTS = { 'ledger check': (name, prompt) => ledgerCheck(prompt) }

// Run the pipeline. `agents` maps a stage ('scan', 'ledger check', 'vet', 'red team', 'finalize', 'second review') to a
// function (name, prompt, call) => output, where name is the territory's family, the part of the ledger, or the
// strategy's name. Returns the script's result plus the calls made and the lines logged.
export async function runPipeline(args, agents) {
  const calls = []
  const logs = []
  const agent = async (prompt, opts = {}) => {
    const label = String(opts.label || '')
    const at = label.indexOf(': ')
    const stage = at < 0 ? label : label.slice(0, at)
    const name = at < 0 ? '' : label.slice(at + 2)
    const call = { stage, name, prompt, phase: opts.phase, schema: opts.schema, agentType: opts.agentType, model: opts.model, effort: opts.effort, n: calls.length }
    calls.push(call)
    await Promise.resolve()
    const fn = agents[stage] || DEFAULT_AGENTS[stage]
    if (!fn) throw new Error(`no scripted agent for stage "${stage}" (${label})`)
    return deepFreeze(await fn(name, prompt, call))
  }
  const parallel = thunks => Promise.all(thunks.map(t => Promise.resolve().then(t).catch(() => null)))
  const pipeline = (items, ...stages) => Promise.all(items.map(async (item, i) => {
    let prev = item
    try {
      for (const stage of stages) prev = await stage(prev, item, i)
    } catch {
      return null
    }
    return prev
  }))
  const budget = { total: null, spent: () => 0, remaining: () => Infinity }
  const run = loadPipeline()
  const result = await run(agent, parallel, pipeline, () => {}, m => logs.push(String(m)), deepFreeze(structuredClone(args)), budget)
  return { result, calls, logs }
}

// ---- Scripted output builders --------------------------------------------------------------
// The defaults of the builders below form a clean pass: a scan whose candidate survives with every link the promise
// caps ask for, a vet and a finalizer whose structured answers the judge passes, and a red team that opened a source
// and found nothing. A scenario changes only what it is about.

// A territory as the draw gives it: a family of venues, a mechanism, and a shift.
export const territory = (family, over = {}) => ({ family, pool: 'markets', mechanism: 'a mechanism', shift: 'a shift', ...over })

const FAMILIES = ['issuer tender and exchange offers', 'trust-backed shares before a vote', 'regulated event-contract exchanges',
  'bank and brokerage account offers', 'exchange fee and rebate schedules', 'government securities auctions',
  'closed-end fund and trust discounts', 'listed options with defined risk', 'card and account reward programs',
  'forecasting tournaments', 'bug bounty and audit contest programs', 'compute the operator already owns']

// The scripted scenarios are written for a narrow launch: four territories and two finalists a round, on 100 searches.
// They pin that size, so each one stays small enough to read. defaultArgs leaves the size to the workflow. Neither
// passes the run's numbers, so the workflow's defaults apply: capital 25000, floor 50, hours 3, no bill rate.
export const baseArgs = (over = {}) => ({
  skillDir: '/skill',
  ledgerPath: '/project/strategies/LEDGER.md',
  ledgerIndexPath: '/tmp/ledger-index.md',
  ledgerIndexParts: 2,
  date: '2026-01-02',
  territories: FAMILIES.map(f => territory(f)),
  // The quick variation sets its own round size, which a size passed beside it would override.
  ...(over.variation === 'quick' ? {} : { perRound: 4, maxFinalists: 2 }),
  searchBudget: 100,
  ...over,
})

// A launch as the skill makes it: twenty-four territories, and no size given.
export const defaultArgs = (over = {}) => {
  const { perRound, maxFinalists, searchBudget, ...rest } = baseArgs()
  return { ...rest, territories: [...FAMILIES.map(f => territory(f)), ...FAMILIES.map(f => territory(f, { mechanism: 'another mechanism', explored: true }))], ...over }
}

// A page that opens, and a clause quoted from one (a quotation is at least 20 characters inside double quotes).
export const U = n => `https://example.com/page-${n}`
export const Q = '"Holders of fewer than 100 shares who tender all of them are not subject to proration."'

export const candidate = (name, over = {}) => ({
  name,
  summary: `${name} collects one payout on one venue by one mechanism`,
  candidateLine: `${name}: on a venue, a payout recurs at a moment, because of a rule.`,
  status: 'survives',
  reason: 'looks promising',
  hardLine: 'none',
  hardLineWhy: '',
  excludedClass: '',
  returnCheck: `20 cycles a year (${U(8)}) × 3,000 dollars (${U(9)}) × 0.03 (${U(10)}), less 40 in costs and the hurdle`,
  netMonth: 130,
  factorsLinked: true,
  signal: { note: 'the offer document', url: U(1) },
  firstHand: [U(5), U(6)],
  payout: { note: 'final results', url: U(6) },
  termsUrl: U(1),
  promise: 7,
  ...over,
})

export const scan = (candidates, over = {}) => ({ signals: [{ note: 'a payout', url: 'https://example.com/payout' }], candidates, searchesUsed: 5, venueLookups: 3, ...over })

export const scores = (over = {}) => ({ evidence: 4, persistence: 3, netReturn: 3, access: 4, bounded: 3, privacy: 4, handsOff: 3, copySafe: 3, feasibility: 4, whyNow: 3, ...over })

// The structured answers of a sound strategy, as a vetter and a finalizer return them: one odd lot per tender offer,
// in a cash account, with every factor linked, the bill rate linked, and the tax treatment read from a linked page.
// The person tenders by hand and the software only reads public filings, so no venue entry says the software signs in.
// At the workflow's default inputs the judge passes them: about 133 dollars a month over the hurdle on 9,000 dollars
// of capital, and the code may be published.
export const answers = (over = {}) => ({
  hardLine: 'none',
  hardLineWhy: '',
  venues: [
    { name: 'Broker', kind: 'the act', use: 'tenders odd lots', signsIn: false, termsUrl: U(1), terms: 'allows', clause: Q },
    { name: 'Broker', kind: 'eligibility', use: 'own account', signsIn: false, termsUrl: U(2), terms: 'allows', clause: Q },
    { name: 'Broker', kind: 'automated access', use: 'reads filings only', signsIn: false, termsUrl: '', terms: 'not used', clause: '' },
    { name: 'Broker', kind: 'publishing', use: 'no interface used', signsIn: false, termsUrl: '', terms: 'not used', clause: '' },
  ],
  acts: [{ act: 'tendering shares in an issuer tender offer', exposure: 'own account under the terms', rule: U(3) }],
  loss: { boundedBy: 'cash account', source: U(4), maxLoss: 9000 },
  nameAppears: [{ where: 'broker account', shows: 'legal name', readableBy: 'venue and authorities', when: 'always' }],
  evidence: [
    { url: U(5), kind: 'venue terms or payout table', shows: 'the odd-lot priority clause' },
    { url: U(6), kind: 'paid-out record', shows: 'final results: odd lots taken in full' },
  ],
  persistence: { reason: 'too small for professionals', otherSide: 'the issuer', url: U(7) },
  arithmetic: {
    cyclesYear: { value: 20, source: U(8) },
    sizePerCycle: { value: 3000, source: U(9) },
    netEdge: { value: 0.03, source: U(10) },
    costsYear: { value: 40, source: 'commissions' },
    fixedCostsYear: { value: 0, source: '' },
    capital: 9000,
    capitalAverage: 4110,
    hurdleRate: { value: 4, kind: 'treasury bills', source: U(11) },
    personHoursWeek: 0.1,
  },
  tax: { treatment: 'settled', likely: `a capital gain (${U(12)})`, worstNetYear: 1500, question: '' },
  publishingCosts: 'nothing',
  disproof: [],
  ...over,
})

export const vet = (name, over = {}) => ({
  passesGates: true,
  status: 'passes',
  reason: 'clears every gate',
  scores: scores(),
  slug: name.toLowerCase(),
  ...answers(),
  // A vetter that follows its prompt never opens a draft's verdict with "Passed": no red team has seen it.
  briefDraft: `# ${name}: draft\n**Verdict:** Not red-teamed: cleared every gate in vetting\n- **Red team:** pending`,
  searchesUsed: 7,
  venueLookups: 4,
  ...over,
})

// A red team that opened one of the brief's sources and found nothing that kills. One that opens none has not
// red-teamed the strategy, so the default is never an empty list.
export const red = (over = {}) => ({
  verdict: 'survives with caveats',
  summary: 'held up',
  sourceChecks: [{ claim: 'odd lots are taken in full', url: U(6), holds: 'holds', note: 'the final results say so' }],
  findings: [],
  failureReasons: ['a', 'b', 'c'],
  publishingCosts: 'nothing',
  searchesUsed: 8,
  venueLookups: 2,
  ...over,
})

export const fin = (name, over = {}) => ({
  survives: true,
  status: 'selected',
  reason: 'the red team found nothing that kills it',
  scores: scores(),
  ...answers(),
  designChanges: [],
  brief: `# ${name}: final\n**Verdict:** Passed with caveats\n- **Red team:** 8 searches, survived`,
  searchesUsed: 1,
  venueLookups: 0,
  ...over,
})

export const confirm = (over = {}) => ({ holds: true, status: 'holds', reason: 'each change stands on what the brief links', hardLine: 'none', hardLineWhy: '', findings: [], ...over })
