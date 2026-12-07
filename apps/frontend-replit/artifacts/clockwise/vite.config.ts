import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "path";
import { readFileSync } from "fs";
import runtimeErrorOverlay from "@replit/vite-plugin-runtime-error-modal";

const rawPort = process.env.PORT ?? "5190";

const port = Number(rawPort);

if (Number.isNaN(port) || port <= 0) {
  throw new Error(`Invalid PORT value: "${rawPort}"`);
}

const basePath = process.env.BASE_PATH ?? "/";
const host = process.env.HOST ?? "127.0.0.1";
const httpsEnabled = process.env.FRONTEND_HTTPS_ENABLED === "true";
const repoRoot = path.resolve(import.meta.dirname, "..", "..", "..", "..");

// API proxy — forward /api/* to the FastAPI backend so the browser never
// makes cross-origin requests during local development.
const apiTarget =
  process.env.API_PROXY_TARGET ??
  `http://${process.env.API_HOST ?? "127.0.0.1"}:${process.env.API_PORT ?? "8443"}`;

const backendHttpsEnabled = process.env.BACKEND_HTTPS_ENABLED === "true";

function resolveFromRepoRoot(filePath: string) {
  return path.isAbsolute(filePath) ? filePath : path.resolve(repoRoot, filePath);
}

const https = httpsEnabled
  ? {
      cert: readFileSync(
        resolveFromRepoRoot(
          process.env.FRONTEND_SSL_CERT_FILE ?? "certs/local/frontend.crt",
        ),
      ),
      key: readFileSync(
        resolveFromRepoRoot(
          process.env.FRONTEND_SSL_KEY_FILE ?? "certs/local/frontend.key",
        ),
      ),
    }
  : undefined;

export default defineConfig({
  base: basePath,
  plugins: [
    react(),
    tailwindcss(),
    runtimeErrorOverlay(),
    ...(process.env.NODE_ENV !== "production" &&
    process.env.REPL_ID !== undefined
      ? [
          await import("@replit/vite-plugin-cartographer").then((m) =>
            m.cartographer({
              root: path.resolve(import.meta.dirname, ".."),
            }),
          ),
          await import("@replit/vite-plugin-dev-banner").then((m) =>
            m.devBanner(),
          ),
        ]
      : []),
  ],
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "src"),
      "@assets": path.resolve(import.meta.dirname, "..", "..", "attached_assets"),
    },
    dedupe: ["react", "react-dom"],
  },
  root: path.resolve(import.meta.dirname),
  build: {
    outDir: path.resolve(import.meta.dirname, "dist/public"),
    emptyOutDir: true,
  },
  server: {
    port,
    strictPort: true,
    host,
    https,
    allowedHosts: true,
    fs: {
      strict: true,
    },
    proxy: {
      "/api": {
        target: apiTarget,
        changeOrigin: true,
        secure: !backendHttpsEnabled,
      },
    },
  },
  preview: {
    port,
    host,
    https,
    allowedHosts: true,
    // `vite preview` doesn't inherit `server.proxy` — without this, a
    // production build can serve pages fine but every /api/* call 404s.
    proxy: {
      "/api": {
        target: apiTarget,
        changeOrigin: true,
        secure: !backendHttpsEnabled,
      },
    },
  },
});
