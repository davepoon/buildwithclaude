import { db } from '@/lib/db/client'
import { marketplaces, marketplaceStats, plugins, submissionReviews } from '@/lib/db/schema'
import { getGitHubClient, GitHubNotFoundError, GitHubRepo } from '@/lib/github/client'
import { parseMarketplaceJson, extractCounts, extractCategories as extractPluginCategories } from './parser'
import { analyzeRepository, hasSkillIndicators } from './repo-analyzer'
import { scanSkillContent, getSubmissionStatus } from './content-scanner'
import { getSearchMaxPages } from './search-pagination'
import { resolveMarketplaceCategories } from './marketplace-categories'
import { eq, sql } from 'drizzle-orm'

// Display names a maintainer asked for, keyed by lower-case owner/repo. The
// default is the repo name title-cased, which cannot express punctuation.
export const DISPLAY_NAME_OVERRIDES: Record<string, string> = {
  'akii-technologies-ltd/akii-seo-ai-search-optimizer': 'Akii: SEO & AI Search Optimizer', // issue 635
}

// Known/seed marketplaces with accurate fallback counts
// Fallback counts are used when marketplace.json parsing fails
const KNOWN_MARKETPLACES = [
  {
    repo: 'davepoon/buildwithclaude',
    url: 'https://buildwithclaude.com',
    displayName: 'Build with Claude',
    description: 'Curated collection of Claude Code plugins, skills, subagents, commands, and hooks.',
    categories: ['subagents', 'commands', 'hooks', 'skills'],
    badges: ['featured'],
    fallbackPluginCount: 50, // 50 plugins in marketplace.json
    fallbackSkillCount: 26, // 26 skills across plugins
  },
  {
    repo: 'Kamalnrf/claude-plugins',
    url: 'https://claude-plugins.dev',
    displayName: 'Claude Plugins',
    description: 'Community registry with CLI for discovering and installing Claude Code plugins.',
    categories: ['plugins', 'skills'],
    badges: ['popular', 'featured'],
    fallbackPluginCount: 100,
    fallbackSkillCount: 50,
  },
  {
    repo: 'ananddtyagi/claude-code-marketplace',
    url: 'https://claudecodecommands.directory',
    displayName: 'Claude Code Marketplace',
    description: 'Community-driven marketplace for Claude Code commands and plugins.',
    categories: ['commands', 'agents'],
    badges: [],
    fallbackPluginCount: 50,
    fallbackSkillCount: 20,
  },
  {
    repo: 'jeremylongshore/claude-code-plugins-plus-skills',
    url: 'https://github.com/jeremylongshore/claude-code-plugins-plus-skills',
    displayName: 'Plugins Plus Skills',
    description: 'Production-ready Agent Skills with interactive Jupyter tutorials.',
    categories: ['skills', 'tutorials'],
    badges: [],
    fallbackPluginCount: 10,
    fallbackSkillCount: 15,
  },
  {
    repo: 'anthropics/claude-code-plugins',
    url: 'https://github.com/anthropics/claude-code-plugins',
    displayName: 'Official Claude Plugins',
    description: 'Official Claude Code plugins from Anthropic.',
    categories: ['official', 'plugins'],
    badges: ['official'],
    fallbackPluginCount: 5,
    fallbackSkillCount: 5,
  },
]

/** Repos whose description/url are hand-written above and must not be overwritten from GitHub. */
export const KNOWN_MARKETPLACE_REPOS = new Set(KNOWN_MARKETPLACES.map((m) => m.repo))

// Curated high-signal skill repositories (owner/repo). Hand-picked from the
// open agent-skills ecosystem (vercel-labs/skills providers, anthropics/skills,
// and other well-known SKILL.md repos). Seeded directly into the crawl so we get
// equivalent coverage to skills.sh without using its key-gated API. These flow
// through processRepository → processSkillRepository like any discovered repo.
const SEED_SKILL_REPOS = [
  'pbakaus/impeccable',
  'emilkowalski/skills',
  'anthropics/skills',
  'vercel-labs/skills',
  'obra/superpowers',
  'addyosmani/agent-skills',
  'ComposioHQ/awesome-claude-skills',
]

export interface IndexResult {
  indexed: number
  failed: number
  durationMs: number
}

/**
 * Main indexing function - discovers and indexes plugin marketplaces
 */
