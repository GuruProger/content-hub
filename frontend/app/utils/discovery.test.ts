import { describe, expect, it } from "vitest";
import {
  buildFeedApiQuery,
  buildFeedRouteQuery,
  feedSortParams,
  parseFeedSort,
} from "./discovery";

describe("discovery feed query helpers", () => {
  it("parses sort values with a safe default", () => {
    expect(parseFeedSort("new")).toBe("new");
    expect(parseFeedSort("top")).toBe("top");
    expect(parseFeedSort("updated")).toBe("updated");
    expect(parseFeedSort("rating")).toBe("new");
    expect(parseFeedSort(undefined)).toBe("new");
  });

  it("maps UI sort options to backend sort params", () => {
    expect(feedSortParams("new")).toEqual({ sort_by: "created_at", order: "desc" });
    expect(feedSortParams("top")).toEqual({ sort_by: "like_count", order: "desc" });
    expect(feedSortParams("updated")).toEqual({ sort_by: "updated_at", order: "desc" });
  });

  it("builds compact route queries preserving filters and sort", () => {
    expect(buildFeedRouteQuery({ page: 1, tag: "", q: "", sort: "new" })).toEqual({});
    expect(
      buildFeedRouteQuery({ page: 3, tag: " Engineering ", q: " async ", sort: "top" }),
    ).toEqual({ tag: "engineering", q: "async", sort: "top", page: "3" });
  });

  it("builds API query with search, tag, pagination and content", () => {
    expect(
      buildFeedApiQuery({ limit: 10, page: 2, tag: "Python", q: " streams ", sort: "top" }),
    ).toEqual({
      limit: 10,
      offset: 10,
      sort_by: "like_count",
      order: "desc",
      include_content: "true",
      tags: "python",
      q: "streams",
    });
    expect(buildFeedApiQuery({ limit: 10, page: 1 })).toEqual({
      limit: 10,
      offset: 0,
      sort_by: "created_at",
      order: "desc",
      include_content: "true",
    });
  });
});
