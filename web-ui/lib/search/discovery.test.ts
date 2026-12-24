import { describe, it } from 'node:test'
import assert from 'node:assert/strict'
import { enrichDocument, interpretTask, recommendCandidates, suggestCollection, broadCapability } from './discovery.ts'
import type { SearchDocument } from './search-types'

const doc = (name: string, description: string, extra: Partial<SearchDocument> = {}): SearchDocument => ({
  objectID: name, type: 'skill', slug: name, name, description, tags: [], categories: [],
  stars: 0, installs: 0, updatedAt: 0, url: `/skill/${name}`, ...extra,
})

describe('task interpretation and evidence', () => {
  it('puts the actual job before conversational filler', () => {
    const intent = interpretTask('I want to make my Next.js app accessible')
    assert.equal(intent.descriptive, true)
    assert.ok(intent.searchQuery.startsWith('accessibility'))
    assert.deepEqual(intent.technologies, ['Next.js'])
    assert.ok(!intent.searchQuery.includes('want'))
  })
  it('recognizes short questions while keeping keyword searches available', () => {
    assert.equal(interpretTask('Which testing tools?').descriptive, true)
    assert.equal(interpretTask('What can review code').descriptive, true)
    assert.equal(interpretTask('code review').descriptive, false)
  })
  it('keeps exact package names unchanged', () => {
    assert.equal(interpretTask('@owner/frontend-design').searchQuery, '@owner/frontend-design')
    assert.equal(interpretTask('svelte-a11y').searchQuery, 'svelte-a11y')
  })
  it('expands a11y without equating authentication and authorization', () => {
    assert.equal(interpretTask('a11y').searchQuery, 'accessibility')
    assert.deepEqual(interpretTask('authorization').capabilities, [])
  })
  it('records evidence from the source rather than from unrelated body prose', () => {
    const enriched = enrichDocument(doc('wallet', 'A Bitcoin wallet.', { content: 'Installation instructions: test your accessibility tooling first.' }))
    assert.deepEqual(enriched.capabilities, [])
    const actual = enrichDocument(doc('web-review', 'Audit WCAG accessibility and keyboard navigation.'))
    assert.ok(actual.capabilities.includes('accessibility'))
    assert.ok(actual.evidence[0].excerpt.includes('WCAG'))
    assert.equal(actual.evidence[0].field, 'description')
  })
  it('leaves requirements unknown when not stated', () => {
    assert.deepEqual(enrichDocument(doc('review', 'Code review.')).requirements, [])
  })
  it('does not treat React Native as React web', () => {
    assert.deepEqual(enrichDocument(doc('mobile', 'Design React Native interfaces.')).technologies, ['React Native'])
  })
  it('distinguishes accessibility audits from computer-use accessibility trees', () => {
    assert.deepEqual(enrichDocument(doc('computer-use', 'Drive apps through the accessibility tree.')).capabilities, [])
    assert.deepEqual(enrichDocument(doc('wallet', 'Make Bitcoin accessible.')).capabilities, [])
  })
  it('does not turn a stated exclusion into a capability', () => {
    assert.deepEqual(enrichDocument(doc('formatter', 'This tool does not support accessibility audits.')).capabilities, [])
  })
})

