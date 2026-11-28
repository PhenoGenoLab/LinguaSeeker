import path from "node:path";
import { defineConfig } from "vitest/config";
import { loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import { readFileSync } from "node:fs";

const pkg = JSON.parse(
  readFileSync(path.resolve(__dirname, "package.json"), "utf-8"),
);

export default defineConfig(({ mode }) => {
  const envDir = path.resolve(__dirname, "../deploy/frontend/dev");
  const env = loadEnv(mode, envDir, "");
  const appVersion = env.VITE_APP_VERSION || pkg.version;

  return {
    envDir,
    plugins: [react()],
    define: {
      __APP_VERSION__: JSON.stringify(appVersion),
    },
    resolve: {
      alias: {
        "@": path.resolve(__dirname, "src"),
      },
    },
    test: {
      environment: "jsdom",
      include: ["tests/**/*.test.tsx"],
      setupFiles: ["tests/setup.ts"],
    },
  };
});
