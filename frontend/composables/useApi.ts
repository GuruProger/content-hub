import { ApiError } from "~/utils/api-error";
import { normalizeApiError } from "~/utils/format";
import { useAuth } from "./useAuth";

type QueryValue = string | number | boolean | null | undefined | Array<string | number>;

export interface RequestOptions {
  method?: string;
  body?: unknown;
  query?: Record<string, QueryValue>;
  headers?: Record<string, string>;
  auth?: boolean;
  retryOn401?: boolean;
}

export function buildQuery(params: Record<string, QueryValue> = {}): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      for (const item of value) {
        if (item === undefined || item === null || item === "") continue;
        search.append(key, String(item));
      }
    } else {
      search.append(key, String(value));
    }
  }
  const out = search.toString();
  return out ? `?${out}` : "";
}

export function useApi() {
  const config = useRuntimeConfig();
  const auth = useAuth();

  function apiUrl(path: string, query?: Record<string, QueryValue>): string {
    const base = String(config.public.apiBase || "").replace(/\/+$/, "");
    const cleanPath = path.startsWith("/") ? path : `/${path}`;
    return `${base}${cleanPath}${buildQuery(query)}`;
  }

  function makeHeaders(options: RequestOptions, token: string | null): Record<string, string> {
    const headers: Record<string, string> = { ...(options.headers || {}) };
    if (options.body instanceof FormData) {
      // Let the browser set the multipart boundary.
    } else if (options.body !== undefined && options.body !== null) {
      headers["Content-Type"] = "application/json";
    }
    if (options.auth !== false && token) {
      headers.Authorization = `Bearer ${token}`;
    }
    return headers;
  }

  function makeBody(options: RequestOptions): BodyInit | null {
    if (options.body === undefined || options.body === null) return null;
    if (options.body instanceof FormData) return options.body;
    return JSON.stringify(options.body);
  }

  async function doFetch(
    path: string,
    options: RequestOptions,
    token: string | null,
  ): Promise<Response> {
    try {
      return await fetch(apiUrl(path, options.query), {
        method: options.method || "GET",
        headers: makeHeaders(options, token),
        body: makeBody(options),
      });
    } catch {
      throw new ApiError(0, "Cannot reach the API. Check your connection and try again.");
    }
  }

  async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
    const useAuth = options.auth !== false;
    let response = await doFetch(path, options, useAuth ? auth.accessToken.value : null);
    let retriedWithRefresh = false;

    if (
      response.status === 401 &&
      useAuth &&
      options.retryOn401 !== false &&
      auth.refreshToken.value
    ) {
      const newToken = await auth.refreshSession();
      if (newToken) {
        retriedWithRefresh = true;
        response = await doFetch(path, options, newToken);
      }
    }

    if (!response.ok) {
      let payload: unknown = null;
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
      const normalized = normalizeApiError(response.status, payload);
      if (response.status === 401 && useAuth && options.retryOn401 !== false) {
        // Never destroy the session when refresh failed transiently; only clear when
        // the refreshed token was rejected or there is no refresh token left.
        if (retriedWithRefresh || !auth.refreshToken.value) {
          auth.clearSession();
        }
      }
      throw new ApiError(normalized.status, normalized.message, normalized.fields);
    }

    if (response.status === 204) return undefined as T;
    const contentType = response.headers.get("content-type") || "";
    if (!contentType.includes("application/json")) {
      return (await response.text()) as unknown as T;
    }
    try {
      return (await response.json()) as T;
    } catch {
      return undefined as T;
    }
  }

  return {
    request,
    get: <T>(path: string, options: Omit<RequestOptions, "method" | "body"> = {}) =>
      request<T>(path, { ...options, method: "GET" }),
    post: <T>(path: string, body?: unknown, options: Omit<RequestOptions, "method" | "body"> = {}) =>
      request<T>(path, { ...options, method: "POST", body }),
    patch: <T>(path: string, body?: unknown, options: Omit<RequestOptions, "method" | "body"> = {}) =>
      request<T>(path, { ...options, method: "PATCH", body }),
    put: <T>(path: string, body?: unknown, options: Omit<RequestOptions, "method" | "body"> = {}) =>
      request<T>(path, { ...options, method: "PUT", body }),
    del: <T>(path: string, options: Omit<RequestOptions, "method" | "body"> = {}) =>
      request<T>(path, { ...options, method: "DELETE" }),
    apiUrl,
  };
}
