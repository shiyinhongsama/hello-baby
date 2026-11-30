// 公共：无头 Chromium 启动参数与可执行文件探测
import { chromium } from 'playwright';
import { existsSync } from 'node:fs';

const CANDIDATES = [
  process.env.PLAYWRIGHT_CHROMIUM_PATH,
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
  '/usr/bin/google-chrome',
  '/usr/bin/chrome',
  '/usr/lib/chromium/chromium',
].filter(Boolean);

export function executablePath() {
  for (const p of CANDIDATES) {
    if (existsSync(p)) return p;
  }
  return undefined; // 交给 Playwright 自带的下载版本
}

export async function launch() {
  return chromium.launch({
    headless: true,
    executablePath: executablePath(),
    args: [
      '--no-sandbox',
      '--disable-dev-shm-usage',
      '--disable-gpu',
      '--blink-settings=imagesEnabled=false',
    ],
  });
}

export const UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36';
