// Asked by the contact form before sending: can this e-mail domain receive mail?
// Only the domain is sent here, never the address. Answers { ok: true|false }.
// When DNS cannot be reached the answer is ok: true, so a visitor is never blocked by a hiccup.
import { canReceive } from '../lib/mail-domains.mjs';

export const handler = async (event) => {
  const { ok, why } = await canReceive((event.queryStringParameters || {}).d);
  return {
    statusCode: 200,
    headers: { 'Content-Type': 'application/json', 'Cache-Control': 'public, max-age=600' },
    body: JSON.stringify({ ok, why }),
  };
};
