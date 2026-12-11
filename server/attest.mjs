// Race-result attestations for the lofi_rally Move package: BCS-encode the Attestation struct exactly as Move does
// (field by field, in declaration order) and sign it with the server's ed25519 key. No packages needed.
import crypto from 'node:crypto';

const uleb = n => { const out = []; do { let b = n & 0x7f; n >>>= 7; if (n) b |= 0x80; out.push(b); } while (n); return Buffer.from(out); };
const bStr = s => { const b = Buffer.from(String(s), 'utf8'); return Buffer.concat([uleb(b.length), b]); };
const bBytes = b => Buffer.concat([uleb(b.length), Buffer.from(b)]);
const bU8 = n => Buffer.from([n & 255]);
const bU64 = n => { const b = Buffer.alloc(8); b.writeBigUInt64LE(BigInt(n)); return b; };
const bAddr = a => { const h = a.replace(/^0x/, '').padStart(64, '0'); if (!/^[0-9a-f]{64}$/i.test(h)) throw new Error('bad address'); return Buffer.from(h, 'hex'); };

/** BCS bytes of lofi_rally::rally::Attestation */
export function attestationBytes(a) {
  return Buffer.concat([bU8(a.kind), bAddr(a.player), bStr(a.track), bU64(a.lapMs), bStr(a.kart), bStr(a.name), bStr(a.ghost),
    bU8(a.medal), bBytes(a.nonce), bU64(a.expiresMs)]);
}
/** key from a 32-byte seed (hex): { sign(bytes) -> 64-byte signature, publicKey: 32 bytes } */
export function signerFromSeed(seedHex) {
  const seed = Buffer.from(seedHex, 'hex');
  if (seed.length !== 32) throw new Error('RESULTS_SIGNING_SEED must be 32 bytes of hex');
  // PKCS#8 wrapper for a raw ed25519 seed
  const key = crypto.createPrivateKey({ key: Buffer.concat([Buffer.from('302e020100300506032b657004220420', 'hex'), seed]), format: 'der', type: 'pkcs8' });
  const publicKey = crypto.createPublicKey(key).export({ format: 'der', type: 'spki' }).subarray(-32);
  return { publicKey, sign: bytes => crypto.sign(null, bytes, key) };
}
