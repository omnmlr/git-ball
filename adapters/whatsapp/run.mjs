import {access, lstat, mkdir, readdir, rmdir} from 'node:fs/promises';
import {isAbsolute, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {parseArgs} from 'node:util';
import {setTimeout as delay} from 'node:timers/promises';
import {boundedPilotSend, confirmedPilotClose, remember, reconnectable, route, runGateway} from './core.mjs';
import {safeParent, validateConfig} from './pilot_config.mjs';

const root = fileURLToPath(new URL('../../', import.meta.url));
const quiet = {level:'silent', trace(){}, debug(){}, info(){}, warn(){}, error(){}, fatal(){}, child(){return this;}};

async function secureSession(path, {preflight=false}={}) {
  const uid = await safeParent(path,root);
  if (!preflight) {
    try { await mkdir(path, {mode:0o700}); } catch (error) { if (error.code !== 'EEXIST') throw error; }
  }
  const own = await lstat(path).catch(error => {
    if (preflight && error.code === 'ENOENT') return;
    throw error;
  });
  if (preflight && !own) return; // Safe to create later, without reading credentials now.
  if (!own.isDirectory() || own.uid !== uid || (own.mode & 0o077))
    throw Error('Session directory must be operator-owned and private (0700).');
  for (const item of await readdir(path)) {
    const st = await lstat(resolve(path, item));
    if (!st.isFile() || st.nlink !== 1 || st.uid !== uid || (st.mode & 0o077))
      throw Error('Session directory has a lock, symlink or unsafe entry; inspect it locally.');
  }
  if (preflight) return;
  const lock = resolve(path, '.gitball-session-lock');
  await mkdir(lock, {mode:0o700});
  return lock;
}

async function main() {
  const {values:o} = parseArgs({options:{
    live:{type:'boolean'}, preflight:{type:'boolean'}, pair:{type:'boolean'}, config:{type:'string'},
    session:{type:'string'}, 'allow-chat':{type:'string', multiple:true}
  }});
  if (!!o.live === !!o.preflight || (o.preflight && o.pair) ||
      !o.config || !isAbsolute(o.config) || !o.session || !isAbsolute(o.session) ||
      !o['allow-chat']?.length || o['allow-chat'].length > 25 ||
      o['allow-chat'].some(j => !/^(?:[0-9]{1,30}(?:-[0-9]{1,30})?@g\.us|[0-9]{1,30}@(?:lid|s\.whatsapp\.net))$/.test(j)))
    throw Error('Select --preflight or --live with absolute paths and an explicit bounded allowlist.');
  if (o.pair && !process.stdout.isTTY) throw Error('Pairing requires a dedicated private terminal.');
  const path = resolve(o.session);
  const config = resolve(o.config);
  const script = resolve(root,'gitball_gateway.py');
  await access(script);
  await validateConfig(config,root,process.env.GITBALL_QUOTA_KEY,path);
  if (o.preflight) {
    await secureSession(path,{preflight:true});
    console.log('WhatsApp pilot preflight passed (offline).');
    return;
  }
  process.umask(0o077);
  const lock = await secureSession(path);
  let stopping=false, current, cancel, connectionGuard, shutdown, retainLock=false;
  const lifetime = new AbortController();
  const requestSocketClose = () => {
    if (current && !shutdown) {
      shutdown=confirmedPilotClose(current).then(confirmed => {
        if (!confirmed) retainLock=true;
      });
    }
    return shutdown;
  };
  const stop = () => {
    if (stopping) return;
    stopping=true;
    lifetime.abort();
    connectionGuard?.abort();
    cancel?.(undefined);
    requestSocketClose();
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
    // The pinned QR pairing path writes `me` and signed `account`
    // metadata; it does not set the phone-code `registered` flag.
    if (!o.pair && (typeof state.creds.me?.id !== 'string' ||
        !state.creds.me.id || !state.creds.account))
      throw Error('A linked local session is required without --pair.');
    const allow = new Set(o['allow-chat']);
    const sent = new Map(), seen = new Map();
    let attempts=0, queue=Promise.resolve(), pending=0;
    while (!stopping && attempts < 5) {
      const sock = makeWASocket({auth:state, logger:quiet, markOnlineOnConnect:false,
        syncFullHistory:false, shouldSyncHistoryMessage:()=>false, generateHighQualityLinkPreview:false});
      current=sock;
      connectionGuard = new AbortController();
      const attempt = connectionGuard;
      let opened=false, openedAt=0;
      let save = Promise.resolve();
      const code = await new Promise(done => {
        const finish = code => { clearTimeout(deadline); attempt.abort(); done(code); };
        cancel=finish;
        const deadline = setTimeout(() => { finish(undefined); stop(); }, 180000);
        sock.ev.on('creds.update', () => {
          if (attempt.signal.aborted) return;
          save=save.then(saveCreds).catch(() => {
            retainLock=true;
            console.error('Session save failed; stopping.');
            finish(undefined);
            stop();
          });
        });
        sock.ev.on('connection.update', ({connection,lastDisconnect,qr:value}) => {
          if (attempt.signal.aborted || stopping) return;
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
              const text=await runGateway({script,config,cwd:root,payload:event.payload,signal:attempt.signal});
              if (text && opened && !stopping) {
                // A close, rejection or deadline leaves delivery uncertain.
                // Never queue the same reply for retry across a new connection.
                try {
                  const reply = await boundedPilotSend(() => sock.sendMessage(
                    event.chat,{text:text.slice(0,4000),linkPreview:null},{quoted:raw}),{signal:attempt.signal});
                  if (reply?.key?.id) remember(sent,event.chat+':'+reply.key.id,text.slice(0,1000));
                } catch {
                  if (!attempt.signal.aborted) {
                    console.error('One pilot reply could not be confirmed; stopping without retry.');
                    stop();
                  }
                }
              }
            }).catch(() => {
              if (!attempt.signal.aborted) console.error('The local gateway could not reply.');
            }).finally(() => { pending--; });
          }
        });
      });
      opened=false;
      cancel=undefined;
      const closing = requestSocketClose();
      try { await boundedPilotSend(() => save,{timeout:5000}); }
      catch { retainLock=true; stop(); }
      await queue;
      await closing;
      current=undefined;
      shutdown=undefined;
      // Never open a replacement connection while the previous one may
      // still own the session or if the final credential write failed.
      if (retainLock) stop();
      if (stopping || !reconnectable(code,mod.DisconnectReason)) break;
      if (openedAt && Date.now() - openedAt > 60000) attempts=0;
      attempts++;
      try {
        await delay(Math.min(30000,1000*2**attempts),undefined,{signal:lifetime.signal});
      } catch (error) {
        if (!lifetime.signal.aborted) throw error;
      }
    }
  } finally {
    stop();
    await requestSocketClose();
    process.removeListener('SIGINT',stop);
    process.removeListener('SIGTERM',stop);
    if (!retainLock) await rmdir(lock);
    else {
      console.error('Shutdown could not be confirmed. Inspect the session lock locally before restart.');
      process.exitCode=1;
    }
  }
}
main().catch(()=>{
  // Do not print raw upstream errors, pairing values, phone numbers or credentials.
  console.error('WhatsApp pilot stopped. Verify dependency, private session path, gateway config and explicit allowlist.');
  process.exitCode=1;
});
