#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DaRkSiDeNeT - private end-to-end encrypted chat  (relay + blind feed store)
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

import asyncio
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
# Feed items persist in object storage (an S3 bucket) when configured, so they
# survive restarts and redeploys. The server stores only the opaque ciphertext
# the browser produced, so it stays blind. Falls back to local disk (used in
# development, or if the bucket env isn't set) so the app always runs.
S3_ENDPOINT = os.environ.get("S3_ENDPOINT", "")
S3_BUCKET = os.environ.get("S3_BUCKET", "")
S3_KEY = os.environ.get("S3_KEY", "")
S3_SECRET = os.environ.get("S3_SECRET", "")
S3_REGION = os.environ.get("S3_REGION", "auto")

_s3_client = None
_feed_locks = {}   # room -> asyncio.Lock (one server process, so this serialises writes)


def _s3():
    global _s3_client
    if not (S3_ENDPOINT and S3_BUCKET and S3_KEY and S3_SECRET):
        return None
    if _s3_client is None:
        import boto3
        from botocore.config import Config
        _s3_client = boto3.client(
            "s3", endpoint_url=S3_ENDPOINT,
            aws_access_key_id=S3_KEY, aws_secret_access_key=S3_SECRET,
            region_name=S3_REGION,
            config=Config(signature_version="s3v4",
                          s3={"addressing_style": "path"}),
        )
    return _s3_client


def _feed_lock(room):
    lk = _feed_locks.get(room)
    if lk is None:
        lk = asyncio.Lock()
        _feed_locks[room] = lk
    return lk


def _feed_key(room):
    h = hashlib.sha256(room.encode("utf-8")).hexdigest()[:40]
    return "feed/" + h + ".jsonl"


def _feed_path(room):
    h = hashlib.sha256(room.encode("utf-8")).hexdigest()[:40]
    return os.path.join(DATA_DIR, "feed_" + h + ".jsonl")


def _read_raw(room):
    """Return the room's feed file as text ('' if none). Blocking; run in executor."""
    cli = _s3()
    if cli is not None:
        try:
            obj = cli.get_object(Bucket=S3_BUCKET, Key=_feed_key(room))
            return obj["Body"].read().decode("utf-8")
        except Exception as e:
            if "NoSuchKey" in str(e) or "404" in str(e) or "Not Found" in str(e):
                return ""
            raise
    path = _feed_path(room)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return f.read()
    return ""


def _write_raw(room, text):
    """Replace the room's feed file with text. Blocking; run in executor."""
    cli = _s3()
    if cli is not None:
        cli.put_object(Bucket=S3_BUCKET, Key=_feed_key(room),
                       Body=text.encode("utf-8"),
                       ContentType="application/x-ndjson")
        return
    with open(_feed_path(room), "w", encoding="utf-8") as f:
        f.write(text)


def _parse(text):
    items = []
    for line in text.splitlines():
        line = line.strip()
        if line:
            try:
                items.append(json.loads(line))
            except Exception:
                pass
    return items


async def feed_get(request):
    room = str(request.query.get("room", ""))[:64]
    if not room:
        return web.json_response({"items": []})
    loop = asyncio.get_event_loop()
    try:
        text = await loop.run_in_executor(None, _read_raw, room)
    except Exception:
        return web.json_response({"items": []})
    items = _parse(text)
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
    loop = asyncio.get_event_loop()
    async with _feed_lock(room):
        try:
            text = await loop.run_in_executor(None, _read_raw, room)
            items = _parse(text)
            items.append(rec)
            items = items[-MAX_FEED_ITEMS:]
            out = "".join(json.dumps(x) + "\n" for x in items)
            await loop.run_in_executor(None, _write_raw, room, out)
        except Exception:
            return web.json_response({"ok": False, "error": "store failed"}, status=500)
    return web.json_response({"ok": True, "id": rec["_id"], "t": rec["_t"]})


_icon_png = None


def _render_icon():
    from io import BytesIO
    from PIL import Image, ImageDraw
    size = 180
    img = Image.new("RGBA", (size, size), (11, 16, 32, 255))
    d = ImageDraw.Draw(img)
    m = size * 0.16
    d.ellipse([m, m, size - m, size - m], outline=(124, 92, 255, 255), width=max(3, int(size * 0.035)))
    bw, bh = size * 0.34, size * 0.26
    bx, by = (size - bw) / 2, size * 0.46
    sw = max(3, int(size * 0.05))
    aw = bw * 0.56
    ax, ay = (size - aw) / 2, by - aw * 0.55
    d.arc([ax, ay, ax + aw, ay + aw], start=180, end=360, fill=(54, 209, 220, 255), width=sw)
    d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=int(size * 0.06), fill=(54, 209, 220, 255))
    k = size * 0.045
    cx, cy = size / 2, by + bh * 0.42
    d.ellipse([cx - k, cy - k, cx + k, cy + k], fill=(11, 16, 32, 255))
    d.rectangle([cx - k * 0.4, cy, cx + k * 0.4, cy + k * 2.2], fill=(11, 16, 32, 255))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


async def apple_icon(request):
    """Generate the iPhone home-screen icon as a valid PNG (iOS ignores SVG icons)."""
    global _icon_png
    if _icon_png is None:
        try:
            _icon_png = _render_icon()
        except Exception:
            raise web.HTTPNotFound()
    return web.Response(body=_icon_png, content_type="image/png",
                        headers={"Cache-Control": "public, max-age=86400"})


async def health(request):
    return web.json_response({"ok": True, "rooms": len(ROOMS)})


def make_app():
    app = web.Application(client_max_size=26 * 1024 * 1024)
    app.router.add_get("/", index)
    app.router.add_get("/ws", ws_handler)
    app.router.add_get("/feed", feed_get)
    app.router.add_post("/feed", feed_post)
    app.router.add_get("/apple-touch-icon.png", apple_icon)
    app.router.add_get("/health", health)
    app.router.add_static("/", STATIC, show_index=False)
    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    web.run_app(make_app(), host="0.0.0.0", port=port)
