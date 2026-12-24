import { describe, expect, it } from "vitest";
import {
  avatarDataUri,
  buildExcerpt,
  formatDate,
  formatDateTime,
  initials,
  normalizeApiError,
  parseTags,
  readingTime,
  relativeTime,
  safeRedirectPath,
  stripArticleMarkup,
  validateTags,
} from "./format";

describe("normalizeApiError", () => {
  it("reads a string detail", () => {
    const result = normalizeApiError(409, { detail: "Username or email already exists." });
    expect(result.message).toBe("Username or email already exists.");
  });

  it("reads a field dict detail", () => {
    const result = normalizeApiError(409, {
      detail: { loc: "username", msg: "Username already taken" },
    });
    expect(result.message).toBe("Username already taken");
    expect(result.fields).toEqual({ username: "Username already taken" });
  });

  it("reads validation arrays", () => {
    const result = normalizeApiError(422, {
      detail: [
        { loc: ["body", "email"], msg: "value is not a valid email address" },
        { loc: ["body", "password"], msg: "String should have at least 8 characters" },
      ],
    });
    expect(result.fields.email).toContain("valid email");
    expect(result.fields.password).toContain("at least 8");
    expect(result.message).toContain("; ");
  });

  it("falls back to a status message", () => {
    expect(normalizeApiError(500, null).message).toBe("Server error");
  });
});

describe("parseTags", () => {
  it("trims, lowercases, drops empties and dedupes", () => {
    expect(parseTags(" Python, FastAPI , python, ,  SQLAlchemy ")).toEqual([
      "python",
      "fastapi",
      "sqlalchemy",
    ]);
  });

  it("validates count and length", () => {
    expect(validateTags(["python"])).toBeNull();
    expect(validateTags(["a".repeat(51)])).toContain("50");
    expect(validateTags(Array.from({ length: 21 }, (_, i) => `t${i}`))).toContain("20");
  });
});

describe("initials", () => {
  it("uses first letters of two name parts", () => {
    expect(initials("maria_volkova")).toBe("MV");
    expect(initials("Maria Volkova")).toBe("MV");
  });

  it("falls back to two characters and question mark", () => {
    expect(initials("dev")).toBe("DE");
    expect(initials("")).toBe("?");
  });
});

describe("readingTime", () => {
  it("returns at least one minute", () => {
    expect(readingTime("")).toBe("1 min read");
    expect(readingTime("one two three")).toBe("1 min read");
  });

  it("rounds up by 200 words per minute", () => {
    const words = Array.from({ length: 201 }, () => "word").join(" ");
    expect(readingTime(words)).toBe("2 min read");
  });
});

describe("buildExcerpt", () => {
  it("collapses whitespace and keeps short text", () => {
    expect(buildExcerpt(" hello\n\n  world ")).toBe("hello world");
  });

  it("cuts on a word boundary with an ellipsis", () => {
    const text = "word ".repeat(60);
    const result = buildExcerpt(text, 40);
    expect(result.length).toBeLessThanOrEqual(40);
    expect(result.endsWith("…")).toBe(true);
  });

  it("strips headings, quotes and fenced code before excerpting", () => {
    const text =
      "Lead paragraph.\n\n## Where we started\n\n> A quote.\n\n```js\nconst x = 1;\n```\n\nClosing line.";
    expect(buildExcerpt(text)).toBe("Lead paragraph. A quote. Closing line.");
  });

  it("strips an unclosed code fence to the end of the text", () => {
    const text = "Lead paragraph.\n\n```js\nconst x = 1;\nconsole.log(x);";
    expect(stripArticleMarkup(text)).toBe("Lead paragraph.");
    expect(buildExcerpt(text)).toBe("Lead paragraph.");
  });
});

