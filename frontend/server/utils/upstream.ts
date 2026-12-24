import { createError, setResponseHeader, type H3Event } from "h3";

export class UpstreamProxyError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "UpstreamProxyError";
  }
}

export interface UpstreamResource {
  body: string;
  contentType: string;
  cacheControl: string | null;
}

function normalizeBaseUrl(baseUrl: string): string {
  return String(baseUrl || "").trim().replace(/\/+$/, "");
}

/** Fetch a text/XML resource from the internal backend API. */
export async function fetchUpstreamResource(
  baseUrl: string,
  path: string,
  fetchImpl: typeof fetch = fetch,
): Promise<UpstreamResource> {
  const base = normalizeBaseUrl(baseUrl);
  if (!base) {
    throw new UpstreamProxyError("API internal base URL is not configured");
  }
  const requestPath = path.startsWith("/") ? path : `/${path}`;
  let response: Response;
  try {
    response = await fetchImpl(`${base}${requestPath}`, {
      headers: { accept: "text/plain, application/xml;q=0.9, */*;q=0.8" },
    });
  } catch {
    throw new UpstreamProxyError("Could not reach the API");
  }
  if (!response.ok) {
    throw new UpstreamProxyError(`API responded with ${response.status}`);
  }
  let body: string;
  try {
    body = await response.text();
  } catch {
    throw new UpstreamProxyError("Could not read the API response");
  }
  return {
    body,
    contentType: response.headers.get("content-type") || "text/plain; charset=utf-8",
    cacheControl: response.headers.get("cache-control"),
  };
}

/**
 * Proxy a public text/XML endpoint from the internal API, preserving
 * Content-Type and Cache-Control and mapping upstream failures to 502.
 */
export async function proxyUpstreamText(
  event: H3Event,
  options: {
    baseUrl: string;
    path: string;
    fallbackContentType: string;
    fetchImpl?: typeof fetch;
  },
): Promise<string> {
  try {
    const resource = await fetchUpstreamResource(
      options.baseUrl,
      options.path,
      options.fetchImpl,
    );
    setResponseHeader(
      event,
      "content-type",
      resource.contentType || options.fallbackContentType,
    );
    if (resource.cacheControl) {
      setResponseHeader(event, "cache-control", resource.cacheControl);
    }
    return resource.body;
  } catch (error) {
    const reason =
      error instanceof UpstreamProxyError ? error.message : "Could not reach the API";
    throw createError({
      statusCode: 502,
      statusMessage: "Bad Gateway",
      message: `Could not load ${options.path}: ${reason}`,
    });
  }
}
