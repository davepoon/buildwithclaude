import type { SearchDocument } from './search-types'

/** Controlled vocabulary, not generated claims. A capability is attached only
 * when the source text contains its evidence; the excerpt is kept for the UI. */
export const CAPABILITIES = [
  { id: 'accessibility', label: 'Accessibility', query: 'accessibility', pattern: /\b(accessibility(?!\s+trees?\b)|a11y|wcag|screen readers?|keyboard navigation|accessible (?:interfaces?|components?|web|apps?|design))\b/i },
  { id: 'design', label: 'Interface design', query: 'design', pattern: /\b(ui|ux|frontend|front.end design|web design|design engineering|design vocabulary|interface design|design system|visual design|user interfaces?|interaction design)\b/i },
  { id: 'game', label: 'Game design', query: 'game', pattern: /\b(game[- ](?:design|development|developer|mechanics|engine)|build games?|gameplay|godot|unity engine|unreal engine)\b/i },
  { id: 'animation', label: 'Animation', query: 'animation', pattern: /\b(animat\w*|motion design|transitions?|gsap|remotion)\b/i },
  { id: 'testing', label: 'Testing', query: 'testing', pattern: /\b(tests?|testing|playwright|cypress|vitest|jest|qa|end.to.end)\b/i },
  { id: 'review', label: 'Code review', query: 'code review', pattern: /\b(code review|review.{0,15}(code|pull requests?)|pull request review)\b/i },
  { id: 'security', label: 'Security', query: 'security', pattern: /\b(security|vulnerabilit\w*|owasp|penetration|pentest)\b/i },
  { id: 'authentication', label: 'Authentication', query: 'authentication', pattern: /\b(authenticat\w*|login|log.in|sign.in|oauth|better.auth)\b/i },
  { id: 'deployment', label: 'Deployment', query: 'deploy', pattern: /\b(deploy\w*|hosting|ci\/cd|continuous delivery)\b/i },
  { id: 'database', label: 'Databases', query: 'database', pattern: /\b(databases?|postgres\w*|sql|prisma|mongodb|supabase)\b/i },
  { id: 'performance', label: 'Performance', query: 'performance', pattern: /\b(performance|profiling|optimi[sz]\w*|slow|core web vitals|lighthouse)\b/i },
  { id: 'documents', label: 'Documents', query: 'document', pattern: /\b(pdf|docx|word document|spreadsheets?|xlsx|powerpoint|pptx|document processing)\b/i },
  { id: 'research', label: 'Research', query: 'research', pattern: /\b(research|web search|fact.check|investigat\w*)\b/i },
  { id: 'debugging', label: 'Debugging', query: 'debug', pattern: /\b(debug\w*|diagnos\w*|root cause|fix.{0,15}bugs?)\b/i },
  { id: 'documentation', label: 'Documentation', query: 'documentation', pattern: /\b(documentation|readme|technical writing|api docs)\b/i },
  { id: 'automation', label: 'Automation', query: 'automation', pattern: /\b(automat\w*|workflows?|scheduled tasks?)\b/i },
  { id: 'email', label: 'Email', query: 'email', pattern: /\b(emails?|newsletters?|mailing)\b/i },
] as const

const TECHNOLOGIES = [
  { label: 'Android', pattern: /\b(android|jetpack compose)\b/i },
  { label: 'iOS', pattern: /\b(ios|iphone|ipad|swiftui|uikit)\b/i },
  { label: 'Figma', pattern: /\bfigma\b/i },
  { label: 'PDF', pattern: /\bpdfs?\b/i },
  { label: 'Next.js', pattern: /\bnext(?:\.js|js| js)\b/i },
  { label: 'React', pattern: /\breact\b(?!\s+native)/i },
  { label: 'React Native', pattern: /\breact.native\b/i },
  { label: 'Vue', pattern: /\bvue(?:\.js|js)?\b/i },
  { label: 'Svelte', pattern: /\bsvelte(?:kit)?\b/i },
  { label: 'Python', pattern: /\bpython\b/i },
  { label: 'TypeScript', pattern: /\btypescript\b/i },
  { label: 'Swift', pattern: /\b(swift|swiftui|uikit|appkit)\b/i },
  { label: 'PostgreSQL', pattern: /\bpostgres(?:ql)?\b/i },
  { label: 'Node.js', pattern: /\bnode(?:\.js|js)\b/i },
  { label: 'Rust', pattern: /\brust\b/i },
  { label: 'Go', pattern: /\b(golang|go language)\b/i },
  { label: 'Playwright', pattern: /\bplaywright\b/i },
  { label: 'Cypress', pattern: /\bcypress\b/i },
  { label: 'GSAP', pattern: /\bgsap\b/i },
  { label: 'Remotion', pattern: /\bremotion\b/i },
  { label: 'Postman', pattern: /\bpostman\b/i },
] as const

