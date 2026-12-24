export interface NormalizedError {
  status: number;
  message: string;
  fields: Record<string, string>;
}

const STATUS_MESSAGES: Record<number, string> = {
  400: "Bad request",
  401: "Not authenticated",
  403: "No access",
  404: "Not found",
  409: "Already exists",
  413: "File is too large",
  415: "Unsupported media type",
  422: "Validation error",
  500: "Server error",
};

function defaultMessage(status: number): string {
  return STATUS_MESSAGES[status] || `Request failed (${status})`;
}

function locationKey(loc: unknown): string {
  if (Array.isArray(loc)) {
    for (let index = loc.length - 1; index >= 0; index -= 1) {
      const part = loc[index];
      if (typeof part === "string" && part !== "body" && part !== "query") {
        return part;
      }
    }
    return "";
  }
  return typeof loc === "string" ? loc : "";
}

export function normalizeApiError(status: number, payload: unknown): NormalizedError {
  const fields: Record<string, string> = {};
  const messages: string[] = [];
  const raw =
    payload && typeof payload === "object" && "detail" in payload
      ? (payload as { detail: unknown }).detail
      : payload;

  if (typeof raw === "string") {
    messages.push(raw);
  } else if (Array.isArray(raw)) {
    for (const item of raw) {
      if (typeof item === "string") {
        messages.push(item);
      } else if (item && typeof item === "object") {
        const record = item as Record<string, unknown>;
        const msg = typeof record.msg === "string" ? record.msg : "";
        const key = locationKey(record.loc);
        if (msg) {
          messages.push(msg);
          if (key) fields[key] = fields[key] ? `${fields[key]} ${msg}` : msg;
        }
      }
    }
  } else if (raw && typeof raw === "object") {
    const record = raw as Record<string, unknown>;
    const msg =
      typeof record.msg === "string"
        ? record.msg
        : typeof record.message === "string"
          ? record.message
          : "";
    const key = locationKey(record.loc);
    if (msg) {
      messages.push(msg);
      if (key) fields[key] = msg;
    }
  }

  return {
    status,
    message: messages.join("; ") || defaultMessage(status),
    fields,
  };
}

export function parseTags(value: string): string[] {
  const seen = new Set<string>();
  const tags: string[] = [];
  for (const part of value.split(",")) {
    const tag = part.trim().toLowerCase();
    if (!tag || seen.has(tag)) continue;
    seen.add(tag);
    tags.push(tag);
  }
  return tags;
}

export function validateTags(tags: string[]): string | null {
  if (tags.length > 20) return "Use at most 20 tags.";
  for (const tag of tags) {
    if (tag.length < 1 || tag.length > 50) {
      return "Each tag must be between 1 and 50 characters.";
    }
  }
  return null;
}

export function initials(username: string | null | undefined): string {
  const name = (username || "").trim();
  if (!name) return "?";
  const parts = name.split(/[\s._-]+/).filter(Boolean);
  const first = parts[0] ?? "";
  const second = parts[1] ?? "";
  if (first && second) {
    return `${first.charAt(0)}${second.charAt(0)}`.toUpperCase();
  }
  return first.slice(0, 2).toUpperCase();
}

export function readingTime(content: string | null | undefined): string {
  const words = (content || "").trim().split(/\s+/).filter(Boolean).length;
  const minutes = Math.max(1, Math.ceil(words / 200));
  return `${minutes} min read`;
}

const NAIVE_DATETIME_RE = /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?$/;

function normalizeTimestamp(iso: string): string {
  if (NAIVE_DATETIME_RE.test(iso)) {
    return `${iso.replace(" ", "T")}Z`;
  }
  return iso;
}

