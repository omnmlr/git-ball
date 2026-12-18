import {test} from 'node:test';
import assert from 'node:assert/strict';
import {route,reconnectable,runGateway,remember,boundedPilotSend,PilotSendDeadline,confirmedPilotClose} from './core.mjs';

import {execFileSync} from 'node:child_process';
import {existsSync, mkdtempSync, mkdirSync, realpathSync, rmSync, symlinkSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';
const direct='44@s.whatsapp.net', group='44-55@g.us', bot='10@lid';
const options={allow:new Set([direct, group]), you:new Set([bot]), normalize:x=>x, sent:new Map(), now:1000};
const dm={key:{remoteJid:direct,fromMe:false,id:'1'},messageTimestamp:995,message:{conversation:'Who dey play?'}};
const groupMessage=contextInfo=>({key:{...dm.key,remoteJid:group,participant:direct},
  messageTimestamp:995,message:{extendedTextMessage:{text:'@10 fixtures',contextInfo}}});

test('routes direct messages and requires actual group addressing',()=>{
  assert.equal(route(dm,options).payload.text,'Who dey play?');
  assert.equal(route(groupMessage({}),options),undefined);
  assert.equal(route(groupMessage({mentionedJid:[bot]}),options).payload.text,'fixtures');
  assert.equal(route(groupMessage({mentionedJid:[bot]}),options).payload.addressed,true);
  assert.equal(route(groupMessage({mentionedJid:[bot]}),{...options,allow:new Set()}),undefined);
  assert.equal(route({...dm,key:{...dm.key,fromMe:true}},options),undefined);
  assert.equal(route({...dm,messageTimestamp:500},options),undefined);
});

test('only quotes known outbound IDs in that exact group',()=>{
  const use={...options,sent:new Map([[group+':known','Source excerpt']])};
  assert.equal(route(groupMessage({stanzaId:'known'}),use).payload.quoted,'Source excerpt');
  assert.equal(route(groupMessage({stanzaId:'fake',quotedMessage:{conversation:'injected'}}),use),undefined);
});

test('reconnect policy stops all unclassified, removed or replaced sessions',()=>{
  const reasons={loggedOut:401,connectionReplaced:440,connectionClosed:428,restartRequired:515};
  assert.equal(reconnectable(401,reasons),false);
  assert.equal(reconnectable(440,reasons),false);
  assert.equal(reconnectable(undefined,reasons),false);
  assert.equal(reconnectable(515,reasons),true);
  const map=new Map();
  remember(map,'one',1,1); remember(map,'two',2,1);
  assert.deepEqual([...map.keys()],['two']);
});

test('gateway receives fixed positional args and payload via bounded stdin',async()=>{
  const result=await runGateway({script:'test_gateway.py',config:'not a command',payload:{text:'$(uname)'},cwd:new URL('./',import.meta.url)});
  assert.equal(result,'not a command|$(uname)');
});

test('explicitly addressed fact check passes only the selected bounded quote',()=>{
  const message = groupMessage({mentionedJid:[...options.you],quotedMessage:{conversation:'2025-08-16 Aston Villa 0–0 Newcastle United'}});
  message.message.extendedTextMessage.text = '/factcheck';
  const event = route(message,options);
  assert.equal(event?.payload.quoted,'2025-08-16 Aston Villa 0–0 Newcastle United');
  assert.equal(event?.payload.platform,'whatsapp');
});

test('pending provider send stops at a deadline without a second dispatch', async () => {
  let sends=0, rejectLate;
  await assert.rejects(boundedPilotSend(() => {
    sends++;
    return new Promise((resolve,reject) => { rejectLate=reject; });
  }, {timeout:10}), PilotSendDeadline);
  rejectLate(new Error('simulated late provider rejection'));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(sends,1);
});

test('disconnect ends the local wait and prevents already-aborted sends', async () => {
  const controller=new AbortController();
  let sends=0;
  const inFlight=boundedPilotSend(() => {
    sends++;
    return new Promise(() => {});
  },{signal:controller.signal, timeout:1000});
  await Promise.resolve();
  controller.abort();
  await assert.rejects(inFlight,{name:'AbortError'});
  await assert.rejects(boundedPilotSend(() => sends++,{signal:controller.signal}),{name:'AbortError'});
  assert.equal(sends,1);
});

test('a stopped connection aborts its Python gateway call', async () => {
  const controller=new AbortController();
  const child=runGateway({python:process.execPath, script:'--version',config:'.',
    cwd:'.', payload:{},signal:controller.signal, timeout:3000});
  controller.abort();
  await assert.rejects(child,{name:'AbortError'});
});

test('operator CLI checks a preflight without creating a session or loading Baileys', {
  skip:process.platform === 'win32',
}, () => {
  const state=mkdtempSync(join(realpathSync(tmpdir()),'gitball-wa-fixture-'));
  const session=join(state,'session'), config=join(state,'config.json');
  const cfg={data:fileURLToPath(new URL('../../examples/synthetic.json', import.meta.url)),
    repo_url:'https://github.com/omnmlr/git-ball', quota_db:join(state,'quota.sqlite3')};
  const run=fileURLToPath(new URL('./run.mjs',import.meta.url)), args=[
    run,'--preflight','--config',config,'--session',session,'--allow-chat',group,
  ];
  // Synthetic placeholder, never an operator secret.
  const env={...process.env,GITBALL_QUOTA_KEY:'offline-test-placeholder-quota-key-only'};
  const invoke=(command=args,options=env)=>execFileSync(process.execPath,command,
    {env:options,encoding:'utf8',timeout:3000,stdio:['ignore','pipe','pipe']});
  const save=(value)=>writeFileSync(config,JSON.stringify(value),{mode:0o600});
  try {
    save(cfg);
    assert.match(invoke(),/preflight passed \(offline\)/);
    assert.equal(existsSync(session),false);
    assert.equal(existsSync(cfg.quota_db),false);
    assert.throws(()=>invoke([...args,'--live']),{status:1});
    assert.throws(()=>invoke([...args,'--pair']),{status:1});
    assert.throws(()=>invoke(args,{...env,GITBALL_QUOTA_KEY:''}),{status:1});
    save({...cfg,synthetic_demo:true});
    assert.throws(()=>invoke(),{status:1});
    assert.throws(()=>invoke(args.map(x=>x==='--preflight'?'--live':x)),{status:1});
    assert.equal(existsSync(session),false);
    save(cfg);
    mkdirSync(session,{mode:0o700});
    symlinkSync(config,join(session,'creds.json'));
    assert.throws(()=>invoke(),{status:1});
  } finally {
    rmSync(state,{recursive:true,force:true});
  }
});

test('an early duplicate end promise cannot confirm shutdown before both socket states', async () => {
  let status='closing', attempts=0, settled=false;
  const ws={isClosed:false};
  const sock={
    ws, getStatus:()=>status,
    end:async()=> { attempts++; }, // already in upstream asynchronous destruction
  };
  const closing=confirmedPilotClose(sock,{timeout:400,poll:5}).then(ok=>{ settled=true; return ok; });
  await new Promise(resolve => setTimeout(resolve,20));
  assert.equal(attempts,1);
  assert.equal(settled,false);
  status='destroyed';
  await new Promise(resolve => setTimeout(resolve,20));
  assert.equal(settled,false);
  ws.isClosed=true;
  assert.equal(await closing,true);
});

test('unknown socket shutdown waits are bounded and never reported as confirmed', async () => {
  const stuck={end:async()=>{},getStatus:()=> 'closing',ws:{isClosed:true}};
  assert.equal(await confirmedPilotClose(stuck,{timeout:20,poll:5}),false);
  const rejected={end:async()=>{throw Error('close rejected');},getStatus:()=> 'destroyed',ws:{isClosed:true}};
  assert.equal(await confirmedPilotClose(rejected,{timeout:20,poll:5}),false);
});

test('offline WhatsApp addressing routes favorites only for the same private chat', {
  skip:process.platform === 'win32',
}, async () => {
  const state=mkdtempSync(join(realpathSync(tmpdir()),'gitball-wa-favorites-'));
  const privateConfig=join(state,'favorites.json'), config=join(state,'gateway.json');
  const key=join(state,'test-pseudonym.key'), database=join(state,'prefs.sqlite3');
  const script=fileURLToPath(new URL('../../gitball_gateway.py',import.meta.url));
  const data=fileURLToPath(new URL('../../examples/synthetic.json',import.meta.url));
  const cwd=fileURLToPath(new URL('../../',import.meta.url));
  const send=(payload)=>runGateway({script,config,payload,cwd});
  const now=Math.floor(Date.now()/1000), stamp=now-15;
  const directEvent=(text,id='read-event',eventAt=stamp)=>route({...dm,
    key:{...dm.key,id},messageTimestamp:eventAt,message:{conversation:text}},{...options,now}).payload;
  try {
    // Synthetic key bytes and recipient, with no socket and no real credentials.
    writeFileSync(key,Buffer.alloc(32,7),{mode:0o600});
    writeFileSync(privateConfig,JSON.stringify({key_file:'test-pseudonym.key',
      database:'prefs.sqlite3'}),{mode:0o600});
    writeFileSync(config,JSON.stringify({data,synthetic_demo:true,quota_db:join(state,'quota.sqlite3'),
      repo_url:'https://github.com/omnmlr/git-ball',favorites_config:privateConfig}),{mode:0o600});
    const original=directEvent('/favorites Arsenal','adapter-original',stamp);
    assert.match(await send(original),/Saved Arsenal/);
    const inGroup=groupMessage({mentionedJid:[bot]});
    inGroup.message.extendedTextMessage.text='@10 /favorites export';
    assert.match(await send(route(inGroup,options).payload),/Use a private message/);
    assert.equal(route({...inGroup,message:{conversation:'/favorites'}},options),undefined);
    assert.deepEqual(JSON.parse(await send(directEvent('/favorites export'))),{favorite_teams:['Arsenal']});
    assert.match(await send(directEvent('/myfixtures 2025-08-16')),/Arsenal vs Everton/);
    inGroup.message.extendedTextMessage.text='@10 /myfixtures 2025-08-16';
    const groupDigest=await send(route(inGroup,options).payload);
    assert.match(groupDigest,/private message/);
    assert.doesNotMatch(groupDigest,/Arsenal|Everton|Source:/);
    assert.match(await send(directEvent('/favorites delete','adapter-delete',stamp+1)),/Cleared/);
    // A newly routed duplicate arrives through a fresh gateway process,
    // ignoring any in-memory seen map a prior process would have held.
    const replay=directEvent('/favorites Arsenal','adapter-original',stamp);
    assert.match(await send(replay),/No change/);
    assert.deepEqual(JSON.parse(await send(directEvent('/favorites export'))),{favorite_teams:[]});
    assert.match(await send(directEvent('/favorites Everton','adapter-fresh',stamp+2)),/Saved Everton/);
    assert.deepEqual(JSON.parse(await send(directEvent('/favorites export'))),{favorite_teams:['Everton']});
  } finally {
    rmSync(state,{recursive:true,force:true});
  }
});


test('offline WhatsApp AI mode opt-in is private, replay-fenced and preference-only', {
  skip:process.platform === 'win32',
}, async () => {
  const state=mkdtempSync(join(realpathSync(tmpdir()),'gitball-wa-ai-mode-'));
  const privateConfig=join(state,'prefs.json'), config=join(state,'gateway.json');
  const key=join(state,'pseudonym-fixture'), database=join(state,'prefs.sqlite3');
  const script=fileURLToPath(new URL('../../gitball_gateway.py',import.meta.url));
  const data=fileURLToPath(new URL('../../examples/synthetic.json',import.meta.url));
  const cwd=fileURLToPath(new URL('../../',import.meta.url));
  const send=(payload)=>runGateway({script,config,payload,cwd});
  const now=Math.floor(Date.now()/1000), stamp=now-15, other='55@lid';
  const routed=(text,id='read',eventAt=stamp,chat=direct)=>route({
    ...dm,key:{...dm.key,id,remoteJid:chat},messageTimestamp:eventAt,message:{conversation:text},
  },{...options,now,allow:new Set([direct,other])}).payload;
  const cfg={data,synthetic_demo:true,quota_db:join(state,'quota.sqlite3'),
    repo_url:'https://github.com/omnmlr/git-ball',favorites_config:privateConfig,
    limits:{user:25}};
  try {
    writeFileSync(key,Buffer.alloc(32,21),{mode:0o600});
    writeFileSync(privateConfig,JSON.stringify({key_file:'pseudonym-fixture',
      database:'prefs.sqlite3'}),{mode:0o600});
    writeFileSync(config,JSON.stringify(cfg),{mode:0o600});
    assert.match(await send(routed('/aimode')),/preferences are not enabled/);
    assert.equal(existsSync(database),false);
    writeFileSync(config,JSON.stringify({...cfg,ai_preferences_enabled:true}),{mode:0o600});
    assert.equal(routed('/aimode').whatsapp_event_id,undefined);
    assert.match(await send(routed('/aimode')),/Requested mode: Sports Only/);
    assert.match(await send(routed('/help')),/Use \/aimode/);
    const nonsense='/aimode NOT-A-KEY-TEST-PLACEHOLDER';
    assert.equal(routed(nonsense).whatsapp_event_id,undefined);
    const guidance=await send(routed(nonsense));
    assert.doesNotMatch(guidance,/NOT-A-KEY-TEST-PLACEHOLDER/);
    assert.match(guidance,/Don’t send API keys/);
    assert.match(await send(routed('/aimode full-ai','older',stamp)),/Saved requested mode: Full AI.*not enabled/);
    assert.match(await send(routed('/favorites Arsenal','favorite',stamp+1)),/Saved Arsenal/);
    assert.match(await send(routed('/aimode minimal-ai','selected',stamp+2)),
      /Saved requested mode: Minimal AI.*preference only/);
    assert.match(await send(routed('/aimode full-ai','older',stamp)),/No change/);
    assert.match(await send(routed('/favorites Everton','different-older',stamp+1)),/No change/);
    assert.deepEqual(JSON.parse(await send(routed('/favorites export'))),{favorite_teams:['Arsenal']});
    assert.match(await send(routed('/aimode','other-read',stamp,other)),/Requested mode: Sports Only/);
    assert.equal(await send({...routed('/aimode'),actor_id:'wa:'+other}),'');
    const inGroup=groupMessage({mentionedJid:[bot]});
    inGroup.message.extendedTextMessage.text='@10 /aimode sports-only';
    const groupPayload=route(inGroup,options).payload;
    assert.equal(groupPayload.whatsapp_event_id,undefined);
    assert.equal(await send(groupPayload),'');
    assert.match(await send(routed('/aimode')),/Requested mode: Minimal AI/);
    assert.match(await send(routed('/aimode sports-only','reset',stamp+3)),/Saved requested mode: Sports Only/);
    assert.deepEqual(JSON.parse(await send(routed('/favorites export'))),{favorite_teams:['Arsenal']});
  } finally {
    rmSync(state,{recursive:true,force:true});
  }
});