export interface CapabilityEvidence { capability: string; label: string; excerpt: string; field: 'name' | 'description' | 'content' }
export interface DiscoveryMetadata {
  capabilities: string[]
  technologies: string[]
  evidence: CapabilityEvidence[]
  requirements: string[]
  discoveryText: string
  enrichmentVersion: number
}

function positiveMatch(text: string, pattern: RegExp): RegExpMatchArray | undefined {
  for (const match of text.matchAll(new RegExp(pattern.source, 'gi'))) {
    const prefix = text.slice(Math.max(0, (match.index ?? 0) - 70), match.index)
    if (!/\b(?:not|never|without|excluding|exclude|doesn't|don't)\b[^.!?;\n]{0,55}$/i.test(prefix)) return match
  }
}

// Meilisearch rejects an entire batch if a text boundary splits a surrogate pair.
function snippet(text: string, start: number, length: number) {
  return text.slice(start, start + length).replace(/^[\uDC00-\uDFFF]|[\uD800-\uDBFF]$/g, '')
}

function excerpt(text: string, match: RegExpMatchArray): string {
  const start = Math.max(0, (match.index ?? 0) - 65)
  return `${start ? '…' : ''}${snippet(text, start, 220).replace(/\s+/g, ' ').trim()}${text.length > start + 220 ? '…' : ''}`
}

export function enrichDocument<T extends Pick<SearchDocument, 'name' | 'description' | 'tags' | 'content'>>(doc: T): T & DiscoveryMetadata {
  const fields = [
    ['description', doc.description], ['name', doc.name], ['content', (doc.content ?? '').slice(0, 6000)],
  ] as const
  // Body-only mentions are weaker evidence than a resource's declared purpose.
  const purpose = `${doc.name} ${doc.description} ${doc.tags.join(' ')}`
  const evidence: CapabilityEvidence[] = []
  for (const capability of CAPABILITIES) {
    if (!positiveMatch(purpose, capability.pattern)) continue
    for (const [field, text] of fields) {
      const match = positiveMatch(text, capability.pattern)
      if (match) { evidence.push({ capability: capability.id, label: capability.label, field, excerpt: excerpt(text, match) }); break }
    }
  }
  const technologies = TECHNOLOGIES.filter((t) => positiveMatch(purpose, t.pattern)).map((t) => t.label)
  const requirements = (doc.description.match(/[^.!?\n]*(?:requires?|prerequisites?|api key)[^.!?\n]*/gi) ?? []).map((s) => snippet(s.trim(), 0, 220)).slice(0, 3)
  const capabilities = evidence.map((e) => e.capability)
  return {
    ...doc, capabilities, technologies, evidence, requirements, enrichmentVersion: 2,
    discoveryText: `${doc.name}. ${snippet(doc.description, 0, 700)}. Capabilities: ${evidence.map((e) => e.label).join(', ')}. Technologies mentioned: ${technologies.join(', ')}.`,
  }
}

const FILLER = new Set('how what where best popular recommend suggest get i we want need would like to can could you help me my our a an the for with in on of and or that which it is are be do does please find show looking something tools tool skills skill plugins plugin agents agent make build app application project improve'.split(' '))

export interface TaskIntent {
  query: string
  searchQuery: string
  capabilities: string[]
  technologies: string[]
  descriptive: boolean
  constraints: string[]
  noPaidDependencies: boolean
  noCredentials: boolean
}

const webTask = /\b(?:web development|web dev|web developers?|(?:building|build|create|develop) (?:a |my )?(?:websites?|web apps?))\b/i
const webEvidence = /\b(?:web (?:development|dev|developers?|frameworks?|applications?|apps?)|front[ -]?end|full[ -]?stack|next\.?js|sveltekit|nuxt|react(?:\.js)?(?! native)|vue\.?js|tailwind(?:css)?|website (?:builder|development))\b/i
const softwareTask = /\b(?:(?:build(?:ing)?|creat(?:e|ing)|develop(?:ing)?|writ(?:e|ing)) (?:new |my |a )?software|software (?:development|engineering))\b/i
const softwareEvidence = /\b(?:software (?:development|engineering|delivery)|feature development|development (?:workflow|lifecycle|toolkit|team)|full[ -]?stack development|spec.driven development|sdlc)\b/i
const androidUI = /\b(?:material (?:design|3)|jetpack compose|compose ui|android (?:ui|design)|mobile (?:ui|ux|design)|ui design|interface design)\b/i

