import { themeToSearchDocument } from './theme-discovery'
import { enrichDocument } from './discovery'
import { httpUrl } from '@/lib/safe-url'
import { and, eq, ne } from 'drizzle-orm'
import { db } from '@/lib/db/client'
import { plugins, mcpServers, marketplaces } from '@/lib/db/schema'
import { getAllSubagents } from '@/lib/subagents-server'
import { getAllCommands } from '@/lib/commands-server'
import { getAllHooks } from '@/lib/hooks-server'
import { getAllSkills } from '@/lib/skills-server'
import { getLocalBuildWithClaudePlugins } from '@/lib/plugin-db-server'
import { themes } from '@/lib/themes'
import { getMeiliClient, getContentIndex, CONTENT_INDEX } from './meilisearch-client'
import {
  CONTENT_INDEX_SETTINGS,
  makeObjectID,
  makeSourceObjectID,
  collapseRelistings,
  urlForDocument,
  SEARCH_CONTENT_TYPES,
  planSync,
  type SyncPlan,
  type SearchContentType,
  type SearchDocument,
} from './search-types'

// Cap stored body length: keeps Meilisearch payloads modest and the index lean.
// The head of a doc carries the most relevant text; `content` is the lowest-
// priority searchable attribute anyway.
const CONTENT_MAX = 12_000
// Documents per addDocuments batch (small enough to bound each HTTP payload).
const ADD_CHUNK = 1000
// Generous wait bound for large delete/add tasks (the corpus is tens of
// thousands of docs). Outer route/cron limits are the real ceiling.
const WAIT = { timeout: 240_000 }

function splitList(value?: string | string[] | null): string[] {
  if (Array.isArray(value)) return value.filter((v): v is string => typeof v === 'string')
  return value ? value.split(',').map((v) => v.trim()).filter(Boolean) : []
}

function truncate(value?: string | null): string | undefined {
  if (!value) return undefined
  return value.length > CONTENT_MAX ? value.slice(0, CONTENT_MAX) : value
}

function epoch(date?: Date | null): number {
  return date instanceof Date ? date.getTime() : 0
}

function dedupe(...lists: (string | undefined | null)[][]): string[] {
  const out = new Set<string>()
  for (const list of lists) for (const v of list) if (v) out.add(v)
  return [...out]
}

// ---------------------------------------------------------------------------
// Markdown-sourced transforms (read from plugins/*; change only on deploy).
// Each is wrapped so one bad source can never abort a full rebuild.
// ---------------------------------------------------------------------------

export function subagentsToDocs(): SearchDocument[] {
  try {
    return getAllSubagents().map((s) => ({
      objectID: makeObjectID('subagent', s.slug),
      type: 'subagent',
      marketplace: 'Build with Claude',
      marketplaceId: 'build-with-claude',
      slug: s.slug,
      name: s.name,
      description: s.description,
      category: s.category,
      categories: [s.category],
      tags: splitList(s.tools),
      content: truncate(s.content),
      stars: 0,
      installs: 0,
      updatedAt: 0,
      url: urlForDocument('subagent', s.slug),
    }))
  } catch (e) {
    console.warn('[search] subagentsToDocs failed:', e)
    return []
  }
}

export function commandsToDocs(): SearchDocument[] {
  try {
    return getAllCommands().map((c) => ({
      objectID: makeObjectID('command', c.slug),
      type: 'command',
      marketplace: 'Build with Claude',
      marketplaceId: 'build-with-claude',
      slug: c.slug,
      name: c.slug, // commands have no name field; the slug is the display title
      description: c.description,
      category: c.category,
      categories: [c.category],
      tags: splitList(c.allowedTools),
      content: truncate(c.content),
      model: c.model,
      stars: 0,
      installs: 0,
      updatedAt: 0,
      url: urlForDocument('command', c.slug),
    }))
  } catch (e) {
    console.warn('[search] commandsToDocs failed:', e)
    return []
  }
}

export function hooksToDocs(): SearchDocument[] {
  try {
    return getAllHooks().map((h) => ({
      objectID: makeObjectID('hook', h.slug),
      type: 'hook',
      marketplace: 'Build with Claude',
      marketplaceId: 'build-with-claude',
      slug: h.slug,
      name: h.name,
      description: h.description,
      category: h.category,
      categories: [h.category],
      // Surface event/matcher/language for search (they are also discrete filters).
      tags: dedupe([h.event, h.matcher, h.language]),
      content: truncate(h.content),
      event: h.event,
      language: h.language,
      stars: 0,
      installs: 0,
      updatedAt: 0,
      url: urlForDocument('hook', h.slug),
    }))
  } catch (e) {
    console.warn('[search] hooksToDocs failed:', e)
    return []
  }
}

