import process from 'node:process'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// In dev the API lives on Flask (`pymanteau serve`, port 5000); the built app is
// served by Flask itself, same-origin.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': process.env.PYMANTEAU_API || 'http://localhost:5000' },
  },
})
