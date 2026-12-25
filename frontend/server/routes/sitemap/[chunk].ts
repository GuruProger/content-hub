import { createError, defineEventHandler } from "h3";
import { proxyUpstreamText } from "../../utils/upstream";

const SITEMAP_CHUNK_PARAM = /^[1-9]\d*\.xml$/;

export default defineEventHandler((event) => {
  const config = useRuntimeConfig(event);
  const chunk = String(event.context.params?.chunk ?? "");
  if (!SITEMAP_CHUNK_PARAM.test(chunk)) {
    throw createError({
      statusCode: 404,
      statusMessage: "Not Found",
      message: "Sitemap not found",
    });
  }
  return proxyUpstreamText(event, {
    baseUrl: String(config.apiInternalBase || "http://localhost:8000"),
    path: `/sitemap/${chunk}`,
    fallbackContentType: "application/xml; charset=utf-8",
  });
});
