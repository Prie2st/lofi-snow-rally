// On-chain side of Lofi Snow Rally (Sui testnet): lap checks, ghost replays on Walrus, signed results for the
// lofi_rally Move package, and gas sponsorship through Shinami Gas Station so players never pay gas.
//
// Environment (see .env.example):
//   RALLY_PACKAGE_ID, RALLY_OBJECT_ID, RALLY_OBJECT_VERSION   the published package and its shared Rally object
//   RESULTS_SIGNING_SEED   32-byte hex seed of the ed25519 key whose public key is set in the Rally object (server only)
//   SHINAMI_GAS_KEY        Shinami access key with Gas Station (Sui Testnet), funded (server only)
//   WALRUS_PUBLISHER, WALRUS_AGGREGATOR   optional, default to the public testnet ones
import crypto from 'node:crypto';
import { attestationBytes, signerFromSeed } from './attest.mjs';

// the published package and its shared Rally object are public: these are the testnet defaults
const DEFAULTS = {
  RALLY_PACKAGE_ID: '0xbe5bad508d0dc2a6130bc84cd1c25f8c6bd2e3e63c29fe4cd0345ab49454850f',
  RALLY_OBJECT_ID: '0x6c8ed3d55fc1e6bbee8d89224ae4fb6b6255e07aeda5909b147ac3ee5d6c1792',
  RALLY_OBJECT_VERSION: '1',
};
const env = k => process.env[k] || DEFAULTS[k] || '';
const PUBLISHER = () => env('WALRUS_PUBLISHER') || 'https://publisher.walrus-testnet.walrus.space';
const AGGREGATOR = () => env('WALRUS_AGGREGATOR') || 'https://aggregator.walrus-testnet.walrus.space';
const GAS_URL = 'https://api.us1.shinami.com/sui/gas/v1';

// what a real lap looks like on each track (metres, milliseconds), and the gold-medal times
const TRACK = {
  snow: { len: 929, minLap: 15000, gold: 25500 },
  bridge: { len: 986, minLap: 18000, gold: 37000 },
  circuit: { len: 3331, minLap: 60000, gold: 97000 },
};
const KARTS = new Set(['green', 'pink', 'red', 'blue', 'frame', 'vespa', 'candy', 'donut', 'berry', 'choc', 'mint']);

export function chainConfig() {
  const ok = !!(env('RALLY_PACKAGE_ID') && env('RALLY_OBJECT_ID') && env('RESULTS_SIGNING_SEED'));
  return ok ? { network: 'testnet', packageId: env('RALLY_PACKAGE_ID'), rallyId: env('RALLY_OBJECT_ID'),
    rallyVersion: env('RALLY_OBJECT_VERSION'), aggregator: AGGREGATOR(), gasless: !!env('SHINAMI_GAS_KEY') } : null;
}

// A replay must be a believable drive round the track: right number of samples for the time, no teleports,
// about one lap of distance, and it ends where it started.
export function checkGhost(track, lapMs, s) {
  const t = TRACK[track];
  if (!t) return 'unknown track';
  if (!Number.isInteger(lapMs) || lapMs < t.minLap || lapMs > 15 * 60000) return 'lap time out of range';
  if (!Array.isArray(s) || s.length < 20 || s.length > 6000) return 'missing replay';
  const want = lapMs / 50;   // 20 samples a second
  if (Math.abs(s.length - want) > Math.max(12, want * 0.08)) return 'replay length does not match the lap time';
  let dist = 0;
  for (let i = 0; i < s.length; i++) {
    const p = s[i];
    if (!Array.isArray(p) || p.length < 5 || p.some(v => typeof v !== 'number' || !isFinite(v))) return 'bad replay sample';
    if (i) {
      const d = Math.hypot(p[0] - s[i - 1][0], p[2] - s[i - 1][2]);
      if (d > 3.8) return 'replay moves impossibly fast';   // > 76 m/s
      dist += d;
    }
  }
  if (dist < t.len * 0.8 || dist > t.len * 1.7) return 'replay is not one lap of this track';
  const a = s[0], b = s[s.length - 1];
  if (Math.hypot(a[0] - b[0], a[2] - b[2]) > 45) return 'replay does not finish where it started';
  return null;
}

export async function walrusStore(obj, epochs = 30) {
  const r = await fetch(`${PUBLISHER()}/v1/blobs?epochs=${epochs}`, { method: 'PUT', body: JSON.stringify(obj) });
  if (!r.ok) throw new Error('Walrus upload failed: HTTP ' + r.status);
  const d = await r.json();
  const id = (d.newlyCreated && d.newlyCreated.blobObject && d.newlyCreated.blobObject.blobId) || (d.alreadyCertified && d.alreadyCertified.blobId);
  if (!id) throw new Error('Walrus upload gave no blob id');
  return id;
}

