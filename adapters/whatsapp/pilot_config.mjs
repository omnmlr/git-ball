import {constants} from 'node:fs';
import {lstat, open, realpath} from 'node:fs/promises';
import {dirname, isAbsolute, relative, sep} from 'node:path';

const CONFIG_LIMIT = 20_000;
const isOutside = (root,path) => {
  const rel = relative(root,path);
  return rel === '..' || rel.startsWith('..' + sep);
};
const isPrivateFile = (st, uid) =>
  st.isFile() && st.nlink === 1 && st.uid === uid && (st.mode & 0o077) === 0;

export async function safeParent(path, root) {
  const uid = process.getuid?.(), parent = dirname(path);
  if (uid == null || !isAbsolute(path) || !isOutside(root,path))
    throw Error('Use an absolute private POSIX path outside the checkout.');
  const st = await lstat(parent);
  if (!(st.isDirectory() && st.uid === uid && (st.mode & 0o022) === 0 && await realpath(parent) === parent))
    throw Error('The parent must be operator-owned and not writable by others.');
  return uid;
}

export async function validateConfig(path, root, quotaKey, session) {
  const uid = await safeParent(path,root);
  if (Buffer.byteLength(quotaKey ?? '', 'utf8') < 32)
    throw Error('Set a private quota key of at least 32 bytes.');
  // O_NONBLOCK avoids hanging on a FIFO. Never follow a swapped symlink.
  const file = await open(path, constants.O_RDONLY | constants.O_NONBLOCK | constants.O_NOFOLLOW);
  let cfg;
  try {
    const st = await file.stat();
    if (!isPrivateFile(st,uid) || st.size > CONFIG_LIMIT)
      throw Error('The config must be a small private regular file.');
    const buffer = Buffer.alloc(CONFIG_LIMIT + 1);
    const {bytesRead} = await file.read(buffer, 0, buffer.length, 0);
    if (bytesRead > CONFIG_LIMIT) throw Error('The config is too large.');
    cfg = JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(buffer.subarray(0,bytesRead)));
  } finally {
    await file.close();
  }
  if (!cfg || Array.isArray(cfg) || typeof cfg !== 'object' ||
      ('synthetic_demo' in cfg && cfg.synthetic_demo !== false) ||
      typeof cfg.data !== 'string' || !isAbsolute(cfg.data) ||
      typeof cfg.quota_db !== 'string' || !isAbsolute(cfg.quota_db))
    throw Error('Disable demo mode and declare absolute data and quota paths.');
  if (typeof cfg.repo_url !== 'string' || new URL(cfg.repo_url).protocol !== 'https:')
    throw Error('Use the project HTTPS URL for help and support.');
  if ([path,cfg.data].some(item => item === session || !isOutside(session,item)))
    throw Error('Keep configuration and data outside the session directory.');
  const data = await lstat(cfg.data);
  if (!data.isFile() || data.size > 10_000_000)
    throw Error('Expected a bounded local fixture file.');
  const statePaths = [cfg.quota_db];
  if (cfg.alerts_db !== undefined) {
    if (typeof cfg.alerts_db !== 'string' || !isAbsolute(cfg.alerts_db))
      throw Error('Use an absolute alert database path.');
    statePaths.push(cfg.alerts_db);
  }
  for (const state of statePaths) {
    if (state === path || state === cfg.data || state === session || !isOutside(session,state) ||
        statePaths.filter(x => x === state).length > 1)
      throw Error('Config, fixture and state paths must be distinct.');
    await safeParent(state,root);
    for (const suffix of ['', '-wal', '-shm', '-journal']) {
      const item = await lstat(state+suffix).catch(error => {
        if (error.code === 'ENOENT') return;
        throw error;
      });
      if (item && !isPrivateFile(item,uid)) throw Error('Unsafe state file.');
    }
  }
}