describe("dates", () => {
  it("formats valid ISO dates", () => {
    expect(formatDate("2026-12-22T12:00:00")).toBe("Dec 22, 2026");
  });

  it("returns empty string for invalid dates", () => {
    expect(formatDate("nope")).toBe("");
  });

  it("formats relative time", () => {
    const now = Date.parse("2026-12-22T12:00:00Z");
    expect(relativeTime("2026-12-22T11:58:00Z", now)).toBe("2m ago");
    expect(relativeTime("2026-12-22T10:00:00Z", now)).toBe("2h ago");
    expect(relativeTime("2026-12-21T12:00:00Z", now)).toBe("1d ago");
  });

  it("treats naive backend UTC timestamps as UTC", () => {
    const now = Date.parse("2026-01-15T10:35:00Z");
    expect(relativeTime("2026-01-15T10:30:00", now)).toBe("5m ago");
    expect(
      relativeTime("2026-01-15T10:30:00.123456", Date.parse("2026-01-15T10:35:00.123456Z")),
    ).toBe("5m ago");
    expect(relativeTime("2026-01-15 10:30:00", now)).toBe("5m ago");
    expect(formatDate("2026-01-15T10:30:00.123456")).toBe("Jan 15, 2026");
  });

  it("leaves explicit offsets alone", () => {
    expect(relativeTime("2026-01-15T10:30:00Z", Date.parse("2026-01-15T10:35:00Z"))).toBe(
      "5m ago",
    );
    expect(relativeTime("2026-01-15T12:30:00+02:00", Date.parse("2026-01-15T10:35:00Z"))).toBe(
      "5m ago",
    );
    expect(relativeTime("2026-01-15T10:30:00+0000", Date.parse("2026-01-15T10:35:00Z"))).toBe(
      "5m ago",
    );
  });

  it("normalizes naive timestamps to UTC across local timezones", () => {
    const originalTz = process.env.TZ;
    try {
      process.env.TZ = "America/New_York";
      expect(new Date("2026-01-15T02:30:00").getTimezoneOffset()).toBe(300);
      // 02:30 UTC is still the previous evening in New York.
      expect(formatDate("2026-01-15T02:30:00")).toBe("Jan 14, 2026");
      expect(formatDateTime("2026-01-15T02:30:00")).toBe("Jan 14, 2026, 21:30");

      process.env.TZ = "Asia/Tokyo";
      expect(new Date("2026-01-15T02:30:00").getTimezoneOffset()).toBe(-540);
      expect(Math.abs(new Date("2026-01-15T02:30:00").getTimezoneOffset())).toBe(540);
      expect(formatDate("2026-01-15T02:30:00")).toBe("Jan 15, 2026");
      expect(formatDateTime("2026-01-15T02:30:00")).toBe("Jan 15, 2026, 11:30");
    } finally {
      if (originalTz === undefined) {
        delete process.env.TZ;
      } else {
        process.env.TZ = originalTz;
      }
    }
  });
});

describe("avatarDataUri", () => {
  const png = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 13]).toString(
    "base64",
  );
  const jpeg = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 0, 16, 74, 70]).toString("base64");
  const gif = Buffer.from("GIF89a\x01\x00\x01\x00", "binary").toString("base64");
  const webp = Buffer.from("RIFF\x00\x00\x00\x00WEBPVP8 ", "binary").toString("base64");

  it("sniffs PNG, JPEG, GIF and WEBP signatures", () => {
    expect(avatarDataUri(png)).toBe(`data:image/png;base64,${png}`);
    expect(avatarDataUri(jpeg)).toBe(`data:image/jpeg;base64,${jpeg}`);
    expect(avatarDataUri(gif)).toBe(`data:image/gif;base64,${gif}`);
    expect(avatarDataUri(webp)).toBe(`data:image/webp;base64,${webp}`);
  });

  it("accepts valid image data uris", () => {
    expect(avatarDataUri(`data:image/png;base64,${png}`)).toBe(`data:image/png;base64,${png}`);
    expect(avatarDataUri(`data:image/jpeg;base64,${jpeg}`)).toBe(`data:image/jpeg;base64,${jpeg}`);
    expect(avatarDataUri(`data:image/jpg;base64,${jpeg}`)).toBe(`data:image/jpg;base64,${jpeg}`);
    expect(avatarDataUri(`data:image/gif;base64,${gif}`)).toBe(`data:image/gif;base64,${gif}`);
    expect(avatarDataUri(`data:image/webp;base64,${webp}`)).toBe(`data:image/webp;base64,${webp}`);
    expect(avatarDataUri("data:IMAGE/PNG;base64,abc")).toBe("data:IMAGE/PNG;base64,abc");
    expect(avatarDataUri("data:image/png;base64,abc")).toBe("data:image/png;base64,abc");
    expect(avatarDataUri("blob:http://localhost:3000/1234")).toBe("blob:http://localhost:3000/1234");
  });

  it("rejects unsafe or invalid data uris and garbage", () => {
    expect(avatarDataUri("blob:")).toBeNull();
    expect(avatarDataUri("blob:with space")).toBeNull();
    expect(avatarDataUri("data:image/svg+xml;base64,PHN2Zz4=")).toBeNull();
    expect(avatarDataUri("data:image/svg+xml;utf8,<svg></svg>")).toBeNull();
    expect(avatarDataUri("data:text/html;base64,PHNjcmlwdD4=")).toBeNull();
    expect(avatarDataUri("data:image/png;base64,")).toBeNull();
    expect(avatarDataUri("data:image/png;base64,!!!!")).toBeNull();
    expect(avatarDataUri("data:image/png;base64,abcde")).toBeNull();
    expect(avatarDataUri("data:image/png;base64,A===")).toBeNull();
    expect(avatarDataUri("")).toBeNull();
    expect(avatarDataUri(null)).toBeNull();
    expect(avatarDataUri("not-base64!!!")).toBeNull();
  });
});

describe("safeRedirectPath", () => {
  it("allows internal paths only", () => {
    expect(safeRedirectPath("/articles/2")).toBe("/articles/2");
    expect(safeRedirectPath("//evil.example")).toBe("/");
    expect(safeRedirectPath("https://evil.example")).toBe("/");
    expect(safeRedirectPath(undefined)).toBe("/");
  });
});
