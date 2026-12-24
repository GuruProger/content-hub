import type { H3Event } from "h3";
import { describe, expect, it, vi } from "vitest";
import { fetchUpstreamResource, proxyUpstreamText, UpstreamProxyError } from "./upstream";

function fakeEvent() {
  const headers: Record<string, string> = {};
  const event = {
    node: {
      res: {
        setHeader(name: string, value: string) {
          headers[name] = value;
        },
      },
    },
  } as unknown as H3Event;
  return { event, headers };
}

describe("upstream SEO proxy", () => {
  it("fetches body and preserves content headers", async () => {
    const fetchImpl = vi.fn(async (input: RequestInfo | URL) => {
      expect(String(input)).toBe("http://backend:8000/sitemap.xml");
      return new Response("<urlset />", {
        status: 200,
        headers: {
          "content-type": "application/xml; charset=utf-8",
          "cache-control": "public, max-age=300",
        },
      });
    });

    const resource = await fetchUpstreamResource(
      "http://backend:8000/",
      "/sitemap.xml",
      fetchImpl,
    );

    expect(resource).toEqual({
      body: "<urlset />",
      contentType: "application/xml; charset=utf-8",
      cacheControl: "public, max-age=300",
    });
  });

  it("writes upstream content-type and cache-control onto the response", async () => {
    const { event, headers } = fakeEvent();
    const fetchImpl = vi.fn(async () =>
      new Response("User-agent: *\nAllow: /\n", {
        status: 200,
        headers: {
          "content-type": "text/plain; charset=utf-8",
          "cache-control": "public, max-age=300",
        },
      }),
    );

    const body = await proxyUpstreamText(event, {
      baseUrl: "http://backend:8000",
      path: "/robots.txt",
      fallbackContentType: "text/plain; charset=utf-8",
      fetchImpl,
    });

    expect(body).toContain("User-agent: *");
    expect(headers["content-type"]).toBe("text/plain; charset=utf-8");
    expect(headers["cache-control"]).toBe("public, max-age=300");
  });

  it("returns 502 when the upstream request fails or responds with an error", async () => {
    const { event } = fakeEvent();
    const network = vi.fn(async () => {
      throw new TypeError("fetch failed");
    });
    await expect(
      proxyUpstreamText(event, {
        baseUrl: "http://backend:8000",
        path: "/robots.txt",
        fallbackContentType: "text/plain; charset=utf-8",
        fetchImpl: network,
      }),
    ).rejects.toMatchObject({ statusCode: 502 });

    const upstream500 = vi.fn(async () => new Response("boom", { status: 500 }));
    await expect(
      proxyUpstreamText(event, {
        baseUrl: "http://backend:8000",
        path: "/sitemap.xml",
        fallbackContentType: "application/xml; charset=utf-8",
        fetchImpl: upstream500,
      }),
    ).rejects.toMatchObject({ statusCode: 502 });
  });

  it("rejects a missing internal base URL", async () => {
    await expect(fetchUpstreamResource("", "/robots.txt")).rejects.toBeInstanceOf(
      UpstreamProxyError,
    );
  });
});
