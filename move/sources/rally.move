/// Lofi Snow Rally on Sui: a global leaderboard for each track and soulbound trophy NFTs.
///
/// Cheat resistance: the game server checks every lap (its ghost replay must be a believable drive round the track),
/// stores the ghost on Walrus, then signs an attestation. This contract only accepts results carrying a valid
/// ed25519 signature from that server key, for the player who sends the transaction, once (nonce), before it expires.
/// Players never pay gas: transactions are sponsored through Shinami Gas Station.
module lofi_rally::rally;

use std::string::String;
use sui::bcs;
use sui::clock::Clock;
use sui::display_registry::{Self, DisplayRegistry};
use sui::ed25519;
use sui::event;
use sui::package;
use sui::table::{Self, Table};

// ----- errors -----
const EExpired: u64 = 2;
const EAlreadyUsed: u64 = 3;
const EBadSignature: u64 = 4;
const ENoSigner: u64 = 5;

// ----- settings -----
const MAX_ENTRIES: u64 = 10;
const KIND_LAP: u8 = 0;
const KIND_CUP: u8 = 1;
const IMAGE_BASE: vector<u8> = b"https://lofi-snow-rally.onrender.com/trophies/";

/// One-time witness, for the Publisher that sets up the trophies' Display.
public struct RALLY has drop {}

/// Lets the deployer set (and rotate) the game server's signing key.
public struct AdminCap has key, store { id: UID }

/// The shared game state: the server's public key, the leaderboards, and spent nonces / given trophies.
public struct Rally has key {
    id: UID,
    signer_pk: vector<u8>,
    boards: vector<Board>,
    used: Table<vector<u8>, bool>,
    laps_recorded: u64,
    trophies_awarded: u64,
}

public struct Board has store, drop {
    track: String,
    entries: vector<Entry>,   // fastest first, one per player, at most MAX_ENTRIES
}

public struct Entry has store, copy, drop {
    player: address,
    name: String,
    kart: String,
    lap_ms: u64,
    ghost: String,            // Walrus blob id of the lap's ghost replay
    at_ms: u64,
}

/// Soulbound (no `store`): it stays in the wallet that earned it.
public struct Trophy has key {
    id: UID,
    name: String,
    kind: String,
    track: String,
    lap_ms: u64,
    ghost: String,
    image_url: String,
    awarded_ms: u64,
}

/// Exactly what the game server signs, BCS-encoded field by field in this order.
public struct Attestation has copy, drop {
    kind: u8,
    player: address,
    track: String,
    lap_ms: u64,
    kart: String,
    name: String,
    ghost: String,
    medal: u8,                // 1 when the lap is under the track's gold time
    nonce: vector<u8>,
    expires_ms: u64,
}

public struct LapRecorded has copy, drop { player: address, name: String, track: String, lap_ms: u64, rank: u64, ghost: String }
public struct TrophyAwarded has copy, drop { player: address, kind: String, track: String, trophy: ID }

fun init(otw: RALLY, ctx: &mut TxContext) {
    let publisher = package::claim(otw, ctx);
    transfer::public_transfer(publisher, ctx.sender());
    transfer::transfer(AdminCap { id: object::new(ctx) }, ctx.sender());
    transfer::share_object(Rally {
        id: object::new(ctx), signer_pk: vector[], boards: vector[], used: table::new(ctx), laps_recorded: 0, trophies_awarded: 0,
    });
}

public fun set_signer(_: &AdminCap, rally: &mut Rally, pk: vector<u8>) { rally.signer_pk = pk; }

#[allow(lint(self_transfer))]
/// Run once after publishing: how wallets and explorers show a Trophy (Display V2, through Sui's shared registry at 0xd).
public fun setup_display(_: &AdminCap, registry: &mut DisplayRegistry, ctx: &mut TxContext) {
    let (mut d, cap) = display_registry::new<Trophy>(registry, std::internal::permit(), ctx);
    d.set(&cap, b"name".to_string(), b"{name}".to_string());
    d.set(&cap, b"description".to_string(), b"Lofi Snow Rally trophy: {kind} ({track}). Earned in the game and bound to this wallet.".to_string());
    d.set(&cap, b"image_url".to_string(), b"{image_url}".to_string());
    d.set(&cap, b"link".to_string(), b"https://lofi-snow-rally.onrender.com".to_string());
    d.set(&cap, b"project_url".to_string(), b"https://github.com/Prie2st/lofi-snow-rally".to_string());
    d.set(&cap, b"creator".to_string(), b"Lofi Snow Rally".to_string());
    d.share();
    transfer::public_transfer(cap, ctx.sender());
}

