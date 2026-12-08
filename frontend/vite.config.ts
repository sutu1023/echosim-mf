import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => ({
  base: mode === 'pages' ? '/echosim-mf/' : '/',
  build: { outDir: mode === 'pages' ? 'dist-pages' : 'dist' },
  plugins: [vue()],
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8097',
      '/health': 'http://127.0.0.1:8097',
    },
  },
}))
