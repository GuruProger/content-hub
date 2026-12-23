import { describe, expect, it } from "vitest";
import { buildFeedUrl } from "./feed";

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
