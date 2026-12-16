# DaRkSiDeNeT 🥧🔒

Private, **end-to-end encrypted** chat and video calling for you and a friend.
No accounts, no phone numbers, no servers that can read your messages.

**Live:** https://cipherpie.ample.run

*by ToxicHaro & Tecspypie*

---

## What it does

- **Encrypted text chat** — messages are encrypted in your browser with AES-256-GCM,
  using a key derived from a shared passphrase (200,000-round PBKDF2). The server
  only ever relays scrambled text and never holds the key.
- **Video & voice calls** — peer-to-peer over WebRTC, always encrypted end-to-end
  (DTLS-SRTP). Call setup is itself encrypted with the same shared key.
- **Password protected** — you and your friend agree one room name and one secret
  passphrase. Without both, nobody can join or read anything.
- **Installs on any device** — it's a PWA, so it adds to the home screen on
  Windows, Android and iPhone from the browser (no app store needed).

## How to use

1. Both people open the site.
2. Agree **one room name** and **one passphrase** out loud or in person.
3. Each enter your name + the same room + the same passphrase → **Enter private chat**.
4. Use the 🎥 / 📞 buttons in the header to start a video or voice call.

> Share the room name and passphrase in person or by voice — never type them
> anywhere else. The passphrase is the key.

## How it works

```
Browser A  ⇄  relay server (blind)  ⇄  Browser B
   │            only sees ciphertext          │
   └──────── WebRTC media, P2P + encrypted ────┘
```

- `server.py` — a small [aiohttp](https://docs.aiohttp.org) relay. It rooms people
  by code and forwards messages between them without ever decrypting them. It also
  relays WebRTC call-setup messages and serves the web app.
- `static/` — the web app: encryption, chat UI, and calling all run in the browser.

## Run it yourself

```bash
pip install -r requirements.txt
python server.py          # serves on http://localhost:8080
```

For calls between two different home networks you need a TURN relay. The app ships
with Google STUN + the free public OpenRelay TURN servers; for maximum reliability
drop in a free [Metered](https://www.metered.ca/tools/openrelay/) API key in the
`ICE` list in `static/index.html`.

## Security notes

- The server is **blind**: it relays ciphertext and WebRTC signalling, and holds no key.
- Encryption uses the browser's built-in Web Crypto API — no home-rolled crypto.
- This is a two-friends tool. It uses a shared passphrase rather than the full
  Signal-style ratchet, so there's no forward secrecy yet — a planned upgrade.

## Licence

MIT — see [LICENSE](LICENSE).
