import type { SearchContentType } from './search-types'

export type SearchSort = 'relevance' | 'stars' | 'installs' | 'updated' | 'newest' | 'oldest' | 'name' | 'name-desc'
export interface SearchFilters {
  type?: SearchContentType | 'all'
  types?: SearchContentType[]
  category?: string
  marketplace?: string
  marketplaceId?: string
  event?: string
  sourceRegistry?: string
  verification?: string
  capability?: string
  technology?: string
}

export function buildSearchFilter(opts: SearchFilters): (string | string[])[] {
  const filters: (string | string[])[] = []
  const exact = (field: string, value?: string) => {
    if (value && value !== 'all') filters.push(`${field} = ${JSON.stringify(value)}`)
  }
  exact('type', opts.type)
  if (opts.types?.length) filters.push(opts.types.map((type) => `type = ${JSON.stringify(type)}`))
  const categories = opts.category?.split(',').map((c) => c.trim()).filter(Boolean) ?? []
  if (categories.length) filters.push(categories.map((c) => `categories = ${JSON.stringify(c)}`))
  if (opts.marketplaceId && opts.marketplaceId !== 'all') {
    const value = JSON.stringify(opts.marketplaceId)
    filters.push([`marketplaceId = ${value}`, `marketplace = ${value}`])
  } else exact('marketplace', opts.marketplace)
  exact('event', opts.event)
  exact('sourceRegistries', opts.sourceRegistry)
  exact('verification', opts.verification)
  exact('technologies', opts.technology)
  exact('capabilities', opts.capability)
  return filters
}

export function buildSearchSort(sort?: SearchSort): string[] | undefined {
  switch (sort) {
    case 'stars': return ['stars:desc', 'objectID:asc']
    case 'installs': return ['installs:desc', 'objectID:asc']
    case 'newest':
    case 'updated': return ['updatedAt:desc', 'objectID:asc']
    case 'oldest': return ['updatedAt:asc', 'objectID:asc']
    case 'name': return ['name:asc', 'objectID:asc']
    case 'name-desc': return ['name:desc', 'objectID:asc']
    default: return undefined
  }
}
