import {spawn} from 'node:child_process';
import {setTimeout as pause} from 'node:timers/promises';

function stripBotAddress(value, botJids) {
  // The caller already checked mention metadata. Only the bot's own normalized
  // phone/LID may be removed, not another user's visible mention or bare text.
  const isBot = digits => botJids.has(digits + '@s.whatsapp.net') || botJids.has(digits + '@lid');
  return value
    .replace(/^\s*@([0-9]{1,30})(?=$|[\s,:;.!?])[,;:.!?]?\s*/, (all, digits) => isBot(digits) ? '' : all)
    .replace(/(?:^|\s+)@([0-9]{1,30})[,;:.!?]?\s*$/, (all, digits) => isBot(digits) ? '' : all)
    .trim();
}

export function route(raw, {allow, you, normalize, sent, now = Date.now() / 1000}) {
  const key = raw?.key;
  const chat = key?.remoteJid;
  const group = typeof chat === 'string' && chat.endsWith('@g.us');
  const direct = typeof chat === 'string' && /@(?:s\.whatsapp\.net|lid)$/.test(chat);
  if ((!group && !direct) || !allow.has(chat) || key.fromMe !== false || !key.id) return;
  const stamp = Number(raw.messageTimestamp);
  if (!Number.isSafeInteger(stamp) || now - stamp > 120 || stamp - now > 15) return;
  const ext = raw.message?.extendedTextMessage;
  const text = raw.message?.conversation ?? ext?.text;
  if (typeof text !== 'string' || !text.trim() || text.length > 1000) return;
  const context = ext?.contextInfo;
  const quote = context?.stanzaId && sent.get(chat + ':' + context.stanzaId);
  const mentioned = Array.isArray(context?.mentionedJid) &&
    context.mentionedJid.some(j => typeof j === 'string' && you.has(normalize(j)));
  if (group && !mentioned && !quote) return;
  const actor = group ? key.participant : chat;
  if (typeof actor !== 'string') return;
  const cleaned = mentioned ? stripBotAddress(text, you) : text.trim();
  if (!cleaned) return;
  const explicitCheck = /^\/?fact[ -]?check\s*$/i.test(cleaned);
  const selected = context?.quotedMessage?.conversation ?? context?.quotedMessage?.extendedTextMessage?.text;
  const chosenQuote = explicitCheck && (direct || mentioned) && typeof selected === 'string'
    && selected.length <= 500 ? selected : quote;
  const favoritesWrite = /^\/favorites +.+$/i.test(cleaned) && !/^\/favorites +export$/i.test(cleaned);
  const aiModeWrite = /^\/aimode\s+(?:sports-only|minimal-ai|full-ai)$/i.test(cleaned);
  const preferenceWrite = direct && (favoritesWrite || aiModeWrite);
  return {chat, id: chat + ':' + key.id, payload: {
    text: cleaned, platform: "whatsapp", addressed: true, scope: group ? 'group' : 'direct', conversation_id: 'wa:' + chat, actor_id: 'wa:' + actor,
    ...(chosenQuote ? {quoted: chosenQuote} : {}),
    // Only the adapter supplies mutation order; never take a token or clock
    // from text or quoted data. Other transports never emit these fields.
    ...(preferenceWrite && typeof key.id === 'string' && /^[A-Za-z0-9_-]{1,128}$/.test(key.id)
      ? {whatsapp_event_id:key.id, whatsapp_event_at:stamp} : {})
  }};
}

export function runGateway({script, config, payload, cwd, python='python3', timeout=8000, signal}) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) { reject(signal.reason); return; }
    const proc = spawn(python, [script, '--config', config], {cwd, shell:false, stdio:['pipe','pipe','ignore']});
    const chunks = [];
    let bytes = 0;
    const cleanup = () => {
      clearTimeout(timer);
      signal?.removeEventListener('abort', abort);
    };
    const abort = () => {
      cleanup();
      proc.kill('SIGKILL');
      reject(signal.reason);
    };
    const fail = () => {
      cleanup();
      proc.kill('SIGKILL');
      reject(new Error('Gateway unavailable'));
    };
    const timer = setTimeout(fail, timeout);
    signal?.addEventListener('abort', abort, {once:true});
    proc.stdout.on('data', chunk => {
      bytes += chunk.length;
      if (bytes > 16000) fail();
      else chunks.push(chunk);
    });
    proc.once('error', fail);
    proc.stdin.on('error', fail);
    proc.once('close', code => {
      cleanup();
      if (code === 0 && bytes <= 16000) resolve(Buffer.concat(chunks).toString('utf8').trim());
      else reject(new Error('Gateway unavailable'));
    });
    proc.stdin.end(JSON.stringify(payload));
  });
}

export function reconnectable(code, reason) {
  return [reason.connectionClosed, reason.connectionLost, reason.timedOut,
    reason.restartRequired, reason.unavailableService].filter(Number.isInteger).includes(code);
}

export function remember(map, key, value, max = 1000) {
  map.set(key, value);
  if (map.size > max) map.delete(map.keys().next().value);
}

export class PilotSendDeadline extends Error {
  constructor() { super('Pilot send timed out without a confirmation.'); }
}

// This bounds waiting, not the underlying provider operation. Once begun,
// a send can succeed after a close/deadline; never replay it on that evidence.
export function boundedPilotSend(send, {signal, timeout = 8000} = {}) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) { reject(signal.reason); return; }
    const aborted = () => finish(reject, signal.reason);
    let pending = true;
    const finish = (complete, value) => {
      if (!pending) return;
      pending = false;
      clearTimeout(timer);
      signal?.removeEventListener('abort', aborted);
      complete(value);
    };
    const timer = setTimeout(() => finish(reject, new PilotSendDeadline()), timeout);
    signal?.addEventListener('abort', aborted, {once:true});
    Promise.resolve().then(() => {
      signal?.throwIfAborted();
      return send();
    }).then(value => finish(resolve, value), error => finish(reject, error));
  });
}

// Baileys end() can return immediately when destruction has already started.
// Observe both the terminal pinned socket status and the underlying WebSocket
// close. A shutdown promise, closed-event alone, or session error is not proof.
export async function confirmedPilotClose(sock, {timeout = 5000, poll = 25} = {}) {
  const checking = new AbortController();
  try {
    await boundedPilotSend(async () => {
      await sock.end(new Error('Local stop'));
      checking.signal.throwIfAborted();
      while (sock.getStatus() !== 'destroyed' || sock.ws?.isClosed !== true)
        await pause(poll, undefined, {signal:checking.signal});
    }, {timeout});
    return true;
  } catch {
    return false;
  } finally {
    checking.abort();
  }
}
