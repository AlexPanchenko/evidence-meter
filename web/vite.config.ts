import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Ports come from `make` (API_PORT, WEB_PORT; per worktree), defaults 8000 and 5173.
const apiPort = process.env.API_PORT ?? '8000'
const webPort = Number(process.env.WEB_PORT ?? '5173')

// Dev server on localhost only; /api goes to the backend (make dev), see docs/adr/0004.
export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: webPort,
    strictPort: true,
    proxy: {
      '/api': { target: `http://127.0.0.1:${apiPort}`, rewrite: (path) => path.replace(/^\/api/, '') },
    },
  },
})
