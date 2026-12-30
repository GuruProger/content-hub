import type { NotificationOut, NotificationType } from "~/types/api";

export const NOTIFICATION_VERBS: Record<NotificationType, string> = {
  comment: "commented on",
  reply: "replied on",
  like_article: "liked your story",
  like_comment: "liked your comment",
  follow: "started following you",
};

export function notificationVerb(type: NotificationType | string): string {
  return NOTIFICATION_VERBS[type as NotificationType] || "sent you a notification";
}

export function notificationTargetLabel(notification: NotificationOut): string {
  if (notification.type === "follow") return notification.actor.username;
  if (notification.article_title) return `“${notification.article_title}”`;
  return "your story";
}

export function notificationLink(notification: NotificationOut): string {
  if (notification.type === "follow" || !notification.article_id) {
    return `/users/${notification.actor.id}`;
  }
  return `/articles/${notification.article_id}#comments`;
}

export function unreadBadgeText(count: number): string {
  const safe = Number.isFinite(count) && count > 0 ? Math.floor(count) : 0;
  if (safe === 0) return "";
  return safe > 99 ? "99+" : String(safe);
}

export function notificationsCountLabel(total: number): string {
  const safe = Number.isFinite(total) && total > 0 ? Math.floor(total) : 0;
  return `${safe} ${safe === 1 ? "notification" : "notifications"}`;
}
