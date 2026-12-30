import { describe, expect, it } from "vitest";
import type { NotificationOut } from "~/types/api";
import {
  notificationLink,
  notificationTargetLabel,
  notificationVerb,
  notificationsCountLabel,
  unreadBadgeText,
} from "./notifications";

function makeNotification(overrides: Partial<NotificationOut> = {}): NotificationOut {
  return {
    id: 1,
    type: "comment",
    actor: { id: 7, username: "jane" },
    article_id: 12,
    article_title: "Story",
    comment_id: 5,
    comment_excerpt: "Hello",
    created_at: "2026-12-30T10:00:00",
    read_at: null,
    ...overrides,
  };
}

describe("notifications utils", () => {
  it("maps types to verbs", () => {
    expect(notificationVerb("comment")).toBe("commented on");
    expect(notificationVerb("reply")).toBe("replied on");
    expect(notificationVerb("like_article")).toBe("liked your story");
    expect(notificationVerb("like_comment")).toBe("liked your comment");
    expect(notificationVerb("follow")).toBe("started following you");
    expect(notificationVerb("other")).toBe("sent you a notification");
  });

  it("builds targets and links", () => {
    expect(notificationTargetLabel(makeNotification())).toBe("“Story”");
    expect(notificationTargetLabel(makeNotification({ article_title: null }))).toBe("your story");
    expect(notificationTargetLabel(makeNotification({ type: "follow" }))).toBe("jane");
    expect(notificationLink(makeNotification())).toBe("/articles/12#comments");
    expect(notificationLink(makeNotification({ type: "follow" }))).toBe("/users/7");
    expect(notificationLink(makeNotification({ article_id: null }))).toBe("/users/7");
  });

  it("formats badges and counts", () => {
    expect(unreadBadgeText(0)).toBe("");
    expect(unreadBadgeText(3)).toBe("3");
    expect(unreadBadgeText(120)).toBe("99+");
    expect(unreadBadgeText(-5)).toBe("");
    expect(notificationsCountLabel(0)).toBe("0 notifications");
    expect(notificationsCountLabel(1)).toBe("1 notification");
    expect(notificationsCountLabel(4)).toBe("4 notifications");
  });
});
