# livekit-plugins-talksign

## 0.1.1 (unreleased)

- Requires `talksign[video]>=0.2.1`. The idle lookup and idle-clip download start at `AvatarSession.start()`
  (before the room handshake), and the idle clip's first frame is shown while the rest downloads: in offline
  tests the avatar appears after ~8 frames (~0.27 s) instead of ~86 frames (~2.9 s) of plain background.
  `source_options={"poster": ...}` (image bytes, RGB array or URL) shows the avatar from the very first frame.

## 0.1.0 (unreleased)

- Requires `talksign>=0.2.0`: the avatar's idle loop is fetched at start (one free call).
- First release: `talksign.AvatarSession` publishes an Echo 2.0 signing video track that signs the agent's
  replies (taken from the transcription output), keeps audio untouched and stops on interruption.
  Targets livekit-agents 1.9.
