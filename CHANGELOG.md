# livekit-plugins-talksign

## 0.1.3

- Fix: with room transcripts off (`RoomOptions(text_output=False)`), a greeting started from
  `on_enter` before the session finished starting was not signed. The avatar now also attaches on
  the first `speech_created`. Checked against a local LiveKit server.

## 0.1.2

- Fix: `AvatarSession.start()` before the room is connected (LiveKit's documented order) no longer
  raises "cannot access local participant before connecting". The agent's identity comes from the
  job token, and the video track is published once the room connects.
- Fix: starting the avatar before `AgentSession.start()` no longer turns off RoomIO's transcription
  output. The avatar now waits for RoomIO's output and wraps it, so room participants keep getting
  agent transcripts; with no transcription output at all it attaches on its own after start.
- Tests use a room that, like the real one, raises before connecting; checked end to end against a
  local LiveKit server (avatar before connect, video + transcripts received, interruption).

## 0.1.1

- Requires `talksign[video]>=0.2.1`. The idle lookup and idle-clip download start at `AvatarSession.start()`
  (before the room handshake), and the idle clip's first frame is shown while the rest downloads: in offline
  tests the avatar appears after ~8 frames (~0.27 s) instead of ~86 frames (~2.9 s) of plain background.
  `source_options={"poster": ...}` (image bytes, RGB array or URL) shows the avatar from the very first frame.

## 0.1.0

- Requires `talksign>=0.2.0`: the avatar's idle loop is fetched at start (one free call).
- First release: `talksign.AvatarSession` publishes an Echo 2.0 signing video track that signs the agent's
  replies (taken from the transcription output), keeps audio untouched and stops on interruption.
  Targets livekit-agents 1.9.
