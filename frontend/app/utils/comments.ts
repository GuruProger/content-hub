import type { CommentOut } from "~/types/api";

export const COMMENT_PREVIEW_LENGTH = 240;

/**
 * Prepare a comment for compact profile listings: keep the text readable
 * (including line breaks) and truncate very long comments with an ellipsis.
 */
export function commentPreview(content: string, maxLength: number = COMMENT_PREVIEW_LENGTH): string {
  const normalized = content.trim();
  if (normalized.length <= maxLength) return normalized;
  const sliceLength = Math.max(0, maxLength - 1);
  return `${normalized.slice(0, sliceLength).trimEnd()}…`;
}

/** Find a comment anywhere in a one-level thread list. */
export function findCommentInTree(items: CommentOut[], id: number): CommentOut | null {
  for (const item of items) {
    if (item.id === id) return item;
    if (item.replies?.length) {
      const nested = findCommentInTree(item.replies, id);
      if (nested) return nested;
    }
  }
  return null;
}

/** Total visible comments, including one-level replies. */
export function countComments(items: CommentOut[]): number {
  return items.reduce((total, item) => total + 1 + (item.replies?.length ?? 0), 0);
}

/** Append a reply to its root thread, ignoring duplicates. */
export function addReplyToTree(items: CommentOut[], parentId: number, reply: CommentOut): CommentOut[] {
  return items.map((item) => {
    if (item.id !== parentId) return item;
    const replies = item.replies ?? [];
    if (replies.some((existing) => existing.id === reply.id)) return item;
    const next = [...replies, reply];
    return { ...item, replies: next, reply_count: next.length };
  });
}

/** Replace an updated root or reply while preserving its nested replies. */
export function updateCommentTree(items: CommentOut[], updated: CommentOut): CommentOut[] {
  return items.map((item) => {
    if (item.id === updated.id) {
      const replies = updated.replies && updated.replies.length ? updated.replies : (item.replies ?? []);
      return {
        ...item,
        ...updated,
        replies,
        reply_count: replies.length,
      };
    }
    if (item.replies?.length) {
      const nextReplies = updateCommentTree(item.replies, updated);
      if (nextReplies.some((reply, index) => reply !== item.replies?.[index])) {
        return { ...item, replies: nextReplies };
      }
    }
    return item;
  });
}

/**
 * Remove a root (with its replies, mirroring the database cascade) or a single
 * reply. Reports whether a root was removed so pagination totals can be adjusted.
 */
export function removeCommentFromTree(
  items: CommentOut[],
  id: number,
): { items: CommentOut[]; removedRoot: boolean; removedCount: number } {
  let removedRoot = false;
  let removedCount = 0;
  const next: CommentOut[] = [];
  for (const item of items) {
    if (item.id === id) {
      removedRoot = true;
      removedCount += 1 + (item.replies?.length ?? 0);
      continue;
    }
    if (item.replies?.length) {
      const replyIndex = item.replies.findIndex((reply) => reply.id === id);
      if (replyIndex >= 0) {
        const replies = item.replies.filter((_, index) => index !== replyIndex);
        removedCount += 1;
        next.push({ ...item, replies, reply_count: replies.length });
        continue;
      }
    }
    next.push(item);
  }
  return { items: next, removedRoot, removedCount };
}