export function localSkillsToDocs(): SearchDocument[] {
  try {
    return getAllSkills().map((s) => ({
      objectID: makeObjectID('skill', s.slug),
      type: 'skill',
      marketplace: 'Build with Claude',
      marketplaceId: 'build-with-claude',
      slug: s.slug,
      name: s.name,
      description: s.description,
      category: s.category,
      categories: [s.category],
      tags: splitList(s.allowedTools),
      content: truncate(s.content),
      model: s.model,
      parentPluginId: makeObjectID('plugin', 'all-skills'),
      sourcePath: `plugins/all-skills/skills/${s.slug}/SKILL.md`,
      sourceUrl: `https://github.com/davepoon/buildwithclaude/blob/main/plugins/all-skills/skills/${encodeURIComponent(s.slug)}/SKILL.md`,
      stars: 0,
      installs: 0,
      updatedAt: 0,
      url: urlForDocument('skill', s.slug),
    }))
  } catch (e) {
    console.warn('[search] localSkillsToDocs failed:', e)
    return []
  }
}

/** Themes come from the curated lib/themes.json listing (changes only on deploy). */
export function themesToDocs(): SearchDocument[] {
  return themes.map(themeToSearchDocument)
}

// ---------------------------------------------------------------------------
// DB-sourced transforms (Postgres is source of truth; refreshed by cron).
// Queried directly so we get the sortable signals (stars/installs/updatedAt).
// ---------------------------------------------------------------------------

/**
 * Detail link for a plugin search doc, mirroring UnifiedPluginCard.getDetailUrl:
 * only Build with Claude plugins have an on-site page (app/plugin/[slug], which
 * resolves by name from local marketplace files); every external-marketplace
 * plugin links to its repository. Without this, external plugins linked to
 * /plugin/<slug>, which 404s because that route only resolves local plugins.
 * Falls back to the /plugins list on the (currently non-existent) case of an
 * external plugin with no repository.
 */
function pluginDetailUrl(
  marketplaceName: string | null | undefined,
  name: string,
  repository: string | null | undefined,
): string {
  if (marketplaceName === 'Build with Claude') return `/plugin/${name}`
  return httpUrl(repository) || '/plugins'
}

