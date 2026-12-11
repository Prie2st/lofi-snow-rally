#[test_only]
module lofi_rally::rally_tests;

use lofi_rally::rally::{Self, Rally, AdminCap, Trophy};
use sui::clock;
use sui::test_scenario as ts;

const ADMIN: address = @0xAD;
const PLAYER: address = @0xA11CE;
// produced by server/attest.mjs with seed 0x11..11 for: lap, PLAYER, snow, 25400 ms, red, Oreva, blobABC, gold, nonce "n1", expires 5000
const PK: vector<u8> = x"d04ab232742bb4ab3a1368bd4615e4e6d0224ab71a016baf8520a332c9778737";
const SIG: vector<u8> = x"495874ccc99a91f69255a464c5567e1c2ce54573807782e43b404ef8a98624c27b295a97aba10d0d8327418e637e203cdf6bdd0fba5971628f643e05ce82490b";

fun setup(): ts::Scenario {
    let mut sc = ts::begin(ADMIN);
    rally::init_for_testing(sc.ctx());
    sc.next_tx(ADMIN);
    let cap = sc.take_from_sender<AdminCap>();
    let mut r = sc.take_shared<Rally>();
    rally::set_signer(&cap, &mut r, PK);
    ts::return_shared(r);
    sc.return_to_sender(cap);
    sc
}

fun submit(sc: &mut ts::Scenario, sender: address, lap_ms: u64) {
    sc.next_tx(sender);
    let mut r = sc.take_shared<Rally>();
    let clk = clock::create_for_testing(sc.ctx());
    rally::submit_lap(&mut r, b"snow".to_string(), lap_ms, b"red".to_string(), b"Oreva".to_string(), b"blobABC".to_string(), 1,
        b"n1", 5000, SIG, &clk, sc.ctx());
    clk.destroy_for_testing();
    ts::return_shared(r);
}

#[test]
fun valid_lap_records_and_awards_two_trophies() {
    let mut sc = setup();
    submit(&mut sc, PLAYER, 25400);
    sc.next_tx(PLAYER);
    let r = sc.take_shared<Rally>();
    assert!(rally::best_lap(&r, b"snow".to_string()) == 25400);
    assert!(rally::laps_recorded(&r) == 1);
    assert!(rally::trophies_awarded(&r) == 2);   // gold medal + track record
    ts::return_shared(r);
    assert!(ts::ids_for_sender<Trophy>(&sc).length() == 2);
    sc.end();
}

#[test, expected_failure(abort_code = lofi_rally::rally::EBadSignature)]
fun tampered_lap_time_is_rejected() {
    let mut sc = setup();
    submit(&mut sc, PLAYER, 20000);   // signature was for 25400
    sc.end();
}

#[test, expected_failure(abort_code = lofi_rally::rally::EAlreadyUsed)]
fun replayed_result_is_rejected() {
    let mut sc = setup();
    submit(&mut sc, PLAYER, 25400);
    submit(&mut sc, PLAYER, 25400);
    sc.end();
}

#[test, expected_failure(abort_code = lofi_rally::rally::EBadSignature)]
fun someone_else_cannot_submit_my_result() {
    let mut sc = setup();
    submit(&mut sc, @0xBAD, 25400);
    sc.end();
}
