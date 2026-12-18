// Trusted raw request adapter. No server or Discord transport is started here.
import {createPublicKey, verify} from 'node:crypto';
import {DatabaseSync} from 'node:sqlite';

const MAX_BODY = 16 * 1024;
const MAX_AGE = 120;
const FUTURE_SKEW = 5;
const ED25519_SPKI = Buffer.from('302a300506032b6570032100', 'hex');
const hex = (value, size) => typeof value === 'string' && value.length === size && /^[0-9a-f]+$/i.test(value);
const snowflake = value => typeof value === 'string' && /^[1-9][0-9]{0,19}$/.test(value)
  && BigInt(value) <= 18446744073709551615n;
const reply = (status, body) => ({status, body});

function privateReply(content) {
  return {type: 4, data: {content, flags: 64, allowed_mentions: {parse: [], replied_user: false}}};
}

export function createReplayJournal(path, {maxEntries = 4096} = {}) {
  if (typeof path !== 'string' || !path || path === ':memory:' || !Number.isInteger(maxEntries)
      || maxEntries < 1 || maxEntries > 100_000) throw new TypeError('Use a bounded local replay database.');
  const db = new DatabaseSync(path);
  db.exec("PRAGMA busy_timeout=90; CREATE TABLE IF NOT EXISTS discord_seen (scope TEXT NOT NULL, id TEXT NOT NULL, expiry INTEGER NOT NULL, PRIMARY KEY(scope,id)); CREATE INDEX IF NOT EXISTS discord_seen_expiry ON discord_seen(expiry); CREATE TABLE IF NOT EXISTS discord_clock (singleton INTEGER PRIMARY KEY CHECK(singleton=1), highest INTEGER NOT NULL)");
  const last = db.prepare("SELECT highest FROM discord_clock WHERE singleton=1");
  const advance = db.prepare("INSERT INTO discord_clock VALUES(1,?) ON CONFLICT(singleton) DO UPDATE SET highest=excluded.highest");
  const expire = db.prepare("DELETE FROM discord_seen WHERE expiry < ?");
  const seen = db.prepare("SELECT 1 FROM discord_seen WHERE scope=? AND id=?");
  const count = db.prepare("SELECT COUNT(*) AS n FROM discord_seen");
  const add = db.prepare("INSERT INTO discord_seen(scope,id,expiry) VALUES(?,?,?)");
  return {
    remember(scope, id, expiry, now) {
      db.exec("BEGIN IMMEDIATE");
      try {
        const high = last.get()?.highest;
        if (high !== undefined && now < high) {
          db.exec("COMMIT");
          return 'clock';
        }
        advance.run(now);
        expire.run(now);
        if (seen.get(scope, id)) {
          db.exec("COMMIT");
          return 'duplicate';
        }
        if (count.get().n >= maxEntries) {
          db.exec("COMMIT");
          return 'full';
        }
        add.run(scope, id, expiry);
        db.exec("COMMIT");
        return 'new';
      } catch (err) {
        db.exec("ROLLBACK");
        throw err;
      }
    },
    close() { db.close(); },
  };
}

export function createSignedInteractionHandler({
  applicationId, publicKeyHex, guildChannels, journal, answer, clock = () => Math.floor(Date.now() / 1000),
}) {
  if (!snowflake(applicationId) || !hex(publicKeyHex, 64) || !Array.isArray(guildChannels) ||
      !guildChannels.length || guildChannels.length > 100 || typeof journal?.remember !== 'function' ||
      typeof answer !== 'function')
    throw new TypeError('Use a pinned application, replay journal, answer handler and exact consent list.');
  const consent = new Set();
  for (const pair of guildChannels) {
    if (!Array.isArray(pair) || pair.length !== 2 || pair.some(value => !snowflake(value)))
      throw new TypeError('An exact guild/channel consent pair is required.');
    consent.add(pair.join('/'));
  }
  const key = createPublicKey({key: Buffer.concat([ED25519_SPKI, Buffer.from(publicKeyHex, 'hex')]),
    type: 'spki', format: 'der'});
  return ({rawBody, timestamp, signature}, signal) => {
    const now = clock();
    if (!Buffer.isBuffer(rawBody) || !rawBody.length) return reply(400, {error: 'Missing raw body.'});
    if (rawBody.length > MAX_BODY) return reply(413, {error: 'Interaction too large.'});
    if (!Number.isSafeInteger(now) || now < 0 || typeof timestamp !== 'string' ||
        !/^[0-9]{1,12}$/.test(timestamp) || !hex(signature, 128))
      return reply(401, {error: 'Interaction authentication failed.'});
    const stampedAt = Number(timestamp);
    if (stampedAt < now - MAX_AGE || stampedAt > now + FUTURE_SKEW ||
        !verify(null, Buffer.concat([Buffer.from(timestamp, 'ascii'), rawBody]), key, Buffer.from(signature, 'hex')))
      return reply(401, {error: 'Interaction authentication failed.'});
    let event;
    try { event = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(rawBody)); }
    catch { return reply(400, {error: 'Invalid interaction JSON.'}); }
    if (!event || event.application_id !== applicationId || event.version !== 1 ||
        !snowflake(event.id) || (event.type !== 1 && event.type !== 2))
      return reply(400, {error: 'Unexpected application interaction.'});
    if (event.type === 2 && (!snowflake(event.guild_id) || !snowflake(event.channel_id) ||
        !consent.has(event.guild_id + '/' + event.channel_id)))
      return reply(403, {error: 'Interaction not in an approved channel.'});
    let marker;
    try { marker = journal.remember(applicationId, event.id, stampedAt + MAX_AGE, now); }
    catch { return reply(503, {error: 'Interaction replay protection unavailable.'}); }
    if (marker === 'duplicate') return reply(409, {error: 'Interaction already processed.'});
    if (marker !== 'new') return reply(503, {error: 'Interaction replay protection unavailable.'});
    if (event.type === 1) return reply(200, {type: 1});
    // Do not forward Discord's continuation token, roles, portraits, or metadata to the sports core.
    const choice = event.data?.options;
    if (event.data?.type !== 1 || event.data?.name !== 'gitball' || !Array.isArray(choice) ||
        choice.length !== 1 || choice[0]?.type !== 3 || choice[0]?.name !== 'ask' ||
        typeof choice[0].value !== 'string' || choice[0].value.length > 1000 || !choice[0].value.trim() ||
        !snowflake(event.member?.user?.id) ||
        (event.member.user.bot !== undefined && event.member.user.bot !== false)) {
      return reply(200, privateReply('Use /gitball ask with a football question.'));
    }
    const selected = {
      type: 2, guild_id: event.guild_id, channel_id: event.channel_id,
      member: {user: {id: event.member.user.id}}, data: {type: 1, name: 'gitball',
        options: [{type: 3, name: 'ask', value: choice[0].value}]},
    };
    const finish = content => reply(200, privateReply(
      typeof content === 'string' && content.trim() && content.length <= 1900
        ? content : 'GitBall could not check that right now.'));
    try {
      const content = answer(selected, signal);
      return content?.then instanceof Function
        ? Promise.resolve(content).then(finish, () => finish(undefined)) : finish(content);
    } catch { return finish(undefined); }
  };
}
