import { describe, expect, it } from "vitest";
import { isAuthProtectedPath, logoutRedirectTarget } from "./auth-routes";

describe("auth route helpers", () => {
  it("identifies protected pages regardless of trailing slash or hash", () => {
    expect(isAuthProtectedPath("/saved")).toBe(true);
    expect(isAuthProtectedPath("/saved/")).toBe(true);
    expect(isAuthProtectedPath("/saved?page=2")).toBe(true);
    expect(isAuthProtectedPath("/articles/new")).toBe(true);
    expect(isAuthProtectedPath("/articles/42/edit")).toBe(true);
    expect(isAuthProtectedPath("/articles/42/edit#top")).toBe(true);
  });

  it("does not treat public pages as protected", () => {
    expect(isAuthProtectedPath("/")).toBe(false);
    expect(isAuthProtectedPath("/articles/42")).toBe(false);
    expect(isAuthProtectedPath("/writers")).toBe(false);
    expect(isAuthProtectedPath("/users/42")).toBe(false);
    expect(isAuthProtectedPath("/login")).toBe(false);
  });

  it("redirects away from protected views before logout", () => {
    expect(logoutRedirectTarget("/saved")).toBe("/");
    expect(logoutRedirectTarget("/articles/new")).toBe("/");
    expect(logoutRedirectTarget("/articles/42/edit")).toBe("/");
    expect(logoutRedirectTarget("/users/42")).toBe("/");
    expect(logoutRedirectTarget("/")).toBeNull();
    expect(logoutRedirectTarget("/articles/42")).toBeNull();
  });
});
