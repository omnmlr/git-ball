// Operator-only HTTP ingress for a later authorized Discord private-guild test.
import {spawn, spawnSync} from 'node:child_process';
import {createServer} from 'node:http';
import {lstatSync, readFileSync} from 'node:fs';
import {dirname, isAbsolute, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createReplayJournal, createSignedInteractionHandler} from './signed-interaction.mjs';

const route = '/interactions';
const timeout = 2300; // Local receipt to write; not a Discord network guarantee.
const maxBody = 16 * 1024;
const error = (status, message) => ({status, body:{error:message}});

function onceHeader(request, target) {
  const values = request.headersDistinct[target];
  return values?.length === 1 ? values[0] : undefined;
}

export function createLoopbackIngress({handle, budgetMs = timeout}) {
  if (typeof handle !== 'function' || !Number.isInteger(budgetMs) || budgetMs < 20 || budgetMs > timeout)
    throw new TypeError('Use a signed handler and bounded receipt deadline.');
  let active = false;
  const makeServer = () => createServer({
    headersTimeout:2000, requestTimeout:2500, connectionsCheckingInterval:250,
    maxHeaderSize:8192, keepAliveTimeout:1000,
  }, (req, res) => {
    const send = ({status, body}) => {
      if (res.writableEnded || res.destroyed) return;
      res.writeHead(status, {'Content-Type':'application/json', Connection:'close',
        'Cache-Control':'no-store'});
      res.end(JSON.stringify(body));
    };
    if (req.url !== route) return send(error(404, 'Not found.'));
    if (req.method !== 'POST') return send(error(405, 'Use POST.'));
    const timestamp = onceHeader(req,'x-signature-timestamp');
    const signature = onceHeader(req,'x-signature-ed25519');
    if (!timestamp || !signature) return send(error(401, 'Interaction authentication failed.'));
    if (active) return send(error(503, 'Local interaction service busy.'));
    active = true;
    const abort = new AbortController();
    const timer = setTimeout(() => {
      abort.abort();
      send(error(503, 'Local interaction deadline exceeded.'));
    }, budgetMs);
    const readTimer = setTimeout(() => send(error(408, 'Request body deadline exceeded.')),
      Math.min(650, budgetMs));
    const chunks = [];
    let size = 0, closed = false, working = false;
    function release() {
      active = false;
    }
    res.once('close', () => {
      closed = true;
      abort.abort();
      clearTimeout(timer);
      clearTimeout(readTimer);
      if (!working) release();
    });
    req.on('error', () => send(error(400, 'Invalid request.')));
    req.on('data', chunk => {
      if (closed || res.writableEnded) return;
      size += chunk.length;
      if (size > maxBody) {
        send(error(413, 'Interaction too large.'));
      } else chunks.push(chunk);
    });
    req.on('end', async () => {
      clearTimeout(readTimer);
      if (closed || res.writableEnded) return;
      working = true;
      try {
        const result = await handle({rawBody:Buffer.concat(chunks), timestamp, signature}, abort.signal);
        send(result);
      } catch {
        send(error(503, 'Local interaction handler unavailable.'));
      } finally {
        clearTimeout(timer);
        // On a valid reply, release only after the previous response has been written.
        if (closed) release();
        else {working = false; if (res.destroyed) release();}
      }
    });
  });
  return {
    listen(port = 0) {
      if (!Number.isInteger(port) || port < 0 || port > 65535) throw new TypeError('Invalid port.');
      const server = makeServer();
      server.maxConnections = 8;
      return new Promise((resolve,reject) => {
        server.once('error',reject);
        server.listen(port,'127.0.0.1', () => {
          server.off('error',reject);
          resolve({port:server.address().port, close:() => new Promise(callback => server.close(callback))});
        });
      });
    },
  };
}

export function localGateway({config, quotaKey, python = 'python3'}) {
  if (!isAbsolute(config) || typeof quotaKey !== 'string' || Buffer.byteLength(quotaKey) < 32)
    throw new TypeError('Use an absolute gateway configuration and private quota key.');
  const script = fileURLToPath(new URL('../../gitball_gateway.py',import.meta.url));
  return (selected, signal) => new Promise(resolve => {
    if (signal?.aborted) return resolve(undefined);
    const child = spawn(python,[script,'--config',config], {
      env:{PATH:process.env.PATH ?? '/usr/bin:/bin', PYTHONNOUSERSITE:'1', PYTHONDONTWRITEBYTECODE:'1',
        GITBALL_QUOTA_KEY:quotaKey}, stdio:['pipe','pipe','ignore'],
    });
    const chunks = [];
    let bytes = 0, failed = false;
    const kill = () => {failed = true; child.kill('SIGKILL');};
    const timer = setTimeout(kill,1450);
    signal?.addEventListener('abort',kill,{once:true});
    child.stdout.on('data',chunk => {
      bytes += chunk.length;
      if (bytes > 8192) kill();
      else chunks.push(chunk);
    });
    child.on('error',() => {failed = true;});
    child.stdin.on('error',() => {failed = true;});
    child.on('close',code => {
      clearTimeout(timer);
      signal?.removeEventListener('abort',kill);
      resolve(!failed && code === 0 ? Buffer.concat(chunks).toString('utf8').trim() : undefined);
    });
    child.stdin.end(JSON.stringify({platform:'discord',scope:'group',addressed:true,
      conversation_id:'discord:channel:'+selected.channel_id, actor_id:'discord:user:'+selected.member.user.id,
      text:selected.data.options[0].value}));
  });
}

