from __future__ import annotations

import asyncio
import json
import time
import traceback
from typing import Any, Dict, List, Optional, Set

from fastapi import WebSocket

from .runtime import read_all_from_config
from .preventive_alarms import process_preventive_alarms

POLL_INTERVAL_MS = 500  # lo imposti da app.py

ws_clients: Set[WebSocket] = set()
ws_lock = asyncio.Lock()

latest_snapshot: Dict[str, Any] = {"ok": False, "timestamp_ms": 0, "values": {}, "plc_status": {}}
snapshot_lock = asyncio.Lock()

poller_task: Optional[asyncio.Task] = None


async def broadcast_json(payload: Dict[str, Any]) -> None:
    async with ws_lock:
        clients = list(ws_clients)

    if not clients:
        return

    msg = json.dumps(payload, ensure_ascii=False)

    async def safe_send(ws: WebSocket):
        try:
            # timeout 1 secondo per client
            await asyncio.wait_for(ws.send_text(msg), timeout=1.0)
        except Exception:
            return ws
        return None

    tasks = [safe_send(ws) for ws in clients]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    dead = [r for r in results if isinstance(r, WebSocket)]

    if dead:
        async with ws_lock:
            for ws in dead:
                ws_clients.discard(ws)


async def poller_loop() -> None:
    global latest_snapshot

    while True:
        try:
            snap = await asyncio.to_thread(read_all_from_config)
        except Exception as e:
            snap = {
                "ok": False,
                "timestamp_ms": int(time.time() * 1000),
                "error": str(e),
                "trace": traceback.format_exc(),
                "values": {},
                "plc_status": {},
            }

        # preventiva: aggiunge lista allarmi attivi (latching)
        try:
            prev = await asyncio.to_thread(process_preventive_alarms, snap)
            snap["preventive_alarms"] = prev
        except Exception:
            snap["preventive_alarms"] = {"active": []}

        async with snapshot_lock:
            latest_snapshot = snap

        await broadcast_json(snap)
        await asyncio.sleep(max(0.05, POLL_INTERVAL_MS / 1000.0))
