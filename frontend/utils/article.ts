export type ArticleBlock =
  | { type: "paragraph"; text: string }
  | { type: "heading"; text: string }
  | { type: "quote"; text: string }
  | { type: "code"; text: string; lang: string };

/**
 * Safe, dependency-free block parser for article bodies.
 * Supports blank-line paragraphs, `## headings`, `> quotes` and ``` fenced code.
 * Output is always rendered as text nodes (never v-html).
 */
export function parseArticleContent(content: string | null | undefined): ArticleBlock[] {
  const source = (content || "").replace(/\r\n/g, "\n");
  const lines = source.split("\n");
  const blocks: ArticleBlock[] = [];
  let paragraph: string[] = [];
  let quote: string[] = [];
  let code: string[] = [];
  let inCode = false;
  let lang = "";

  function flushParagraph(): void {
    const text = paragraph.join("\n").trim();
    if (text) blocks.push({ type: "paragraph", text });
    paragraph = [];
  }

  function flushQuote(): void {
    const text = quote.join("\n").trim();
    if (text) blocks.push({ type: "quote", text });
    quote = [];
  }

  function flushCode(): void {
    if (code.length) blocks.push({ type: "code", lang, text: code.join("\n") });
    code = [];
    lang = "";
  }

  for (const line of lines) {
    if (inCode) {
      if (line.trim() === "```") {
        inCode = false;
        flushCode();
      } else {
        code.push(line);
      }
      continue;
    }

    const fence = line.match(/^\s*```(\S*)\s*$/);
    if (fence) {
      flushParagraph();
      flushQuote();
      inCode = true;
      lang = fence[1] || "";
      continue;
    }

    if (line.trim() === "") {
      flushParagraph();
      flushQuote();
      continue;
    }

    if (line.startsWith(">")) {
      flushParagraph();
      quote.push(line.replace(/^>\s?/, ""));
      continue;
    }
    flushQuote();

    const heading = line.match(/^#{1,3}\s+(.+)$/);
    if (heading) {
      flushParagraph();
      blocks.push({ type: "heading", text: heading[1].trim() });
      continue;
    }

    paragraph.push(line);
  }

  if (inCode) flushCode();
  flushParagraph();
  flushQuote();
  return blocks;
}