function ownedPrivateFile(path, limit) {
  const info = lstatSync(path);
  if (!info.isFile() || info.uid !== process.geteuid() || (info.mode & 0o777) !== 0o600
      || info.nlink !== 1 || info.size > limit) throw new Error('Invalid private file.');
}

function statePath(path) {
  if (typeof path !== 'string' || !isAbsolute(path) || resolve(path) !== path)
    throw new Error('Use an absolute local state path.');
  const parent = lstatSync(dirname(path));
  if (!parent.isDirectory() || parent.uid !== process.geteuid() || (parent.mode & 0o777) !== 0o700)
    throw new Error('Use an owned private state directory.');
}

function validateSetup(filename) {
  if (!isAbsolute(filename)) throw new Error('Use one absolute operator configuration.');
  ownedPrivateFile(filename, 16384);
  const cfg = JSON.parse(readFileSync(filename,'utf8'));
  statePath(cfg.gatewayConfig);
  statePath(cfg.journal);
  ownedPrivateFile(cfg.gatewayConfig,20000);
  const gateway = JSON.parse(readFileSync(cfg.gatewayConfig,'utf8'));
  statePath(gateway.quota_db);
  if (new Set([filename,cfg.gatewayConfig,cfg.journal,gateway.quota_db]).size !== 4
      || gateway.synthetic_demo !== false || typeof gateway.data !== 'string'
      || !isAbsolute(gateway.data) || typeof gateway.repo_url !== 'string'
      || !gateway.repo_url.startsWith('https://')
      || [filename,cfg.gatewayConfig,cfg.journal,gateway.quota_db].includes(gateway.data))
    throw new Error('Invalid local non-demo gateway configuration.');
  for (const state of [cfg.journal,gateway.quota_db]) {
    try { ownedPrivateFile(state,Infinity); }
    catch (err) { if (err.code !== 'ENOENT') throw err; }
  }
  const port = cfg.port ?? 8788;
  if (!Number.isInteger(port) || port < 0 || port > 65535) throw new Error('Invalid loopback port.');
  // Reuse the signed ingress's actual syntactic validation, without touching state.
  createSignedInteractionHandler({applicationId:cfg.applicationId,publicKeyHex:cfg.publicKeyHex,
    guildChannels:cfg.guildChannels, journal:{remember(){throw new Error('Preflight does not claim events.');}},
    answer(){throw new Error('Preflight does not answer events.');}});
  const check = spawnSync('python3',['-c',
    'import os, stat, sys; from zoneinfo import ZoneInfo\n'
    + 'from gitball_gateway import bounded_json, load_matches\n'
    + 'with open(sys.argv[1], "rb") as cfg: settings = bounded_json(cfg, 20000)\n'
    + 'zone = ZoneInfo(settings.get("source_zone", "Europe/London"))\n'
    + 'ZoneInfo(settings.get("timezone", "Africa/Lagos"))\n'
    + 'with os.fdopen(os.open(settings["data"], os.O_RDONLY | os.O_NONBLOCK), "rb") as src:\n'
    + '    if not stat.S_ISREG(os.fstat(src.fileno()).st_mode): raise ValueError("snapshot must be regular")\n'
    + '    data = bounded_json(src, 10000000)\n'
    + '    if not isinstance(data.get("matches"), list): raise ValueError("invalid snapshot")\n'
    + '    for _, _, home, away, _ in load_matches(data, zone):\n'
    + '        if not isinstance(home, str) or not isinstance(away, str): raise ValueError("invalid clubs")',
  cfg.gatewayConfig], {
    cwd:fileURLToPath(new URL('../../',import.meta.url)),
    env:{PATH:process.env.PATH ?? '/usr/bin:/bin',PYTHONNOUSERSITE:'1',PYTHONDONTWRITEBYTECODE:'1'},
    stdio:'ignore', timeout:2400, killSignal:'SIGKILL',
  });
  if (check.error || check.status !== 0) throw new Error('Local Python snapshot check did not pass.');
  return {cfg,port};
}

async function main() {
  const args = process.argv.slice(2);
  const preflight = args.length === 2 && args[0] === '--preflight';
  if (!preflight && args.length !== 1) throw new Error('Use one operator configuration.');
  const {cfg,port} = validateSetup(args.at(-1));
  if (preflight) {
    console.log('Discord local preflight passed: configuration and snapshot only; no listener, replay state, signatures or account checked.');
    return;
  }
  const answer = localGateway({config:cfg.gatewayConfig,quotaKey:process.env.GITBALL_QUOTA_KEY});
  process.umask(0o077);
  const journal = createReplayJournal(cfg.journal);
  try {
    const handle = createSignedInteractionHandler({applicationId:cfg.applicationId,
      publicKeyHex:cfg.publicKeyHex, guildChannels:cfg.guildChannels, journal, answer});
    const listener = await createLoopbackIngress({handle}).listen(port);
    console.log('Discord private ingress listening on 127.0.0.1:' + listener.port + route);
    const shutdown = async () => {
      await listener.close();
      journal.close();
    };
    process.once('SIGTERM',shutdown);
    process.once('SIGINT',shutdown);
  } catch (err) {
    journal.close();
    throw err;
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) main().catch(() => {
  console.error('Discord ingress unavailable. Check local credentials, paths, permissions, or port.');
  process.exitCode = 1;
});
