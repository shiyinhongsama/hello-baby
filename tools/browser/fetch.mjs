// 无头 Chromium：抓取单个 URL 的正文
import { launch, UA } from './browser.mjs';

const args = process.argv.slice(2);
const url = args[0];
const getArg = (name, dflt) => {
  const i = args.indexOf(`--${name}`);
  return i >= 0 && args[i + 1] ? args[i + 1] : dflt;
};
const waitMs = parseInt(getArg('wait', '3000'), 10);
const maxChars = parseInt(getArg('max-chars', '6000'), 10);

const browser = await launch();
try {
  const ctx = await browser.newContext({ userAgent: UA, locale: 'zh-CN' });
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 45000 });
  await page.waitForTimeout(waitMs);
  const title = await page.title();
  const text = await page.evaluate(() => {
    const drop = ['script', 'style', 'noscript', 'svg', 'nav', 'header', 'footer', 'aside', 'form'];
    drop.forEach((t) => document.querySelectorAll(t).forEach((n) => n.remove()));
    const main = document.querySelector('article, main, [role=main]') || document.body;
    return (main.innerText || '').replace(/\n{3,}/g, '\n\n').trim();
  });
  console.log(`URL: ${url}\n标题: ${title}\n---\n${text.slice(0, maxChars)}`);
} finally {
  await browser.close();
}
