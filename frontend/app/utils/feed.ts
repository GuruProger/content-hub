/**
 * Build the public RSS feed URL from the configured API base.
 */
export function buildFeedUrl(apiBase: string): string {
  const base = (apiBase || "").trim().replace(/\/+$/, "");
  return base ? `${base}/feed.xml` : "/feed.xml";
}

/**
 * Build the RSS feed URL filtered to one tag. A blank tag falls back to the main feed.
 */
export function buildTagFeedUrl(apiBase: string, tag: string): string {
  const normalized = (tag || "").trim().toLowerCase();
  if (!normalized) return buildFeedUrl(apiBase);
  return `${buildFeedUrl(apiBase)}?tag=${encodeURIComponent(normalized)}`;
}

/**
 * Build the RSS feed URL for one author's published stories. Invalid ids fall
 * back to the main feed.
 */
export function buildAuthorFeedUrl(apiBase: string, userId: number): string {
  const base = buildFeedUrl(apiBase);
  if (!Number.isInteger(userId) || userId <= 0) return base;
  return `${base}?user_id=${userId}`;
}
