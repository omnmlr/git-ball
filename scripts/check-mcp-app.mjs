// Optional, local-only MCP SDK + sandboxed Chromium rehearsal. See INSTALL.md.
import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';
import {createServer} from 'node:http';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

const standings=process.argv.includes('--standings');
const name=standings ? 'compute_standings' : 'find_results';
const count=standings ? '5 clubs' : '2 recorded results';
const sdk=process.env.GITBALL_TEST_MCP_SDK;
const browser=process.env.GITBALL_HEADLESS_CHROMIUM;
assert.ok(sdk && browser, 'Set GITBALL_TEST_MCP_SDK (package directory) and GITBALL_HEADLESS_CHROMIUM (executable).');
// Fail before loading the SDK or starting the MCP process and local server.
const browserArgs=['--headless','--disable-background-networking','--dump-dom'];
const preflight=spawnSync(browser,[...browserArgs,'about:blank'],{
  encoding:'utf8',timeout:8000,maxBuffer:256*1024,
});
if(preflight.error || preflight.status!==0 || !preflight.stdout?.includes('<html')){
  console.error('A working, sandboxed Chromium is required. Set GITBALL_HEADLESS_CHROMIUM to the executable on a host that supports its normal sandbox, then retry.');
  process.exit(2);
}
const fromSdk=file=>import(pathToFileURL(resolve(sdk,'dist/esm/client',file)).href);
const {Client}=await fromSdk('index.js');
const {StdioClientTransport}=await fromSdk('stdio.js');
const transport=new StdioClientTransport({command:'python3',args:[
  'gitball_mcp.py','--data','examples/synthetic.json','--source','GitBall synthetic demo',
  '--synthetic','--as-of','2025-08-18T21:00:00+01:00',
]});
const client=new Client({name:'gitball-optional-widget-rehearsal',version:'1.0.0'});
await client.connect(transport);
let host;
try {
  const [{tools},{resources}]=await Promise.all([client.listTools(),client.listResources()]);
  const uri=tools.find(x=>x.name===name)._meta.ui.resourceUri;
  assert.equal(resources[0].uri,uri);
  const {contents:[resource]}=await client.readResource({uri});
  assert.equal(resource.mimeType,'text/html;profile=mcp-app');
  assert.deepEqual(resource._meta.ui.csp.connectDomains,[]);
  const args=standings ? {through:'2025-08-17',limit:1} : {date_from:'2025-08-16',date_to:'2025-08-17',limit:1};
  const initial=await client.callTool({name,arguments:args});
  assert.deepEqual(JSON.parse(initial.content[0].text),initial.structuredContent);
  const nextArgs=standings ? {through:'2025-08-31',limit:1}
    : {date_from:'2025-08-16',date_to:'2025-08-17',team:'Arsenal',limit:1};
  const nextResult=await client.callTool({name,arguments:nextArgs});
  const offsets=[];
  let config;
  const quote=x=>JSON.stringify(x).replaceAll('<','\\u003c');
  const probe=`<script>
  const q=id=>document.getElementById(id), state=()=>({
    width:innerWidth,scroll:document.documentElement.scrollWidth,
    theme:document.documentElement.dataset.theme,rows:q('matches').innerText,
    title:q('title').innerText, facts:q('facts').innerText, labels:q('table-labels').hidden,
    scope:q('scope').innerText,status:q('status').innerText,
    source:q('source').innerText,hidden:q('matches').hidden,controlsHidden:q('controls').hidden,
  });
  let first,second,back,waiting,afterStale,finished=false;
  const watch=new MutationObserver(()=>{
    if(finished)return;
    const s=q('status').textContent;
    if(!first&&s==='1–1 of ${count}'){
      first=state();q('next').click();
    }else if(first&&!second&&s==='2–2 of ${count}'){
      second=state();q('previous').click();
    }else if(second&&!back&&s==='1–1 of ${count}'){
      back=state();
      parent.postMessage({nextQueryPlease:true},'*');
    }else if(back&&!waiting&&s==='Loading results…'){
      waiting=state();
      parent.postMessage({injectOldResult:true},'*');
    }else if(afterStale&&s!=='Loading results…'){
      finished=true;watch.disconnect();
      parent.postMessage({report:[first,second,back,waiting,afterStale,state()]},'*');
    }
  });
  watch.observe(q('status'),{childList:true});
  addEventListener('message', e=>{
    if(e.source!==parent||e.data?.inspectAfterStale!==true)return;
    afterStale=state();
    parent.postMessage({staleInspected:true},'*');
  });
  </script>`;
  host=createServer(async(req,res)=>{
    if(req.method==='GET'&&req.url==='/'){
      const hostPage=`<!doctype html><meta charset=utf-8><body><script>
const frame=document.createElement('iframe');
frame.style.cssText='display:block;width:${config.width}px;height:765px;border:0';
frame.setAttribute('sandbox','allow-scripts');
const send=value=>frame.contentWindow.postMessage({jsonrpc:'2.0',...value},'*');
addEventListener('message',async e=>{
  if(e.source!==frame.contentWindow)return;
  const v=e.data;
  if(v?.method==='ui/initialize')send({id:v.id,result:{protocolVersion:'2026-01-26',hostCapabilities:{serverTools:{}},hostContext:{theme:${quote(config.theme)}}}});
  if(v?.method==='ui/notifications/initialized'){
    send({method:'ui/notifications/tool-input',params:{arguments:${quote(args)}}});
    send({method:'ui/notifications/tool-result',params:${quote(initial)}});
  }
  if(v?.method==='tools/call'){
    const r=await fetch('/page',{method:'POST',body:JSON.stringify(v.params)}).then(r=>r.json());
    send({id:v.id,result:r});
  }
  if(v?.nextQueryPlease===true)send({method:'ui/notifications/tool-input',params:{arguments:${quote(nextArgs)}}});
  if(v?.injectOldResult===true){
    send({method:'ui/notifications/tool-result',params:${quote(initial)}});
    send({inspectAfterStale:true});
  }
  if(v?.staleInspected===true)send({method:'ui/notifications/tool-result',params:${quote(nextResult)}});
  if(Array.isArray(v?.report))document.body.dataset.report=JSON.stringify(v.report);
});
frame.srcdoc=${quote(resource.text.replace('</body>',probe+'</body>'))};
document.body.append(frame);
</script></body>`;
      res.setHeader('Content-Type','text/html');res.end(hostPage);
    }else if(req.method==='POST'&&req.url==='/page'){
      const chunks=[];
      let size=0;
      try{
        for await(const piece of req){size+=piece.length;assert.ok(size<=2048);chunks.push(piece);}
        const input=JSON.parse(Buffer.concat(chunks));
        const offset=input.arguments.offset;
        assert.deepEqual(input,{name,arguments:{...args,offset}});
        assert.ok(offset===0||offset===1);
        offsets.push(offset);
        res.setHeader('Content-Type','application/json');
        res.end(JSON.stringify(await client.callTool(input)));
      }catch{res.writeHead(500).end();}
    }else res.writeHead(404).end();
  });
  await new Promise(fulfill=>host.listen(0,'127.0.0.1',fulfill));
  for(const width of [320,390]) for(const theme of ['dark','light']){
    config={width,theme};
    const start=offsets.length;
    const output=await new Promise((fulfill,reject)=>{
      const p=spawn(browser,[...browserArgs,'--virtual-time-budget=7000',
        'http://127.0.0.1:'+host.address().port+'/']);
      let out='', err='';
      p.stdout.on('data',x=>out+=x);p.stderr.on('data',x=>err+=x);
      const timer=setTimeout(()=>p.kill(),15000);
      p.on('error',reject);p.on('close',code=>{clearTimeout(timer);code?reject(new Error(err)):fulfill(out);});
    });
    const attr=output.match(/data-report="([^"]+)"/)?.[1];
    assert.ok(attr,'Iframe did not report both pagination actions.');
    const [first,second,back,waiting,afterStale,latest]=JSON.parse(attr.replaceAll('&quot;','"').replaceAll('&amp;','&'));
    for(const s of [first,second,back]){
      assert.equal(s.width,width);assert.ok(s.scroll<=width);assert.equal(s.theme,theme);
      assert.equal(s.scope,'Demo data · Not live');
    }
    assert.match(first.rows,standings ? /Arsenal/ : /Aston Villa/);
    assert.match(second.rows,standings ? /Aston Villa/ : /Manchester United/);
    if(standings){
      assert.equal(first.title,'Snapshot standings');
      assert.match(first.facts,/2025-08-17.*Not official/);
      assert.match(first.source,/no official deductions or tie-breaks/);
      assert.equal(first.labels,false);
      assert.equal(waiting.labels,true);
    }
    assert.deepEqual(back,first);
    assert.equal(waiting.rows,'');
    assert.equal(waiting.source,'');
    assert.equal(waiting.hidden,true);
    assert.equal(waiting.controlsHidden,true);
    assert.equal(waiting.status,'Loading results…');
    assert.deepEqual(afterStale,waiting);
    assert.match(latest.rows,/Arsenal/);
    if(standings){
      assert.match(latest.facts,/Through 2025-08-18/);
    } else {
      assert.match(latest.facts,/Arsenal/);
    }
    assert.deepEqual(offsets.slice(start),[1,0]);
    console.log(`GitBall ${name} card: ${width}px ${theme}, next + previous with real MCP tool calls`);
  }
} finally {
  await client.close();
  if(host) await new Promise(fulfill=>host.close(fulfill));
}
