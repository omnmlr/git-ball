import {test} from 'node:test';
import assert from 'node:assert/strict';
import {route,reconnectable,runGateway,remember} from './core.mjs';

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
