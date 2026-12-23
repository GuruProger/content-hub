const MAX_SEARCH_LENGTH = 200;

export function normalizeWriterSearch(value: unknown): string {
  if (typeof value !== "string") return "";
  return value.trim().slice(0, MAX_SEARCH_LENGTH);
}

export function buildWritersApiQuery(input: {
  limit: number;
  page: number;
  q?: unknown;
}): Record<string, string | number> {
  const limit = Number.isFinite(input.limit) && input.limit > 0 ? Math.floor(input.limit) : 20;
  const page = Number.isFinite(input.page) && input.page > 0 ? Math.floor(input.page) : 1;
  const query: Record<string, string | number> = {
    limit,
    offset: (page - 1) * limit,
  };
  const q = normalizeWriterSearch(input.q);
  if (q) query.q = q;
  return query;
}

export function buildWritersRouteQuery(q: unknown): Record<string, string> {
  const normalized = normalizeWriterSearch(q);
  return normalized ? { q: normalized } : {};
}

export function writersCountLabel(total: number): string {
  const safe = Math.max(0, Number.isFinite(total) ? Math.floor(total) : 0);
  return `${safe} ${safe === 1 ? "writer" : "writers"}`;
}

export function publishedStoriesLabel(count: number): string {
  const safe = Math.max(0, Number.isFinite(count) ? Math.floor(count) : 0);
  return `${safe} published ${safe === 1 ? "story" : "stories"}`;
}