export async function pluginsToDocs(): Promise<SearchDocument[]> {
  const docs: SearchDocument[] = []

  // 1. DB plugins (external marketplaces)
  try {
    const rows = await db
      .select({
        slug: plugins.slug,
        name: plugins.name,
        description: plugins.description,
        content: plugins.content,
        categories: plugins.categories,
        keywords: plugins.keywords,
        marketplaceName: plugins.marketplaceName,
        marketplaceId: plugins.marketplaceId,
        repository: plugins.repository,
        sourcePath: plugins.sourcePath,
        installCommand: plugins.installCommand,
        stars: plugins.stars,
        installs: plugins.installs,
        updatedAt: plugins.updatedAt,
      })
      .from(plugins)
      .where(
        and(
          eq(plugins.active, true),
          eq(plugins.type, 'plugin'),
          ne(plugins.submissionStatus, 'rejected'),
        ),
      )
    // The plugin indexer never fills plugins.stars, so a plugin takes the stars
    // of the repository it lives in. Without this every plugin ties at 0 and
    // the stars ranking rule cannot put the original above a copy.
    // Only a listing hosted by that repository's own marketplace gets them: a
    // marketplace entry can name any repository, and must not be able to
    // borrow a popular project's stars by pointing at it.
    const repos = await db
      .select({ id: marketplaces.id, repository: marketplaces.repository, stars: marketplaces.stars })
      .from(marketplaces)
    const starsByRepo = new Map(repos.map((m) => [m.repository.toLowerCase(), m.stars]))
    const repoById = new Map(repos.map((m) => [m.id, m.repository.toLowerCase()]))
    const ranked = rows.map((p) => {
      const repo = p.repository?.toLowerCase() ?? ''
      const hosted = !!p.marketplaceId && repoById.get(p.marketplaceId) === repo
      return { ...p, hosted, stars: hosted ? starsByRepo.get(repo) || 0 : 0 }
    })
    for (const [key, p] of collapseRelistings(ranked)) {
      docs.push({
        objectID: makeObjectID('plugin', key),
        type: 'plugin',
        slug: p.slug,
        name: p.name,
        description: p.description ?? '',
        category: p.categories?.[0],
        categories: p.categories ?? [],
        tags: p.keywords ?? [],
        content: truncate(p.content),
        marketplace: p.marketplaceName ?? undefined,
        marketplaceId: p.marketplaceId ?? undefined,
        stars: p.stars ?? 0,
        installs: p.installs ?? 0,
        updatedAt: epoch(p.updatedAt),
        sourceUrl: httpUrl(p.repository),
        installCommand: p.installCommand ?? undefined,
        url: pluginDetailUrl(p.marketplaceName, p.name, p.repository),
      })
    }
  } catch (e) {
    console.warn('[search] pluginsToDocs (db) failed:', e)
  }

  // 2. Local Build with Claude plugins (from marketplace.json) — not in the DB
  // table, but shown on /plugins, so they must be searchable. Their detail URL
  // and slug key on `name` (see UnifiedPluginCard.getDetailUrl).
  try {
    const local = getLocalBuildWithClaudePlugins().filter((p) => p.type === 'plugin')
    for (const p of local) {
      const slug = p.slug ?? p.name
      docs.push({
        objectID: makeObjectID('plugin', slug),
        type: 'plugin',
        slug,
        name: p.name,
        description: p.description ?? '',
        category: p.category,
        categories: p.category ? [p.category] : [],
        tags: p.tags ?? [],
        marketplace: p.marketplaceName ?? undefined,
        marketplaceId: p.marketplaceId ?? undefined,
        stars: p.stars ?? 0,
        installs: p.installs ?? 0,
        updatedAt: 0,
        url: pluginDetailUrl(p.marketplaceName, p.name, p.repository),
      })
    }
  } catch (e) {
    console.warn('[search] pluginsToDocs (local) failed:', e)
  }

  return docs
}

/**
 * DB-imported skills live in the `plugins` table with type='skill' (this is the
 * source the skill detail page resolves from). Local file skills are indexed
 * separately by localSkillsToDocs(); source-scoped IDs preserve both records.
 */
export async function dbSkillsToDocs(): Promise<SearchDocument[]> {
  return dbResourcesToDocs('skill')
}

async function dbResourcesToDocs(type: 'skill' | 'subagent' | 'command' | 'hook'): Promise<SearchDocument[]> {
  try {
    const rows = await db
      .select({
        slug: plugins.slug,
        name: plugins.name,
        description: plugins.description,
        content: plugins.content,
        categories: plugins.categories,
        keywords: plugins.keywords,
        marketplaceName: plugins.marketplaceName,
        marketplaceId: plugins.marketplaceId,
        repository: plugins.repository,
        sourcePath: plugins.sourcePath,
        installCommand: plugins.installCommand,
        stars: plugins.stars,
        installs: plugins.installs,
        updatedAt: plugins.updatedAt,
      })
      .from(plugins)
      .where(
        and(
          eq(plugins.active, true),
          eq(plugins.type, type),
          ne(plugins.submissionStatus, 'rejected'),
        ),
      )
    return rows.map((p) => ({
      objectID: makeSourceObjectID(type, p.slug, p.repository || p.marketplaceId || p.marketplaceName || 'database'),
      type,
      slug: p.slug,
      name: p.name,
      description: p.description ?? '',
      category: p.categories?.[0],
      categories: p.categories ?? [],
      tags: p.keywords ?? [],
      content: truncate(p.content),
      marketplace: p.marketplaceName ?? undefined,
      marketplaceId: p.marketplaceId ?? undefined,
      stars: p.stars ?? 0,
      installs: p.installs ?? 0,
      updatedAt: epoch(p.updatedAt),
      sourceUrl: p.sourcePath && httpUrl(p.repository) ? httpUrl(p.repository)!.replace(/\/$/, '') + '/blob/HEAD/' + p.sourcePath : httpUrl(p.repository),
      sourcePath: p.sourcePath ?? undefined,
      installCommand: p.installCommand ?? undefined,
      url: type === 'skill' ? urlForDocument(type, p.slug) : httpUrl(p.repository) || '/plugins',
    }))
  } catch (e) {
    console.warn('[search] dbSkillsToDocs failed:', e)
    return []
  }
}

