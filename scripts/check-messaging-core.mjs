// Rehearse scores, fixtures and tables without opening a provider connection.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {generateKeyPairSync, sign} from 'node:crypto';
import {mkdtempSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {route, runGateway} from '../adapters/whatsapp/core.mjs';
import {createReplayJournal, createSignedInteractionHandler} from '../adapters/discord/signed-interaction.mjs';
import {localGateway} from '../adapters/discord/private-ingress.mjs';

if (process.argv.length !== 2)
  throw new Error('Use the built-in synthetic replay only; no credentials or arguments.');

const root = fileURLToPath(new URL('../', import.meta.url));
const dir = mkdtempSync(join(tmpdir(), 'gitball-messaging-core-'));
const config = join(dir, 'gateway.json');
const script = join(root, 'gitball_gateway.py');
// Child processes use only the fixture quota key, never an operator's key.
const quotaKey = 'fixture-only-messaging-core-not-for-real-use';
process.env.GITBALL_QUOTA_KEY = quotaKey;
process.env.PYTHONDONTWRITEBYTECODE = '1';

const now = Math.floor(Date.now() / 1000);
const resultLine = 'Aston Villa 0–0 Newcastle United (FT)';
const sourceLine = 'Source: Synthetic core replay';
const snapshot = sourceLine+' (snapshot, not live).';
const cases = [
  {name:'results', english:'Show results on 2025-08-16', pidgin:'Abeg, show results on 2025-08-16',
    check(lines) { assert.deepEqual(lines.slice(0,2),[resultLine,snapshot]); }},
  {name:'fixtures', english:'Show fixtures on 2025-08-16', pidgin:'Abeg, who dey play on 2025-08-16?',
    check(lines) {
      assert.match(lines[0],/^19:00 WAT · Arsenal vs Everton/); // No score is recorded for this fixture.
      assert.ok(!lines[0].includes('(FT)'));
      assert.deepEqual(lines.slice(1,3),[resultLine,snapshot]);
    }},
  {name:'table', english:'Show the league table as of 2025-08-16',
    pidgin:'Abeg, make I see the league table as of 2025-08-16?',
    check(lines) {
      assert.ok(lines.includes('Computed from the snapshot. Not official or live.'));
      assert.ok(lines.includes('Source-date cutoff: 2025-08-16 (not a refresh time).'));
      assert.ok(lines.includes('1. Aston Villa · 1 pts · GD +0 · P1'));
      assert.ok(lines.includes('3. Arsenal · 0 pts · GD +0 · P0')); // Excludes the next day's Arsenal win.
      assert.ok(!lines.some(line => line.includes('Manchester United')));
      assert.equal(lines.at(-1),sourceLine);
    }},
];

const telegramReplay = String.raw`
import json, sys
from pathlib import Path
from gitball_gateway import response
from telegram_bot import poll_once

data = json.load(sys.stdin)
cfg = json.loads(Path(data['config']).read_text(encoding='utf-8'))
now = data['now']

def update(id, text, chat, group=False):
    item = {'date': now, 'text': text, 'chat': {'id': chat, 'type': 'supergroup' if group else 'private'},
            'from': {'id': 42, 'is_bot': False}}
    if group:
        item.update(is_topic_message=True, message_thread_id=19)
    return {'update_id': id, 'message': item}

sends = []
def fake(method, params):
    if method == 'getUpdates':
        return [update(1, 'ambient chatter', -100, True), update(2, data['english'], 42),
                update(3, '/gitball@GitBallDemoBot ' + data['pidgin'], -100, True),
                update(4, data['english'], 99)]
    assert method == 'sendMessage'
    sends.append(params)
    return {}

assert poll_once(fake, 0, {'id': 7, 'username': 'GitBallDemoBot'}, {42, -100}, None, lambda: now,
                 gateway_answer=lambda e, t: response(e, cfg, t)) == (5, 0)
print(json.dumps(sends))
`;

let journal;
try {
  writeFileSync(config, JSON.stringify({
    synthetic_demo:true, source:'Synthetic core replay', repo_url:'https://github.com/omnmlr/git-ball',
    data:join(root,'examples','synthetic.json'), quota_db:join(dir,'quota.sqlite'),
  }), {mode:0o600});

  const dm = '42@s.whatsapp.net', group = '123@g.us', bot = '7@s.whatsapp.net';
  const routeConfig = {allow:new Set([dm,group]), you:new Set([bot]), normalize:jid=>jid, sent:new Map(), now};
  const wa = (id, chat, text, addressed=false) => route({key:{id,remoteJid:chat,participant:dm,fromMe:false},
    messageTimestamp:now, message:addressed
      ? {extendedTextMessage:{text:'@7, '+text,contextInfo:{mentionedJid:[bot]}}}
      : {conversation:text}},routeConfig);
  const {privateKey,publicKey} = generateKeyPairSync('ed25519');
  const applicationId = '1500';
  journal = createReplayJournal(join(dir,'nonce.sqlite'));
  const discord = createSignedInteractionHandler({applicationId, journal, guildChannels:[['1000','1001']],
    publicKeyHex:publicKey.export({type:'spki',format:'der'}).subarray(-32).toString('hex'),
    answer:localGateway({config,quotaKey}), clock:()=>now});

  const request = (id,channel_id,question) => {
    const rawBody = Buffer.from(JSON.stringify({version:1,application_id:applicationId,type:2,id,
      guild_id:'1000',channel_id,member:{user:{id:'1002'}},
      data:{type:1,name:'gitball',options:[{type:3,name:'ask',value:question}]}}));
    const timestamp = String(now);
    return {rawBody,timestamp,signature:sign(null,Buffer.concat([Buffer.from(timestamp),rawBody]),privateKey).toString('hex')};
  };

  for (const [index,{name,english,pidgin,check}] of cases.entries()) {
    assert.equal(wa(`w${index}-3`,group,pidgin),undefined);
    assert.equal(wa(`w${index}-4`,'99@s.whatsapp.net',english),undefined);
    const waDirect = await runGateway({script,config,cwd:root,payload:wa(`w${index}-1`,dm,english).payload});
    const waGroup = await runGateway({script,config,cwd:root,payload:wa(`w${index}-2`,group,pidgin,true).payload});

    const tg = spawnSync('python3',['-B','-c',telegramReplay],{
      cwd:root, input:JSON.stringify({config,now,english,pidgin}), encoding:'utf8', timeout:5000, maxBuffer:16384,
      env:{PATH:process.env.PATH ?? '/usr/bin:/bin', PYTHONNOUSERSITE:'1', GITBALL_QUOTA_KEY:quotaKey},
    });
    assert.equal(tg.status,0,'The offline Telegram replay could not run.');
    const [tgDirect,tgGroup,...extra] = JSON.parse(tg.stdout);
    assert.equal(extra.length,0);
    assert.equal(tgDirect.chat_id,42);
    assert.equal(tgDirect.message_thread_id,undefined);
    assert.equal(tgGroup.chat_id,-100);
    assert.equal(tgGroup.message_thread_id,19);

    const id = String(1502 + index);
    assert.equal((await discord(request(id,'1009',english))).status,403);
    const allowed = request(id,'1001',english);
    const reply = await discord(allowed);
    assert.equal(reply.status,200);
    assert.equal(reply.body.type,4);
    assert.equal(reply.body.data.flags,64);
    assert.deepEqual(reply.body.data.allowed_mentions,{parse:[],replied_user:false});
    assert.equal((await discord(allowed)).status,409);

    const answers = [waDirect,waGroup,tgDirect.text,tgGroup.text,reply.body.data.content];
    assert.equal(new Set(answers).size,1,`Replies disagreed for ${name}.`);
    check(answers[0].split('\n'));
    console.log(`Passed ${name}: same clearly sourced reply on all five routes.`);
  }
  console.log('WhatsApp DM/mention, Telegram DM/addressed topic and Discord private guild; ambient, unlisted and duplicate handling passed.');
  console.log('Offline synthetic snapshot only; no provider connection or listening socket.');
} finally {
  journal?.close();
  rmSync(dir,{recursive:true,force:true});
}
