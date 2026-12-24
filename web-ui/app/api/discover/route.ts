import { NextRequest, NextResponse } from 'next/server'
import { z } from 'zod'
import { searchContent } from '@/lib/search/search-content'
import { CAPABILITIES, discoveryQueries, interpretTask, recommendCandidates } from '@/lib/search/discovery'
import { themes } from '@/lib/themes'
import { themeToSearchDocument, recommendThemes } from '@/lib/search/theme-discovery'
import { SEARCH_CONTENT_TYPES } from '@/lib/search/search-types'

export const dynamic = 'force-dynamic'
const inputSchema = z.object({
  query: z.string().trim().min(2).max(500),
  type: z.enum(['all', ...SEARCH_CONTENT_TYPES]).default('all'),
  limit: z.number().int().min(1).max(60).default(5),
  category: z.string().max(1000).optional(),
  marketplaceId: z.string().max(200).optional(),
  event: z.string().max(100).optional(),
  sourceRegistry: z.string().max(100).optional(),
  verification: z.string().max(100).optional(),
  marketplace: z.string().max(200).optional(),
  technology: z.string().max(40).optional(),
}).strict()

/** Counts bytes as they arrive: Content-Length is absent on chunked requests. */
async function readLimited(request: NextRequest, max: number): Promise<string | null> {
  const reader = request.body?.getReader()
  if (!reader) return ''
  const decoder = new TextDecoder()
  let text = ''
  for (let size = 0; ;) {
    const { done, value } = await reader.read()
    if (done) return text + decoder.decode()
    size += value.byteLength
    if (size > max) { await reader.cancel(); return null }
    text += decoder.decode(value, { stream: true })
  }
}

export async function POST(request: NextRequest) {
  let body: unknown
  try {
    const raw = await readLimited(request, 4096)
    if (raw === null) return NextResponse.json({ error: 'Describe your task in 500 characters or fewer.' }, { status: 413 })
    body = JSON.parse(raw)
  } catch { return NextResponse.json({ error: 'Send a valid task description.' }, { status: 400 }) }
  const parsed = inputSchema.safeParse(body)
  if (!parsed.success) return NextResponse.json({ error: 'Describe your task using 2–500 characters and a valid catalog.' }, { status: 400 })
  try {
    const { query, limit, ...filters } = parsed.data
    const intent = interpretTask(query)
    if (filters.type === 'theme') {
      const docs = themes.map(themeToSearchDocument)
      const unsupportedFilter = Object.entries(filters).some(([key, value]) =>
        !['type', 'category'].includes(key) && value && value !== 'all')
      const recommendations = unsupportedFilter ? [] : recommendThemes(docs, query, filters.category)
      return NextResponse.json({
        query, intent, recommendations, missingCapabilities: [],
        retrieval: 'metadata', source: 'catalog', candidateCount: docs.length,
      }, { headers: { 'Cache-Control': 'no-store' } })
    }

    const plugins = /\bplugins?\b/i.test(query)
    const skills = /\bskills?\b/i.test(query)
    const type = filters.type === 'all' && plugins !== skills ? (plugins ? 'plugin' : 'skill') : filters.type
    const base = { ...filters, type, limit: 40, offset: 0 } as const
    // Separate capability retrieval prevents a compound task's first clause
    // from crowding out useful candidates for later clauses. Bound fan-out.
    const capabilityQueries = intent.capabilities.length > 0
      ? CAPABILITIES.filter((c) => intent.capabilities.includes(c.id)).slice(0, 4).map((c) => c.query)
      : []
    const results = await Promise.all([
      searchContent({ ...base, query, semantic: true }),
      ...discoveryQueries(intent).map(q => searchContent({ ...base, query: q, keywordsOnly: true, limit: 50 })),
      ...intent.capabilities.slice(0, 3).map(capability =>
        searchContent({ ...base, query: '', capability, sort: 'stars', limit: 12 })),


      ...capabilityQueries.map((q) => searchContent({ ...base, query: q, limit: 20 })),
      // Named tools/frameworks must make the candidate pool even when long
      // bodies matching generic task words would otherwise crowd them out.
      ...intent.technologies.slice(0, 2).map((q) => searchContent({ ...base, query: q, limit: 20 })),
    ])
    const candidates = new Map(results.flatMap((r) => r.items).map((d) => [d.objectID, d]))
    const recommendations = recommendCandidates([...candidates.values()], intent, limit)
    const covered = new Set(recommendations.flatMap((r) => r.matchedCapabilities))
    const missingCapabilities = CAPABILITIES.filter((c) => intent.capabilities.includes(c.id) && !covered.has(c.id)).map((c) => c.label)
    // Do not send whole resource bodies to the browser; the source evidence
    // excerpt and verified record URLs are sufficient to explain each choice.
    const items = recommendations.map((r) => ({ ...r, item: { ...r.item, content: undefined, _formatted: undefined } }))
    return NextResponse.json({
      query, intent, recommendations: items, missingCapabilities,
      retrieval: results[0].retrieval,
      source: results[0].source,
      candidateCount: candidates.size,
    }, { headers: { 'Cache-Control': 'no-store' } })
  } catch (error) {
    console.error('[discover] retrieval failed:', error instanceof Error ? error.message : 'unknown error')
    return NextResponse.json({ error: 'Recommendations are unavailable. Try catalog search or retry in a moment.' }, { status: 503 })
  }
}
