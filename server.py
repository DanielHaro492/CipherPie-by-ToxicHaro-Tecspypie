#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CipherPie - private end-to-end encrypted chat  (relay + blind feed store)
=========================================================================

A tiny relay: it rooms people by a code and passes messages between them, but it
NEVER sees what's inside. Every message is encrypted in the browser with a key
derived from a passphrase the server never receives, so the server only ever
relays scrambled bytes. It also relays WebRTC call-setup messages.

It additionally stores a shared "news feed" per room so posts persist even when
everyone is offline. Feed items are stored OPAQUE: each one is a blob the browser
already encrypted, so the server keeps ciphertext it cannot read.

Serves the web app (works on Windows, Android and iPhone in a browser, and
installs to the phone home screen) from the same port.

by ToxicHaro & Tecspypie.
"""

import hashlib
import json
import os
import time
from collections import defaultdict

from aiohttp import web, WSMsgType

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(HERE, "data"))
os.makedirs(DATA_DIR, exist_ok=True)

ROOMS = defaultdict(set)   # room code -> set of websockets
PEERS = {}                 # ws -> {"room","name"}
MAX_PER_ROOM = 12
MAX_FEED_ITEMS = 2000


# ----------------------------- relay -----------------------------
async def index(request):
    return web.FileResponse(os.path.join(STATIC, "index.html"))


def _names(room):
    return [PEERS[w]["name"] for w in ROOMS.get(room, ()) if w in PEERS]


async def _broadcast(room, payload, exclude=None):
    for ws in list(ROOMS.get(room, ())):
        if ws is exclude:
            continue
        try:
            await ws.send_json(payload)
        except Exception:
            pass


async def _leave(ws):
    info = PEERS.pop(ws, None)
    if not info:
        return
    room, name = info["room"], info["name"]
    ROOMS[room].discard(ws)
    if not ROOMS[room]:
        ROOMS.pop(room, None)
    else:
        await _broadcast(room, {"type": "presence", "event": "left", "name": name,
                                "count": len(ROOMS.get(room, ())), "users": _names(room)})


async def ws_handler(request):
    ws = web.WebSocketResponse(heartbeat=25, max_msg_size=24 * 1024 * 1024)
    await ws.prepare(request)
    try:
        async for msg in ws:
            if msg.type == WSMsgType.ERROR:
                break
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                data = json.loads(msg.data)
            except Exception:
                continue

            mtype = data.get("type")

            if mtype == "join":
                room = str(data.get("room", ""))[:64].strip()
                name = str(data.get("name", "friend"))[:40]
                if not room:
                    await ws.send_json({"type": "error", "error": "no room code"})
                    continue
                if len(ROOMS.get(room, ())) >= MAX_PER_ROOM:
                    await ws.send_json({"type": "error", "error": "room full"})
                    continue
                ROOMS[room].add(ws)
                PEERS[ws] = {"room": room, "name": name}
                await ws.send_json({"type": "joined", "count": len(ROOMS[room]), "users": _names(room)})
                await _broadcast(room, {"type": "presence", "event": "joined", "name": name,
                                        "count": len(ROOMS[room]), "users": _names(room)}, exclude=ws)
                continue

            if ws not in PEERS:
                continue

            room = PEERS[ws]["room"]
            # relay everything else blind to the other peers
            data["_t"] = int(time.time() * 1000)
            await _broadcast(room, data, exclude=ws)
    finally:
        await _leave(ws)
    return ws


# ----------------------------- feed (blind store) -----------------------------
def _feed_path(room):
    h = hashlib.sha256(room.encode("utf-8")).hexdigest()[:40]
    return os.path.join(DATA_DIR, "feed_" + h + ".jsonl")


async def feed_get(request):
    room = str(request.query.get("room", ""))[:64]
    if not room:
        return web.json_response({"items": []})
    path = _feed_path(room)
    items = []
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            items.append(json.loads(line))
                        except Exception:
                            pass
        except Exception:
            pass
    return web.json_response({"items": items[-MAX_FEED_ITEMS:]})


async def feed_post(request):
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "bad json"}, status=400)
    room = str(data.get("room", ""))[:64].strip()
    item = data.get("item")
    # item must be an opaque encrypted blob {iv, ct}
    if not room or not isinstance(item, dict) or "iv" not in item or "ct" not in item:
        return web.json_response({"ok": False, "error": "bad item"}, status=400)
    rec = {"iv": str(item["iv"])[:64], "ct": str(item["ct"])[:2_000_000],
           "_t": int(time.time() * 1000), "_id": os.urandom(8).hex()}
    try:
        with open(_feed_path(room), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    except Exception:
        return web.json_response({"ok": False, "error": "store failed"}, status=500)
    return web.json_response({"ok": True, "id": rec["_id"], "t": rec["_t"]})


async def health(request):
    return web.json_response({"ok": True, "rooms": len(ROOMS)})


def make_app():
    app = web.Application(client_max_size=26 * 1024 * 1024)
    app.router.add_get("/", index)
    app.router.add_get("/ws", ws_handler)
    app.router.add_get("/feed", feed_get)
    app.router.add_post("/feed", feed_post)
    app.router.add_get("/health", health)
    app.router.add_static("/", STATIC, show_index=False)
    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    web.run_app(make_app(), host="0.0.0.0", port=port)