/** Preserve the catalog's Docker-availability filter even for servers whose
 * primary registry is the official registry. */
function mcpSourceRegistries(primary: string, methods: string | null): string[] {
  const sources = [primary]
  try {
    const parsed: unknown = JSON.parse(methods ?? '[]')
    if (Array.isArray(parsed) && parsed.some((m) => m && typeof m === 'object' && ['docker', 'docker-mcp'].includes(m.type))) sources.push('docker')
  } catch { /* A malformed optional field does not remove the primary source. */ }
  return [...new Set(sources)]
}

export async function mcpServersToDocs(): Promise<SearchDocument[]> {
  try {
    const rows = await db
      .select({
        slug: mcpServers.slug,
        name: mcpServers.name,
        displayName: mcpServers.displayName,
        description: mcpServers.description,
        category: mcpServers.category,
        tags: mcpServers.tags,
        vendor: mcpServers.vendor,
        sourceRegistry: mcpServers.sourceRegistry,
        verification: mcpServers.verificationStatus,
        installationMethods: mcpServers.installationMethods,
        githubStars: mcpServers.githubStars,
        dockerPulls: mcpServers.dockerPulls,
        npmDownloads: mcpServers.npmDownloads,
        updatedAt: mcpServers.updatedAt,
      })
      .from(mcpServers)
      .where(eq(mcpServers.active, true))
    return rows.map((m) => ({
      objectID: makeObjectID('mcp-server', m.slug),
      type: 'mcp-server',
      slug: m.slug,
      name: m.displayName || m.name,
      description: m.description ?? '',
      category: m.category,
      categories: m.category ? [m.category] : [],
      tags: dedupe(m.tags ?? [], [m.vendor]),
      vendor: m.vendor ?? undefined,
      sourceRegistry: m.sourceRegistry,
      sourceRegistries: mcpSourceRegistries(m.sourceRegistry, m.installationMethods),
      verification: m.verification ?? undefined,
      stars: m.githubStars ?? 0,
      installs: Math.max(m.dockerPulls ?? 0, m.npmDownloads ?? 0),
      updatedAt: epoch(m.updatedAt),
      url: urlForDocument('mcp-server', m.slug),
    }))
  } catch (e) {
    console.warn('[search] mcpServersToDocs failed:', e)
    return []
  }
}

export async function marketplacesToDocs(): Promise<SearchDocument[]> {
  try {
    const rows = await db
      .select({
        namespace: marketplaces.namespace,
        name: marketplaces.name,
        displayName: marketplaces.displayName,
        description: marketplaces.description,
        categories: marketplaces.categories,
        maintainerName: marketplaces.maintainerName,
        stars: marketplaces.stars,
        installs: marketplaces.installs,
        updatedAt: marketplaces.updatedAt,
      })
      .from(marketplaces)
      .where(eq(marketplaces.active, true))
    return rows.map((m) => ({
      objectID: makeObjectID('marketplace', m.namespace),
      type: 'marketplace',
      slug: m.namespace,
      name: m.displayName,
      description: m.description ?? '',
      category: m.categories?.[0],
      categories: m.categories ?? [],
      tags: dedupe(m.categories ?? [], [m.maintainerName]),
      marketplace: m.displayName,
      stars: m.stars ?? 0,
      installs: m.installs ?? 0,
      updatedAt: epoch(m.updatedAt),
      url: urlForDocument('marketplace', m.namespace, m.displayName),
    }))
  } catch (e) {
    console.warn('[search] marketplacesToDocs failed:', e)
    return []
  }
}

// ---------------------------------------------------------------------------
// Aggregation
// ---------------------------------------------------------------------------

/** Source-scoped database IDs preserve same-slug resources from different sources. */
async function skillDocs(): Promise<SearchDocument[]> {
  const local = localSkillsToDocs()
  const dbSkills = await dbSkillsToDocs()
  return [...local, ...dbSkills]
}

