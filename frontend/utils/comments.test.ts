import { describe, expect, it } from "vitest";
import { commentPreview } from "./comments";

describe("commentPreview", () => {
  it("returns short comments trimmed without adding an ellipsis", () => {
    expect(commentPreview("  Short thought  ")).toBe("Short thought");
    expect(commentPreview("Line one\nline two")).toBe("Line one\nline two");
  });

  it("truncates long comments to the limit with an ellipsis", () => {
    const long = "word ".repeat(80);
    const preview = commentPreview(long);
    expect(preview.length).toBeLessThanOrEqual(240);
    expect(preview.endsWith("…")).toBe(true);
    expect(preview.endsWith(" …")).toBe(false);
  });

  it("handles empty content and custom limits", () => {
    expect(commentPreview("   ")).toBe("");
    expect(commentPreview("abcdefghij", 6)).toBe("abcde…");
    expect(commentPreview("abc", 1)).toBe("…");
  });
});