export async function indexMarketplaces(): Promise<IndexResult> {
  const startTime = Date.now()
  const github = getGitHubClient()
  await github.assertAuthenticated()

  let indexed = 0
  let failed = 0

  // Collect repos to process
  const repoSet = new Set<string>()

  // Add known marketplaces
  KNOWN_MARKETPLACES.forEach((m) => repoSet.add(m.repo))

  // Add curated high-signal skill repos (deduped by the Set; processed via the
  // processRepository → processSkillRepository fallback like any other repo).
  SEED_SKILL_REPOS.forEach((r) => repoSet.add(r))

  // Search GitHub for marketplace.json files + expanded queries
  const codeQueries = [
    'filename:marketplace.json path:.claude-plugin',
    'filename:SKILL.md',
    'filename:SKILL.md path:skills',
    'filename:SKILL.md path:.claude/skills',
    'filename:plugin.json path:.claude',
  ]

  for (const searchQuery of codeQueries) {
    try {
      const searchResult = await github.searchCode(searchQuery)
      console.log(`Found ${searchResult.total_count} results for: ${searchQuery}`)

      const maxPages = getSearchMaxPages(searchResult.total_count)

      for (let page = 1; page <= maxPages; page++) {
        const pageResult = page === 1 ? searchResult : await github.searchCode(searchQuery, page)

        for (const item of pageResult.items) {
          repoSet.add(item.repository.full_name)
        }
      }
    } catch (error) {
      console.error(`GitHub code search failed for "${searchQuery}":`, error)
    }
  }

  // Topic-based repository search. These are noisier than the code queries, so
  // cap pagination lower and rely on the downstream scan + submission gate.
  const topicQueries = [
    'claude-code-skill',
    'claude-code-skills',
    'claude-skill',
    'agent-skill',
    'agent-skills',
    'anthropic-skill',
    'claude-agent-skill',
    'claude-code-plugins',
  ]

  const TOPIC_PAGE_CAP = 3

  for (const topic of topicQueries) {
    try {
      const first = await github.searchRepositories(`topic:${topic}`)
      console.log(`Found ${first.totalCount} repos for topic: ${topic}`)
      const maxPages = getSearchMaxPages(first.totalCount, undefined, TOPIC_PAGE_CAP)
      for (let page = 1; page <= maxPages; page++) {
        const pageResult = page === 1 ? first : await github.searchRepositories(`topic:${topic}`, page)
        for (const repo of pageResult.repos) {
          repoSet.add(repo.full_name)
        }
      }
    } catch (error) {
      console.error(`Topic search failed for "${topic}":`, error)
    }
  }

  // One batched metadata pass over everything the searches returned, so a
  // marketplace we already have costs nothing unless it has new commits. (Its
  // card metadata is refreshed by the plugin indexer, which checks every
  // marketplace each run.)
  const metaByRepo = await github.fetchReposMetadata([...repoSet])
  const known = new Map(
    (
      await db
        .select({ namespace: marketplaces.namespace, sourcePushedAt: marketplaces.sourcePushedAt })
        .from(marketplaces)
    ).map((m) => [m.namespace, m.sourcePushedAt]),
  )

  console.log(`Processing ${repoSet.size} repositories...`)
  let unchanged = 0
  let missing = 0

  // Process each repo
  for (const repoFullName of repoSet) {
    const repoMeta = metaByRepo.get(repoFullName)
    if (!repoMeta) {
      missing++
      continue
    }
    const indexedPushedAt = known.get(`@${repoMeta.owner.login}/${repoMeta.name}`)
    if (!SEED_SKILL_REPOS.includes(repoFullName) && indexedPushedAt && repoMeta.pushed_at && new Date(repoMeta.pushed_at) <= indexedPushedAt) {
      unchanged++
      continue
    }
    try {
      const result = await processRepository(repoFullName, repoMeta)
      if (result) {
        // Seed collections may also publish marketplace manifests. Extract
        // individual skills even when marketplace detection succeeds.
        if (SEED_SKILL_REPOS.includes(repoFullName)) await processSkillRepository(repoFullName)
        indexed++
      } else {
        // Not a marketplace — check if it has skill indicators
        try {
          if (!repoMeta.fork && hasSkillIndicators(repoMeta)) {
            const skillResult = await processSkillRepository(repoFullName)
            if (skillResult) indexed++
          }
        } catch {
          // Metadata fetch failed, skip
        }
      }
    } catch (error) {
      console.error(`Failed to process ${repoFullName}:`, error)
      failed++
    }
  }

  console.log(
    `Marketplace discovery done: found ${repoSet.size}, indexed ${indexed}, ` +
      `unchanged ${unchanged}, missing ${missing}, failed ${failed}`,
  )

  return {
    indexed,
    failed,
    durationMs: Date.now() - startTime,
  }
}

