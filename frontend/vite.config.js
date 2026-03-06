import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vitejs.dev/config/
export default defineConfig({
    plugins: [react()],
    server: {
        port: 3000,
        // Proxy API requests to Flask backend during development
        proxy: {
            '/api': {
                target: 'http://127.0.0.1:5001',
                changeOrigin: true,
                timeout: 60000,
                proxyTimeout: 60000,
            }
        }
    },
    build: {
        outDir: 'dist',
        sourcemap: true,
    }
})
