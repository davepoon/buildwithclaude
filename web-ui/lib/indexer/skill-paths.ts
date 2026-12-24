/** Prefer canonical skill files and collapse identical compatibility copies. */
export function selectSkillPaths(entries: { path: string; sha?: string }[]): string[] {
  const priority = (path: string) => /^(skills?\/)/.test(path) ? 0 : /^\.agents\/skills\//.test(path) ? 1 : 2
  const canonical = entries.filter(entry => /^skills?\//.test(entry.path) && entry.path.endsWith('SKILL.md'))
  const candidates = canonical.length ? canonical : entries
  const files = candidates.filter(entry => entry.path.endsWith('SKILL.md') && !/(^|\/)(?:tests?|fixtures|node_modules)\//.test(entry.path))
    .sort((a, b) => priority(a.path) - priority(b.path) || a.path.localeCompare(b.path))
  const seen = new Set<string>()
  return files.filter(entry => {
    const key = entry.sha || entry.path
    if (seen.has(key)) return false
    seen.add(key)
    return true
  }).map(entry => entry.path)
}
