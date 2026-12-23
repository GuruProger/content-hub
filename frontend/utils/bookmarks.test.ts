import { describe, expect, it } from "vitest";
import { ApiError } from "./api-error";
import { pageAfterRemoval, reconcileSaveError } from "./bookmarks";

describe("bookmark helpers", () => {
  it("reconciles already-saved and already-removed conflicts", () => {
    expect(reconcileSaveError(true, new ApiError(400, "Bookmark already exists"))).toBe(true);
    expect(reconcileSaveError(false, new ApiError(404, "Bookmark not found"))).toBe(false);
  });

  it("does not reconcile unrelated failures", () => {
    expect(reconcileSaveError(true, new ApiError(400, "Database integrity error"))).toBeNull();
    expect(reconcileSaveError(true, new ApiError(404, "Article not found"))).toBeNull();
    expect(reconcileSaveError(false, new ApiError(500, "Server error"))).toBeNull();
    expect(reconcileSaveError(true, new Error("network"))).toBeNull();
  });

  it("keeps the page when the list has no following items", () => {
    expect(
      pageAfterRemoval({ page: 1, limit: 10, remainingOnPage: 4, totalAfter: 4 }),
    ).toBeNull();
    expect(
      pageAfterRemoval({ page: 2, limit: 10, remainingOnPage: 3, totalAfter: 13 }),
    ).toBeNull();
  });

  it("refetches the current page to pull in the next item", () => {
    expect(
      pageAfterRemoval({ page: 1, limit: 10, remainingOnPage: 9, totalAfter: 14 }),
    ).toBe(1);
    expect(
      pageAfterRemoval({ page: 2, limit: 10, remainingOnPage: 5, totalAfter: 25 }),
    ).toBe(2);
  });

  it("falls back to the previous page when the last page becomes empty", () => {
    expect(
      pageAfterRemoval({ page: 3, limit: 10, remainingOnPage: 0, totalAfter: 20 }),
    ).toBe(2);
    expect(
      pageAfterRemoval({ page: 2, limit: 10, remainingOnPage: 0, totalAfter: 0 }),
    ).toBeNull();
  });
});
