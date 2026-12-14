// A stand-in for the Workflow tool, so workflows/idea-pipeline.js can be run with scripted agent
// output. It follows the tool's documented semantics: agent() resolves to the agent's structured
// output or null; parallel() never rejects and turns a failed thunk into null; pipeline() runs each
// item through its stages on its own, calls each stage with (previous, item, index), and drops an
// item to null when a stage throws. It is stricter than the tool in two ways, so the script can't lean on what the tool
// doesn't promise: the script runs in strict mode, and what an agent returns is frozen, as are the args.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
export const SKILL_DIR = join(here, '..', '.claude', 'skills', 'new-software-idea')
export const PIPELINE = join(SKILL_DIR, 'workflows', 'idea-pipeline.js')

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

// The names a ledger re-read prompt lists.
export const reread = prompt => {
  const block = /-----BEGIN NAMES-----\n([\s\S]*?)\n-----END NAMES-----/.exec(prompt)
  return block ? block[1].split('\n').map(line => line.replace(/^- /, '')) : []
}
// The candidates a ledger-check prompt lists, by name.
export const checked = prompt => {
  const block = /-----BEGIN CANDIDATES-----\n([\s\S]*?)\n-----END CANDIDATES-----/.exec(prompt)
  return block ? block[1].split('\n').map(line => /^- ([^:]+):/.exec(line)).filter(Boolean).map(m => m[1]) : []
}
// What one agent of the ledger check returns: every candidate is new unless `over` says otherwise for its name.
export const ledgerCheck = (prompt, over = {}, top = {}) => ({
  readAll: true,
  results: checked(prompt).map(name => ({ name, repeats: false, ledgerIdea: 'none', why: 'nothing in this part does that job', closest: [], nameTaken: false, ...(over[name] || {}) })),
  ...top,
})
// A scenario that doesn't script the ledger check gets one that finds nothing, as on a first run, and a re-read of the
// ledger that finds no row another run has added since.
const DEFAULT_AGENTS = { 'ledger check': (name, prompt) => ledgerCheck(prompt), 'ledger reread': () => ({ searched: true, rows: [] }) }

// Run the pipeline. `agents` maps a stage ('scan', 'ledger check', 'vet', 'red team', 'finalize') to a function
// (name, prompt, call) => output, where name is the territory's domain, the part of the ledger, or the idea's name.
// Returns the script's result plus the calls made and the lines logged.
export async function runPipeline(args, agents) {
  const calls = []
  const logs = []
  const agent = async (prompt, opts = {}) => {
    const label = String(opts.label || '')
    const cut = label.indexOf(': ')
    const stage = cut < 0 ? label : label.slice(0, cut)
    const name = cut < 0 ? '' : label.slice(cut + 2)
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
// A territory as the default draw gives it: a domain, a job, and a shift. Under an opt-in copy rule it also carries a kind of data.
export const territory = (domain, over = {}) => ({ domain, pool: 'business', job: 'a job', shift: 'a shift', ...over })

const DOMAINS = ['plumbers', 'florists', 'notaries', 'caterers', 'birders', 'knitters', 'hunters', 'expats',
  'tax preparers', 'landscapers', 'handymen', 'bookkeepers']

// The scripted scenarios are written for a narrow launch: four territories and two finalists a round, on 100 searches.
// They pin that size, so each one stays small enough to read. defaultArgs leaves the size to the workflow.
export const baseArgs = (over = {}) => ({
  skillDir: '/skill',
  ledgerPath: '/project/ideas/LEDGER.md',
  ledgerIndexPath: '/tmp/ledger-index.md',
  ledgerIndexParts: 2,
  date: '2026-01-02',
  territories: DOMAINS.map(territory),
  // The quick variation sets its own round size, which a size passed beside it would override.
  ...(over.variation === 'quick' ? {} : { perRound: 4, maxFinalists: 2 }),
  searchBudget: 100,
  ...over,
})

// A launch as the skill makes it: twenty-four territories, and no size given.
export const defaultArgs = (over = {}) => {
  const { perRound, maxFinalists, searchBudget, ...rest } = baseArgs()
  return { ...rest, territories: [...DOMAINS, ...DOMAINS.map(d => `${d} of the north`)].map(territory), ...over }
}

export const candidate = (name, over = {}) => ({
  name,
  summary: `${name} does one job for one kind of user`,
  candidateLine: `${name}: a user can do a thing at a moment.`,
  track: 'now',
  status: 'survives',
  reason: 'looks promising',
  ceilingCheck: '30,000 buyers (https://example.com/count) against 11,000 needed',
  countLinked: true,
  headroom: 2.7,
  signal: { note: 'a complaint', url: 'https://example.com/thread' },
  promise: 7,
  ...over,
})

export const scan = (candidates, over = {}) => ({ signals: [{ note: 'a pain', url: 'https://example.com/pain' }], candidates, searchesUsed: 5, venueLookups: 3, ...over })

const DIMS = ['pain', 'evidence', 'revenue', 'acquisition', 'handsOff', 'copySafe', 'uniqueness', 'feasibility', 'whyNow']
export const scores = (over = {}) => ({ ...Object.fromEntries(DIMS.map(d => [d, d === 'handsOff' ? 4 : 3])), ...over })

export const vet = (name, over = {}) => ({
  passesGates: true,
  track: 'now',
  status: 'passes',
  reason: 'clears every gate',
  // A vetter that kills on demand, revenue, or reach links the page that shows the contrary. A scenario about an idea
  // the searches settled nothing on passes disproof: [].
  disproof: ['https://example.com/contrary'],
  scores: scores(),
  slug: name.toLowerCase(),
  hasDirectEquivalent: false,
  directEquivalent: 'none',
  gapComplaints: [],
  // A vetter that follows its prompt never opens a draft's verdict with "Passed": no red team has seen it.
  briefDraft: `# ${name}: draft\n**Verdict:** Not red-teamed: cleared every gate in vetting\n- **Red team:** pending`,
  searchesUsed: 7,
  venueLookups: 4,
  ...over,
})

export const red = (over = {}) => ({ verdict: 'survives with caveats', summary: 'held up', sourceChecks: [], findings: [], failureReasons: ['a', 'b', 'c'], searchesUsed: 8, venueLookups: 2, ...over })

export const fin = (name, over = {}) => ({
  survives: true,
  status: 'selected',
  reason: 'the red team found nothing that kills it',
  disproof: ['https://example.com/contrary'],
  scores: scores(),
  hasDirectEquivalent: false,
  directEquivalent: 'none',
  gapComplaints: [],
  designChanges: [],
  brief: `# ${name}: final\n**Verdict:** Passed with caveats\n- **Red team:** 8 searches, survived`,
  searchesUsed: 1,
  venueLookups: 0,
  ...over,
})

export const confirm = (over = {}) => ({ holds: true, status: 'holds', reason: 'each change stands on what the brief links', findings: [], ...over })
