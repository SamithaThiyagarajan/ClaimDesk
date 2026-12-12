import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The ops desk owns port 3001 (the customer app gets 3000). strictPort keeps
// a stray second instance from silently drifting onto the customer port.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 3001,
    strictPort: true,
  },
});
