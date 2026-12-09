// Runs by itself after each successful publish of the site.
// Tells Bing (and the other search engines that share IndexNow: Yandex, Seznam, Naver…) which pages
// changed, so they come back to read them quickly. Bing also feeds Copilot and ChatGPT search.
// The pages that changed are the ones dated today (or yesterday, for a publish around midnight)
// in the sitemap. The key is public by design: it is also served at https://chrlsproduction.com/<key>.txt
const SITE = 'https://chrlsproduction.com';
const KEY = '45e58d813144566115dff70915123f32';

export const handler = async (event) => {
  let payload = {};
  try { payload = JSON.parse(event.body || '{}').payload || {}; } catch (e) { /* not a deploy event */ }
  if (payload.context && payload.context !== 'production') return { statusCode: 200, body: 'not production' };
  try {
    const xml = await (await fetch(`${SITE}/sitemap.xml`, { signal: AbortSignal.timeout(8000) })).text();
    const day = (d) => new Date(Date.now() - d * 86400000).toISOString().slice(0, 10);
    const recent = new Set([day(0), day(1)]);
    const urls = [...xml.matchAll(/<url>([\s\S]*?)<\/url>/g)]
      .map((m) => ({ loc: (m[1].match(/<loc>([^<]+)<\/loc>/) || [])[1], mod: (m[1].match(/<lastmod>([^<]+)<\/lastmod>/) || [])[1] }))
      .filter((u) => u.loc && recent.has(u.mod))
      .map((u) => u.loc);
    if (!urls.length) return { statusCode: 200, body: 'nothing changed' };
    const res = await fetch('https://api.indexnow.org/indexnow', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
      body: JSON.stringify({ host: 'chrlsproduction.com', key: KEY, keyLocation: `${SITE}/${KEY}.txt`, urlList: urls }),
      signal: AbortSignal.timeout(8000),
    });
    console.log(`IndexNow: ${urls.length} pages sent, answer ${res.status}`);
    return { statusCode: 200, body: `sent ${urls.length}: ${res.status}` };
  } catch (e) {
    console.log('IndexNow skipped:', e.message);
    return { statusCode: 200, body: 'skipped' };
  }
};
