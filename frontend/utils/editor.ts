export interface EditorFields {
  title: string;
  content: string;
  tags: string[];
  is_published: boolean;
}

export interface StoredDraft extends EditorFields {
  savedAt: number;
}

export const DRAFT_AUTOSAVE_DELAY = 700;

const TITLE_MAX_LENGTH = 255;
const CONTENT_MAX_LENGTH = 100000;
const TAGS_MAX_COUNT = 20;
const TAG_MAX_LENGTH = 50;

export function draftStorageKey(userId: number, articleId?: number | null): string {
  return `content-hub:article-draft:${userId}:${articleId ?? "new"}`;
}

export function serializeDraft(fields: EditorFields, savedAt: number): string {
  const draft: StoredDraft = {
    title: fields.title,
    content: fields.content,
    tags: [...fields.tags],
    is_published: fields.is_published,
    savedAt,
  };
  return JSON.stringify(draft);
}

export function parseStoredDraft(raw: string | null): StoredDraft | null {
  if (!raw) return null;
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return null;
  const record = parsed as Record<string, unknown>;
  if (typeof record.title !== "string" || record.title.length > TITLE_MAX_LENGTH) return null;
  if (typeof record.content !== "string" || record.content.length > CONTENT_MAX_LENGTH) {
    return null;
  }
  if (typeof record.is_published !== "boolean") return null;
  if (typeof record.savedAt !== "number" || !Number.isFinite(record.savedAt) || record.savedAt <= 0) {
    return null;
  }
  if (!Array.isArray(record.tags) || record.tags.length > TAGS_MAX_COUNT) return null;
  const tags: string[] = [];
  for (const tag of record.tags) {
    if (typeof tag !== "string" || tag.length < 1 || tag.length > TAG_MAX_LENGTH) return null;
    tags.push(tag);
  }
  return {
    title: record.title,
    content: record.content,
    tags,
    is_published: record.is_published,
    savedAt: record.savedAt,
  };
}

export function isSameEditorFields(a: EditorFields, b: EditorFields): boolean {
  if (
    a.title !== b.title ||
    a.content !== b.content ||
    a.is_published !== b.is_published ||
    a.tags.length !== b.tags.length
  ) {
    return false;
  }
  return a.tags.every((tag, index) => tag === b.tags[index]);
}

export function isArticleDirty(initial: EditorFields, current: EditorFields): boolean {
  return !isSameEditorFields(initial, current);
}

export function draftFields(draft: StoredDraft): EditorFields {
  return {
    title: draft.title,
    content: draft.content,
    tags: [...draft.tags],
    is_published: draft.is_published,
  };
}

export function restorableDraft(
  initial: EditorFields,
  stored: StoredDraft | null,
): StoredDraft | null {
  if (!stored || !isArticleDirty(initial, stored)) return null;
  return stored;
}

export function formatDraftTime(savedAt: number): string {
  const date = new Date(savedAt);
  if (Number.isNaN(date.getTime())) return "";
  const hours = String(date.getHours()).padStart(2, "0");
  const minutes = String(date.getMinutes()).padStart(2, "0");
  return `${hours}:${minutes}`;
}

export function draftStatusText(input: {
  dirty: boolean;
  draftSavedAt: number | null;
  restoredAt: number | null;
  unavailable?: boolean;
}): string {
  if (!input.dirty) return "";
  if (input.unavailable) return "Local autosave unavailable in this browser.";
  if (input.draftSavedAt !== null) {
    const time = formatDraftTime(input.draftSavedAt);
    if (input.restoredAt !== null && input.restoredAt === input.draftSavedAt) {
      return `Local draft restored from ${time}`;
    }
    return `Draft saved locally at ${time}`;
  }
  return "Unsaved changes";
}
