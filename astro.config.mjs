import node from "@astrojs/node";
import { defineConfig } from "astro/config";

export default defineConfig({
  adapter: node({ mode: "standalone" }),
  output: "server",
  site: process.env.SITE_URL ?? "http://localhost:4321",
  trailingSlash: "never",
  build: { format: "file" },
});