export function discoveryQueries(intent: TaskIntent): string[] {
  if (webTask.test(intent.query)) return ['web development', 'frontend development', 'full stack web', 'web framework']
  if (softwareTask.test(intent.query)) return ['software development', 'feature development', 'development workflow']
  if (intent.technologies.includes('Android') && /\b(design|ui|ux)\b/i.test(intent.query)) {
    return ['android design', 'jetpack compose', 'material design android']
  }
  return []
}

export function interpretTask(query: string): TaskIntent {
  const trimmed = query.trim().slice(0, 500)
  const capabilities = CAPABILITIES.filter((c) => c.id === 'design' && broadCapability(trimmed) === 'design' ? true : c.id === 'accessibility' ? /\b(accessib\w*|a11y|wcag|screen readers?|keyboard navigation)\b/i.test(trimmed) : c.pattern.test(trimmed)).map((c) => c.id)
  if (/\bgames?\b/i.test(trimmed) && !capabilities.includes('game')) capabilities.push('game')
  const technologies = TECHNOLOGIES.filter((t) => t.pattern.test(trimmed)).map((t) => t.label)
  const words = trimmed.split(/\s+/)
  const descriptive = words.length > 4 || trimmed.endsWith('?') || /^(?:how|what|which|where)\s+(?:can|do|does|is|are|should|will)\b/i.test(trimmed)
  const meaningful = words.filter((w) => !FILLER.has(w.toLowerCase().replace(/[^\w]/g, '')))
  // Capability comes first: Meilisearch's last-word relaxation should drop
  // secondary context before the actual job, not the other way around.
  const primary = CAPABILITIES.filter((c) => capabilities.includes(c.id)).map((c) => c.query)
  const searchQuery = descriptive
    ? [...new Set([...primary, ...meaningful.filter((word) => !CAPABILITIES.some((c) => c.pattern.test(word)) && !/^accessible$/i.test(word))])].join(' ')
    : trimmed.toLowerCase() === 'a11y' ? 'accessibility' : trimmed
  const constraints = (trimmed.match(/\b(?:without|no|must|only|exclude)\b[^.!?\n]{0,120}/gi) ?? []).slice(0, 3)
  const noPaidDependencies = /\b(?:without|no|exclude)\b.{0,30}\b(?:paid|subscriptions?|payment)\b/i.test(trimmed)
  const noCredentials = /\b(?:without|no|exclude)\b.{0,30}\b(?:api keys?|credentials?|sign.?up)\b/i.test(trimmed)
  return { query: trimmed, searchQuery: searchQuery || trimmed, capabilities, technologies, descriptive, constraints, noPaidDependencies, noCredentials }
}

export interface Recommendation {
  item: SearchDocument
  reasons: string[]
  evidence: CapabilityEvidence[]
  technologies: string[]
  requirements: string[]
  matchedCapabilities: string[]
  alternatives: number
  partial: boolean
}

/** Deterministic, evidence-backed selection. Never invent an installation
 * command or imply that a source mention establishes verified compatibility. */
