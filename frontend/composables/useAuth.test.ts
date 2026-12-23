import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useAuth } from "./useAuth";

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

function noContent(): Response {
  return new Response(null, { status: 204 });
}

function resetState() {
  (globalThis as { __resetNuxtState?: () => void }).__resetNuxtState?.();
}

function seedSession(overrides: Record<string, unknown> = {}) {
  const session = {
    access_token: "old-access",
    refresh_token: "old-refresh",
    user: ME,
    ...overrides,
  };
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  return session;
}

function readStored(): unknown {
  const raw = window.localStorage.getItem(STORAGE_KEY);
  return raw ? JSON.parse(raw) : null;
}

beforeEach(() => {
  resetState();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("useAuth logout", () => {
  it("refreshes and retries logout when the access token is expired", async () => {
    const calls: Array<{ url: string; auth: string | null }> = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const headers = (init?.headers || {}) as Record<string, string>;
      const auth = headers.Authorization || null;
      calls.push({ url, auth });
      if (url.endsWith("/jwt/logout/")) {
        if (auth === "Bearer old-access") return jsonResponse({ detail: "Invalid token" }, 401);
        if (auth === "Bearer new-access") return noContent();
        return jsonResponse({ detail: "Invalid token" }, 401);
      }
      if (url.endsWith("/jwt/refresh/")) return jsonResponse(NEW_TOKEN);
      throw new Error(`Unexpected fetch ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    seedSession();
    const auth = useAuth();
    auth.loadFromStorage();

    await auth.logout();

    expect(calls).toEqual([
      { url: "http://api.test/jwt/logout/", auth: "Bearer old-access" },
      { url: "http://api.test/jwt/refresh/", auth: null },
      { url: "http://api.test/jwt/logout/", auth: "Bearer new-access" },
    ]);
    expect(auth.accessToken.value).toBeNull();
    expect(auth.refreshToken.value).toBeNull();
    expect(auth.user.value).toBeNull();
    expect(window.localStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it("refreshes before logout when only a refresh token is stored", async () => {
    const calls: Array<{ url: string; auth: string | null }> = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const headers = (init?.headers || {}) as Record<string, string>;
      calls.push({ url, auth: headers.Authorization || null });
      if (url.endsWith("/jwt/refresh/")) return jsonResponse(NEW_TOKEN);
      if (url.endsWith("/jwt/logout/")) return noContent();
      throw new Error(`Unexpected fetch ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    seedSession({ access_token: null });
    const auth = useAuth();
    auth.loadFromStorage();

    await auth.logout();

    expect(calls).toEqual([
      { url: "http://api.test/jwt/refresh/", auth: null },
      { url: "http://api.test/jwt/logout/", auth: "Bearer new-access" },
    ]);
    expect(auth.accessToken.value).toBeNull();
    expect(auth.refreshToken.value).toBeNull();
    expect(window.localStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it("does not loop retries when the refreshed logout also fails", async () => {
    const calls: string[] = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      calls.push(url);
      if (url.endsWith("/jwt/refresh/")) return jsonResponse(NEW_TOKEN);
      if (url.endsWith("/jwt/logout/")) return jsonResponse({ detail: "Invalid token" }, 401);
      throw new Error(`Unexpected fetch ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    seedSession();
    const auth = useAuth();
    auth.loadFromStorage();

    await auth.logout();

    expect(calls).toEqual([
      "http://api.test/jwt/logout/",
      "http://api.test/jwt/refresh/",
      "http://api.test/jwt/logout/",
    ]);
    expect(auth.accessToken.value).toBeNull();
    expect(auth.refreshToken.value).toBeNull();
    expect(auth.user.value).toBeNull();
    expect(window.localStorage.getItem(STORAGE_KEY)).toBeNull();
  });
});

describe("useAuth init", () => {
  it("preserves the session on a network error", async () => {
    const urls: string[] = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      urls.push(String(input));
      throw new TypeError("Failed to fetch");
    });
    vi.stubGlobal("fetch", fetchMock);
    seedSession();

    const auth = useAuth();
    await auth.init();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(urls).toEqual(["http://api.test/jwt/users/me/"]);
    expect(auth.accessToken.value).toBe("old-access");
    expect(auth.refreshToken.value).toBe("old-refresh");
    expect(auth.user.value).toEqual(ME);
    expect(auth.initialized.value).toBe(true);
    expect(readStored()).toEqual({
      access_token: "old-access",
      refresh_token: "old-refresh",
      user: ME,
    });
  });

  it("preserves the session when fetchMe fails with a 5xx", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ detail: "Server error" }, 500));
    vi.stubGlobal("fetch", fetchMock);
    seedSession();

    const auth = useAuth();
    await auth.init();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(auth.accessToken.value).toBe("old-access");
    expect(auth.user.value).toEqual(ME);
    expect(readStored()).not.toBeNull();
  });

  it("preserves the session when refresh fails with a 5xx", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/jwt/users/me/")) return jsonResponse({ detail: "Invalid token" }, 401);
      if (url.endsWith("/jwt/refresh/")) return jsonResponse({ detail: "Server error" }, 500);
      throw new Error(`Unexpected fetch ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    seedSession();

    const auth = useAuth();
    await auth.init();

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(auth.accessToken.value).toBe("old-access");
    expect(auth.refreshToken.value).toBe("old-refresh");
    expect(auth.user.value).toEqual(ME);
    expect(auth.initialized.value).toBe(true);
    expect(readStored()).toEqual({
      access_token: "old-access",
      refresh_token: "old-refresh",
      user: ME,
    });
  });

  it("clears the session when fetchMe 401 is followed by refresh 401", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/jwt/users/me/")) return jsonResponse({ detail: "Invalid token" }, 401);
      if (url.endsWith("/jwt/refresh/")) return jsonResponse({ detail: "Invalid refresh token" }, 401);
      throw new Error(`Unexpected fetch ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    seedSession();

    const auth = useAuth();
    await auth.init();

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(auth.accessToken.value).toBeNull();
    expect(auth.refreshToken.value).toBeNull();
    expect(auth.user.value).toBeNull();
    expect(auth.initialized.value).toBe(true);
    expect(window.localStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it("refreshes after a 401 and fetches the profile with the new token", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const headers = (init?.headers || {}) as Record<string, string>;
      if (url.endsWith("/jwt/users/me/")) {
        if (headers.Authorization === "Bearer old-access") {
          return jsonResponse({ detail: "Invalid token" }, 401);
        }
        if (headers.Authorization === "Bearer new-access") return jsonResponse(ME);
      }
      if (url.endsWith("/jwt/refresh/")) return jsonResponse(NEW_TOKEN);
      throw new Error(`Unexpected fetch ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    seedSession();

    const auth = useAuth();
    await auth.init();

    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(auth.accessToken.value).toBe("new-access");
    expect(auth.refreshToken.value).toBe("new-refresh");
    expect(auth.user.value).toEqual(ME);
    expect(readStored()).toEqual({
      access_token: "new-access",
      refresh_token: "new-refresh",
      user: ME,
    });
  });
});

describe("useAuth refreshSession", () => {
  it("shares one in-flight refresh request between concurrent callers", async () => {
    let release!: (response: Response) => void;
    const gate = new Promise<Response>((resolve) => {
      release = resolve;
    });
    const fetchMock = vi.fn(() => gate);
    vi.stubGlobal("fetch", fetchMock);
    seedSession();

    const auth = useAuth();
    auth.loadFromStorage();

    const first = auth.refreshSession();
    const second = auth.refreshSession();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    release(jsonResponse(NEW_TOKEN));
    const results = await Promise.all([first, second]);

    expect(results).toEqual(["new-access", "new-access"]);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(auth.accessToken.value).toBe("new-access");
    expect(auth.refreshToken.value).toBe("new-refresh");
  });

  it("keeps tokens on a transient refresh failure", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ detail: "Server error" }, 503));
    vi.stubGlobal("fetch", fetchMock);
    seedSession();

    const auth = useAuth();
    auth.loadFromStorage();

    expect(await auth.refreshSession()).toBeNull();
    expect(auth.accessToken.value).toBe("old-access");
    expect(auth.refreshToken.value).toBe("old-refresh");
    expect(auth.user.value).toEqual(ME);
    expect(readStored()).not.toBeNull();
  });

  it("clears tokens when the refresh token is rejected", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ detail: "Invalid refresh token" }, 401));
    vi.stubGlobal("fetch", fetchMock);
    seedSession();

    const auth = useAuth();
    auth.loadFromStorage();

    expect(await auth.refreshSession()).toBeNull();
    expect(auth.accessToken.value).toBeNull();
    expect(auth.refreshToken.value).toBeNull();
    expect(auth.user.value).toBeNull();
    expect(window.localStorage.getItem(STORAGE_KEY)).toBeNull();
  });
});
