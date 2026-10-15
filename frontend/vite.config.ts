import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The build goes to app/static. FastAPI serves it in Databricks Apps.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  build: {
    outDir: "../app/static",
    emptyOutDir: true,
  },
  server: {
    // Local work: the FastAPI back end runs on port 8000.
    proxy: { "/api": "http://localhost:8000" },
  },
});
