"""TikTok Live Co-Host Engine: TikTokLive integration, Priority Queue, Co-Host Brain, and sw-TZ-RehemaNeural TTS."""

import asyncio
import base64
import io
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

from fastapi import WebSocket

from app.core.config import get_settings

settings = get_settings()

EMOTION_TAGS = ("happy", "laugh", "curious", "surprised", "warm")

PRIORITY_HOST_MIC = 1
PRIORITY_VIEWER = 2
PRIORITY_FOLLOWER = 3


@dataclass(order=True)
class QueuedEvent:
    priority: int
    seq: int
    kind: str = field(compare=False)  # "host_mic" | "comment" | "gift" | "follow"
    username: str = field(compare=False)
    text: str = field(compare=False)
    meta: Dict[str, Any] = field(default_factory=dict, compare=False)


def parse_emotion_tag(raw_text: str) -> tuple[str, str]:
    """Extract leading [emotion] tag and return (emotion, clean_spoken_text)."""
    m = re.match(r"^\s*\[(happy|laugh|curious|surprised|warm)\]\s*(.*)$", raw_text, flags=re.IGNORECASE | re.DOTALL)
    if m:
        return m.group(1).lower(), m.group(2).strip()
    return "warm", raw_text.strip()


async def synthesize_rehema_tts_base64(text: str) -> Optional[str]:
    """Synthesize Tanzanian female speech using edge-tts sw-TZ-RehemaNeural."""
    try:
        import edge_tts

        communicate = edge_tts.Communicate(text, "sw-TZ-RehemaNeural")
        buf = io.BytesIO()
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                buf.write(chunk["data"])
        data = buf.getvalue()
        if data:
            return base64.b64encode(data).decode("ascii")
    except Exception:
        return None
    return None


async def generate_tanzanian_cohost_reply(
    kind: str,
    username: str,
    text: str,
    followers_batch: Optional[List[str]] = None,
) -> str:
    """
    Generate a lively, charismatic Tanzanian Kiswahili co-host response prefixed
    with an emotion tag: [happy], [laugh], [curious], [surprised], or [warm].
    """
    if kind == "follow" and followers_batch:
        if len(followers_batch) == 1:
            return (
                f"[warm] Oya @{followers_batch[0]}, karibu sana kwenye familia yetu ya live! "
                "Asante kwa ku-follow, jisikie nyumbani kabisa!"
            )
        names = ", ".join(f"@{u}" for u in followers_batch[:-1]) + f" na @{followers_batch[-1]}"
        return (
            f"[happy] Karibuni sana {names} kwenye live yetu! "
            "Asanteni sana kwa ku-follow, leo tuna vibe kubwa hapa!"
        )

    if kind == "gift":
        return (
            f"[surprised] Eeh bwana @{username}, asante sana kwa gift ya {text}! "
            "Umefanya live yetu iwake moto kabisa!"
        )

    lowered = text.lower()
    if kind == "comment":
        if any(w in lowered for w in ["haha", "😂", "🤣", "lol", "cheka", "utani"]):
            return (
                f"[laugh] Hahaha @{username}, umenichekesha sana! "
                "Unajua kwenye live ya leo hatuna stress kabisa, endelea kuleta vibe!"
            )
        if "?" in text or any(w in lowered for w in ["vipi", "nini", "lini", "wapi", "kwanini", "je"]):
            return (
                f"[curious] Swali zuri sana @{username}! "
                f"Kuhusu ulivyouliza, hapa tunaongea live kwa Kiswahili chetu cha kawaida—wewe unaonaje upande wako?"
            )
        return (
            f"[happy] Asante sana @{username} kwa comment yako! "
            "Nimeiona hapo kwenye chat, endelea kushiriki nasi!"
        )

    # Host microphone speech (free-flowing two-way co-host conversation)
    if any(w in lowered for w in ["cheka", "haha", "utani", "funny", "joke"]):
        return "[laugh] Hahaha kweli kabisa! Hapo umeniacha hoi, wasikilizaji wetu nao wanafurahia vibe hii!"
    if "?" in text or any(w in lowered for w in ["unadhani", "unasemaje", "unaonaje", "what do you think"]):
        return (
            "[curious] Hapo umeuliza point nzito sana! "
            "Kwa maoni yangu, tukienda kwa style hii ya mazungumzo ya moja kwa moja, watu wata-enjoy sana. Wewe unapendekeza tuanzie wapi?"
        )
    if any(w in lowered for w in ["habari", "mambo", "karibu", "salama", "hello", "hi"]):
        return (
            "[happy] Poa sana co-host! Mimi nipo tayari kabisa kwa show ya leo. "
            "Tuwasalimu watazamaji wetu na tuanze mazungumzo!"
        )
    if any(w in lowered for w in ["wow", "amazing", "ajabu", "hatari", "kubwa"]):
        return "[surprised] Serious?! Hiyo ni habari kubwa sana—tuwape wasikilizaji undani wake sasa hivi!"

    return (
        "[warm] Nimekusikia vizuri sana! Hiyo point yako ina uzito, "
        "na nina uhakika chat yetu nayo ina maoni. Tuendelee!"
    )


