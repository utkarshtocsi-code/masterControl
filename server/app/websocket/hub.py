"""Real-time WebSocket hub for Device Agents and Admin Console clients."""

import asyncio
import json
import uuid
from typing import Any, Dict, Optional, Set
from fastapi import WebSocket


class ConnectionHub:
    def __init__(self) -> None:
        self._agent_sockets: Dict[int, WebSocket] = {}
        self._admin_sockets: Set[WebSocket] = set()
        self._remote_viewers: Dict[int, Dict[str, WebSocket]] = {}
        self._pending_commands: Dict[str, asyncio.Future[Dict[str, Any]]] = {}
        self._lock = asyncio.Lock()

    async def register_agent(self, device_id: int, ws: WebSocket) -> None:
        async with self._lock:
            old = self._agent_sockets.get(device_id)
            if old and old is not ws:
                try:
                    await old.close(code=4000, reason="Replaced by new connection")
                except Exception:
                    pass
            self._agent_sockets[device_id] = ws

    async def unregister_agent(self, device_id: int, ws: WebSocket) -> None:
        async with self._lock:
            if self._agent_sockets.get(device_id) is ws:
                self._agent_sockets.pop(device_id, None)

    def is_device_online(self, device_id: int) -> bool:
        return device_id in self._agent_sockets

    async def disconnect_device(self, device_id: int, reason: str = "Revoked") -> None:
        async with self._lock:
            ws = self._agent_sockets.pop(device_id, None)
        if ws:
            try:
                await ws.close(code=4001, reason=reason)
            except Exception:
                pass

    async def register_admin(self, ws: WebSocket) -> None:
        async with self._lock:
            self._admin_sockets.add(ws)

    async def unregister_admin(self, ws: WebSocket) -> None:
        async with self._lock:
            self._admin_sockets.discard(ws)

    async def broadcast_to_admins(self, event_type: str, data: Dict[str, Any]) -> None:
        message = json.dumps({"event": event_type, "data": data}, default=str)
        async with self._lock:
            sockets = list(self._admin_sockets)
        dead: list[WebSocket] = []
        for ws in sockets:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._admin_sockets.discard(ws)

    async def send_command(
        self,
        device_id: int,
        action: str,
        params: Optional[Dict[str, Any]] = None,
        timeout: float = 15.0,
    ) -> Dict[str, Any]:
        async with self._lock:
            ws = self._agent_sockets.get(device_id)
        if not ws:
            raise ConnectionError("Device is currently offline")

        request_id = str(uuid.uuid4())
        loop = asyncio.get_running_loop()
        future: asyncio.Future[Dict[str, Any]] = loop.create_future()
        self._pending_commands[request_id] = future

        payload = {
            "type": "command",
            "request_id": request_id,
            "action": action,
            "params": params or {},
        }
        try:
            await ws.send_text(json.dumps(payload))
            return await asyncio.wait_for(future, timeout=timeout)
        finally:
            self._pending_commands.pop(request_id, None)

    def resolve_command(self, request_id: str, result: Dict[str, Any]) -> None:
        future = self._pending_commands.get(request_id)
        if future and not future.done():
            future.set_result(result)

    async def send_to_agent(self, device_id: int, payload: Dict[str, Any]) -> bool:
        async with self._lock:
            ws = self._agent_sockets.get(device_id)
        if not ws:
            return False
        try:
            await ws.send_text(json.dumps(payload))
            return True
        except Exception:
            return False

    async def register_remote_viewer(self, device_id: int, session_uid: str, ws: WebSocket) -> None:
        async with self._lock:
            self._remote_viewers.setdefault(device_id, {})[session_uid] = ws

    async def unregister_remote_viewer(self, device_id: int, session_uid: str, ws: WebSocket) -> None:
        async with self._lock:
            viewers = self._remote_viewers.get(device_id)
            if viewers and viewers.get(session_uid) is ws:
                viewers.pop(session_uid, None)
                if not viewers:
                    self._remote_viewers.pop(device_id, None)

    def has_remote_viewers(self, device_id: int) -> bool:
        return bool(self._remote_viewers.get(device_id))

    async def forward_screen_frame(self, device_id: int, frame_data: Dict[str, Any]) -> None:
        async with self._lock:
            viewers = list(self._remote_viewers.get(device_id, {}).values())
        if not viewers:
            return
        msg = json.dumps({"type": "screen_frame", "data": frame_data})
        for ws in viewers:
            try:
                await ws.send_text(msg)
            except Exception:
                pass

    async def forward_screen_bytes(self, device_id: int, frame_bytes: bytes) -> None:
        async with self._lock:
            viewers = list(self._remote_viewers.get(device_id, {}).values())
        if not viewers:
            return
        for ws in viewers:
            try:
                await ws.send_bytes(frame_bytes)
            except Exception:
                pass


hub = ConnectionHub()
