"""Talksign AvatarSession with a real AgentSession, a fake room and a fake Talksign API."""

from __future__ import annotations

import asyncio

import numpy as np
import pytest

from livekit import rtc
from livekit.agents import Agent, AgentSession
from livekit.agents.voice.io import TextOutput
from livekit.plugins import talksign

from .conftest import BASE, KEY, H, W, color_of
from .fakes import FakeAudioOutput, FakeRoom, aiter_frames, tone


class RecordingTextOutput(TextOutput):
    """Stands in for RoomIO's transcription output."""

    def __init__(self) -> None:
        super().__init__(label="Recorder", next_in_chain=None)
        self.text: list[str] = []

    async def capture_text(self, text: str) -> None:
        self.text.append(text)

    def flush(self) -> None:
        self.text.append("<flush>")


@pytest.fixture
def captured(monkeypatch):
    frames: list[tuple[float, rtc.VideoFrame]] = []
    original = rtc.VideoSource.capture_frame

    def capture(self, frame, **kw):
        frames.append((asyncio.get_running_loop().time(), frame))
        return original(self, frame, **kw)

    monkeypatch.setattr(rtc.VideoSource, "capture_frame", capture)
    return frames


def colors(frames, since=0.0):
    out = []
    for t, f in frames:
        if t < since:
            continue
        assert (f.width, f.height, f.type) == (W, H, rtc.VideoBufferType.RGB24)
        out.append(color_of(np.frombuffer(bytes(f.data), dtype=np.uint8).reshape(H, W, 3)))
    return out


def runs(cs):
    return [c for i, c in enumerate(cs) if i == 0 or cs[i - 1] != c]


async def setup(**kw):
    session = AgentSession()
    speaker = FakeAudioOutput()
    session.output.audio = speaker
    room = FakeRoom()
    avatar = talksign.AvatarSession(
        avatar_id="arthur",
        sign_language="asl",
        api_key=KEY,
        base_url=BASE,
        width=W,
        height=H,
        source_options={"crossfade_ms": 0},
        **kw,
    )
    # before session.start and before the room connects, as in LiveKit's avatar examples
    await avatar.start(session, room=room)
    assert session.output.transcription is None  # must not turn RoomIO's text output off
    await session.start(Agent(instructions="test"))
    room.connect()
    recorder = RecordingTextOutput()
    session.output.transcription = (
        recorder  # what RoomIO does on start: the plugin must stay in front
    )
    return session, speaker, room, avatar, recorder


async def test_signs_reply_and_publishes_video(fake_api, captured):
    session, speaker, room, avatar, recorder = await setup()
    try:
        await asyncio.sleep(0.2)
        audio = tone(0.6)
        handle = session.say("Red blue. Green", audio=aiter_frames(audio))
        await handle
        await asyncio.sleep(1.4)
    finally:
        await avatar.aclose()
        await session.aclose()

    # video track published by the agent's own participant
    assert avatar.avatar_identity == "agent-1"
    [pub] = room.local_participant.published
    assert (
        isinstance(pub.track, rtc.LocalVideoTrack)
        and pub.options.source == rtc.TrackSource.SOURCE_CAMERA
    )
    assert room.local_participant.unpublished == ["TR_0"]  # unpublished on close

    # reply text reached Echo in order, and the transcription chain still got it unchanged
    assert fake_api.texts == ["Red blue.", "Green"]
    assert "".join(t for t in recorder.text if t != "<flush>") == "Red blue. Green"

    # audio untouched: the speaker got exactly the frames the agent produced
    assert len(speaker.frames) == len(audio)
    assert all(bytes(a.data) == bytes(b.data) for a, b in zip(speaker.frames, audio, strict=True))

    cs = colors(captured)
    assert len(cs) >= 30
    seq = [c for c in runs(cs) if c in ("red", "blue", "green", "black")]
    assert seq.index("red") < seq.index("blue") < seq.index("green")
    assert seq[-1] == "black"


async def test_interruption_stops_signing(fake_api, captured):
    session, speaker, room, avatar, recorder = await setup()
    loop = asyncio.get_running_loop()
    try:
        long = " ".join(["red", "blue"] * 10) + "."
        handle = session.say(long, audio=aiter_frames(tone(5.0)))
        await asyncio.sleep(0.8)
        assert avatar.is_signing
        t_int = loop.time()
        session.interrupt()
        await handle
        assert handle.interrupted
        await asyncio.sleep(0.6)
        assert not avatar.is_signing
    finally:
        await avatar.aclose()
        await session.aclose()
    before = colors(captured)
    after = colors(captured, since=t_int + 0.2)
    assert "red" in before and "blue" in before
    assert after and after[-5:] == ["black"] * 5
    assert after.count("red") + after.count("blue") == 0


