#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CipherPie - private end-to-end encrypted chat  (relay server)
=============================================================

A tiny relay: it rooms people by a code and passes messages between them, but it
NEVER sees what's inside. Every message is encrypted in the browser with a key
derived from a passphrase the server never receives, so the server only ever
relays scrambled bytes. It also relays WebRTC call-setup messages so two people
can start a video call.

Serves the web app (works on Windows, Android and iPhone in a browser, and
installs to the phone home screen) from the same port.

by ToxicHaro & Tecspypie.
"""

import json
import os
import time
from collections import defaultdict

from aiohttp import web, WSMsgType

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")

# room code -> set of websockets currently in it
ROOMS = defaultdict(set)
# ws -> (room, name)
PEERS = {}
MAX_PER_ROOM = 6          # a private chat is 2, but allow a small group


async def index(request):
    return web.FileResponse(os.path.join(STATIC, "index.html"))


def _peer_count(room):
    return len(ROOMS.get(room, ()))


async def _broadcast(room, payload, exclude=None):
    """Send a server message (JSON) to everyone in the room except `exclude`."""
    dead = []
    for ws in list(ROOMS.get(room, ())):
        if ws is exclude:
            continue
        try:
            await ws.send_json(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        await _leave(ws)


async def _leave(ws):
    info = PEERS.pop(ws, None)
    if not info:
        return
    room, name = info
    ROOMS[room].discard(ws)
    if not ROOMS[room]:
        ROOMS.pop(room, None)
    else:
        await _broadcast(room, {"type": "presence", "count": _peer_count(room),
                                "event": "left", "name": name})


async def ws_handler(request):
    ws = web.WebSocketResponse(heartbeat=25, max_msg_size=24 * 1024 * 1024)
    await ws.prepare(request)
    joined_room = None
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

            # ---- join a room (first message) ----
            if mtype == "join":
                room = str(data.get("room", ""))[:64].strip()
                name = str(data.get("name", "friend"))[:40]
                if not room:
                    await ws.send_json({"type": "error", "error": "no room code"})
                    continue
                if _peer_count(room) >= MAX_PER_ROOM:
                    await ws.send_json({"type": "error", "error": "room full"})
                    continue
                joined_room = room
                ROOMS[room].add(ws)
                PEERS[ws] = (room, name)
                await ws.send_json({"type": "joined", "count": _peer_count(room)})
                await _broadcast(room, {"type": "presence", "count": _peer_count(room),
                                        "event": "joined", "name": name}, exclude=ws)
                continue

            if ws not in PEERS:
                continue  # must join first

            room, _ = PEERS[ws]

            # ---- relay everything else, blind, to the other peers ----
            # Covers encrypted chat messages AND WebRTC call signalling.
            # The server does not and cannot read encrypted payloads.
            data["_t"] = int(time.time() * 1000)
            await _broadcast(room, data, exclude=ws)
    finally:
        await _leave(ws)
    return ws


async def health(request):
    return web.json_response({"ok": True, "rooms": len(ROOMS)})


def make_app():
    app = web.Application()
    app.router.add_get("/", index)
    app.router.add_get("/ws", ws_handler)
    app.router.add_get("/health", health)
    app.router.add_static("/", STATIC, show_index=False)
    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    web.run_app(make_app(), host="0.0.0.0", port=port)
