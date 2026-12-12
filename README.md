# Lofi Snow Rally

A 3D arcade kart racer in the browser starring **Lofi the Yeti**, built for **CLAY Hackathon III**.
Drift through snowy forests, grab ice-crystal power-ups, race friends online, and sign in with Google to get your own
**Sui** wallet through zkLogin.

## Features

- **Three tracks**: Snow Trail (wide and easy), Bridge Circuit (a tight figure-of-eight with a bridge), Circuit C (3.3 km of hills).
- **Six karts** with real stats (top speed, acceleration, handling, drift, off-road) and a turntable kart selector.
- **Arcade driving**: drift to charge boosts (blue, gold, pink sparks), rocket starts, slipstreaming, ramps and air tricks,
  powder snow you sink into off the road, flagged packed-snow shortcuts.
- **Items** (carry up to 3): cocoa boost, homing snowball, triple snowball, ice patch, fake crystal, snow shield, blizzard.
  Item odds depend on how far behind you are.
- **Rivals with personality**: Blizz, Mochi and Tundra race, taunt and hold grudges.
- **Modes**: Race, Time Trial (with your best-lap ghost and gold/silver/bronze medals), and the three-race **Snow Cup**.
- **Unlockables**: karts and fur colours earned by winning races, medals and cups.
- **Online rooms**: up to 4 players join with a room code or invite link; empty grid spots are filled by rivals.
- **Sui zkLogin** (testnet): sign in with Google and get a Sui address with no seed phrase, via Shinami.
- Synthesised lofi soundtrack and sound effects (Web Audio, no audio files).

## On Sui and Walrus

- **Move package `lofi_rally`** (Sui testnet): `0xbe5bad508d0dc2a6130bc84cd1c25f8c6bd2e3e63c29fe4cd0345ab49454850f`
  - A global top-10 leaderboard per track in a shared `Rally` object (`0x6c8ed3d55fc1e6bbee8d89224ae4fb6b6255e07aeda5909b147ac3ee5d6c1792`).
  - **Cheat-resistant results**: the game server checks each lap's ghost replay (sample count matches the time, no teleporting,
    one full lap of distance, ends where it started), then signs an attestation. The contract only accepts results with a
    valid ed25519 signature from that key, for the transaction's sender, once (nonce), before it expires.
  - **Soulbound trophy NFTs** (Display V2): Gold medal, Track record and Snow Cup champion, minted straight to the player.
  - Source and unit tests in `move/` (`sui move test`).
- **Walrus**: every leaderboard lap's ghost replay is stored on Walrus; the leaderboard's 👻 Race button downloads it from a
  Walrus aggregator so you can race anyone on the board.
- **zkLogin + gasless**: players sign in with Google (zkLogin via Shinami) and Shinami Gas Station sponsors every
  transaction, so nobody needs SUI or a wallet extension.

## Run it locally

Needs Node 20 or newer. No packages to install.

```bash
node server/zklogin-server.mjs
# open http://localhost:8787/
```

The game runs without any keys. Google sign-in needs two values in a `.env` file (copy `.env.example`):

| Variable | Where it comes from |
| --- | --- |
| `SHINAMI_WALLET_KEY` | [Shinami](https://app.shinami.com) > Access Keys > new key for **Sui Testnet** with **Wallet Services**. Server only: never put it in the HTML. |
| `GOOGLE_CLIENT_ID` | Google Cloud Console > APIs & Services > Credentials > OAuth client ID (Web application). Add your site's URL with a trailing `/` (for example `http://localhost:8787/`) as an authorized redirect URI. |

## Deploy (Render)

1. In [Render](https://render.com): **New > Blueprint**, pick this repository. `render.yaml` sets up one free web service.
2. Enter `SHINAMI_WALLET_KEY` and `GOOGLE_CLIENT_ID` when Render asks.
3. Add the service URL (for example `https://lofi-snow-rally.onrender.com/`) as an authorized redirect URI of the Google OAuth client.

Free Render services sleep after 15 minutes without visitors; the first visit after that takes about a minute.

## How it works

- `lofi-snow-rally.html`: the whole game (Three.js r128, toon shading, physics, AI, UI, online client).
- `server/zklogin-server.mjs`: a dependency-free Node server that serves the game, runs online rooms over WebSocket
  (rooms, start time, relaying kart states and item events), and forwards exactly two zkLogin calls to Shinami
  (`shinami_zkw_getOrCreateZkLoginWallet`, `shinami_zkp_createZkLoginProof`) so the access key never reaches the browser.
- `blender/`: the headless Blender scripts that built the yeti, converted the karts and tracks, and slimmed the trees.
- `*-model.txt`: the 3D models as base64 GLB.

## Credits

- Karts: "Golf Kart | DAE IGP | MoustacheKart" by Félicien Lebegge, "Race Kart Pink Style" by Zackery S,
  "Modular Go-kart" by Jungle Jim, "Cartoonish Go-Kart" by CaptCaviness, "Go-Kart" by oliogam, "Sugar rush karts | Storybook" by Razy (Peppermint, Sprinkles, Strawberry, Fudge Bruiser, Mint Cake), all
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), modified.
- Bridge Circuit: "Lowpoly Racetrack" by FSkala, CC BY 4.0, modified.
- Trees: "Realistic fir trees pack (LODS, gameready)" by LOLIPOP, CC BY 4.0, modified.
- Circuit C: "Race Track - C .001 - 3.3km" by Kristo.V, [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)
  (non-commercial use only), modified.
- The Scooter kart ("Vespa-Kart" by Lux87) is under the Sketchfab Standard licence and is **not included** in this repository;
  the game hides it when the model file is absent.
- Lofi the Yeti is the hackathon host's character; the in-game yeti is an original 3D model built from its reference art.
