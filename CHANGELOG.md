# livekit-plugins-talksign

## 0.1.0 (unreleased)

- Requires `talksign>=0.2.0`: the avatar's idle loop is fetched at start (one free call), so the avatar
  shows from the first frame instead of a blank background.
- First release: `talksign.AvatarSession` publishes an Echo 2.0 signing video track that signs the agent's
  replies (taken from the transcription output), keeps audio untouched and stops on interruption.
  Targets livekit-agents 1.9.
