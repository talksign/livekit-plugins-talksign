"""Offline stand-ins for the LiveKit room and the speaker (the AgentSession is real)."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

from livekit import rtc
from livekit.agents.voice.io import AudioOutput, AudioOutputCapabilities


@dataclass
class FakePublication:
    sid: str
    track: rtc.LocalVideoTrack
    options: rtc.TrackPublishOptions


@dataclass
class FakeLocalParticipant:
    identity: str = "agent-1"
    published: list[FakePublication] = field(default_factory=list)
    unpublished: list[str] = field(default_factory=list)

    async def publish_track(self, track, options):
        pub = FakePublication(f"TR_{len(self.published)}", track, options)
        self.published.append(pub)
        return pub

    async def unpublish_track(self, sid: str) -> None:
        self.unpublished.append(sid)


class FakeRoom(rtc.EventEmitter):
    """Looks like an ``rtc.Room`` to the plugin; never touches a server.

    Like the real room, ``local_participant`` raises until the room is connected."""

    def __init__(self) -> None:
        super().__init__()
        self.name = "test-room"
        self._local = FakeLocalParticipant()
        self.connected = False

    @property
    def local_participant(self) -> FakeLocalParticipant:
        if not self.connected:
            raise Exception("cannot access local participant before connecting")
        return self._local

    def isconnected(self) -> bool:
        return self.connected

    def connect(self) -> None:
        """What AgentSession.start does in a job: the room connects."""
        self.connected = True
        self.emit("connection_state_changed", rtc.ConnectionState.CONN_CONNECTED)


class FakeAudioOutput(AudioOutput):
    """Plays captured audio in real time (just waits), like a speaker would."""

    def __init__(self) -> None:
        super().__init__(
            label="FakeSpeaker",
            capabilities=AudioOutputCapabilities(pause=False),
            sample_rate=24000,
        )
        self.frames: list[rtc.AudioFrame] = []
        self._pushed = 0.0
        self._started: float | None = None
        self._task: asyncio.Task[None] | None = None

    async def capture_frame(self, frame: rtc.AudioFrame) -> None:
        await super().capture_frame(frame)
        if self._started is None:
            self._started = time.monotonic()
            self.on_playback_started(created_at=time.time())
        self.frames.append(frame)
        self._pushed += frame.duration

    def flush(self) -> None:
        super().flush()
        if self._started is None:
            return
        remaining = max(0.0, self._pushed - (time.monotonic() - self._started))
        pushed = self._pushed
        self._reset()

        async def _play() -> None:
            await asyncio.sleep(remaining)
            self.on_playback_finished(playback_position=pushed, interrupted=False)

        self._task = asyncio.ensure_future(_play())

    def clear_buffer(self) -> None:
        if self._task is not None and not self._task.done():
            self._task.cancel()
            self.on_playback_finished(playback_position=0.0, interrupted=True)
        elif self._started is not None:
            self._reset()
            self.on_playback_finished(playback_position=0.0, interrupted=True)
        self._task = None

    def _reset(self) -> None:
        self._started = None
        self._pushed = 0.0


def tone(seconds: float, *, rate: int = 24000, value: int = 1000) -> list[rtc.AudioFrame]:
    """10 ms frames of a constant signal."""
    n = rate // 100
    data = value.to_bytes(2, "little", signed=True) * n
    return [rtc.AudioFrame(data, rate, 1, n) for _ in range(int(seconds * 100))]


async def aiter_frames(frames):
    for f in frames:
        yield f