export function recommendCandidates(docs: SearchDocument[], intent: TaskIntent, limit = 5): Recommendation[] {
  const words = [...new Set(intent.searchQuery.toLowerCase().match(/[a-z0-9]+/g) ?? [])].filter(w => w.length > 2 && !FILLER.has(w))
  const specific = intent.technologies.filter(t => ['Playwright', 'Cypress', 'Android', 'iOS', 'Figma', 'PDF', 'GSAP', 'Remotion'].includes(t))
  const broadDesign = broadCapability(intent.query) === 'design'
  const mobileDesign = /\b(?:design|ui|ux)\b/i.test(intent.query) && specific.some(t => t === 'iOS' || t === 'Android')
  const web = webTask.test(intent.query)
  const software = softwareTask.test(intent.query)
  const androidDesign = mobileDesign && intent.technologies.includes('Android')
  const ranked = docs.map((doc, rank) => {
    const meta = enrichDocument(doc)
    const matched = meta.capabilities.filter((c) => intent.capabilities.includes(c))
    const preferred = intent.technologies.includes('Next.js') ? [...intent.technologies, 'React'] : intent.technologies
    const technologies = meta.technologies.filter((t) => preferred.includes(t))
    const purpose = `${doc.name} ${doc.description} ${doc.tags.join(' ')}`.toLowerCase()
    const tokens = new Set(purpose.match(/[a-z0-9]+/g))
    const wordMatches = words.filter(w => tokens.has(w))
    const nameTokens = new Set(doc.name.toLowerCase().match(/[a-z0-9]+/g))
    const nameMatches = wordMatches.filter(w => nameTokens.has(w))
    const exact = doc.name.toLowerCase() === intent.query.toLowerCase()
    // A known task needs actual purpose evidence. Body boilerplate alone must
    // not let an unrelated plugin pass as a suitable recommendation.
    const toolMatch = specific.some(t => technologies.includes(t))
    const focus = doc.name + ' ' + doc.description.slice(0, 240)
    const normalized = focus.replace(/[-_]/g, ' ')
    const androidFit = androidUI.test(normalized) || /\b(?:android|compose)\b.{0,60}\b(?:design|layouts?|components?|ui|ux)\b/i.test(normalized)
    const designFit = androidDesign ? androidFit : !mobileDesign || /\b(?:design\w*|ui|ux|interfaces?|components?|layouts?|swiftui|jetpack compose)\b/i.test(focus.replace(/[-_]/g, ' '))
    const testingFit = !specific.includes('Playwright') || /\b(?:playwright|test(?:s|ing)?|e2e|end.to.end)\b/i.test(focus)
    const relevant = exact || ((!web || webEvidence.test(normalized)) && (!software || softwareEvidence.test(normalized)) && designFit && testingFit && (!specific.length || toolMatch) &&
      (intent.capabilities.length ? matched.length > 0 : web || software || technologies.length > 0 || wordMatches.length > 0))
    const violatesConstraint = (intent.noPaidDependencies && /\b(?:paid|subscription|premium)\b|\$\d/i.test(doc.description)) || (intent.noCredentials && meta.requirements.some((r) => /api key|credentials?|sign.?up/i.test(r)))
    const webFrameworks = ['Next.js', 'React', 'Vue', 'Svelte']
    const conflictingFramework = intent.technologies.some((t) => webFrameworks.includes(t)) && meta.technologies.some((t) => [...webFrameworks, 'React Native', 'Swift'].includes(t)) && !technologies.length
    // A bounded popularity signal only breaks close relevance scores. It
    // cannot outweigh an explicit framework match or a matched capability.
    const popularity = Math.min(4, Math.log10(1 + Math.max(0, Number.isFinite(doc.stars) ? doc.stars : 0)))
    // A dedicated testing/auditing/debugging resource is a stronger fit for
    // that task than a general toolkit with an incidental matching feature.
    // Interface design is itself broad, so it does not receive this bonus.
    const dedicated = CAPABILITIES.filter(capability =>
      capability.id !== 'design' && matched.includes(capability.id) &&
      capability.pattern.test(doc.name.replace(/[-_]/g, ' '))).length * 6
    const nameBonus = broadDesign ? 0 : nameMatches.length * 5
    const specialist = androidDesign && /\b(?:android design|android ui|material design|material 3|jetpack compose|compose ui)\b/i.test(normalized) ? 15 : 0
    // Broad requests favor reusable workflows and interface guidance over niche integrations.
    const workflow = software && /^(?:software |feature |full stack |development )/i.test(normalized) ? 8 : 0
    const interfaceFit = androidDesign && /\b(?:material design|compose ui|android design|styles|theming|ui components)\b/i.test(normalized) ? 8 : 0
    const webFit = web && /\b(?:web development|web developer|frontend development|full stack web|web framework)\b/i.test(normalized) ? 12 : 0
    const score = webFit + workflow + interfaceFit + specialist + nameBonus + dedicated + popularity + (exact ? 1000 : 0) + matched.length * 30 + technologies.length * 18 + wordMatches.length * 2 - rank / 100
    const evidence = meta.evidence.filter((e) => matched.includes(e.capability))
    const reasons = evidence.slice(0, 2).map(e => e.label)
    if (web && !exact) reasons.push('Web development · ' + normalized.match(webEvidence)?.[0])
    if (software && softwareEvidence.test(normalized)) reasons.push('Software development')
    if (technologies.length) reasons.unshift(`Mentions ${technologies.join(' and ')}`)
    if (!reasons.length && relevant) reasons.push(`Its name or description matches ${wordMatches.slice(0, 3).join(', ') || 'your search'}.`)
    const partial = matched.length < intent.capabilities.length || (intent.technologies.length > 0 && technologies.length === 0) || intent.constraints.length > 0
    return { doc, meta, score, relevant: relevant && !conflictingFramework && !violatesConstraint, matched, evidence, reasons, partial }
  }).filter((r) => r.relevant).sort((a, b) => b.score - a.score)
  const chosen = new Map<string, Recommendation>()
  for (const row of ranked) {
    // Exact source descriptions can reveal relistings. Avoid grouping terse
    // generic descriptions or distinct resources solely by their name.
    const description = row.doc.description.trim().toLowerCase().replace(/\s+/g, ' ')
    const key = description.length > 80 ? `${row.doc.type}:${row.doc.name.toLowerCase()}:${description}` : row.doc.objectID
    const existing = chosen.get(key)
    if (existing) { existing.alternatives++; continue }
    chosen.set(key, { item: row.doc, reasons: row.reasons, evidence: row.evidence, technologies: row.meta.technologies, requirements: row.meta.requirements, matchedCapabilities: row.matched, alternatives: 0, partial: row.partial })
  }
  // Prefer coverage of still-uncovered parts of a compound task.
  const pool = [...chosen.values()]
  const selected: Recommendation[] = []
  const uncovered = new Set(intent.capabilities)
  while (selected.length < limit && pool.length) {
    const index = selected.length && uncovered.size ? pool.findIndex((r) => r.matchedCapabilities.some((c) => uncovered.has(c))) : 0
    const [next] = pool.splice(index < 0 ? 0 : index, 1)
    if (selected.some((r) => r.item.objectID === next.item.parentPluginId || r.item.parentPluginId === next.item.objectID)) continue
    selected.push(next)
    for (const capability of next.matchedCapabilities) uncovered.delete(capability)
  }
  return selected
}

