import { describe, expect, it } from "vitest";
import {
  followButtonAriaLabel,
  followButtonText,
  followEndpoint,
  followersLabel,
  followingFeedQuery,
  followingLabel,
} from "./follows";

describe("follows utils", () => {
  it("formats follower and following counters", () => {
    expect(followersLabel(0)).toBe("0 followers");
    expect(followersLabel(1)).toBe("1 follower");
    expect(followersLabel(12)).toBe("12 followers");
    expect(followersLabel(-3)).toBe("0 followers");
    expect(followingLabel(0)).toBe("0 following");
    expect(followingLabel(4)).toBe("4 following");
  });

  it("labels follow buttons", () => {
    expect(followButtonText(false, false)).toBe("Follow");
    expect(followButtonText(true, false)).toBe("Following");
    expect(followButtonText(true, true)).toBe("Unfollowing…");
    expect(followButtonText(false, true)).toBe("Following…");
    expect(followButtonAriaLabel("jane", false)).toBe("Follow jane");
    expect(followButtonAriaLabel("jane", true)).toBe("Unfollow jane");
  });

  it("builds endpoints and feed pagination", () => {
    expect(followEndpoint(7)).toBe("/api/v1/follows/7");
    expect(followEndpoint(7.9)).toBe("/api/v1/follows/7");
    expect(followingFeedQuery(3, 10)).toEqual({ limit: 10, offset: 20 });
    expect(followingFeedQuery(0, 0)).toEqual({ limit: 1, offset: 0 });
  });
});
