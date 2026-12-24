export type FeedSort = "new" | "top" | "updated";

export interface FeedQueryState {
  page: number;
  tag: string;
  q: string;
  sort: FeedSort;
}

export const FEED_SORT_OPTIONS: ReadonlyArray<{ value: FeedSort; label: string }> = [
  { value: "new", label: "Newest" },
  { value: "top", label: "Most liked" },
  { value: "updated", label: "Recently updated" },
];

export function parseFeedSort(value: unknown): FeedSort {
  return value === "top" || value === "updated" ? value : "new";
}

export function feedSortParams(sort: FeedSort): {
  sort_by: "created_at" | "like_count" | "updated_at";
  order: "desc";
} {
  if (sort === "top") return { sort_by: "like_count", order: "desc" };
  if (sort === "updated") return { sort_by: "updated_at", order: "desc" };
  return { sort_by: "created_at", order: "desc" };
}

export function buildFeedRouteQuery(state: Partial<FeedQueryState>): Record<string, string> {
  const query: Record<string, string> = {};
  const tag = (state.tag || "").trim().toLowerCase();
  const q = (state.q || "").trim();
  const sort = state.sort || "new";
  const page = state.page && state.page > 1 ? state.page : 1;
  if (tag) query.tag = tag;
  if (q) query.q = q;
  if (sort !== "new") query.sort = sort;
  if (page > 1) query.page = String(page);
  return query;
}

export function buildFeedApiQuery(input: {
  limit: number;
  page: number;
  tag?: string;
  q?: string;
  sort?: FeedSort;
}): Record<string, string | number> {
  const tag = (input.tag || "").trim().toLowerCase();
  const q = (input.q || "").trim();
  const { sort_by, order } = feedSortParams(input.sort || "new");
  const query: Record<string, string | number> = {
    limit: input.limit,
    offset: Math.max(0, input.page - 1) * input.limit,
    sort_by,
    order,
    include_content: "true",
  };
  if (tag) query.tags = tag;
  if (q) query.q = q;
  return query;
}