export const DISCOVERY_EXAMPLES = [
  { label: 'Improve my interface', query: 'Design a polished React interface with accessible components', capability: 'design' },
  { label: 'Review my code', query: 'Review my code for bugs and security vulnerabilities', capability: 'review' },
  { label: 'Test my app', query: 'Test my application with Playwright end-to-end tests', capability: 'testing' },
  { label: 'Work with documents', query: 'Extract and organize information from PDF documents', capability: 'documents' },
  { label: 'Deploy a project', query: 'Deploy my application and set up continuous delivery', capability: 'deployment' },
  { label: 'Find the bottleneck', query: 'Diagnose slow performance in my Next.js application', capability: 'performance' },
] as const

/** Pick complementary jobs from the ranked shortlist. Every role comes from
 * the record's own metadata, and every member retains its catalog URL. */
export function suggestCollection(query: string, recommendations: Recommendation[]) {
  if (recommendations.length < 2) return null
  const intent = interpretTask(query)
  const seo = /\b(?:seo|search engine optimi[sz]ation)\b/i.test(query)
  const jobs: { label: string; pattern: RegExp }[] = seo ? [
    { label: 'Research keywords', pattern: /keyword research|keyword gaps/i },
    { label: 'Improve existing pages', pattern: /page improvements|indexing evidence/i },
    { label: 'Compare competitors', pattern: /competitor traffic|competitor analysis|competitive analysis/i },
    { label: 'Audit site content', pattern: /audit sites|content audits?|site audits?/i },
  ] : []
  const members: { recommendation: Recommendation; role: string }[] = []
  const add = (recommendation: Recommendation, role: string) => {
    if (members.length < 3 && !members.some(m => m.recommendation.item.objectID === recommendation.item.objectID)) members.push({ recommendation, role })
  }
  for (const job of jobs) {
    const match = recommendations.find(r => job.pattern.test(r.item.name + ' ' + r.item.description) && !members.some(m => m.recommendation === r))
    if (match) add(match, job.label)
  }
  for (const capability of intent.capabilities) {
    const match = recommendations.find(r => r.matchedCapabilities.includes(capability))
    const label = CAPABILITIES.find(c => c.id === capability)?.label
    if (match && label) add(match, label)
  }
  for (const r of recommendations) {
    if (!members.some(m => m.recommendation.item.type === r.item.type)) add(r, '')
  }
  for (const r of recommendations) add(r, '')
  const topic = seo && jobs.some(job => members.some(m => m.role === job.label)) ? 'SEO' : intent.technologies[0] || CAPABILITIES.find(c => intent.capabilities.includes(c.id))?.label
  return { title: topic ? topic + ' toolkit' : 'Tools for “' + query + '”', members }
}


/** Short topic searches resolve to evidence-backed capability matches. */
export function broadCapability(query: string): string | undefined {
  const topic = query.toLowerCase().replace(/\b(?:plugins?|skills?|tools?|agents?|for)\b/g, '').replace(/\s+/g, ' ').trim()
  if (['design', 'ui design', 'ux design', 'frontend design', 'web design'].includes(topic)) return 'design'
  return undefined
}