describe('recommendation guarantees', () => {
  const intent = interpretTask('I want to make my Next.js app accessible')
  const relevant = doc('web-accessibility', 'WCAG accessibility review and keyboard navigation for Next.js.')
  const generic = doc('general-accessibility', 'Accessibility auditing for web interfaces.')
  const native = doc('swift-accessibility', 'SwiftUI accessibility review and auditing for UIKit.')
  const wallet = doc('wallet', 'A wallet to make Bitcoin accessible.', { stars: 999999 })
  it('ranks relevant community resources ahead of local results regardless of popularity', () => {
    const local = doc('local-design', 'Frontend design and UI systems.', { marketplaceId: 'build-with-claude', stars: 999999 })
    const community = doc('community-auditor', 'WCAG accessibility review for Next.js.', { marketplaceId: 'community', sourceUrl: 'https://github.com/community/auditor' })
    const query = interpretTask('Make my Next.js app accessible')
    assert.equal(recommendCandidates([local, community], query)[0].item.objectID, community.objectID)
    assert.equal(recommendCandidates([community, local], query)[0].item.objectID, community.objectID)
  })
  it('prefers explicit stack mentions over popularity', () => {
    const results = recommendCandidates([generic, native, wallet, relevant], intent)
    assert.equal(results[0].item.objectID, relevant.objectID)
    assert.ok(!results.some((r) => r.item.objectID === native.objectID))
  })
  it('marks unknown stack support as partial instead of verified', () => {
    const [result] = recommendCandidates([generic], intent)
    assert.equal(result.partial, true)
    assert.deepEqual(result.technologies, [])
  })
  it('only returns retrieved IDs, evidence, and source-provided install commands', () => {
    const [result] = recommendCandidates([relevant], intent)
    assert.equal(result.item.objectID, relevant.objectID)
    assert.equal(result.item.installCommand, undefined)
    assert.ok(result.evidence.every((e) => (relevant[e.field] ?? '').includes(e.excerpt)))
  })
  it('keeps an exact-name lookup first', () => {
    const named = doc('web-accessibility', 'Web accessibility reviews.')
    assert.equal(recommendCandidates([generic, named], interpretTask('web-accessibility'))[0].item.objectID, named.objectID)
  })
  it('groups exact long source descriptions but not merely same-named tools', () => {
    const description = 'Audit accessibility with WCAG checks, keyboard navigation testing, focus management, and screen reader inspection.'
    const results = recommendCandidates([doc('same', description, { objectID: 'one' }), doc('same', description, { objectID: 'two' }), doc('three', 'WCAG accessibility audit for a different workflow.')], intent)
    assert.equal(results.length, 2)
    assert.equal(results[0].alternatives, 1)
  })
  it('includes complementary resources for compound tasks', () => {
    const results = recommendCandidates([
      doc('design-1', 'Frontend design for React interfaces.'),
      doc('design-2', 'UI design for React components.'),
      doc('tests', 'End-to-end testing with Playwright.'),
    ], interpretTask('Design my interface and test it with Playwright'), 2)
    assert.ok(results.some((r) => r.item.name === 'tests'))
  })
  it('puts a named testing tool ahead of generic test setup', () => {
    const results = recommendCandidates([doc('mutation-testing', 'Setup mutation testing for code quality.'), doc('webapp-testing', 'Test local web applications using Playwright.')], interpretTask('Test my application with Playwright end-to-end tests'))
    assert.equal(results[0].item.name, 'webapp-testing')
  })
  it('does not recommend a bundle alongside a skill it already contains', () => {
    const bundle = doc('bundle', 'Frontend design and accessible components.', { type: 'plugin' })
    const child = doc('child', 'Frontend design and accessible components for React.', { parentPluginId: bundle.objectID })
    assert.equal(recommendCandidates([bundle, child], interpretTask('Design a React interface')).length, 1)
  })
  it('returns no recommendation for an unsupported request', () => {
    assert.deepEqual(recommendCandidates([relevant], interpretTask('teleport unicorns to Jupiter')), [])
  })
  it('excludes stated paid dependencies and keeps unknown cost marked for review', () => {
    const results = recommendCandidates([doc('paid-auditor', 'Accessibility auditing. Requires a paid subscription.'), generic], interpretTask('Accessibility auditing without paid dependencies'))
    assert.deepEqual(results.map((r) => r.item.name), [generic.name])
    assert.equal(results[0].partial, true)
  })
  it('does not recommend a known API-key requirement when credentials are excluded', () => {
    assert.deepEqual(recommendCandidates([doc('cloud-auditor', 'Accessibility auditing requires an API key.')], interpretTask('Accessibility auditing without API keys')), [])
  })
})

