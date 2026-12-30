import { avatarDataUri } from "~/utils/format";

export const ALLOWED_COVER_TYPES = ["image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif"];
export const MAX_COVER_BYTES = 5 * 1024 * 1024;

export interface CoverChange {
  file: File | null;
  remove: boolean;
}

export function coverDataUri(value: string | null | undefined): string | null {
  return avatarDataUri(value);
}

export function validateCoverFile(file: Pick<File, "type" | "size">): string | null {
  if (!ALLOWED_COVER_TYPES.includes(file.type.toLowerCase())) {
    return "Unsupported image format. Use JPEG, PNG, WEBP or GIF.";
  }
  if (file.size > MAX_COVER_BYTES) {
    return "Cover must be 5 MB or smaller.";
  }
  return null;
}

export function coverFormData(file: File): FormData {
  const form = new FormData();
  form.append("cover", file);
  return form;
}
