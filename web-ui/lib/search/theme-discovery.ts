import type { Theme } from '../themes'
import { makeObjectID, urlForDocument, type SearchDocument } from './search-types.ts'
import type { Recommendation } from './discovery'

export function themeToSearchDocument(theme: Theme): SearchDocument {
  const appearances = theme.appearance === 'both' ? ['dark', 'light', 'both'] : [theme.appearance || '']
  return {
    objectID: makeObjectID('theme', theme.slug), type: 'theme', slug: theme.slug,
    name: theme.name, description: theme.description, category: theme.kind, categories: [theme.kind],
    appearance: theme.appearance,
    tags: ['theme', theme.kind, theme.author, ...appearances].filter(Boolean),
    stars: 0, installs: 0, updatedAt: 0,
    sourceUrl: 'https://github.com/' + theme.repo + (theme.path ? '/tree/main/' + theme.path : ''),
    url: urlForDocument('theme', theme.slug, theme.name),
  }
}

const FILLER = new Set('what which how can could would should i we you my me our want need like find show recommend recommendations suggest some any a an the theme themes color colors colour colours palette palettes scheme schemes mode modes use uses using try please for of to with and or that is are be app apps claude code best good nice look looking in on work works run runs support supports appearance background backgrounds coding programming development'.split(' '))
const DESCRIPTORS: Record<string, RegExp> = {
  animated: /\b(animat\w*|moving|swaying|drifting|spinning|swim\w*|breathing|walking)\b/i,
  blue: /\b(blue|navy|cyan|cyanotype)\b/i,
  pastel: /\bpastel\b/i,
}

/** Theme recommendations use the curated catalog's appearance, surface and
 * descriptions. Generic tool capability requirements do not apply to themes. */
export function recommendThemes(docs: SearchDocument[], query: string, category = 'all', limit = 5): Recommendation[] {
  const words: string[] = query.toLowerCase().match(/[a-z0-9][a-z0-9.+-]*/g) || []
  const negative = new Set([...query.toLowerCase().matchAll(/\b(?:without|not|no)\s+(dark|light|animated|animations?)\b/g)].map(match => /^animat/.test(match[1]) ? 'animated' : match[1]))
  const dark = words.includes('dark') && !negative.has('dark')
  const light = words.includes('light') && !negative.has('light')
  const appearance = dark && light ? 'both' : dark ? 'dark' : light ? 'light' : undefined
  const terminal = words.some(word => ['terminal', 'cli', 'command-line'].includes(word))
  const desktop = words.includes('desktop')
  const kind = terminal && desktop ? undefined : terminal ? 'terminal' : desktop ? 'desktop' : undefined
  const tokens = [...new Set(words
    .filter(word => !FILLER.has(word) && !['dark', 'light', 'both', 'desktop', 'terminal', 'cli', 'command-line', 'without', 'not', 'no'].includes(word))
    .map(word => /^(?:animation|animations|animate|animated)$/.test(word) ? 'animated' : word))]
    .filter(word => !negative.has(word))
  const matches = (text: string, token: string) => DESCRIPTORS[token]?.test(text) ?? text.includes(token)

  return docs.filter(doc => {
    if (doc.type !== 'theme') return false
    if (category !== 'all' && doc.category !== category) return false
    if (kind && doc.category !== kind) return false
    if (appearance === 'both' && doc.appearance !== 'both') return false
    if (appearance && appearance !== 'both' && ![appearance, 'both'].includes(doc.appearance || '')) return false
    if ([...negative].some(term => term === 'animated'
      ? DESCRIPTORS.animated.test(doc.description)
      : [term, 'both'].includes(doc.appearance || ''))) return false
    const text = (doc.name + ' ' + doc.description).toLowerCase()
    return tokens.every(token => matches(text, token))
  }).map(doc => {
    const reasons = [doc.category === 'terminal' ? 'Runs in the Claude Code terminal.' : 'Runs in the Claude desktop app.']
    if (appearance) reasons.push(doc.appearance === 'both' ? 'Supports both light and dark appearance.' : 'Supports ' + doc.appearance + ' appearance.')
    if (tokens.length) reasons.push('Its name or description matches ' + tokens.join(', ') + '.')
    const score = (doc.name.toLowerCase() === query.trim().toLowerCase() ? 100 : 0) +
      tokens.filter(token => matches(doc.name.toLowerCase(), token)).length * 4 +
      (appearance && doc.appearance === appearance ? 2 : 0)
    const recommendation: Recommendation = {
      item: { ...doc, url: doc.sourceUrl || doc.url }, reasons, evidence: [],
      technologies: [], requirements: [], matchedCapabilities: [], alternatives: 0, partial: false,
    }
    return { recommendation, score }
  }).sort((a, b) => b.score - a.score || a.recommendation.item.name.localeCompare(b.recommendation.item.name))
    .slice(0, limit).map(row => row.recommendation)
}