// The attestation is rebuilt with the sender as the player, so a result signed for someone else fails the signature check.
fun check(rally: &mut Rally, a: &Attestation, sig: &vector<u8>, clock: &Clock) {
    assert!(rally.signer_pk.length() == 32, ENoSigner);
    assert!(clock.timestamp_ms() <= a.expires_ms, EExpired);
    assert!(!rally.used.contains(a.nonce), EAlreadyUsed);
    assert!(ed25519::ed25519_verify(sig, &rally.signer_pk, &bcs::to_bytes(a)), EBadSignature);
    rally.used.add(a.nonce, true);
}

/// Record a lap the server has checked. Keeps each player's best; gives trophies for a gold-medal lap
/// and for taking first place (one of each per player per track).
public fun submit_lap(
    rally: &mut Rally, track: String, lap_ms: u64, kart: String, name: String, ghost: String, medal: u8,
    nonce: vector<u8>, expires_ms: u64, sig: vector<u8>, clock: &Clock, ctx: &mut TxContext,
) {
    let player = ctx.sender();
    let a = Attestation { kind: KIND_LAP, player, track, lap_ms, kart, name, ghost, medal, nonce, expires_ms };
    check(rally, &a, &sig, clock);
    rally.laps_recorded = rally.laps_recorded + 1;
    let now = clock.timestamp_ms();
    let rank = place(rally, track, Entry { player, name, kart, lap_ms, ghost, at_ms: now });
    event::emit(LapRecorded { player, name, track, lap_ms, rank, ghost });
    if (medal == 1) award(rally, b"Gold medal", b"gold", track, lap_ms, ghost, now, ctx);
    if (rank == 1) award(rally, b"Track record", b"record", track, lap_ms, ghost, now, ctx);
}

/// The Snow Cup trophy, for a cup win the server has attested.
public fun claim_cup(rally: &mut Rally, name: String, nonce: vector<u8>, expires_ms: u64, sig: vector<u8>, clock: &Clock, ctx: &mut TxContext) {
    let player = ctx.sender();
    let a = Attestation {
        kind: KIND_CUP, player, track: b"cup".to_string(), lap_ms: 0, kart: b"".to_string(), name, ghost: b"".to_string(),
        medal: 0, nonce, expires_ms,
    };
    check(rally, &a, &sig, clock);
    award(rally, b"Snow Cup champion", b"cup", b"cup".to_string(), 0, b"".to_string(), clock.timestamp_ms(), ctx);
}

/// Put an entry on its track's board (fastest first, one per player, top MAX_ENTRIES). Returns its rank, 0 if it didn't place.
fun place(rally: &mut Rally, track: String, e: Entry): u64 {
    let mut b = 0;
    let n = rally.boards.length();
    while (b < n && rally.boards[b].track != track) b = b + 1;
    if (b == n) rally.boards.push_back(Board { track, entries: vector[] });
    let entries = &mut rally.boards[b].entries;
    // the player's existing entry: keep whichever is faster
    let mut i = 0;
    while (i < entries.length()) {
        if (entries[i].player == e.player) {
            if (entries[i].lap_ms <= e.lap_ms) return 0;
            entries.remove(i);
            break
        };
        i = i + 1;
    };
    let mut at = 0;
    while (at < entries.length() && entries[at].lap_ms <= e.lap_ms) at = at + 1;
    if (at >= MAX_ENTRIES) return 0;
    entries.insert(e, at);
    if (entries.length() > MAX_ENTRIES) { entries.pop_back(); };
    at + 1
}

fun award(rally: &mut Rally, label: vector<u8>, slug: vector<u8>, track: String, lap_ms: u64, ghost: String, now: u64, ctx: &mut TxContext) {
    let player = ctx.sender();
    // one trophy of each kind per player per track
    let mut key = bcs::to_bytes(&player);
    key.append(slug);
    key.append(*track.as_bytes());
    if (rally.used.contains(key)) return;
    rally.used.add(key, true);
    let mut image = IMAGE_BASE.to_string();
    image.append(slug.to_string());
    image.append(b".png".to_string());
    let t = Trophy {
        id: object::new(ctx), name: label.to_string(), kind: slug.to_string(), track, lap_ms, ghost, image_url: image, awarded_ms: now,
    };
    let tid = object::id(&t);
    rally.trophies_awarded = rally.trophies_awarded + 1;
    event::emit(TrophyAwarded { player, kind: slug.to_string(), track: t.track, trophy: tid });
    transfer::transfer(t, player);
}

// ----- read helpers (handy for tests and other packages) -----
public fun laps_recorded(rally: &Rally): u64 { rally.laps_recorded }
public fun trophies_awarded(rally: &Rally): u64 { rally.trophies_awarded }
/// Fastest lap on a track, 0 if none yet.
public fun best_lap(rally: &Rally, track: String): u64 {
    let mut i = 0;
    while (i < rally.boards.length()) {
        let b = &rally.boards[i];
        if (b.track == track) return if (b.entries.length() > 0) b.entries[0].lap_ms else 0;
        i = i + 1;
    };
    0
}

#[test_only]
public fun init_for_testing(ctx: &mut TxContext) { init(RALLY {}, ctx) }
