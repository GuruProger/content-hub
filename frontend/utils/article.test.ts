import { describe, expect, it } from "vitest";
import { parseArticleContent } from "./article";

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