function toDate(iso: string): Date | null {
  if (!iso) return null;
  const normalized = normalizeTimestamp(iso.trim());
  const date = new Date(normalized);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatDate(iso: string | null | undefined): string {
  const date = toDate(iso || "");
  if (!date) return "";
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(date);
}

export function formatDateTime(iso: string | null | undefined): string {
  const date = toDate(iso || "");
  if (!date) return "";
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

export function relativeTime(
  iso: string | null | undefined,
  now: number = Date.now(),
): string {
  const date = toDate(iso || "");
  if (!date) return "";
  const seconds = Math.max(0, Math.floor((now - date.getTime()) / 1000));
  if (seconds < 60) return "just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days}d ago`;
  return formatDate(iso);
}

export function stripArticleMarkup(text: string | null | undefined): string {
  return (text || "")
    .replace(/\r\n/g, "\n")
    .replace(/```[\s\S]*?(?:```|$)/g, " ")
    .replace(/^```.*$/gm, " ")
    .replace(/^[ \t]{0,3}#{1,6}[ \t].*$/gm, " ")
    .replace(/^\s{0,3}>\s?/gm, "")
    .replace(/\s+/g, " ")
    .trim();
}

export function buildExcerpt(text: string | null | undefined, maxLength = 160): string {
  const clean = stripArticleMarkup(text);
  if (!clean) return "";
  if (clean.length <= maxLength) return clean;
  const cut = clean.slice(0, maxLength - 1);
  const lastSpace = cut.lastIndexOf(" ");
  const base = lastSpace > maxLength * 0.6 ? cut.slice(0, lastSpace) : cut;
  return `${base.replace(/[,.;:\s]+$/, "")}…`;
}

function sniffImageType(base64: string): string | null {
  try {
    const head = atob(base64.slice(0, 32));
    const bytes: number[] = [];
    for (let index = 0; index < head.length; index += 1) {
      bytes.push(head.charCodeAt(index));
    }
    if (bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) return "image/jpeg";
    if (bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e && bytes[3] === 0x47) {
      return "image/png";
    }
    if (bytes[0] === 0x47 && bytes[1] === 0x49 && bytes[2] === 0x46) return "image/gif";
    if (
      bytes.length >= 12 &&
      bytes[0] === 0x52 &&
      bytes[1] === 0x49 &&
      bytes[2] === 0x46 &&
      bytes[3] === 0x46 &&
      bytes[8] === 0x57 &&
      bytes[9] === 0x45 &&
      bytes[10] === 0x42 &&
      bytes[11] === 0x50
    ) {
      return "image/webp";
    }
  } catch {
    return null;
  }
  return null;
}

const ALLOWED_AVATAR_DATA_URI_RE = /^data:image\/(png|jpeg|jpg|gif|webp);base64,([A-Za-z0-9+/]+={0,2})$/i;
const ALLOWED_AVATAR_BLOB_URL_RE = /^blob:[^\s]+$/i;

function isValidBase64Payload(payload: string): boolean {
  if (!payload) return false;
  if (!/^[A-Za-z0-9+/]+={0,2}$/.test(payload)) return false;
  if (payload.length % 4 === 1) return false;
  try {
    atob(payload);
    return true;
  } catch {
    return false;
  }
}

export function avatarDataUri(value: string | null | undefined): string | null {
  if (!value) return null;
  const trimmed = value.trim();
  if (!trimmed) return null;
  if (trimmed.toLowerCase().startsWith("data:")) {
    const match = ALLOWED_AVATAR_DATA_URI_RE.exec(trimmed);
    if (!match) return null;
    const payload = match[2];
    if (!payload || !isValidBase64Payload(payload)) return null;
    return trimmed;
  }
  // Local object URLs from the avatar file picker; the browser only resolves
  // blob URLs created in the current origin.
  if (ALLOWED_AVATAR_BLOB_URL_RE.test(trimmed)) return trimmed;
  const clean = trimmed.replace(/\s+/g, "");
  if (!isValidBase64Payload(clean)) return null;
  const mime = sniffImageType(clean);
  if (!mime) return null;
  return `data:${mime};base64,${clean}`;
}

export function safeRedirectPath(value: unknown, fallback = "/"): string {
  if (typeof value !== "string") return fallback;
  if (!value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) {
    return fallback;
  }
  return value;
}

export function describeValidationErrors(fields: Record<string, string>): string {
  const entries = Object.entries(fields);
  if (!entries.length) return "";
  return entries.map(([key, msg]) => `${key}: ${msg}`).join("; ");
}
