// Rehearse five addressed football replies without opening a provider connection.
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
const english = 'Show results on 2025-08-16';
const pidgin = 'Abeg, show results on 2025-08-16';
const resultLine = 'Aston Villa 0–0 Newcastle United (FT)';
const sourceLine = 'Source: Synthetic core replay (snapshot, not live).';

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
  assert.equal(wa('w3',group,pidgin),undefined);
  assert.equal(wa('w4','99@s.whatsapp.net',english),undefined);
  const waDirect = await runGateway({script,config,cwd:root,payload:wa('w1',dm,english).payload});
  const waGroup = await runGateway({script,config,cwd:root,payload:wa('w2',group,pidgin,true).payload});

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

  const {privateKey,publicKey} = generateKeyPairSync('ed25519');
  const applicationId = '1500';
  journal = createReplayJournal(join(dir,'nonce.sqlite'));
  const discord = createSignedInteractionHandler({applicationId, journal, guildChannels:[['1000','1001']],
    publicKeyHex:publicKey.export({type:'spki',format:'der'}).subarray(-32).toString('hex'),
    answer:localGateway({config,quotaKey}), clock:()=>now});
  const request = channel_id => {
    const rawBody = Buffer.from(JSON.stringify({version:1,application_id:applicationId,type:2,id:'1502',
      guild_id:'1000',channel_id,member:{user:{id:'1002'}},
      data:{type:1,name:'gitball',options:[{type:3,name:'ask',value:english}]}}));
    const timestamp = String(now);
    return {rawBody,timestamp,signature:sign(null,Buffer.concat([Buffer.from(timestamp),rawBody]),privateKey).toString('hex')};
  };
  assert.equal((await discord(request('1009'))).status,403);
  const allowed = request('1001');
  const reply = await discord(allowed);
  assert.equal(reply.status,200);
  assert.equal(reply.body.type,4);
  assert.equal(reply.body.data.flags,64);
  assert.deepEqual(reply.body.data.allowed_mentions,{parse:[],replied_user:false});
  assert.equal((await discord(allowed)).status,409);

  const answers = [waDirect,waGroup,tgDirect.text,tgGroup.text,reply.body.data.content];
  assert.equal(new Set(answers).size,1);
  assert.deepEqual(answers[0].split('\n').slice(0,2),[resultLine,sourceLine]);
  console.log(resultLine+'\n'+sourceLine);
  console.log('Same sourced reply: WhatsApp DM and mentioned group; Telegram DM and addressed topic; Discord private guild response.');
  console.log('Ambient/unlisted inputs ignored; Discord duplicate rejected. Offline only; no provider or socket started.');
} finally {
  journal?.close();
  rmSync(dir,{recursive:true,force:true});
}