describe('suggested collections', () => {
  const docs = [
    doc('seo-keywords', 'SEO keyword research'),
    doc('seo-pages', 'SEO indexing evidence'),
    doc('seo-compare', 'SEO competitor analysis'),
    doc('seo-general', 'SEO tools'),
  ]
  const ranked = recommendCandidates(docs, interpretTask('SEO'))
  it('selects distinct resources for complementary SEO jobs', () => {
    const kit = suggestCollection('SEO', ranked)
    assert.equal(kit?.title, 'SEO toolkit')
    assert.deepEqual(kit.members.map(m => m.role), ['Research keywords', 'Improve existing pages', 'Compare competitors'])
    assert.equal(new Set(kit.members.map(m => m.recommendation.item.objectID)).size, 3)
  })
  it('requires at least two recommendations', () => {
    assert.equal(suggestCollection('SEO', ranked.slice(0, 1)), null)
    assert.equal(suggestCollection('SEO', []), null)
  })
})


describe('design topic relevance', () => {
  it('understands broad design queries and frontend questions', () => {
    assert.equal(broadCapability('design'), 'design')
    assert.equal(broadCapability('design skills'), 'design')
    assert.equal(broadCapability('frontend design plugins'), 'design')
    assert.equal(broadCapability('frontend-design-pro'), undefined)
    assert.ok(interpretTask('How can I design a polished frontend?').capabilities.includes('design'))
  })
  it('keeps unrelated merchandise and database design outside UI recommendations', () => {
    const rows = recommendCandidates([
      doc('shirts', 'Design t-shirts and print merchandise.', { stars: 9999999 }),
      doc('database', 'Design database schemas.', { stars: 9999999 }),
      doc('impeccable', 'The design vocabulary for your coding agent.', { stars: 10000 }),
      doc('emil-design-eng', 'Frontend engineering and interface design guidance.', { stars: 5000 }),
    ], interpretTask('design'))
    assert.equal(rows.length, 2)
    assert.ok(rows.every(r => ['impeccable', 'emil-design-eng'].includes(r.item.name)))
  })
  it('keeps dedicated accessibility expertise above a popular general toolkit', () => {
    const general = doc('design-kit', 'Frontend design, UI interfaces, accessibility and animation.', { stars: 1000000 })
    const specialist = doc('accessibility-specialist', 'WCAG accessibility audits and keyboard navigation.')
    assert.equal(recommendCandidates([general, specialist], interpretTask('Audit my app accessibility'))[0].item.name, 'accessibility-specialist')
  })
  it('uses bounded popularity for equally relevant matches without overwhelming framework fit', () => {
    const generic = doc('popular', 'Frontend design for web interfaces.', { stars: 1000000 })
    const specific = doc('react', 'Frontend design for React interfaces.')
    assert.equal(recommendCandidates([specific, generic], interpretTask('design'))[0].item.name, 'popular')
    assert.equal(recommendCandidates([generic, specific], interpretTask('Design my React frontend'))[0].item.name, 'react')
  })
})


