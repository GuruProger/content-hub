export type ArticleBlock =
  | { type: "paragraph"; text: string }
  | { type: "heading"; text: string }
  | { type: "quote"; text: string }
  | { type: "code"; text: string; lang: string };

export interface TableOfContentsEntry {
  id: string;
  text: string;
  blockIndex: number;
}

/** Turn heading text into a stable, URL-safe anchor id. */
export function slugifyHeading(text: string): string {
  const slug = (text || "")
    .toLowerCase()
    .trim()
    .replace(/[^\p{L}\p{N}\s-]/gu, "")
    .replace(/\s+/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-+|-+$/g, "");
  return slug || "section";
}

/**
 * Reading progress as a whole percentage (0–100) for the current scroll
 * position. Returns 0 when the page cannot scroll or values are invalid.
 */
export function readingProgressPercent(
  scrollY: number,
  scrollHeight: number,
  viewportHeight: number,
): number {
  const scrollable = scrollHeight - viewportHeight;
  if (!Number.isFinite(scrollable) || scrollable <= 0) return 0;
  const ratio = scrollY / scrollable;
  if (!Number.isFinite(ratio) || ratio <= 0) return 0;
  return Math.round(Math.min(1, ratio) * 100);
}

/** Prefix shared by generated heading anchors to avoid static page ids. */
export const HEADING_ID_PREFIX = "article-heading-";

/**
 * Collect heading anchors for an article body. Every generated id is prefixed
 * with `article-heading-` so it cannot collide with static ids on the page
 * (`comments`, `related-title`, …). Duplicate headings (including headings that
 * already end in `-2`, `-3`, …) get the next free deterministic suffix.
 */
export function buildTableOfContents(
  content: string | null | undefined,
  blocks: ArticleBlock[] = parseArticleContent(content),
): TableOfContentsEntry[] {
  const used = new Set<string>();
  const entries: TableOfContentsEntry[] = [];
  blocks.forEach((block, blockIndex) => {
    if (block.type !== "heading") return;
    const base = `${HEADING_ID_PREFIX}${slugifyHeading(block.text)}`;
    let id = base;
    let suffix = 2;
    while (used.has(id)) {
      id = `${base}-${suffix}`;
      suffix += 1;
    }
    used.add(id);
    entries.push({ id, text: block.text, blockIndex });
  });
  return entries;
}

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
      blocks.push({ type: "heading", text: (heading[1] ?? "").trim() });
      continue;
    }

    paragraph.push(line);
  }

  if (inCode) flushCode();
  flushParagraph();
  flushQuote();
  return blocks;
}
