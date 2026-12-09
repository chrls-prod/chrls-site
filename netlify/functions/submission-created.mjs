// Runs by itself after each message sent through the contact form (Netlify Forms, spam already filtered):
//  1. sends the message to Dario (reply goes straight to the visitor), with a warning when the visitor's
//     address looks wrong (misspelled provider, or a domain that cannot receive mail);
//  2. sends the visitor a copy of their message, unless their address looks wrong.
// Off until these environment variables are set in Netlify (Keys and secrets):
//   SMTP_HOST  mail.infomaniak.com      SMTP_PORT  465
//   SMTP_USER  dario@chrlsproduction.com
//   SMTP_PASS  a device password created for this mailbox (Infomaniak)
//   MAIL_FROM  CHRLS Production <dario@chrlsproduction.com>   (optional)
//   OWNER_EMAIL  where new messages go (optional, SMTP_USER by default)
import nodemailer from 'nodemailer';
import { suggest, canReceive } from '../lib/mail-domains.mjs';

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
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const handler = async (event) => {
  const { SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, MAIL_FROM, OWNER_EMAIL } = process.env;
  if (!SMTP_HOST || !SMTP_USER || !SMTP_PASS) return { statusCode: 200, body: 'mail off' };
  let payload;
  try { payload = JSON.parse(event.body || '{}').payload; } catch (e) { return { statusCode: 200 }; }
  if (!payload || payload.form_name !== 'contact') return { statusCode: 200 };
  const d = payload.data || {};
  if (d['bot-field']) return { statusCode: 200 };

  const lang = TEXT[d.langue] ? d.langue : 'fr';
  const name = clean(d.nom, 120);
  const to = clean(d.email, 200);
  const type = clean(d.type, 120), source = clean(d.source, 120);
  const message = String(d.message || '').slice(0, 5000);
  const validSyntax = EMAIL.test(to);
  const domain = validSyntax ? to.slice(to.lastIndexOf('@') + 1).toLowerCase() : '';
  const typo = validSyntax ? suggest(domain) : null;
  const reach = validSyntax ? await canReceive(domain) : { ok: false, why: 'syntax' };

  const port = Number(SMTP_PORT || 465);
  const mail = nodemailer.createTransport({ host: SMTP_HOST, port, secure: port === 465, auth: { user: SMTP_USER, pass: SMTP_PASS } });

  // the copy is not sent to an address that looks wrong (a misspelled domain may belong to someone else)
  const copyOk = validSyntax && reach.ok && !typo;

  // 1. the message, to Dario
  const warn = [];
  if (!validSyntax) warn.push('l’adresse e-mail est incomplète ou invalide');
  else if (!reach.ok) warn.push(`le domaine « ${domain} » ne reçoit pas d’e-mails`);
  if (typo) warn.push(`faute de frappe probable dans l’adresse (« ${domain} » au lieu de « ${typo} »)`);
  const fixHint = typo ? `Vérifie l’adresse avant de répondre : sans doute ${to.slice(0, to.lastIndexOf('@'))}@${typo}.` : 'Pas de réponse possible par e-mail à cette adresse.';
  const ownerText = [
    warn.length ? `⚠ Attention : ${warn.join(' ; ')}. Aucune copie n’a été envoyée au visiteur.\n` : null,
    `Nom : ${name || '(vide)'}`,
    `E-mail : ${to || '(vide)'}`,
    type ? `Type de projet : ${type}` : null,
    source ? `Connu via : ${source}` : null,
    `Langue du site : ${lang.toUpperCase()}`,
    '',
    'Message :',
    message || '(vide)',
    '',
    '—',
    copyOk ? 'Réponds directement à cet e-mail pour écrire au visiteur.' : fixHint,
  ].filter((l) => l !== null).join('\n');
  try {
    await mail.sendMail({
      from: `Site CHRLS Production <${SMTP_USER}>`,
      to: OWNER_EMAIL || SMTP_USER,
      replyTo: validSyntax ? { name: name || to, address: to } : undefined,
      subject: `${warn.length ? '⚠ ' : ''}Nouveau message du site — ${name || 'sans nom'}${type ? ` (${type})` : ''}`,
      text: ownerText,
    });
  } catch (e) {
    console.error('message not sent to owner:', e && e.message);
  }

  // 2. the copy, to the visitor
  if (!copyOk) return { statusCode: 200 };
  const t = TEXT[lang];
  const fields = [type ? `${t.labels.type}${t.sep}${type}` : null, source ? `${t.labels.source}${t.sep}${source}` : null].filter(Boolean);
  const lines = [t.hello(name), '', t.body, '', ...fields, `${t.labels.message}${t.sep.trimEnd()}`, message, '', t.bye];
  try {
    await mail.sendMail({ from: MAIL_FROM || `CHRLS Production <${SMTP_USER}>`, to, replyTo: SMTP_USER, subject: t.subject, text: lines.join('\n') });
  } catch (e) {
    console.error('copy not sent:', e && e.message);
  }
  return { statusCode: 200 };
};
