import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";
import { readFileSync } from "node:fs";

export default defineConfig(({ mode }) => {
  // Frontend env lives under deploy/frontend/<env>; production builds use the
  // production dir, everything else (dev, test) uses dev.
  const envName = mode === "production" || mode === "staging" ? "production" : "dev";
  const envDir = path.resolve(__dirname, `../deploy/frontend/${envName}`);
  const env = loadEnv(mode, envDir, "");
  const apiKey = env.API_KEY || "";
  const backendUrl = env.BACKEND_URL || "http://localhost:8000";

  // Subpath mount point (e.g. "/linguaseeker"). Vite `base` must end with "/"
  // and live at the TOP level (not under build:). Production sets VITE_BASE_PATH
  // so index.html references /<mount>/assets/... and API/health URLs derive
  // from import.meta.env.BASE_URL (see lib/api/client.ts, useBackendHealth.ts).
  const rawBasePath = env.VITE_BASE_PATH || "/";
  const base = rawBasePath.endsWith("/") ? rawBasePath : `${rawBasePath}/`;

  const apiProxy = {
    target: backendUrl,
    changeOrigin: true,
    ...(apiKey ? { headers: { "X-API-Key": apiKey } } : {}),
    ...(base !== "/" ? { rewrite: (requestPath: string) => requestPath.slice(base.length - 1) } : {}),
  };

  const pkg = JSON.parse(readFileSync(path.resolve(__dirname, "package.json"), "utf-8"));
  const appVersion = env.VITE_APP_VERSION || pkg.version;

  return {
    envDir,
    base,
    plugins: [react()],
    define: {
      __APP_VERSION__: JSON.stringify(appVersion),
    },
    resolve: {
      alias: {
        "@": path.resolve(__dirname, "src"),
      },
    },
    server: {
      host: true,
      port: 3000,
      proxy: {
        [`${base}api/v1`]: apiProxy,
        [`${base}api/v2`]: apiProxy,
        [`${base}health`]: {
          target: backendUrl,
          changeOrigin: true,
        },
      },
    },
    build: {
      outDir: "dist",
      sourcemap: true,
    },
  };
});