/**
 * Process a single repository to determine if it's a marketplace
 */
async function processRepository(repoFullName: string, repoMeta: GitHubRepo): Promise<boolean> {
  const github = getGitHubClient()

  // Skip forks
  if (repoMeta.fork) {
    console.log(`Skipping ${repoFullName}: is a fork`)
    return false
  }

  // Check if this is a marketplace (not just a single plugin)
  if (!isMarketplace(repoMeta, repoFullName)) {
    console.log(`Skipping ${repoFullName}: not a marketplace`)
    return false
  }

  // Try to fetch marketplace.json
  let pluginCount = 0
  let skillCount = 0
  let jsonCategories: string[] = []

  try {
    const content = await github.fetchFileContent(repoFullName, '.claude-plugin/marketplace.json')
    const marketplace = parseMarketplaceJson(content, repoFullName)

    if (marketplace) {
      const counts = extractCounts(marketplace)
      pluginCount = counts.pluginCount
      skillCount = counts.skillCount
      jsonCategories = extractPluginCategories(marketplace)
      console.log(`  Parsed ${repoFullName}: ${pluginCount} plugins, ${skillCount} skills`)
    } else {
      console.log(`  Failed to parse marketplace.json from ${repoFullName}`)
    }
  } catch (error) {
    // A request that failed says nothing about the manifest: let the caller
    // skip this repo rather than record it as having no plugins.
    if (!(error instanceof GitHubNotFoundError)) throw error
    // Try alternate path
    try {
      const content = await github.fetchFileContent(repoFullName, 'marketplace.json')
      const marketplace = parseMarketplaceJson(content, repoFullName)

      if (marketplace) {
        const counts = extractCounts(marketplace)
        pluginCount = counts.pluginCount
        skillCount = counts.skillCount
        jsonCategories = extractPluginCategories(marketplace)
        console.log(`  Parsed ${repoFullName} (alt path): ${pluginCount} plugins, ${skillCount} skills`)
      } else {
        console.log(`  Failed to parse marketplace.json from ${repoFullName} (alt path)`)
      }
    } catch (altError) {
      if (!(altError instanceof GitHubNotFoundError)) throw altError
      // No marketplace.json found, use estimated counts from known marketplaces
      console.log(`  No marketplace.json found in ${repoFullName}, using fallback counts`)
    }
  }

  // Check for known marketplace overrides
  const known = KNOWN_MARKETPLACES.find((m) => m.repo === repoFullName)

  const namespace = `@${repoMeta.owner.login}/${repoMeta.name}`

  // Upsert marketplace
  await db
    .insert(marketplaces)
    .values({
      name: repoMeta.name,
      displayName:
        known?.displayName ||
        DISPLAY_NAME_OVERRIDES[repoFullName.toLowerCase()] ||
        formatDisplayName(repoMeta.name),
      namespace,
      url: known?.url || repoMeta.homepage || repoMeta.html_url,
      repository: repoMeta.html_url,
      installCommand: `/plugin marketplace add ${repoFullName}`,
      pluginCount: pluginCount || known?.fallbackPluginCount || 0,
      skillCount: skillCount || known?.fallbackSkillCount || 0,
      description: known?.description || repoMeta.description || '',
      categories: resolveMarketplaceCategories(known, jsonCategories, repoMeta),
      badges: known?.badges || [],
      maintainerName: repoMeta.owner.login,
      maintainerGithub: repoMeta.owner.login,
      stars: repoMeta.stargazers_count,
      verified: known?.badges?.includes('official') || false,
      lastIndexedAt: new Date(),
    })
    .onConflictDoUpdate({
      target: marketplaces.namespace,
      set: {
        displayName: sql`COALESCE(EXCLUDED.display_name, ${marketplaces.displayName})`,
        url: sql`EXCLUDED.url`,
        pluginCount: sql`EXCLUDED.plugin_count`,
        skillCount: sql`EXCLUDED.skill_count`,
        description: sql`COALESCE(EXCLUDED.description, ${marketplaces.description})`,
        categories: sql`EXCLUDED.categories`,
        stars: sql`EXCLUDED.stars`,
        lastIndexedAt: sql`EXCLUDED.last_indexed_at`,
        updatedAt: sql`NOW()`,
      },
    })

  // Record stats snapshot
  const existingMarketplace = await db
    .select({ id: marketplaces.id })
    .from(marketplaces)
    .where(eq(marketplaces.namespace, namespace))
    .limit(1)

  if (existingMarketplace.length > 0) {
    await db.insert(marketplaceStats).values({
      marketplaceId: existingMarketplace[0].id,
      pluginCount,
      skillCount,
      stars: repoMeta.stargazers_count,
    })
  }

  console.log(`Indexed marketplace: ${repoFullName}`)
  return true
}

