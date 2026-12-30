export interface Token {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface Me {
  id: number;
  username: string;
  email: string;
  is_admin: boolean;
  /** UNIX timestamp in seconds (backend returns an integer, not an ISO string). */
  logged_in_at: number;
}

export interface AuthSession {
  id: number;
  user_agent: string | null;
  created_at: string;
  last_used_at: string;
  expires_at: string;
  is_current: boolean;
}

export interface UserPublic {
  id: number;
  username: string;
  bio: string | null;
  created_at: string;
  rating: number;
  avatar: string | null;
  followers_count?: number;
  following_count?: number;
  is_following?: boolean;
}

export type AdminUserStatus = "active" | "banned" | "deleted";

export interface AdminUser {
  id: number;
  username: string;
  email: string;
  is_admin: boolean;
  status: AdminUserStatus;
  bio: string | null;
  created_at: string;
  rating: number;
}

export interface FollowUser {
  id: number;
  username: string;
  bio: string | null;
  created_at: string;
  published_article_count: number;
  followers_count?: number;
  is_following?: boolean;
}

export type NotificationType = "comment" | "reply" | "like_article" | "like_comment" | "follow";

export interface NotificationOut {
  id: number;
  type: NotificationType;
  actor: AuthorBrief;
  article_id: number | null;
  article_title: string | null;
  comment_id: number | null;
  comment_excerpt: string | null;
  created_at: string;
  read_at: string | null;
}

/** PATCH /api/v1/users/{id} replaces the avatar URL with a boolean status. */
export type UserUpdateResponse = Omit<UserPublic, "avatar"> & {
  avatar: string | boolean | null;
};

export interface AuthorBrief {
  id: number;
  username: string;
}

export interface TagRead {
  id: number;
  name: string;
}

export interface TagSummary {
  id: number;
  name: string;
  article_count: number;
}

export interface WriterSummary {
  id: number;
  username: string;
  bio: string | null;
  created_at: string;
  published_article_count: number;
  followers_count?: number;
  is_following?: boolean;
}

export interface Article {
  id: number;
  title: string;
  content?: string;
  user_id: number;
  author: AuthorBrief;
  created_at: string;
  updated_at: string;
  is_published: boolean;
  rating: number;
  like_count: number;
  comment_count?: number;
  is_liked: boolean;
  is_saved: boolean;
  tags: TagRead[];
  cover_url?: string | null;
}

export interface BookmarkOut {
  article_id: number;
  user_id: number;
  created_at: string;
}

export interface CommentOut {
  id: number;
  content: string;
  article_id: number;
  article_title: string;
  user_id: number;
  author: AuthorBrief;
  parent_id?: number | null;
  reply_count?: number;
  replies?: CommentOut[];
  created_at: string;
  like_count: number;
  is_liked: boolean;
}

export interface LikeOut {
  article_id?: number;
  comment_id?: number;
  user_id: number;
  created_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface CreateArticlePayload {
  title: string;
  content: string;
  user_id: number;
  is_published?: boolean;
  tags?: string[];
}

export interface UpdateArticlePayload {
  title?: string;
  content?: string;
  is_published?: boolean;
  tags?: string[];
}