class TikTokCohostManager:
    """Manages TikTokLive connection, priority queue, follower batching, and WS broadcasts."""

    def __init__(self) -> None:
        self.queue: asyncio.PriorityQueue[QueuedEvent] = asyncio.PriorityQueue()
        self._seq = 0
        self._follower_buffer: List[str] = []
        self._follower_flush_task: Optional[asyncio.Task] = None
        self._worker_task: Optional[asyncio.Task] = None
        self._tiktok_task: Optional[asyncio.Task] = None
        self._tiktok_client: Any = None

        self.stream_clients: Set[WebSocket] = set()
        self.admin_clients: Set[WebSocket] = set()

        self.connected_username: Optional[str] = None
        self.tiktok_status: str = "disconnected"
        self.is_muted: bool = False
        self.is_speaking: bool = False
        self.character_style: str = "pop_culture"
        self.recent_logs: List[Dict[str, Any]] = []
        self.pending_items: List[Dict[str, Any]] = []
        self._speak_done_event = asyncio.Event()
        self._speak_done_event.set()

    def ensure_worker(self) -> None:
        if self._worker_task is None or self._worker_task.done():
            self._worker_task = asyncio.create_task(self._process_queue())

    async def broadcast(self, payload: Dict[str, Any]) -> None:
        dead_stream = []
        for ws in list(self.stream_clients):
            try:
                await ws.send_json(payload)
            except Exception:
                dead_stream.append(ws)
        for ws in dead_stream:
            self.stream_clients.discard(ws)

        dead_admin = []
        for ws in list(self.admin_clients):
            try:
                await ws.send_json(payload)
            except Exception:
                dead_admin.append(ws)
        for ws in dead_admin:
            self.admin_clients.discard(ws)

    def _snapshot_state(self) -> Dict[str, Any]:
        return {
            "type": "state_snapshot",
            "tiktok_username": self.connected_username,
            "tiktok_status": self.tiktok_status,
            "is_muted": self.is_muted,
            "is_speaking": self.is_speaking,
            "character_style": self.character_style,
            "queue_size": self.queue.qsize(),
            "follower_buffer": list(self._follower_buffer),
            "recent_logs": self.recent_logs[-20:],
        }

    async def enqueue_event(
        self,
        kind: str,
        username: str,
        text: str = "",
        meta: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.ensure_worker()

        if kind == "follow":
            clean_u = username.lstrip("@")
            if clean_u not in self._follower_buffer:
                self._follower_buffer.append(clean_u)
            if self._follower_flush_task is None or self._follower_flush_task.done():
                self._follower_flush_task = asyncio.create_task(self._flush_followers_after_delay())
            await self.broadcast(self._snapshot_state())
            return

        priority = PRIORITY_HOST_MIC if kind == "host_mic" else PRIORITY_VIEWER
        self._seq += 1
        ev = QueuedEvent(
            priority=priority,
            seq=self._seq,
            kind=kind,
            username=username.lstrip("@"),
            text=text,
            meta=meta or {},
        )
        await self.queue.put(ev)
        await self.broadcast(self._snapshot_state())

    async def _flush_followers_after_delay(self) -> None:
        """Batch multiple new followers joining within 1.2s into one warm shoutout."""
        await asyncio.sleep(1.2)
        if not self._follower_buffer:
            return
        batch = list(self._follower_buffer)
        self._follower_buffer.clear()
        self._seq += 1
        ev = QueuedEvent(
            priority=PRIORITY_FOLLOWER,
            seq=self._seq,
            kind="follow",
            username=batch[0],
            text="",
            meta={"followers_batch": batch},
        )
        await self.queue.put(ev)
        await self.broadcast(self._snapshot_state())

    async def _process_queue(self) -> None:
        while True:
            ev = await self.queue.get()
            try:
                if self.is_muted:
                    await self.broadcast(self._snapshot_state())
                    continue

                raw_reply = await generate_tanzanian_cohost_reply(
                    kind=ev.kind,
                    username=ev.username,
                    text=ev.text,
                    followers_batch=ev.meta.get("followers_batch"),
                )
                emotion, spoken_text = parse_emotion_tag(raw_reply)
                audio_b64 = await synthesize_rehema_tts_base64(spoken_text)

                self.is_speaking = True
                self._speak_done_event.clear()

                entry = {
                    "id": f"ev-{int(time.time() * 1000)}-{ev.seq}",
                    "kind": ev.kind,
                    "priority": ev.priority,
                    "username": ev.username,
                    "input_text": ev.text or ", ".join(ev.meta.get("followers_batch", [])),
                    "emotion": emotion,
                    "reply_tagged": raw_reply,
                    "spoken_text": spoken_text,
                    "voice": "sw-TZ-RehemaNeural",
                }
                self.recent_logs.append(entry)
                if len(self.recent_logs) > 50:
                    self.recent_logs = self.recent_logs[-50:]

                await self.broadcast(
                    {
                        "type": "cohost_speak",
                        **entry,
                        "audio_base64": audio_b64,
                    }
                )
                await self.broadcast(self._snapshot_state())

                # Wait for /stream client to finish playback (or fallback timeout) so she never talks over herself
                est_sec = max(2.2, min(10.0, len(spoken_text.split()) * 0.42))
                try:
                    await asyncio.wait_for(self._speak_done_event.wait(), timeout=est_sec)
                except asyncio.TimeoutError:
                    pass
                self.is_speaking = False
                await self.broadcast(self._snapshot_state())
            finally:
                self.queue.task_done()

    def mark_speaking_done(self) -> None:
        self.is_speaking = False
        self._speak_done_event.set()

    async def connect_tiktok(self, username: str) -> Dict[str, Any]:
        clean_user = username.strip().lstrip("@")
        if not clean_user:
            return {"status": "error", "detail": "Username is required"}

        await self.disconnect_tiktok()
        self.connected_username = clean_user
        self.tiktok_status = "connecting"
        await self.broadcast(self._snapshot_state())

        async def _run_client() -> None:
            try:
                from TikTokLive import TikTokLiveClient
                from TikTokLive.events import CommentEvent, ConnectEvent, FollowEvent, GiftEvent

                client = TikTokLiveClient(unique_id=clean_user)
                self._tiktok_client = client

                @client.on(ConnectEvent)
                async def on_connect(_ev: ConnectEvent) -> None:
                    self.tiktok_status = "connected"
                    await self.broadcast(self._snapshot_state())

                @client.on(CommentEvent)
                async def on_comment(ev: CommentEvent) -> None:
                    await self.enqueue_event(
                        "comment",
                        ev.user.unique_id or ev.user.nickname or "viewer",
                        ev.comment,
                    )

                @client.on(FollowEvent)
                async def on_follow(ev: FollowEvent) -> None:
                    await self.enqueue_event(
                        "follow",
                        ev.user.unique_id or ev.user.nickname or "follower",
                    )

                @client.on(GiftEvent)
                async def on_gift(ev: GiftEvent) -> None:
                    gift_name = getattr(ev.gift, "name", "Gift")
                    await self.enqueue_event(
                        "gift",
                        ev.user.unique_id or ev.user.nickname or "supporter",
                        str(gift_name),
                    )

                await client.connect()
            except Exception as exc:
                self.tiktok_status = f"offline_or_unavailable ({type(exc).__name__})"
                await self.broadcast(self._snapshot_state())

        self._tiktok_task = asyncio.create_task(_run_client())
        return {"status": self.tiktok_status, "username": clean_user}

    async def disconnect_tiktok(self) -> None:
        if self._tiktok_client is not None:
            try:
                await self._tiktok_client.disconnect()
            except Exception:
                pass
            self._tiktok_client = None
        if self._tiktok_task is not None and not self._tiktok_task.done():
            self._tiktok_task.cancel()
        self.tiktok_status = "disconnected"
        await self.broadcast(self._snapshot_state())


cohost_manager = TikTokCohostManager()
