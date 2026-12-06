import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5175,
    proxy: {
      // Proxy les appels /api vers le backend FastAPI.
      // Cible 127.0.0.1 (IPv4) explicite : uvicorn ecoute en IPv4 par defaut,
      // alors que Node resout 'localhost' en IPv6 (::1) sur macOS,
      // ce qui fait echouer le proxy avec Network Error / WS onerror.
      '/api': {
        target: 'http://127.0.0.1:8030',
        changeOrigin: false,
        ws: true,
      },
    },
  },
})
