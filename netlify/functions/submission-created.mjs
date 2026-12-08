// Runs by itself after each message sent through the contact form (Netlify Forms, spam already filtered):
// sends the visitor a copy of their message, from the CHRLS Production address.
// Off until these environment variables are set in Netlify (Site configuration > Environment variables):
//   SMTP_HOST  mail.infomaniak.com      SMTP_PORT  465
//   SMTP_USER  dario@chrlsproduction.com
//   SMTP_PASS  an application password created for this mailbox
//   MAIL_FROM  CHRLS Production <dario@chrlsproduction.com>   (optional)
import nodemailer from 'nodemailer';

const TEXT = {
  fr: {
    subject: 'Votre message à CHRLS Production',
    hello: (n) => `Bonjour ${n},`,
    body: 'Merci pour votre message, je l’ai bien reçu et je vous réponds dans les plus brefs délais.\nEn voici une copie :',
    labels: { type: 'Type de projet', source: 'Vous m’avez connu via', message: 'Message' }, sep: ' : ',
    bye: 'À bientôt,\nDario — CHRLS Production\nhttps://chrlsproduction.com',
  },
  en: {
    subject: 'Your message to CHRLS Production',
    hello: (n) => `Hello ${n},`,
    body: 'Thank you for your message. I have received it and will get back to you as soon as possible.\nHere is a copy:',
    labels: { type: 'Type of project', source: 'Found me via', message: 'Message' }, sep: ': ',
    bye: 'Talk soon,\nDario — CHRLS Production\nhttps://chrlsproduction.com',
  },
  nl: {
    subject: 'Uw bericht aan CHRLS Production',
    hello: (n) => `Hallo ${n},`,
    body: 'Bedankt voor uw bericht. Ik heb het goed ontvangen en neem zo snel mogelijk contact met u op.\nHier is een kopie:',
    labels: { type: 'Soort project', source: 'Gevonden via', message: 'Bericht' }, sep: ': ',
    bye: 'Tot binnenkort,\nDario — CHRLS Production\nhttps://chrlsproduction.com',
  },
};

const clean = (v, max) => String(v || '').replace(/[\r\n]+/g, ' ').trim().slice(0, max);

export const handler = async (event) => {
  const { SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, MAIL_FROM } = process.env;
  if (!SMTP_HOST || !SMTP_USER || !SMTP_PASS) return { statusCode: 200, body: 'copy off' };
  let payload;
  try { payload = JSON.parse(event.body || '{}').payload; } catch (e) { return { statusCode: 200 }; }
  if (!payload || payload.form_name !== 'contact') return { statusCode: 200 };
  const d = payload.data || {};
  if (d['bot-field']) return { statusCode: 200 };
  const to = clean(d.email, 200);
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(to)) return { statusCode: 200 };
  const t = TEXT[d.langue] || TEXT.fr;
  const name = clean(d.nom, 120) || '';
  const fields = [
    d.type ? `${t.labels.type}${t.sep}${clean(d.type, 120)}` : null,
    d.source ? `${t.labels.source}${t.sep}${clean(d.source, 120)}` : null,
  ].filter(Boolean);
  const lines = [t.hello(name), '', t.body, '', ...fields, `${t.labels.message}${t.sep.trimEnd()}`, String(d.message || '').slice(0, 5000), '', t.bye];
  const port = Number(SMTP_PORT || 465);
  const mail = nodemailer.createTransport({ host: SMTP_HOST, port, secure: port === 465, auth: { user: SMTP_USER, pass: SMTP_PASS } });
  try {
    await mail.sendMail({ from: MAIL_FROM || `CHRLS Production <${SMTP_USER}>`, to, replyTo: SMTP_USER, subject: t.subject, text: lines.join('\n') });
  } catch (e) {
    console.error('copy not sent:', e && e.message);
  }
  return { statusCode: 200 };
};
