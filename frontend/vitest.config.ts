import { fileURLToPath } from "node:url";
import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vitest/config";

const root = fileURLToPath(new URL(".", import.meta.url));
const appRoot = fileURLToPath(new URL("./app/", import.meta.url));

export default defineConfig({
  root,
  plugins: [
    {
      name: "vitest-client-flag",
      enforce: "pre",
      transform(code) {
        if (!code.includes("import.meta.client")) return null;
        return {
          code: code.replace(/\bimport\.meta\.client\b/g, "true"),
          map: null,
        };
      },
    },
    // Vitest bundles its own Vite version for config typings; plugin-vue is type-compatible at runtime.
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    vue() as any,
  ],
  resolve: {
    alias: {
      "~": appRoot,
    },
  },
  define: {
    "import.meta.client": "true",
  },
  test: {
    environment: "node",
    setupFiles: ["./vitest.setup.ts"],
    include: ["**/*.test.ts"],
    exclude: ["node_modules", ".nuxt", ".output", "dist"],
    coverage: {
      provider: "v8",
      reporter: ["text", "json-summary"],
      include: ["app/**/*.{ts,vue}"],
      exclude: ["app/**/*.test.ts", "app/types/**"],
      thresholds: {
        statements: 30,
        branches: 34,
        functions: 26,
        lines: 31,
      },
    },
  },
});
