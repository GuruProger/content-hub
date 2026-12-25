// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  compatibilityDate: "2024-11-01",
  ssr: false,
  devtools: { enabled: false },

  modules: ["@primevue/nuxt-module", "@nuxt/eslint"],

  // The module only generates `.nuxt/eslint.config.mjs`; formatting is handled by Prettier.
  eslint: {
    config: {
      stylistic: false,
    },
  },

  css: ["~/assets/css/main.css"],

  runtimeConfig: {
    // Server-side origin used by Nitro proxy routes (robots.txt, sitemap.xml).
    apiInternalBase: process.env.NUXT_API_INTERNAL_BASE || "http://localhost:8000",
    public: {
      apiBase: process.env.NUXT_PUBLIC_API_BASE || "http://localhost:8000",
    },
  },

  primevue: {
    components: {
      prefix: "Prime",
      include: "*",
      exclude: ["Form", "FormField", "Editor", "Chart"],
    },
    importTheme: {
      from: "~/theme/grid-ink",
      as: "GridInkTheme",
    },
    options: {
      ripple: false,
      inputVariant: "outlined",
    },
  },

  app: {
    head: {
      title: "Content Hub",
      htmlAttrs: { lang: "en" },
      meta: [
        { charset: "utf-8" },
        { name: "viewport", content: "width=device-width, initial-scale=1" },
        {
          name: "description",
          content:
            "Independent journal of software craft — engineering, design, and the daily practice of shipping work that lasts.",
        },
      ],
      link: [{ rel: "icon", type: "image/svg+xml", href: "/favicon.svg" }],
    },
  },

  devServer: {
    port: 3000,
    host: "0.0.0.0",
  },

  vite: {
    server: {
      watch: {
        usePolling: true,
      },
      allowedHosts: true,
      strictPort: true,
    },
  },
});
