import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { speechApi } from './server/speech-api.js'

export default defineConfig({
  plugins: [vue(), speechApi()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    fs: {
      deny: ['.env', '.env.*', '*.{crt,pem}', '**/.git/**', '**/.venv/**', '**/.run/**', '**/models/**'],
    },
  },
})
