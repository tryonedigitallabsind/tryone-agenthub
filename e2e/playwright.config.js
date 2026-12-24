import { defineConfig } from '@playwright/test';

const python = process.env.PYTHON || 'python';

export default defineConfig({
  testDir: '.',
  timeout: 60_000,
  workers: 1,
  use: {
    baseURL: 'http://127.0.0.1:8077', viewport: { width: 1440, height: 900 },
    launchOptions: process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {},
  },
  webServer: {
    command: `rm -rf /tmp/agenthub-e2e && cd ../backend && ${python} -m uvicorn app.main:app --port 8077`,
    url: 'http://127.0.0.1:8077/api/health',
    env: { ...process.env, AGENTHUB_DATA_DIR: '/tmp/agenthub-e2e', AGENTHUB_OLLAMA_URL: 'http://127.0.0.1:9' },
  },
});