/**
 * Determine if a repository is a marketplace (collection of plugins)
 */
function isMarketplace(repo: GitHubRepo, repoFullName: string): boolean {
  // Known repos are always marketplaces
  if (KNOWN_MARKETPLACES.some((m) => m.repo === repoFullName)) {
    return true
  }

  // Check topics
  const marketplaceTopics = ['marketplace', 'registry', 'collection', 'awesome', 'claude-code-plugins']
  if (repo.topics?.some((t) => marketplaceTopics.includes(t.toLowerCase()))) {
    return true
  }

  // Check name/description for marketplace indicators
  const indicators = ['marketplace', 'registry', 'collection', 'plugins', 'awesome']
  const nameDesc = `${repo.name} ${repo.description || ''}`.toLowerCase()
  if (indicators.some((ind) => nameDesc.includes(ind))) {
    return true
  }

  // If it has a marketplace.json, it's likely a marketplace
  // This is the default case since we found it via search
  return true
}

/**
 * Format repository name as display name
 */
function formatDisplayName(name: string): string {
  return name
    .split(/[-_]/)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ')
}

/**
 * Process a repository that has skill indicators but is not a marketplace.
 * Uses the repo analyzer to extract skills and upserts them into the plugins table.
 */
async function processSkillRepository(repoFullName: string): Promise<boolean> {
  try {
    const analysis = await analyzeRepository(repoFullName)

    if (analysis.skills.length === 0) {
      console.log(`No skills found in ${repoFullName}`)
      return false
    }

    console.log(`Found ${analysis.skills.length} skills in ${repoFullName} (${analysis.detectionMethod})`)

    for (const skill of analysis.skills) {
      // Scan content
      const scanResult = scanSkillContent(skill.content || skill.description, {
        name: skill.name,
        description: skill.description,
        installCommand: skill.installCommand,
      })

      const status = getSubmissionStatus(scanResult)
      const namespace = `@${analysis.owner}/${skill.slug}`

      const upserted = await db
        .insert(plugins)
        .values({
          name: skill.name,
          namespace,
          slug: skill.slug,
          marketplaceName: 'Auto-Discovered',
          repository: `https://github.com/${repoFullName}`,
          description: skill.description,
          author: analysis.owner,
          type: 'skill',
          categories: skill.category ? [skill.category] : [],
          keywords: [],
          installCommand: skill.installCommand || `npx skills add ${repoFullName}`,
          stars: analysis.stars,
          submissionStatus: status,
          content: skill.content,
          sourcePath: skill.sourcePath,
          lastIndexedAt: new Date(),
        })
        .onConflictDoUpdate({
          target: plugins.namespace,
          set: {
            description: sql`EXCLUDED.description`,
            author: sql`EXCLUDED.author`,
            categories: sql`EXCLUDED.categories`,
            installCommand: sql`EXCLUDED.install_command`,
            stars: sql`EXCLUDED.stars`,
            submissionStatus: sql`EXCLUDED.submission_status`,
            content: sql`EXCLUDED.content`,
            sourcePath: sql`EXCLUDED.source_path`,
            lastIndexedAt: sql`EXCLUDED.last_indexed_at`,
            updatedAt: sql`NOW()`,
          },
        })
        .returning({ id: plugins.id })

      // Record scan review
      if (upserted.length > 0) {
        await db.insert(submissionReviews).values({
          pluginId: upserted[0].id,
          scanResult: JSON.stringify(scanResult),
          reviewedBy: 'auto-scanner',
          decision: status,
          reason: status !== 'approved'
            ? `Auto-scan: ${scanResult.flags.map(f => f.detail).join('; ')}`
            : undefined,
        })
      }
    }

    console.log(`Indexed ${analysis.skills.length} skills from ${repoFullName}`)
    return true
  } catch (error) {
    console.error(`Failed to process skill repo ${repoFullName}:`, error)
    return false
  }
}
