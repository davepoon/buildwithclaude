/** Marketplace manifests are third-party input: only http(s) URLs may become links. */
export function httpUrl(value?: string | null): string | undefined {
  return value && /^https?:\/\//i.test(value.trim()) ? value.trim() : undefined
}
