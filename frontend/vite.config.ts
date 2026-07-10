import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import path from 'node:path'

export default defineConfig({
  base: '/',
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'https://u528859-78351e099688.westd.seetacloud.com:8443',
        changeOrigin: true,
        secure: false,
        configure: (proxy) => {
          proxy.on('proxyReq', (proxyReq, req) => {
            // Preserve raw body for multipart/form-data uploads — the
            // default http-proxy behaviour may re-parse and break the
            // boundary-delimited body when changeOrigin is active.
            if (req.headers['content-type']?.includes('multipart/form-data')) {
              proxyReq.setHeader('content-type', req.headers['content-type'])
            }
          })
        },
      },
    },
  },
})
