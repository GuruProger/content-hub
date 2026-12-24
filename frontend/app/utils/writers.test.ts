import { describe, expect, it } from "vitest";
import {
  buildWritersApiQuery,
  buildWritersRouteQuery,
  normalizeWriterSearch,
  publishedStoriesLabel,
  writersCountLabel,
} from "./writers";

describe("writers directory helpers", () => {
  it("normalizes query strings by trimming and capping length", () => {
    expect(normalizeWriterSearch("  Systems writer  ")).toBe("Systems writer");
    expect(normalizeWriterSearch(undefined)).toBe("");
    expect(normalizeWriterSearch(42)).toBe("");
    expect(normalizeWriterSearch("x".repeat(250))).toHaveLength(200);
  });

  it("builds API queries with page offsets and optional search", () => {
    expect(buildWritersApiQuery({ limit: 12, page: 3, q: "  rust " })).toEqual({
      limit: 12,
      offset: 24,
      q: "rust",
    });
    expect(buildWritersApiQuery({ limit: 12, page: 1 })).toEqual({
      limit: 12,
      offset: 0,
    });
    expect(buildWritersApiQuery({ limit: 12, page: -2, q: "   " })).toEqual({
      limit: 12,
      offset: 0,
    });
  });

  it("builds route query objects with trimmed search", () => {
    expect(buildWritersRouteQuery("  node  ")).toEqual({ q: "node" });
    expect(buildWritersRouteQuery("   ")).toEqual({});
  });

  it("formats counts with singular and plural labels", () => {
    expect(writersCountLabel(0)).toBe("0 writers");
    expect(writersCountLabel(1)).toBe("1 writer");
    expect(writersCountLabel(12)).toBe("12 writers");
    expect(publishedStoriesLabel(0)).toBe("0 published stories");
    expect(publishedStoriesLabel(1)).toBe("1 published story");
    expect(publishedStoriesLabel(5)).toBe("5 published stories");
    expect(publishedStoriesLabel(-3)).toBe("0 published stories");
  });
});
