/** Offline latency through the actual WhatsApp parser and Python child launcher. */
import {route, runGateway} from '../adapters/whatsapp/core.mjs';
import {mkdtemp, rm, writeFile} from 'node:fs/promises';
import {availableParallelism, tmpdir, platform, arch} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
import {performance} from 'node:perf_hooks';

const root = fileURLToPath(new URL('../', import.meta.url));
const stamp = 1755367200; // Synthetic message timestamp; route clock matches.
const N = 48;
const bot = '99999@s.whatsapp.net';
const settings = {
  allow: new Set(Array.from({length: 8}, (_, i) => (10000 + i) + '@g.us')),
  you: new Set([bot]), normalize: text => text, sent: new Map(), now: stamp,
};
const workload = [
  ['Who dey play on 2025-08-16?', 'Arsenal vs Everton'],
  ['Results on 2025-08-16', 'Aston Villa 0–0 Newcastle United'],
];

function event(i, addressed) {
  const [query, expected] = workload[i % workload.length];
  return [route({
    key: {id: 'demo-' + i, participant: (40000 + i) + '@s.whatsapp.net',
      remoteJid: (10000 + (i % 8)) + '@g.us', fromMe: false},
    messageTimestamp: stamp,
    message: {extendedTextMessage: {text: addressed ? '@99999 ' + query : query,
      contextInfo: {mentionedJid: addressed ? [bot] : []}}},
  }, settings), expected];
}

function ms(x) { return Number(x.toFixed(2)); }

async function load(directory, concurrency, number) {
  const config = join(directory, 'config-' + concurrency + '.json');
  await writeFile(config, JSON.stringify({
    synthetic_demo: true, data: join(root, 'examples', 'synthetic.json'),
    quota_db: join(directory, 'quota-' + concurrency + '.sqlite3'),
    source: 'synthetic transport benchmark', timezone: 'Africa/Lagos',
    repo_url: 'https://github.com/omnmlr/git-ball',
  }), {mode: 0o600});
  // Warm schema and verify the same actual subprocess path before timing.
  await query(number + 1);
  async function query(i) {
    const start = performance.now();
    const [parsed, expected] = event(i, true);
    if (!parsed) throw Error('Addressed synthetic message was not routed');
    const answer = await runGateway({
      script: join(root, 'gitball_gateway.py'), config, payload: parsed.payload, cwd: root,
    });
    if (!answer.includes(expected) || !answer.includes('Source: synthetic transport benchmark'))
      throw Error('Gateway did not return the expected synthetic result and source');
    return performance.now() - start;
  }
  const start = performance.now();
  const lanes = await Promise.allSettled(Array.from({length: concurrency}, async (_, slot) => {
    const times = [];
    for (let i = slot; i < number; i += concurrency) times.push(await query(i));
    return times;
  }));
  if (lanes.some(lane => lane.status === 'rejected')) throw Error('One or more lanes failed');
  const wall = performance.now() - start;
  const times = lanes.flatMap(lane => lane.value).sort((a, b) => a - b);
  const percentile = p => ms(times[Math.ceil(p * times.length) - 1]);
  return {concurrency, replies: times.length, wall_ms: ms(wall),
    replies_per_s: ms(times.length * 1000 / wall), p50_ms: percentile(.5), p95_ms: percentile(.95)};
}

async function main() {
  if (process.argv.length > 3 || (process.argv[2] && process.argv[2] !== '--smoke'))
    throw Error('Usage: node analytics/adapter_gateway_latency.mjs [--smoke]');
  delete process.env.GITBALL_QUOTA_KEY;
  const python = spawnSync('python3', ['--version'], {encoding: 'utf8', timeout: 5000});
  if (python.status !== 0) throw Error('Python 3 is required');
  const directory = await mkdtemp(join(tmpdir(), 'gitball-adapter-bench-'));
  try {
    const smoke = process.argv[2] === '--smoke';
    const n = smoke ? 6 : N;
    for (let i = 0; i < n; ++i) {
      if (event(i, false)[0]) throw Error('Unaddressed synthetic message escaped the router');
    }
    const runs = [];
    for (const slots of smoke ? [1] : [1, 4, 8]) runs.push(await load(directory, slots, n));
    console.log(JSON.stringify({
      workload: 'synthetic group route + actual Python child launch + local SQLite, no messaging network',
      environment: {platform: platform(), arch: arch(), available_parallelism: availableParallelism(),
        node: process.version, python: python.stdout.trim()},
      unaddressed_groups_suppressed: n, runs,
    }));
  } finally {
    await rm(directory, {recursive: true, force: true});
  }
}
main().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
