import { describe, expect, it } from "vitest";
import { coverDataUri, coverFormData, MAX_COVER_BYTES, validateCoverFile } from "./covers";

const PNG_BASE64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==";

describe("coverDataUri", () => {
  it("builds a data URI from raw base64", () => {
    expect(coverDataUri(PNG_BASE64)).toBe(`data:image/png;base64,${PNG_BASE64}`);
  });

  it("keeps valid data URIs and blob URLs", () => {
    const dataUri = `data:image/jpeg;base64,${PNG_BASE64}`;
    expect(coverDataUri(dataUri)).toBe(dataUri);
    expect(coverDataUri("blob:http://localhost/abc")).toBe("blob:http://localhost/abc");
  });

  it("rejects empty and invalid values", () => {
    expect(coverDataUri(null)).toBeNull();
    expect(coverDataUri("")).toBeNull();
    expect(coverDataUri("not an image")).toBeNull();
    expect(coverDataUri("data:text/html;base64,PGgxPg==")).toBeNull();
  });
});

describe("validateCoverFile", () => {
  it("accepts supported image types within the size limit", () => {
    expect(validateCoverFile({ type: "image/png", size: 1024 })).toBeNull();
    expect(validateCoverFile({ type: "IMAGE/JPEG", size: MAX_COVER_BYTES })).toBeNull();
  });

  it("rejects unsupported types and oversized files", () => {
    expect(validateCoverFile({ type: "image/bmp", size: 1024 })).toContain("Unsupported image format");
    expect(validateCoverFile({ type: "image/png", size: MAX_COVER_BYTES + 1 })).toContain("5 MB");
  });
});

describe("coverFormData", () => {
  it("appends the file under the cover field", () => {
    const file = new File(["image"], "cover.png", { type: "image/png" });
    const form = coverFormData(file);
    expect(form.get("cover")).toBe(file);
  });
});
