import { defineEventHandler } from "h3";
import { proxyUpstreamText } from "../utils/upstream";

export default defineEventHandler((event) => {
  const config = useRuntimeConfig(event);
  return proxyUpstreamText(event, {
    baseUrl: String(config.apiInternalBase || "http://localhost:8000"),
    path: "/robots.txt",
    fallbackContentType: "text/plain; charset=utf-8",
  });
});
