import { defineEventHandler } from "h3";
import { proxyUpstreamText } from "../utils/upstream";

export default defineEventHandler((event) => {
  const config = useRuntimeConfig(event);
  return proxyUpstreamText(event, {
    baseUrl: String(config.apiInternalBase || "http://localhost:8000"),
    path: "/sitemap.xml",
    fallbackContentType: "application/xml; charset=utf-8",
  });
});
