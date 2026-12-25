import { computed } from "vue";
import type { Me, Token } from "~/types/api";
import { ApiError, isApiError } from "~/utils/api-error";
import { normalizeApiError } from "~/utils/format";

const STORAGE_KEY = "content-hub-auth-v1";

interface StoredSession {
  access_token: string | null;
  refresh_token: string | null;
  user: Me | null;
}

let refreshPromise: Promise<string | null> | null = null;
let initPromise: Promise<void> | null = null;

export function useAuth() {
  const config = useRuntimeConfig();
  const user = useState<Me | null>("auth.user", () => null);
  const accessToken = useState<string | null>("auth.access_token", () => null);
  const refreshToken = useState<string | null>("auth.refresh_token", () => null);
  const initialized = useState<boolean>("auth.initialized", () => false);

  const isAuthenticated = computed(() => Boolean(accessToken.value && user.value));

  function apiUrl(path: string): string {
    const base = String(config.public.apiBase || "").replace(/\/+$/, "");
    return `${base}${path}`;
  }

  function persist(): void {
    if (!import.meta.client) return;
    const session: StoredSession = {
      access_token: accessToken.value,
      refresh_token: refreshToken.value,
      user: user.value,
    };
    if (!session.access_token && !session.refresh_token && !session.user) {
      window.localStorage.removeItem(STORAGE_KEY);
      return;
    }
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  }

  function loadFromStorage(): void {
    if (!import.meta.client) return;
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw) as Partial<StoredSession>;
      accessToken.value = typeof parsed.access_token === "string" ? parsed.access_token : null;
      refreshToken.value = typeof parsed.refresh_token === "string" ? parsed.refresh_token : null;
      user.value = parsed.user && typeof parsed.user === "object" ? (parsed.user as Me) : null;
    } catch {
      window.localStorage.removeItem(STORAGE_KEY);
    }
  }

  function clearSession(): void {
    accessToken.value = null;
    refreshToken.value = null;
    user.value = null;
    if (import.meta.client) {
      window.localStorage.removeItem(STORAGE_KEY);
    }
  }

  async function rawRequest<T>(
    path: string,
    options: {
      method?: string;
      body?: BodyInit | null;
      headers?: Record<string, string>;
      token?: string | null;
    } = {},
  ): Promise<T> {
    const headers: Record<string, string> = { ...(options.headers || {}) };
    if (options.token) headers.Authorization = `Bearer ${options.token}`;

    let response: Response;
    try {
      response = await fetch(apiUrl(path), {
        method: options.method || "GET",
        headers,
        body: options.body ?? null,
      });
    } catch {
      throw new ApiError(0, "Cannot reach the API. Is the backend running?");
    }

    if (!response.ok) {
      let payload: unknown;
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
      const normalized = normalizeApiError(response.status, payload);
      throw new ApiError(normalized.status, normalized.message, normalized.fields);
    }

    if (response.status === 204) return undefined as T;
    try {
      return (await response.json()) as T;
    } catch {
      return undefined as T;
    }
  }

  function storeTokens(token: Token): void {
    accessToken.value = token.access_token;
    refreshToken.value = token.refresh_token;
    persist();
  }

  async function fetchMe(): Promise<Me> {
    if (!accessToken.value) throw new ApiError(401, "Not authenticated");
    const me = await rawRequest<Me>("/jwt/users/me/", {
      token: accessToken.value,
    });
    user.value = me;
    persist();
    return me;
  }

  function isAuthFailure(error: unknown): boolean {
    return isApiError(error) && (error.status === 401 || error.status === 403);
  }

  async function refreshSession(): Promise<string | null> {
    if (!refreshToken.value) return null;
    if (refreshPromise) return refreshPromise;
    const currentRefresh = refreshToken.value;
    refreshPromise = (async () => {
      try {
        const token = await rawRequest<Token>("/jwt/refresh/", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: currentRefresh }),
        });
        accessToken.value = token.access_token;
        refreshToken.value = token.refresh_token;
        persist();
        return token.access_token;
      } catch (error) {
        // Only drop the local session when the refresh token was definitively rejected.
        // Network errors and 5xx responses are transient and must not log the user out.
        if (isAuthFailure(error)) {
          clearSession();
        }
        return null;
      } finally {
        refreshPromise = null;
      }
    })();
    return refreshPromise;
  }

  async function init(): Promise<void> {
    if (!import.meta.client) return;
    if (initialized.value) return;
    if (initPromise) return initPromise;
    initPromise = (async () => {
      loadFromStorage();
      if (accessToken.value) {
        try {
          await fetchMe();
        } catch (error) {
          if (isAuthFailure(error)) {
            const refreshed = await refreshSession();
            if (refreshed) {
              try {
                await fetchMe();
              } catch (meError) {
                if (isAuthFailure(meError)) {
                  clearSession();
                }
              }
            }
            // If refreshSession returned null due to an auth failure it already cleared
            // the session; transient failures preserve tokens and localStorage.
          }
          // Transient fetchMe failures keep the stored session intact.
        }
      }
      initialized.value = true;
    })();
    try {
      await initPromise;
    } finally {
      initPromise = null;
    }
  }

  async function login(username: string, password: string): Promise<Me> {
    const body = new URLSearchParams();
    body.set("username", username.trim());
    body.set("password", password);
    const token = await rawRequest<Token>("/jwt/login/", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: body.toString(),
    });
    storeTokens(token);
    try {
      return await fetchMe();
    } catch (error) {
      clearSession();
      throw error;
    }
  }

  async function register(username: string, email: string, password: string): Promise<Me> {
    const token = await rawRequest<Token>("/jwt/register/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: username.trim().toLowerCase(),
        email: email.trim().toLowerCase(),
        password,
      }),
    });
    storeTokens(token);
    try {
      return await fetchMe();
    } catch (error) {
      clearSession();
      throw error;
    }
  }

  async function logout(): Promise<void> {
    try {
      let token = accessToken.value;
      if (!token && refreshToken.value) {
        token = await refreshSession();
      }
      if (token) {
        try {
          await rawRequest<undefined>("/jwt/logout/", {
            method: "POST",
            token,
          });
        } catch (error) {
          if (isApiError(error) && error.status === 401 && refreshToken.value) {
            const refreshed = await refreshSession();
            if (refreshed) {
              try {
                await rawRequest<undefined>("/jwt/logout/", {
                  method: "POST",
                  token: refreshed,
                });
              } catch {
                // Retry failed; local cleanup still wins.
              }
            }
          }
        }
      }
    } catch {
      // Token may already be revoked; local cleanup always wins.
    } finally {
      clearSession();
    }
  }

  return {
    user,
    accessToken,
    refreshToken,
    initialized,
    isAuthenticated,
    init,
    login,
    register,
    logout,
    fetchMe,
    refreshSession,
    clearSession,
    loadFromStorage,
  };
}
