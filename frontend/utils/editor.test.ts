import { describe, expect, it } from "vitest";
import {
  draftFields,
  draftStatusText,
  draftStorageKey,
  formatDraftTime,
  isArticleDirty,
  isSameEditorFields,
  parseStoredDraft,
  restorableDraft,
  serializeDraft,
  type EditorFields,
} from "./editor";

const BASE: EditorFields = {
  title: "Draft title",
  content: "First paragraph.\n\n## Heading",
  tags: ["python", "fastapi"],
  is_published: false,
};

describe("editor draft helpers", () => {
  it("builds isolated storage keys per user and article", () => {
    expect(draftStorageKey(2, null)).toBe("content-hub:article-draft:2:new");
    expect(draftStorageKey(2, 15)).toBe("content-hub:article-draft:2:15");
    expect(draftStorageKey(3, 15)).not.toBe(draftStorageKey(2, 15));
  });

  it("round-trips a saved draft", () => {
    const raw = serializeDraft(BASE, 1700000000000);
    expect(parseStoredDraft(raw)).toEqual({ ...BASE, savedAt: 1700000000000 });
  });

  it("rejects missing, malformed, or out-of-bounds drafts", () => {
    expect(parseStoredDraft(null)).toBeNull();
    expect(parseStoredDraft("{")).toBeNull();
    expect(parseStoredDraft(JSON.stringify({ title: "only title" }))).toBeNull();
    expect(
      parseStoredDraft(
        JSON.stringify({
          ...BASE,
          savedAt: 1700000000000,
          tags: ["ok", ""],
        }),
      ),
    ).toBeNull();
    expect(
      parseStoredDraft(
        JSON.stringify({
          ...BASE,
          savedAt: 1700000000000,
          is_published: "yes",
        }),
      ),
    ).toBeNull();
    expect(
      parseStoredDraft(
        JSON.stringify({
          ...BASE,
          savedAt: Number.NaN,
        }),
      ),
    ).toBeNull();
  });

  it("detects dirty changes across fields and tags", () => {
    expect(isSameEditorFields(BASE, { ...BASE, tags: [...BASE.tags] })).toBe(true);
    expect(isArticleDirty(BASE, { ...BASE })).toBe(false);
    expect(isArticleDirty(BASE, { ...BASE, title: "Changed" })).toBe(true);
    expect(isArticleDirty(BASE, { ...BASE, content: "Changed" })).toBe(true);
    expect(isArticleDirty(BASE, { ...BASE, is_published: true })).toBe(true);
    expect(isArticleDirty(BASE, { ...BASE, tags: ["python"] })).toBe(true);
  });

  it("restores only drafts that differ from the saved baseline", () => {
    const stored = { ...BASE, content: "Locally edited", savedAt: 1700000000000 };
    expect(restorableDraft(BASE, null)).toBeNull();
    expect(restorableDraft(BASE, { ...BASE, savedAt: 1700000000000 })).toBeNull();
    expect(restorableDraft(BASE, stored)).toEqual(stored);
    expect(draftFields(stored)).toEqual({ ...BASE, content: "Locally edited" });
  });

  it("formats local draft times and status copy", () => {
    const savedAt = new Date(2026, 0, 1, 9, 5).getTime();
    expect(formatDraftTime(savedAt)).toBe("09:05");
    expect(
      draftStatusText({ dirty: false, draftSavedAt: null, restoredAt: null }),
    ).toBe("");
    expect(
      draftStatusText({ dirty: true, draftSavedAt: null, restoredAt: null }),
    ).toBe("Unsaved changes");
    expect(
      draftStatusText({ dirty: true, draftSavedAt: savedAt, restoredAt: null }),
    ).toBe("Draft saved locally at 09:05");
    expect(
      draftStatusText({ dirty: true, draftSavedAt: savedAt, restoredAt: savedAt }),
    ).toBe("Local draft restored from 09:05");
    expect(
      draftStatusText({
        dirty: true,
        draftSavedAt: null,
        restoredAt: null,
        unavailable: true,
      }),
    ).toBe("Local autosave unavailable in this browser.");
  });
});