const clean = (v, n) => String(v == null ? '' : v).replace(/[^\p{L}\p{N} ._\-']/gu, '').trim().slice(0, n);
const isAddr = a => typeof a === 'string' && /^0x[0-9a-f]{64}$/.test(a);
let signer = null;
const getSigner = () => signer || (signer = signerFromSeed(env('RESULTS_SIGNING_SEED')));

function attest(fields) {
  const a = Object.assign({ nonce: crypto.randomBytes(16), expiresMs: Date.now() + 10 * 60 * 1000 }, fields);
  const sig = getSigner().sign(attestationBytes(a));
  return { kind: a.kind, player: a.player, track: a.track, lapMs: a.lapMs, kart: a.kart, name: a.name, ghost: a.ghost, medal: a.medal,
    nonce: Buffer.from(a.nonce).toString('hex'), expiresMs: a.expiresMs, sig: Buffer.from(sig).toString('hex') };
}

/** POST /api/lap { address, track, lapMs, kart, name, ghost: [[x,y,z,_,h], ...] } */
export async function handleLap(body) {
  if (!chainConfig()) return [503, { error: 'On-chain leaderboard is not set up on this server' }];
  if (!isAddr(body.address)) return [400, { error: 'bad address' }];
  // daily challenge boards are keyed d<YYYYMMDD>:<track>, accepted only today and yesterday (UTC)
  const daily = /^d(\d{8}):(snow|bridge|circuit)$/.exec(String(body.track || ''));
  if (daily) {
    const ymd = t => new Date(t).toISOString().slice(0, 10).replace(/-/g, '');
    if (![ymd(Date.now()), ymd(Date.now() - 86400000)].includes(daily[1])) return [400, { error: 'that daily challenge is over' }];
  }
  const base = daily ? daily[2] : body.track;
  const lapMs = Math.round(Number(body.lapMs));
  const bad = checkGhost(base, lapMs, body.ghost);
  if (bad) return [400, { error: 'Lap not accepted: ' + bad }];
  const ghost = await walrusStore({ v: 1, game: 'lofi-snow-rally', track: body.track, time: lapMs / 1000, s: body.ghost });
  const t = TRACK[base];
  return [200, attest({ kind: 0, player: body.address, track: body.track, lapMs, kart: KARTS.has(body.kart) ? body.kart : 'green',
    name: clean(body.name, 18) || 'Racer', ghost, medal: !daily && lapMs <= t.gold ? 1 : 0 })];
}

/** POST /api/cup { address, name } (the trophy contract gives one per wallet) */
export async function handleCup(body) {
  if (!chainConfig()) return [503, { error: 'On-chain trophies are not set up on this server' }];
  if (!isAddr(body.address)) return [400, { error: 'bad address' }];
  return [200, attest({ kind: 1, player: body.address, track: 'cup', lapMs: 0, kart: '', name: clean(body.name, 18) || 'Racer', ghost: '', medal: 0 })];
}

/** POST /api/sponsor { txKind (base64), sender } -> Shinami pays the gas; returns the full tx bytes and the sponsor's signature */
export async function handleSponsor(body) {
  if (!env('SHINAMI_GAS_KEY')) return [503, { error: 'Gas sponsorship is not set up on this server' }];
  if (!isAddr(body.sender) || typeof body.txKind !== 'string' || body.txKind.length > 20000) return [400, { error: 'bad request' }];
  // only sponsor calls into our own package: its id must appear in the transaction kind
  const kind = Buffer.from(body.txKind, 'base64');
  if (!kind.includes(Buffer.from(env('RALLY_PACKAGE_ID').slice(2), 'hex'))) return [400, { error: 'only Lofi Snow Rally transactions are sponsored' }];
  const r = await fetch(GAS_URL, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-API-Key': env('SHINAMI_GAS_KEY') },
    body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'gas_sponsorTransactionBlock', params: [body.txKind, body.sender, 50000000] }) });
  const d = await r.json().catch(() => ({}));
  if (d.error) return [502, { error: 'Shinami: ' + (d.error.message || 'sponsorship failed') }];
  return [200, { txBytes: d.result.txBytes, signature: d.result.signature }];
}

export const signerPublicKeyHex = () => env('RESULTS_SIGNING_SEED') ? Buffer.from(getSigner().publicKey).toString('hex') : '';
