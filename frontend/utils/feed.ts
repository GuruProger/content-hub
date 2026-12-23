/**
 * Build the public RSS feed URL from the configured API base.
 */
export function buildFeedUrl(apiBase: string): string {
  const base = (apiBase || "").trim().replace(/\/+$/, "");
  return base ? `${base}/feed.xml` : "/feed.xml";
}
