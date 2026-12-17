// Local rehearsal only. This never accepts a real Discord public/private key.
import {generateKeyPairSync, sign} from 'node:crypto';
import {mkdtempSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {createReplayJournal, createSignedInteractionHandler} from './signed-interaction.mjs';

export const sampleDate = '2025-08-16T18:30:00+01:00';
export const sampleClock = Date.parse(sampleDate) / 1000;
const repo = fileURLToPath(new URL('../../', import.meta.url));
const applicationId = '1500';

export function fixtureKeyring() {
  const {privateKey, publicKey} = generateKeyPairSync('ed25519');
  const publicKeyHex = publicKey.export({type: 'spki', format: 'der'}).subarray(-32).toString('hex');
  return {publicKeyHex, request(rawBody, timestamp = String(sampleClock)) {
    const signature = sign(null, Buffer.concat([Buffer.from(timestamp), rawBody]), privateKey).toString('hex');
    return {timestamp, rawBody, signature};
  }};
}

export const ping = Buffer.from('{"version":1,"application_id":"1500","type":1,"id":"1501"}');
export const command = Buffer.from(JSON.stringify({version:1,application_id:applicationId,type:2,id:'1502',
  guild_id:'1000',channel_id:'1001',member:{user:{id:'1002'}},
  data:{type:1,name:'gitball',options:[{type:3,name:'ask',value:'Who dey play today?'}]}}));

export function answerFixture(payload) {
  const child = spawnSync('python3', ['-m','adapters.discord.fixture','--config','examples/gateway.json',
    '--now',sampleDate,'--allow-channel','1001'], {
    cwd:repo, env:{PATH:process.env.PATH ?? '/usr/bin:/bin', PYTHONNOUSERSITE:'1'},
    input:JSON.stringify(payload), timeout:1500, maxBuffer:16384, encoding:'utf-8',
  });
  if (child.error || child.status !== 0) return undefined;
  return JSON.parse(child.stdout)?.data?.content;
}

export function rehearse() {
  const dir = mkdtempSync(join(tmpdir(),'gitball-discord-signed-'));
  const journal = createReplayJournal(join(dir,'nonce.sqlite3'));
  try {
    const keyring = fixtureKeyring();
    const handler = createSignedInteractionHandler({
      applicationId, publicKeyHex:keyring.publicKeyHex, journal, clock:() => sampleClock,
      guildChannels:[['1000','1001']], answer:answerFixture,
    });
    const request = keyring.request(command);
    return {fixture:true, ping:handler(keyring.request(ping)), command:handler(request), replay:handler(request)};
  } finally {
    journal.close();
    rmSync(dir,{recursive:true,force:true});
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) console.log(JSON.stringify(rehearse(),null,2));
