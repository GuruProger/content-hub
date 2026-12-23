import { describe, expect, it } from "vitest";
import { buildTableOfContents, parseArticleContent, readingProgressPercent, slugifyHeading } from "./article";

describe("parseArticleContent", () => {
  it("splits paragraphs on blank lines", () => {
    const blocks = parseArticleContent("First line\nsame paragraph.\n\nSecond paragraph.");
    expect(blocks).toEqual([
      { type: "paragraph", text: "First line\nsame paragraph." },
      { type: "paragraph", text: "Second paragraph." },
    ]);
  });

  it("handles headings, quotes and fenced code", () => {
    const blocks = parseArticleContent(
      "# Title\n\n> A quote\n> continued\n\n## Where We Started\n\nText\n\n```python\nprint('hi')\n```\n\nAfter.",
    );
    expect(blocks).toEqual([
      { type: "heading", text: "Title" },
      { type: "quote", text: "A quote\ncontinued" },
      { type: "heading", text: "Where We Started" },
      { type: "paragraph", text: "Text" },
      { type: "code", lang: "python", text: "print('hi')" },
      { type: "paragraph", text: "After." },
    ]);
  });

  it("keeps an unterminated fence as code", () => {
    const blocks = parseArticleContent("Before\n\n```js\nconst x = 1;");
    expect(blocks[1]).toEqual({ type: "code", lang: "js", text: "const x = 1;" });
  });

  it("returns no blocks for empty input", () => {
    expect(parseArticleContent("")).toEqual([]);
    expect(parseArticleContent(null)).toEqual([]);
  });
});

describe("slugifyHeading", () => {
  it("normalizes punctuation, case and whitespace", () => {
    expect(slugifyHeading("  Where We Started  ")).toBe("where-we-started");
    expect(slugifyHeading("Q&A: Rust + Python!")).toBe("qa-rust-python");
    expect(slugifyHeading("!!!")).toBe("section");
    expect(slugifyHeading("Привет мир")).toBe("привет-мир");
  });
});

describe("buildTableOfContents", () => {
  const content = [
    "# Intro",
    "",
    "Body text.",
    "",
    "## Setup & Config",
    "",
    "> quote",
    "",
    "## Setup & Config",
    "",
    "```python",
    "## not a heading",
    "```",
    "",
    "### Summary",
  ].join("\n");

  it("collects headings with block indexes and unique ids", () => {
    const blocks = parseArticleContent(content);
    const toc = buildTableOfContents(content, blocks);
    expect(toc).toEqual([
      { id: "intro", text: "Intro", blockIndex: 0 },
      { id: "setup-config", text: "Setup & Config", blockIndex: 2 },
      { id: "setup-config-2", text: "Setup & Config", blockIndex: 4 },
      { id: "summary", text: "Summary", blockIndex: 6 },
    ]);
    for (const entry of toc) {
      const block = blocks[entry.blockIndex];
      expect(block?.type).toBe("heading");
      expect(block?.text).toBe(entry.text);
    }
  });

  it("returns an empty list when there are no headings", () => {
    expect(buildTableOfContents("Just text.\n\nAnother paragraph.")).toEqual([]);
    expect(buildTableOfContents("")).toEqual([]);
    expect(buildTableOfContents(null)).toEqual([]);
  });
});

describe("readingProgressPercent", () => {
  it("maps scroll position to a clamped whole percentage", () => {
    expect(readingProgressPercent(0, 3000, 1000)).toBe(0);
    expect(readingProgressPercent(1000, 3000, 1000)).toBe(50);
    expect(readingProgressPercent(2000, 3000, 1000)).toBe(100);
    expect(readingProgressPercent(2500, 3000, 1000)).toBe(100);
    expect(readingProgressPercent(-40, 3000, 1000)).toBe(0);
  });

  it("returns zero for pages that cannot scroll or invalid numbers", () => {
    expect(readingProgressPercent(100, 800, 1000)).toBe(0);
    expect(readingProgressPercent(Number.NaN, 3000, 1000)).toBe(0);
    expect(readingProgressPercent(10, Number.POSITIVE_INFINITY, 1000)).toBe(0);
  });
});