async function rawDocsForType(type: SearchContentType): Promise<SearchDocument[]> {
  switch (type) {
    case 'subagent':
      return [...subagentsToDocs(), ...await dbResourcesToDocs('subagent')]
    case 'command':
      return [...commandsToDocs(), ...await dbResourcesToDocs('command')]
    case 'hook':
      return [...hooksToDocs(), ...await dbResourcesToDocs('hook')]
    case 'skill':
      return skillDocs()
    case 'plugin':
      return pluginsToDocs()
    case 'mcp-server':
      return mcpServersToDocs()
    case 'marketplace':
      return marketplacesToDocs()
    case 'theme':
      return themesToDocs()
  }
}

/** Enrich every source through one boundary; hashes include this metadata. */
export async function docsForType(type: SearchContentType): Promise<SearchDocument[]> {
  return (await rawDocsForType(type)).map(enrichDocument)
}

/** Every document for a full rebuild, deduped by stable identity. */
export async function allDocs(): Promise<SearchDocument[]> {
  const groups = await Promise.all(SEARCH_CONTENT_TYPES.map(docsForType))
  const unique = new Map<string, SearchDocument>()
  for (const group of groups) for (const doc of group) if (!unique.has(doc.objectID)) unique.set(doc.objectID, doc)
  return [...unique.values()]
}

// ---------------------------------------------------------------------------
// Provisioning + indexing operations
// ---------------------------------------------------------------------------

/** Idempotently ensure the index exists and its settings are applied. */
export async function ensureContentIndex(): Promise<boolean> {
  const client = getMeiliClient()
  if (!client) return false
  try {
    await client.getIndex(CONTENT_INDEX) // throws if missing
  } catch {
    assertSucceeded(await client.createIndex(CONTENT_INDEX, { primaryKey: 'objectID' }).waitTask(WAIT))
  }
  // WAIT, not the client's 5s default: the task queue is FIFO and shared, so a
  // settings task can sit behind another reindex's document batches for a while.
  assertSucceeded(await client.index(CONTENT_INDEX).updateSettings(CONTENT_INDEX_SETTINGS).waitTask(WAIT))
  return true
}

/** Fail loudly on a task Meilisearch processed but rejected (waitTask resolves either way). */
function assertSucceeded(task: { uid: number; status: string; error?: { message?: string } | null }): void {
  if (task.status !== 'succeeded') {
    throw new Error(`Meilisearch task ${task.uid} ${task.status}: ${task.error?.message ?? 'no error message'}`)
  }
}

async function addDocs(docs: SearchDocument[]): Promise<void> {
  const index = getContentIndex()!
  // Enqueue every chunk (fast HTTP POSTs), then wait for each. Meilisearch
  // processes tasks FIFO, so the waits after the first return almost at once.
  const taskUids: number[] = []
  for (let i = 0; i < docs.length; i += ADD_CHUNK) {
    const enqueued = await index.addDocuments(docs.slice(i, i + ADD_CHUNK), { primaryKey: 'objectID' })
    taskUids.push(enqueued.taskUid)
  }
  for (const uid of taskUids) {
    assertSucceeded(await index.tasks.waitForTask(uid, WAIT))
  }
}

/** objectID → hash for every document of a type currently in the index. */
async function indexedHashes(type: SearchContentType): Promise<Map<string, string | undefined>> {
  const index = getContentIndex()!
  const out = new Map<string, string | undefined>()
  for (let offset = 0; ; offset += ADD_CHUNK) {
    const page = await index.getDocuments<Pick<SearchDocument, 'objectID' | 'hash'>>({
      filter: `type = "${type}"`,
      fields: ['objectID', 'hash'],
      limit: ADD_CHUNK,
      offset,
    })
    for (const d of page.results) out.set(d.objectID, d.hash)
    if (page.results.length < ADD_CHUNK) return out
  }
}

/** What a sync of this type would send and remove, without touching the index. */
async function planType(type: SearchContentType): Promise<SyncPlan & { total: number; indexed: number }> {
  const docs = await docsForType(type)
  // The transforms swallow source errors and return []. Every type has content,
  // so an empty result means the source failed — never sync on it.
  if (docs.length === 0) {
    throw new Error(`reindex ${type}: source returned 0 documents; index left untouched`)
  }
  const indexed = await indexedHashes(type)
  return { ...planSync(docs, indexed), total: docs.length, indexed: indexed.size }
}

export interface ReindexTypeResult {
  type: SearchContentType
  /** Documents sent to Meilisearch (new or changed). */
  added: number
  /** Documents removed because the source no longer has them. */
  deleted: number
  unchanged: number
  durationMs: number
  skipped?: boolean
}

