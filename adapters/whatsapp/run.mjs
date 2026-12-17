import {access, lstat, mkdir, readdir, realpath, rmdir} from 'node:fs/promises';
import {isAbsolute, relative, resolve, dirname, sep} from 'node:path';
import {fileURLToPath} from 'node:url';
import {parseArgs} from 'node:util';
import {remember, reconnectable, route, runGateway} from './core.mjs';

const root = fileURLToPath(new URL('../../', import.meta.url));
const quiet = {level:'silent', trace(){}, debug(){}, info(){}, warn(){}, error(){}, fatal(){}, child(){return this;}};

async function secureSession(path) {
  const fromRoot = relative(root,path);
  if (!isAbsolute(path) || process.platform === 'win32' ||
      (fromRoot !== '..' && !fromRoot.startsWith('..' + sep))) throw Error('Use a private absolute POSIX session directory outside the checkout.');
  const parent = await lstat(dirname(path));
  if ((await realpath(dirname(path))) !== dirname(path) || !parent.isDirectory() || parent.uid !== process.getuid() || (parent.mode & 0o022))
    throw Error('Session parent must be owned by the operator and not group/world writable.');
  try { await mkdir(path, {mode:0o700}); } catch (error) { if (error.code !== 'EEXIST') throw error; }
  const own = await lstat(path);
  if (!own.isDirectory() || own.uid !== process.getuid() || (own.mode & 0o077))
    throw Error('Session directory must be operator-owned and private (0700).');
  for (const item of await readdir(path)) {
    const st = await lstat(resolve(path, item));
    if (!st.isFile() || st.nlink !== 1 || st.uid !== process.getuid() || (st.mode & 0o077))
      throw Error('Session directory has a lock, symlink or unsafe entry; inspect it locally.');
  }
  const lock = resolve(path, '.gitball-session-lock');
  await mkdir(lock, {mode:0o700});
  return lock;
}

async function main() {
  const {values:o} = parseArgs({options:{
    live:{type:'boolean'}, pair:{type:'boolean'}, config:{type:'string'},
    session:{type:'string'}, 'allow-chat':{type:'string', multiple:true}
  }});
  if (!o.live || !o.config || !o.session || !o['allow-chat']?.length ||
      o['allow-chat'].some(j => !/^[0-9-]+@(?:g\.us|lid|s\.whatsapp\.net)$/.test(j)))
    throw Error('Explicit --live, --config, --session and at least one exact --allow-chat JID are required.');
  if (o.pair && !process.stdout.isTTY) throw Error('Pairing requires a dedicated private terminal.');
  const path = resolve(o.session);
  const config = resolve(o.config);
  const script = resolve(root,'gitball_gateway.py');
  await access(config);
  await access(script);
  process.umask(0o077);
  const lock = await secureSession(path);
  let stopping=false, current, cancel;
  const stop = () => {
    stopping=true;
    cancel?.(undefined);
    current?.end(new Error('Local stop'));
  };
  process.once('SIGINT', stop);
  process.once('SIGTERM', stop);
  try {
    const mod = await import('@whiskeysockets/baileys');
    const makeWASocket = mod.makeWASocket ?? mod.default;
    if (typeof makeWASocket !== 'function' || typeof mod.useMultiFileAuthState !== 'function' ||
        typeof mod.jidNormalizedUser !== 'function' || !mod.DisconnectReason)
      throw Error('Pinned Baileys exports failed conformance.');
    const qr = o.pair ? (await import('qrcode-terminal')).default : undefined;
    const {state,saveCreds} = await mod.useMultiFileAuthState(path);
    const allow = new Set(o['allow-chat']);
    const sent = new Map(), seen = new Map();
    let attempts=0, queue=Promise.resolve(), pending=0;
    while (!stopping && attempts < 5) {
      const sock = makeWASocket({auth:state, logger:quiet, markOnlineOnConnect:false,
        syncFullHistory:false, shouldSyncHistoryMessage:()=>false, generateHighQualityLinkPreview:false});
      current=sock;
      let opened=false, openedAt=0;
      let save = Promise.resolve();
      const code = await new Promise(done => {
        const finish = code => { clearTimeout(deadline); done(code); };
        cancel=finish;
        const deadline = setTimeout(() => { finish(undefined); sock.end(new Error('Connect timeout')); }, 180000);
        sock.ev.on('creds.update', () => {
          save=save.then(saveCreds).catch(() => { console.error('Session save failed; stopping.'); finish(undefined); stop(); });
        });
        sock.ev.on('connection.update', ({connection,lastDisconnect,qr:value}) => {
          if (value) {
            if (!qr) { console.error('Pairing required; adapter stopped.'); finish(undefined); stop(); }
            else qr.generate(value,{small:true});
          }
          if (connection === 'open') { clearTimeout(deadline); opened=true; openedAt=Date.now(); console.log('WhatsApp pilot connected.'); }
          if (connection === 'close') { opened=false; finish(lastDisconnect?.error?.output?.statusCode); }
        });
        sock.ev.on('messages.upsert', ({type,messages,requestId}) => {
          if (!opened || stopping || type !== 'notify' || requestId != null || !Array.isArray(messages)) return;
          const you = new Set([sock.user?.id,sock.user?.lid].filter(Boolean).map(mod.jidNormalizedUser));
          for (const raw of messages) {
            const event=route(raw,{allow,you,normalize:mod.jidNormalizedUser,sent});
            if (!event || seen.has(event.id) || pending >= 24) continue;
            remember(seen,event.id,true);
            pending++;
            queue=queue.then(async () => {
              if (!opened || stopping) return;
              const text=await runGateway({script,config,cwd:root,payload:event.payload});
              if (text && opened && !stopping) {
                const reply=await sock.sendMessage(event.chat,{text:text.slice(0,4000),linkPreview:null},{quoted:raw});
                if (reply?.key?.id) remember(sent,event.chat+':'+reply.key.id,text.slice(0,1000));
              }
            }).catch(() => console.error('One pilot reply could not be confirmed.')).finally(() => { pending--; });
          }
        });
      });
      opened=false;
      cancel=undefined;
      await save;
      await queue;
      if (stopping || !reconnectable(code,mod.DisconnectReason)) break;
      if (openedAt && Date.now() - openedAt > 60000) attempts=0;
      attempts++;
      await new Promise(done=>setTimeout(done,Math.min(30000,1000*2**attempts)));
    }
  } finally {
    stopping=true;
    cancel?.(undefined);
    current?.end(new Error('Local stop'));
    await rmdir(lock);
  }
}
main().catch(error=>{
  // Do not print raw upstream errors, pairing values, phone numbers or credentials.
  console.error('WhatsApp pilot stopped. Verify dependency, private session path, gateway config and explicit allowlist.');
  process.exitCode=1;
});
