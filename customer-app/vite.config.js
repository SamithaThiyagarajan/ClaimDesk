import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The customer app owns port 3000 (the ops app gets 3001). strictPort keeps a
// stray second instance from silently drifting onto the ops app's port.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    strictPort: true,
  },
});
