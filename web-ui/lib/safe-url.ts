/** Marketplace manifests are third-party input: only http(s) URLs may become links. */
export function httpUrl(value?: string | null): string | undefined {
  return value && /^https?:\/\//i.test(value.trim()) ? value.trim() : undefined
}

/** Link to the exact folder being installed when the catalog pins a GitHub subdirectory. */
export function pluginRepositoryUrl(repository: unknown, source: unknown): string | undefined {
  const root = typeof repository === 'string' ? httpUrl(repository) : undefined
  if (!root || !/^https:\/\/github\.com\/[\w-]+\/[\w-][\w.-]*$/.test(root)) return root
  if (!source || typeof source !== 'object') return root

  const { source: kind, url, sha, path } = source as Record<string, unknown>
  if (kind !== 'git-subdir' || url !== `${root}.git`) return root
  if (typeof sha !== 'string' || !/^[0-9a-f]{40}$/.test(sha)) return root
  if (typeof path !== 'string' || !path.split('/').every(part => /^[\w-][\w.-]*$/.test(part))) return root
  return `${root}/tree/${sha}/${path}`
}
