import { isApiError } from "./api-error";

/**
 * Reconcile an optimistic save/unsave action with a conflicting backend state.
 *
 * Returns the corrected state when the error means the desired state already
 * holds (400 "already exists" after saving, 404 after unsaving), or null when
 * the error should be surfaced as a real failure.
 */
export function reconcileSaveError(wantSaved: boolean, error: unknown): boolean | null {
  if (!isApiError(error)) return null;
  if (wantSaved && error.status === 400 && /already exists/i.test(error.message)) {
    return true;
  }
  if (!wantSaved && error.status === 404) {
    return false;
  }
  return null;
}

/**
 * Compute the page to reload after removing an item from a paginated list.
 *
 * Returns null when the current page can keep its remaining items; otherwise
 * returns the page whose data should be refetched (the same page to fill the
 * gap from the next page, or the previous page when the last page emptied).
 */
export function pageAfterRemoval(input: {
  page: number;
  limit: number;
  remainingOnPage: number;
  totalAfter: number;
}): number | null {
  if (input.totalAfter === 0) return null;
  const maxPage = Math.max(1, Math.ceil(input.totalAfter / input.limit));
  if (input.page > maxPage) return maxPage;
  const endIndex = (input.page - 1) * input.limit + input.remainingOnPage;
  if (endIndex < input.totalAfter) return input.page;
  return null;
}
