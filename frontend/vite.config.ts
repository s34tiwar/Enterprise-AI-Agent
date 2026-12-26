import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'AGENT_')
  const target = new URL(env.AGENT_BACKEND_URL || 'http://127.0.0.1:8000')
  if (!['http:', 'https:'].includes(target.protocol) || target.username || target.password ||
      target.pathname !== '/' || target.search || target.hash) {
    throw new Error('AGENT_BACKEND_URL must be a plain HTTP(S) origin')
  }
  const proxy = { '/api/v1': { target: target.origin, changeOrigin: true } }
  return {
    plugins: [react()],
    server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy },
    preview: { host: '127.0.0.1', proxy },
  }
})
