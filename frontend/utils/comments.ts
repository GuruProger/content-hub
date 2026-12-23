export const COMMENT_PREVIEW_LENGTH = 240;

/**
 * Prepare a comment for compact profile listings: keep the text readable
 * (including line breaks) and truncate very long comments with an ellipsis.
 */
export function commentPreview(
  content: string,
  maxLength: number = COMMENT_PREVIEW_LENGTH,
): string {
  const normalized = content.trim();
  if (normalized.length <= maxLength) return normalized;
  const sliceLength = Math.max(0, maxLength - 1);
  return `${normalized.slice(0, sliceLength).trimEnd()}…`;
}