async def test_clean_shutdown_restores_session(fake_api, captured):
    session, speaker, room, avatar, recorder = await setup()
    session.say("blue.", audio=aiter_frames(tone(0.2)))
    await asyncio.sleep(0.5)
    await avatar.aclose()
    await avatar.aclose()  # idempotent
    assert session.output.transcription is recorder  # our wrapper removed
    assert room.local_participant.unpublished == ["TR_0"]
    assert avatar._source is None and avatar._video_task is None
    assert avatar._client._http.is_closed  # owned client closed
    n = len(captured)
    await asyncio.sleep(0.2)
    assert len(captured) == n  # no more frames
    session.output.transcription = RecordingTextOutput()  # no re-wrap after close
    assert isinstance(session.output.transcription, RecordingTextOutput)
    await session.aclose()


def test_missing_key_raises():
    with pytest.raises(talksign.TalksignException):
        talksign.AvatarSession()


async def test_avatar_visible_almost_at_once_before_any_reply(fake_api, captured):
    """The idle lookup + download start in AvatarSession.start(): the avatar shows within ~0.3 s."""
    session, speaker, room, avatar, recorder = await setup()
    try:
        await asyncio.sleep(0.8)
    finally:
        await avatar.aclose()
        await session.aclose()
    cs = colors(captured)
    assert fake_api.avatar_gets == 1 and fake_api.texts == []
    assert "black" in cs and cs.index("black") <= 9, cs[
        :12
    ]  # <= 0.3 s of plain background at 30 FPS


async def test_start_before_room_connects(fake_api, captured):
    """avatar.start() runs before the room is connected: no error, video starts once connected."""
    session = AgentSession()
    session.output.audio = FakeAudioOutput()
    room = FakeRoom()
    avatar = talksign.AvatarSession(api_key=KEY, base_url=BASE, width=W, height=H)
    try:
        await avatar.start(session, room=room)  # would raise if it read room.local_participant
        await asyncio.sleep(0.2)
        assert room._local.published == []  # nothing published before the room connects
        room.connect()
        await asyncio.sleep(0.2)
        assert len(room.local_participant.published) == 1
        assert avatar.avatar_identity == "agent-1"
    finally:
        await avatar.aclose()
        await session.aclose()


async def test_keeps_roomio_transcription_on(fake_api, captured):
    """Started before the session, the avatar leaves transcription unset so AgentSession.start
    keeps RoomIO's text output; it then wraps RoomIO's output when that appears."""
    session = AgentSession()
    session.output.audio = FakeAudioOutput()
    room = FakeRoom()
    avatar = talksign.AvatarSession(api_key=KEY, base_url=BASE, width=W, height=H)
    try:
        await avatar.start(session, room=room)
        assert session.output.transcription is None
        roomio = RecordingTextOutput()
        session.output.transcription = roomio  # RoomIO.start, inside AgentSession.start
        wrapper = session.output.transcription
        assert type(wrapper).__name__ == "_SigningTextOutput" and wrapper.next_in_chain is roomio
    finally:
        await avatar.aclose()
        await session.aclose()


async def test_attaches_when_session_has_no_transcription(fake_api, captured):
    """No RoomIO text output at all (e.g. text_output=False): the avatar still gets the text."""
    session = AgentSession()
    session.output.audio = FakeAudioOutput()
    room = FakeRoom()
    avatar = talksign.AvatarSession(api_key=KEY, base_url=BASE, width=W, height=H)
    try:
        await avatar.start(session, room=room)
        await session.start(Agent(instructions="test"))
        wrapper = session.output.transcription
        assert type(wrapper).__name__ == "_SigningTextOutput" and wrapper.next_in_chain is None
    finally:
        await avatar.aclose()
        await session.aclose()


async def test_greeting_before_start_with_no_transcription(fake_api, captured):
    """text_output=False + a greeting from on_enter: the first speech_created can come before the
    session reports started; the avatar must attach then, not miss the greeting."""
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    session = AgentSession()
    session.output.audio = FakeAudioOutput()
    room = FakeRoom()
    avatar = talksign.AvatarSession(api_key=KEY, base_url=BASE, width=W, height=H)
    try:
        await avatar.start(session, room=room)
        assert session.output.transcription is None
        avatar._on_speech_created(SimpleNamespace(speech_handle=MagicMock()))
        wrapper = session.output.transcription
        assert type(wrapper).__name__ == "_SigningTextOutput" and wrapper.next_in_chain is None
    finally:
        await avatar.aclose()
        await session.aclose()
