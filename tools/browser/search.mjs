// 无头 Chromium：搜索引擎检索，输出结果列表（标题 + URL + 摘要）
import { launch, UA } from './browser.mjs';

const args = process.argv.slice(2);
const query = args[0];
const getArg = (name, dflt) => {
  const i = args.indexOf(`--${name}`);
  return i >= 0 && args[i + 1] ? args[i + 1] : dflt;
};
const waitMs = parseInt(getArg('wait', '3000'), 10);
const limit = parseInt(getArg('limit', '8'), 10);

const browser = await launch();
try {
  const ctx = await browser.newContext({ userAgent: UA, locale: 'zh-CN' });
  const page = await ctx.newPage();
  const url = `https://www.bing.com/search?q=${encodeURIComponent(query)}&setlang=zh-Hans`;
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 45000 });
  await page.waitForTimeout(waitMs);
  const results = await page.evaluate(() => {
    const out = [];
    document.querySelectorAll('li.b_algo').forEach((li) => {
      const a = li.querySelector('h2 a');
      const snippet = li.querySelector('.b_caption p, .b_lineclamp2, p');
      if (a) {
        out.push({
          title: (a.innerText || '').trim(),
          url: a.href,
          snippet: (snippet ? snippet.innerText : '').trim().slice(0, 300),
        });
      }
    });
    return out;
  });
  if (!results.length) {
    console.log('没有取到检索结果');
  } else {
    console.log(`检索: ${query}`);
    results.slice(0, limit).forEach((r, i) => {
      console.log(`\n${i + 1}. ${r.title}\n   ${r.url}\n   ${r.snippet}`);
    });
  }
} finally {
  await browser.close();
}
