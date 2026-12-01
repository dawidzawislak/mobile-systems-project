import { defineConfig } from "vite";
import type { AliasOptions } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";
import path from "path";

const root = path.resolve(__dirname, "src");

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      strategies: "generateSW",
      registerType: "prompt",
      injectRegister: false,
      filename: "sw.js",

      manifest: false,

      workbox: {
        cleanupOutdatedCaches: true,
        skipWaiting: false,
        clientsClaim: false,

        globPatterns: [
          "**/*.{js,css,html,ico,png,svg,webp,woff,woff2}"
        ],

        navigateFallback: "/index.html",
        navigateFallbackDenylist: [
          /^\/api(?:\/|$)/
        ],

        runtimeCaching: []
      },

      devOptions: {
        enabled: false
      }
    })
  ],

  resolve: {
    alias: {
      "@": root,
    } as AliasOptions,
  },

  server: {
    host: true,
    port: 5173,
    allowedHosts: [".ngrok-free.dev"],
  },
});