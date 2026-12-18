import assert from 'node:assert/strict';
import {mkdtempSync, rmSync, writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {createLoopbackIngress, localGateway} from './private-ingress.mjs';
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

test('signed local HTTP runs the real gateway and never uses a remote Discord callback', async t => {
  const dir = mkdtempSync(join(tmpdir(), 'gitball-discord-http-'));
  const config = join(dir,'gateway.json');
  writeFileSync(config,JSON.stringify({
    data:fileURLToPath(new URL('../../examples/synthetic.json',import.meta.url)),
    quota_db:join(dir,'quota.sqlite3'), source:'Synthetic HTTP snapshot',
    repo_url:'https://github.com/omnmlr/git-ball',
  }),{mode:0o600});
  const journal = createReplayJournal(join(dir,'seen.sqlite3'));
  t.after(() => {journal.close();rmSync(dir,{recursive:true,force:true});});
  const keyring = fixtureKeyring();
  const answer = localGateway({config,quotaKey:'offline-test-key-not-a-real-secret-000'});
  const handle = createSignedInteractionHandler({applicationId:'1500',guildChannels:[['1000','1001']],
    publicKeyHex:keyring.publicKeyHex,journal,clock:() => sampleClock,answer});
  const listener = await createLoopbackIngress({handle}).listen();
  t.after(listener.close);
  const base = 'http://127.0.0.1:' + listener.port;
  function send(raw, path='/interactions') {
    const {signature,timestamp} = keyring.request(raw);
    return fetch(base+path,{method:'POST',headers:{'x-signature-timestamp':timestamp,
      'x-signature-ed25519':signature,'content-type':'application/json'},body:raw});
  }
  const historical = {...event,data:{...event.data,
    options:[{type:3,name:'ask',value:'Results on 2025-08-17'}]}};
  assert.equal((await send(ping,'/')).status,404);
  assert.deepEqual(await (await send(ping)).json(),{type:1});
  assert.equal((await send(encode({...historical,channel_id:'1009'}))).status,403);
  const result = await send(encode(historical));
  assert.equal(result.status,200);
  const body = await result.json();
  assert.equal(body.type,4);
  assert.equal(body.data.flags,64);
  assert.deepEqual(body.data.allowed_mentions,{parse:[],replied_user:false});
  assert.match(body.data.content,/Manchester United 0–1 Arsenal \(FT\)/);
  assert.match(body.data.content,/Synthetic HTTP snapshot \(snapshot, not live\)/);
  assert.equal((await send(encode(historical))).status,409);
});

test('request budget aborts a slow local handler without a late response', async t => {
  let aborted = false;
  const listener = await createLoopbackIngress({budgetMs:250,handle:(_,signal) => new Promise(resolve => {
    signal.addEventListener('abort',() => {
      aborted = true;
      resolve({status:200,body:{late:true}});
    },{once:true});
  })}).listen();
  t.after(listener.close);
  const res = await fetch('http://127.0.0.1:'+listener.port+'/interactions',{
    method:'POST',headers:{'x-signature-timestamp':'fixture','x-signature-ed25519':'fixture'},body:'{}',
  });
  assert.equal(res.status,503);
  assert.equal(aborted,true);
  assert.equal((await res.json()).late,undefined);
});
