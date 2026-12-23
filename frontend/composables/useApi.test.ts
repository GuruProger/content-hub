import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "~/utils/api-error";
import { useAuth } from "./useAuth";
import { buildQuery, useApi } from "./useApi";

const STORAGE_KEY = "content-hub-auth-v1";

const ME = {
  id: 7,
  username: "jane",
  email: "jane@example.com",
  is_admin: false,
  logged_in_at: "2026-01-01T00:00:00",
};

const NEW_TOKEN = {
  access_token: "new-access",
  refresh_token: "new-refresh",
  token_type: "bearer",
  expires_in: 600,
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function resetState() {
  (globalThis as { __resetNuxtState?: () => void }).__resetNuxtState?.();
}

function seedSession(overrides: Record<string, unknown> = {}) {
  window.localStorage.setItem(
    STORAGE_KEY,
    JSON.stringify({
      access_token: "old-access",
      refresh_token: "old-refresh",
      user: ME,
      ...overrides,
    }),
  );
}

function setupAuth() {
  seedSession();
  const auth = useAuth();
  auth.loadFromStorage();
  return auth;
}

beforeEach(() => {
  resetState();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("buildQuery", () => {
  it("returns an empty string for no or empty params", () => {
    expect(buildQuery()).toBe("");
    expect(buildQuery({ a: undefined, b: null, c: "" })).toBe("");
  });

  it("serializes strings, numbers, booleans and arrays", () => {
    expect(buildQuery({ a: "x", b: 2, c: true })).toBe("?a=x&b=2&c=true");
    expect(buildQuery({ tag: ["one", "", "two"], page: 3 })).toBe(
      "?tag=one&tag=two&page=3",
    );
  });
});

describe("useApi request auth handling", () => {
  it("refreshes once and retries after a 401", async () => {
    const calls: Array<{ url: string; auth: string | null }> = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const headers = (init?.headers || {}) as Record<string, string>;
      const auth = headers.Authorization || null;
      calls.push({ url, auth });
      if (url === "http://api.test/api/v1/thing") {
        if (auth === "Bearer old-access") return jsonResponse({ detail: "Invalid token" }, 401);
        if (auth === "Bearer new-access") return jsonResponse({ ok: true });
      }
      if (url === "http://api.test/jwt/refresh/") return jsonResponse(NEW_TOKEN);
      throw new Error(`Unexpected fetch ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    const auth = setupAuth();
    const api = useApi();

    await expect(api.get<{ ok: boolean }>("/api/v1/thing")).resolves.toEqual({ ok: true });

    expect(calls).toEqual([
      { url: "http://api.test/api/v1/thing", auth: "Bearer old-access" },
      { url: "http://api.test/jwt/refresh/", auth: null },
      { url: "http://api.test/api/v1/thing", auth: "Bearer new-access" },
    ]);
    expect(auth.accessToken.value).toBe("new-access");
  });

  it("does not clear the session when refresh fails transiently", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "http://api.test/api/v1/thing") {
        return jsonResponse({ detail: "Invalid token" }, 401);
      }
      if (url === "http://api.test/jwt/refresh/") {
        return jsonResponse({ detail: "Server error" }, 500);
      }
      throw new Error(`Unexpected fetch ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    const auth = setupAuth();
    const api = useApi();

    const error = await api.get("/api/v1/thing").catch((caught: unknown) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 401 });

    expect(auth.accessToken.value).toBe("old-access");
    expect(auth.refreshToken.value).toBe("old-refresh");
    expect(auth.user.value).toEqual(ME);
    expect(window.localStorage.getItem(STORAGE_KEY)).not.toBeNull();
  });

  it("clears the session when the refreshed token is still rejected", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const headers = (init?.headers || {}) as Record<string, string>;
      if (url === "http://api.test/api/v1/thing") {
        if (headers.Authorization === "Bearer old-access") {
          return jsonResponse({ detail: "Invalid token" }, 401);
        }
        if (headers.Authorization === "Bearer new-access") {
          return jsonResponse({ detail: "Invalid token" }, 401);
        }
      }
      if (url === "http://api.test/jwt/refresh/") return jsonResponse(NEW_TOKEN);
      throw new Error(`Unexpected fetch ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    const auth = setupAuth();
    const api = useApi();

    await expect(api.get("/api/v1/thing")).rejects.toMatchObject({ status: 401 });

    expect(auth.accessToken.value).toBeNull();
    expect(auth.refreshToken.value).toBeNull();
    expect(auth.user.value).toBeNull();
    expect(window.localStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it("clears the session when a 401 leaves no refresh token", async () => {
    seedSession({ refresh_token: null });
    const auth = useAuth();
    auth.loadFromStorage();

    const fetchMock = vi.fn(async () => jsonResponse({ detail: "Invalid token" }, 401));
    vi.stubGlobal("fetch", fetchMock);

    const api = useApi();
    await expect(api.get("/api/v1/thing")).rejects.toMatchObject({ status: 401 });

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(auth.accessToken.value).toBeNull();
    expect(auth.user.value).toBeNull();
    expect(window.localStorage.getItem(STORAGE_KEY)).toBeNull();
  });
});
