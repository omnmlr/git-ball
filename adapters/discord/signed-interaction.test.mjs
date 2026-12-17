import assert from 'node:assert/strict';
import {mkdtempSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import test from 'node:test';
import {createReplayJournal, createSignedInteractionHandler} from './signed-interaction.mjs';
import {command, fixtureKeyring, ping, rehearse, sampleClock} from './signed-fixture.mjs';

const encode = value => Buffer.from(JSON.stringify(value));
const event = JSON.parse(command);
function setup(t, {maxEntries = 10, answer = () => 'fixture answer'} = {}) {
  const dir = mkdtempSync(join(tmpdir(), 'gitball-discord-test-'));
  const file = join(dir, 'seen.sqlite3');
  let journal = createReplayJournal(file, {maxEntries});
  let now = sampleClock;
  const keyring = fixtureKeyring();
  const handler = () => createSignedInteractionHandler({
    applicationId: '1500', guildChannels: [['1000', '1001']], journal,
    publicKeyHex: keyring.publicKeyHex, clock: () => now, answer,
  });
  t.after(() => {
    journal.close();
    rmSync(dir, {recursive: true, force: true});
  });
  return {request: keyring.request, handler, setClock(n) { now = n; },
    restart() { journal.close(); journal = createReplayJournal(file, {maxEntries}); }};
}

test('real deterministic fixture returns signed PONG, ephemeral football answer, and no replay callback', () => {
  const proof = rehearse();
  assert.deepEqual(proof.ping, {status: 200, body: {type: 1}});
  assert.equal(proof.command.body.type, 4);
  assert.equal(proof.command.body.data.flags, 64);
  assert.deepEqual(proof.command.body.data.allowed_mentions, {parse: [], replied_user: false});
  assert.match(proof.command.body.data.content, /Arsenal/);
  assert.match(proof.command.body.data.content, /synthetic example \(snapshot, not live\)/);
  assert.equal(proof.replay.status, 409);
});

test('authenticates exact raw bytes and time before processing', t => {
  let calls = 0;
  const {request, handler} = setup(t, {answer: () => { calls++; return 'never'; }});
  const handle = handler();
  const signed = request(command);
  assert.equal(handle({...signed, rawBody: Buffer.concat([command, Buffer.from(' ')])}).status, 401);
  assert.equal(handle(request(command, String(sampleClock - 121))).status, 401);
  assert.equal(handle(request(command, String(sampleClock + 6))).status, 401);
  assert.equal(handle({...signed, rawBody: Buffer.alloc(16 * 1024 + 1)}).status, 413);
  assert.equal(handle(request(Buffer.from('invalid JSON'))).status, 400);
  assert.equal(calls, 0);
});

test('requires exact application, guild, channel and a known interaction version', t => {
  let calls = 0;
  const {request, handler} = setup(t, {answer: () => { calls++; return 'never'; }});
  const handle = handler();
  const signed = edits => request(encode({...event, ...edits}));
  assert.equal(handle(signed({application_id: '1504'})).status, 400);
  assert.equal(handle(signed({version: 2})).status, 400);
  assert.equal(handle(signed({guild_id: '1003'})).status, 403);
  assert.equal(handle(signed({channel_id: '1003'})).status, 403);
  assert.equal(calls, 0);
});

test('replays are rejected after reopening SQLite; bounded capacity recovers only on age expiry', t => {
  const fixture = setup(t, {maxEntries: 1});
  const pingRequest = fixture.request(ping);
  assert.equal(fixture.handler()(pingRequest).status, 200);
  fixture.restart();
  assert.equal(fixture.handler()(pingRequest).status, 409);
  assert.equal(fixture.handler()(fixture.request(command)).status, 503);
  fixture.setClock(sampleClock + 121);
  assert.equal(fixture.handler()(pingRequest).status, 401);
  assert.equal(fixture.handler()(fixture.request(command, String(sampleClock + 121))).status, 200);
});

test('only selected guild command fields reach the gateway; no continuation token/roles forwarded', t => {
  let selected;
  const fixture = setup(t, {answer: payload => { selected = payload; return 'fixture answer'; }});
  const withMetadata = {...event, token: 'synthetic-omitted', member: {...event.member, roles: ['900']}};
  assert.equal(fixture.handler()(fixture.request(encode(withMetadata))).body.data.content, 'fixture answer');
  assert.equal(selected.token, undefined);
  assert.equal(selected.member.roles, undefined);
  assert.equal(selected.member.user.id, '1002');
});

test('clock rollback cannot reopen a pruned replay window', t => {
  const fixture = setup(t);
  const oldPing = fixture.request(ping);
  assert.equal(fixture.handler()(oldPing).status, 200);
  fixture.setClock(sampleClock + 121);
  assert.equal(fixture.handler()(fixture.request(command, String(sampleClock + 121))).status, 200);
  fixture.restart();
  fixture.setClock(sampleClock);
  assert.equal(fixture.handler()(oldPing).status, 503);
});