/**
 * Bring one type in step with its source incrementally: send only the
 * documents whose content hash differs from what the index holds, and remove
 * the ones the source dropped. Unchanged documents are not touched, so a
 * routine run costs two reads and a handful of writes.
 *
 * `force` lifts the mass-deletion guard below.
 */
export async function reindexType(type: SearchContentType, force = false): Promise<ReindexTypeResult> {
  const start = Date.now()
  if (!(await ensureContentIndex())) {
    return { type, added: 0, deleted: 0, unchanged: 0, durationMs: 0, skipped: true }
  }
  const index = getContentIndex()!
  const plan = await planType(type)
  // A source that half-failed (e.g. the DB query threw but local files loaded)
  // looks like most of the type being deleted. Refuse rather than gut search.
  // A source that still has most of its documents is not that case, even if
  // their ids all changed.
  if (
    !force &&
    plan.remove.length > 100 &&
    plan.remove.length > plan.indexed / 2 &&
    plan.total < plan.indexed / 2
  ) {
    throw new Error(
      `reindex ${type}: would delete ${plan.remove.length} of ${plan.indexed} indexed documents; ` +
        `refusing (source probably failed). Pass force=1 if this is intended.`,
    )
  }
  await addDocs(plan.upsert)
  for (let i = 0; i < plan.remove.length; i += ADD_CHUNK) {
    assertSucceeded(await index.deleteDocuments(plan.remove.slice(i, i + ADD_CHUNK)).waitTask(WAIT))
  }
  return {
    type,
    added: plan.upsert.length,
    deleted: plan.remove.length,
    unchanged: plan.unchanged,
    durationMs: Date.now() - start,
  }
}

type ReindexManyResult = { added: number; deleted: number; durationMs: number; byType: Record<string, number>; skipped?: boolean }

async function reindexTypes(types: SearchContentType[], force: boolean): Promise<ReindexManyResult> {
  const start = Date.now()
  if (!(await ensureContentIndex())) return { added: 0, deleted: 0, durationMs: 0, byType: {}, skipped: true }
  const byType: Record<string, number> = {}
  const errors: string[] = []
  let added = 0
  let deleted = 0
  for (const type of types) {
    try {
      const r = await reindexType(type, force)
      byType[type] = r.added
      added += r.added
      deleted += r.deleted
    } catch (e) {
      // Keep going so one bad type does not block the rest, then report it.
      errors.push(e instanceof Error ? e.message : String(e))
    }
  }
  if (errors.length) throw new Error(`reindex: ${errors.join('; ')}`)
  return { added, deleted, durationMs: Date.now() - start, byType }
}

/**
 * Refresh deploy-static content. `plugin` includes local Build with Claude
 * marketplace entries plus DB rows, so new local plugins do not wait for the
 * external marketplace indexer to make them searchable.
 */
export function reindexMarkdown(force = false): Promise<ReindexManyResult> {
  return reindexTypes(['subagent', 'command', 'hook', 'skill', 'plugin', 'theme'], force)
}

/** Sync every type. `byType` counts the documents sent, not the totals. */
export function reindexAll(force = false): Promise<ReindexManyResult> {
  return reindexTypes(SEARCH_CONTENT_TYPES, force)
}

export interface SearchTypeDrift {
  /** Documents the source has. */
  source: number
  /** Documents the index has. */
  indexed: number
  /** Missing from the index, or indexed with out-of-date content. */
  stale: number
  /** In the index but gone from the source. */
  extra: number
}

/**
 * How far the index is from its sources, per type, without changing anything.
 * All `stale` and `extra` at 0 means search holds exactly what the site has.
 */
export async function searchIndexDrift(
  types: SearchContentType[] = SEARCH_CONTENT_TYPES,
): Promise<Record<string, SearchTypeDrift | { error: string }> | null> {
  if (!getContentIndex()) return null
  const out: Record<string, SearchTypeDrift | { error: string }> = {}
  for (const type of types) {
    try {
      const plan = await planType(type)
      out[type] = { source: plan.total, indexed: plan.indexed, stale: plan.upsert.length, extra: plan.remove.length }
    } catch (e) {
      out[type] = { error: e instanceof Error ? e.message : String(e) }
    }
  }
  return out
}
