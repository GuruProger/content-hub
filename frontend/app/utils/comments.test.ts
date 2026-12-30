import { describe, expect, it } from "vitest";
import type { CommentOut } from "~/types/api";
import {
  addReplyToTree,
  commentPreview,
  countComments,
  findCommentInTree,
  removeCommentFromTree,
  updateCommentTree,
} from "./comments";

describe("commentPreview", () => {
  it("returns short comments trimmed without adding an ellipsis", () => {
    expect(commentPreview("  Short thought  ")).toBe("Short thought");
    expect(commentPreview("Line one\nline two")).toBe("Line one\nline two");
  });

  it("truncates long comments to the limit with an ellipsis", () => {
    const long = "word ".repeat(80);
    const preview = commentPreview(long);
    expect(preview.length).toBeLessThanOrEqual(240);
    expect(preview.endsWith("…")).toBe(true);
    expect(preview.endsWith(" …")).toBe(false);
  });

  it("handles empty content and custom limits", () => {
    expect(commentPreview("   ")).toBe("");
    expect(commentPreview("abcdefghij", 6)).toBe("abcde…");
    expect(commentPreview("abc", 1)).toBe("…");
  });
});

function makeComment(id: number, overrides: Partial<CommentOut> = {}): CommentOut {
  return {
    id,
    content: `Comment ${id}`,
    article_id: 1,
    article_title: "Story",
    user_id: 1,
    author: { id: 1, username: "writer" },
    created_at: "2026-12-30T10:00:00",
    like_count: 0,
    is_liked: false,
    parent_id: null,
    reply_count: 0,
    replies: [],
    ...overrides,
  };
}

describe("comment thread utilities", () => {
  it("adds replies to the matching root without duplicates", () => {
    const root = makeComment(1);
    const other = makeComment(2);
    const reply = makeComment(3, { parent_id: 1 });
    const added = addReplyToTree([root, other], 1, reply);
    expect(added[0]?.replies).toEqual([reply]);
    expect(added[0]?.reply_count).toBe(1);
    expect(added[1]).toBe(other);
    expect(addReplyToTree(added, 1, reply)[0]?.replies).toHaveLength(1);
    expect(addReplyToTree(added, 99, reply)).toEqual(added);
  });

  it("finds and counts comments across roots and replies", () => {
    const reply = makeComment(3, { parent_id: 1 });
    const tree = [makeComment(1, { replies: [reply], reply_count: 1 }), makeComment(2)];
    expect(findCommentInTree(tree, 3)).toEqual(reply);
    expect(findCommentInTree(tree, 2)?.id).toBe(2);
    expect(findCommentInTree(tree, 99)).toBeNull();
    expect(countComments(tree)).toBe(3);
  });

  it("updates root and reply content while preserving thread structure", () => {
    const reply = makeComment(3, { parent_id: 1, content: "Old reply" });
    const tree = [makeComment(1, { replies: [reply], reply_count: 1 }), makeComment(2)];
    const updatedRoot = updateCommentTree(tree, makeComment(1, { content: "New root" }));
    expect(updatedRoot[0]?.content).toBe("New root");
    expect(updatedRoot[0]?.replies?.map((item) => item.id)).toEqual([3]);
    expect(updatedRoot[0]?.reply_count).toBe(1);

    const updatedReply = updateCommentTree(tree, makeComment(3, { parent_id: 1, content: "New reply" }));
    expect(updatedReply[0]?.replies?.[0]?.content).toBe("New reply");
    expect(updatedReply[0]?.reply_count).toBe(1);
    expect(updatedReply[1]).toBe(tree[1]);
  });

  it("removes a reply or a whole root thread", () => {
    const reply = makeComment(3, { parent_id: 1 });
    const tree = [makeComment(1, { replies: [reply], reply_count: 1 }), makeComment(2)];
    const afterReply = removeCommentFromTree(tree, 3);
    expect(afterReply.removedRoot).toBe(false);
    expect(afterReply.removedCount).toBe(1);
    expect(afterReply.items[0]?.replies).toEqual([]);
    expect(afterReply.items[0]?.reply_count).toBe(0);

    const afterRoot = removeCommentFromTree(tree, 1);
    expect(afterRoot.removedRoot).toBe(true);
    expect(afterRoot.removedCount).toBe(2);
    expect(afterRoot.items.map((item) => item.id)).toEqual([2]);

    const missing = removeCommentFromTree(tree, 99);
    expect(missing).toEqual({ items: tree, removedRoot: false, removedCount: 0 });
  });
});