describe('theme preferences', () => {
  const theme = (name: string, appearance: 'dark' | 'light' | 'both', kind: 'desktop' | 'terminal', description = '') =>
    doc(name, description, { type: 'theme', appearance, category: kind, sourceUrl: 'https://github.com/example/' + name })
  const docs = [
    theme('dark-desktop', 'dark', 'desktop', 'An animated blue background.'),
    theme('light-desktop', 'light', 'desktop', 'A plain white background.'),
    theme('pastel-terminal', 'both', 'terminal', 'Pastel colors for the terminal.'),
  ]
  it('answers the dark-theme suggested question using appearance metadata', async () => {
    const { recommendThemes } = await import('./theme-discovery.ts')
    const rows = recommendThemes(docs, 'What dark themes can I try?')
    assert.deepEqual(rows.map(r => r.item.name), ['dark-desktop', 'pastel-terminal'])
    assert.equal(rows[0].item.url, docs[0].sourceUrl)
  })
  it('answers the pastel suggested question from source descriptions', async () => {
    const { recommendThemes } = await import('./theme-discovery.ts')
    assert.deepEqual(recommendThemes(docs, 'Which themes use pastel colors?').map(r => r.item.name), ['pastel-terminal'])
  })
  it('respects terminal and desktop filters and conflicting requests', async () => {
    const { recommendThemes } = await import('./theme-discovery.ts')
    assert.equal(recommendThemes(docs, 'dark terminal theme')[0].item.name, 'pastel-terminal')
    assert.deepEqual(recommendThemes(docs, 'dark terminal theme', 'desktop'), [])
  })
  it('handles animation preferences and unsupported colors honestly', async () => {
    const { recommendThemes } = await import('./theme-discovery.ts')
    assert.equal(recommendThemes(docs, 'animated blue desktop theme')[0].item.name, 'dark-desktop')
    assert.ok(recommendThemes(docs, 'dark theme without animation').every(r => r.item.name !== 'dark-desktop'))
    assert.deepEqual(recommendThemes(docs, 'ultraviolet terminal theme'), [])
  })
})

describe('specific discovery requests', () => {
  for (const [query, description, unrelated] of [
    ['How can I test with Playwright?', 'Playwright browser testing', 'Cypress testing'],
    ['Android design', 'Jetpack Compose UI design', 'SwiftUI interface design'],
    ['How can I design a game?', 'Gameplay and level design', 'Frontend design'],
    ['Extract PDF tables', 'PDF extraction', 'PowerPoint slides'],
    ['How can I design a native iOS app?', 'SwiftUI components', 'Android UI design'],
  ]) {
    it(query, () => {
      const rows = recommendCandidates([doc('popular', unrelated, { stars: 100000 }), doc('specialist', description)], interpretTask(query))
      assert.deepEqual(rows.map(row => row.item.name), ['specialist'])
    })
  }
})

describe('production catalog regressions', () => {
  it('matches software workflows without matching buildings or licensing', () => {
    const rows = recommendCandidates([
      doc('design-building-types', 'Architectural plans for buildings'),
      doc('license-keys', 'Issue software license keys'),
      doc('dev-team', 'Full-stack development workflow for shipping features'),
    ], interpretTask('plugins for building software'))
    assert.deepEqual(rows.map(r => r.item.name), ['dev-team'])
  })
  it('prefers Android UI guidance over device debugging', () => {
    const rows = recommendCandidates([
      doc('android-adb', 'Inspect Android apps for debugging'),
      doc('compose', 'Material Design and Jetpack Compose components'),
    ], interpretTask('Android design'))
    assert.deepEqual(rows.map(r => r.item.name), ['compose'])
  })
  it('keeps indexed snippets valid when emoji cross the truncation boundary', () => {
    const item = enrichDocument(doc('sample', 'a'.repeat(699) + '🌟'))
    assert.ok(!JSON.stringify(item).includes('\\ud83c'))
  })
})

describe('web development discovery', () => {
  it('returns additional matching tools without padding results with generic web mentions', () => {
    const candidates = [
      doc('web', 'Web search and development news', { stars: 200000 }),
      ...Array.from({ length: 20 }, (_, i) => doc('tool-' + i, 'Build applications with SvelteKit.')),
      doc('web-development-agents', 'Full stack web development and React components'),
    ]
    const rows = recommendCandidates(candidates, interpretTask('plugins for web development'), 60)
    assert.equal(rows.length, 21)
    assert.equal(rows[0].item.name, 'web-development-agents')
    assert.ok(!rows.some(row => row.item.name === 'web'))
  })
})
