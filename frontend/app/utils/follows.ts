export function followersLabel(count: number): string {
  const safe = Number.isFinite(count) && count > 0 ? Math.floor(count) : 0;
  return `${safe} ${safe === 1 ? "follower" : "followers"}`;
}

export function followingLabel(count: number): string {
  const safe = Number.isFinite(count) && count > 0 ? Math.floor(count) : 0;
  return `${safe} following`;
}

export function followButtonText(isFollowing: boolean, pending: boolean): string {
  if (pending) return isFollowing ? "Unfollowing…" : "Following…";
  return isFollowing ? "Following" : "Follow";
}

export function followButtonAriaLabel(username: string, isFollowing: boolean): string {
  return isFollowing ? `Unfollow ${username}` : `Follow ${username}`;
}

export function followEndpoint(userId: number): string {
  return `/api/v1/follows/${Math.max(0, Math.floor(userId))}`;
}

export function followingFeedQuery(page: number, limit: number): { limit: number; offset: number } {
  const safeLimit = Math.max(1, Math.floor(limit));
  const safePage = Math.max(1, Math.floor(page));
  return { limit: safeLimit, offset: (safePage - 1) * safeLimit };
}
