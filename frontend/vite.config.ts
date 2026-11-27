import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

/**
 * Le frontend ne connaît que des chemins relatifs (`/chat`, `/triage`,
 * `/tickets/fichiers`) : en développement Vite les relaie vers l'API FastAPI,
 * dont l'adresse se règle par `VITE_API_PROXY` sans toucher au code.
 */
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', '')
  const cible = env.VITE_API_PROXY || 'http://127.0.0.1:8000'

  return {
    plugins: [react()],
    server: {
      host: '127.0.0.1',
      port: Number(env.VITE_PORT) || 5173,
      proxy: {
        '/chat': { target: cible, changeOrigin: true },
        '/triage': { target: cible, changeOrigin: true },
        '/tickets': { target: cible, changeOrigin: true },
      },
    },
  }
})
