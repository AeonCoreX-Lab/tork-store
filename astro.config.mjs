import { cpSync } from 'node:fs';
import { defineConfig } from 'astro/config';
import react from '@astrojs/react';

// Serve the generated registry files beside the website so the
// editor / Module Hub can fetch them from the same static host:
// the full index.json (compatibility) and the crates.io-style
// sparse/ tree (single-package fetches).
const registryFiles = {
  name: 'tork-registry-files',
  hooks: {
    'astro:build:done': ({ dir }) => {
      cpSync(new URL('./index.json', import.meta.url),
        new URL('./index.json', dir));
      cpSync(new URL('./sparse', import.meta.url),
        new URL('./sparse', dir), { recursive: true });
    },
  },
};

export default defineConfig({
  site: 'https://aeoncorex-lab.github.io',
  base: '/tork-store',
  integrations: [react(), registryFiles],
});
