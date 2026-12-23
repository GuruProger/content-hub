import { describe, expect, it } from "vitest";
import { buildAuthorFeedUrl, buildFeedUrl, buildTagFeedUrl } from "./feed";

describe("buildFeedUrl", () => {
  it("appends the feed path to an API base", () => {
    expect(buildFeedUrl("http://localhost:8000")).toBe("http://localhost:8000/feed.xml");
  });

  it("normalizes surrounding whitespace and trailing slashes", () => {
    expect(buildFeedUrl("  http://localhost:8000/// ")).toBe("http://localhost:8000/feed.xml");
    expect(buildFeedUrl("https://api.example.com/backend/")).toBe(
      "https://api.example.com/backend/feed.xml",
    );
  });

  it("falls back to a same-origin path for an empty base", () => {
    expect(buildFeedUrl("")).toBe("/feed.xml");
    expect(buildFeedUrl("   ")).toBe("/feed.xml");
  });
});

describe("buildTagFeedUrl", () => {
  it("encodes the normalized tag as a query parameter", () => {
    expect(buildTagFeedUrl("http://localhost:8000", "  Python ")).toBe(
      "http://localhost:8000/feed.xml?tag=python",
    );
    expect(buildTagFeedUrl("", "c++")).toBe("/feed.xml?tag=c%2B%2B");
  });

  it("falls back to the main feed when the tag is blank", () => {
    expect(buildTagFeedUrl("http://localhost:8000", "   ")).toBe(
      "http://localhost:8000/feed.xml",
    );
    expect(buildTagFeedUrl("", "")).toBe("/feed.xml");
  });
});

describe("buildAuthorFeedUrl", () => {
  it("builds an author-filtered feed URL for positive integer ids", () => {
    expect(buildAuthorFeedUrl("http://localhost:8000/", 12)).toBe(
      "http://localhost:8000/feed.xml?user_id=12",
    );
    expect(buildAuthorFeedUrl("", 3)).toBe("/feed.xml?user_id=3");
  });

  it("falls back to the main feed for invalid ids", () => {
    expect(buildAuthorFeedUrl("http://localhost:8000", 0)).toBe(
      "http://localhost:8000/feed.xml",
    );
    expect(buildAuthorFeedUrl("http://localhost:8000", -2)).toBe(
      "http://localhost:8000/feed.xml",
    );
    expect(buildAuthorFeedUrl("http://localhost:8000", 1.5)).toBe(
      "http://localhost:8000/feed.xml",
    );
  });
});
