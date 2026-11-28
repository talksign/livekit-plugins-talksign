# Copyright 2026 Talksign
# SPDX-License-Identifier: Apache-2.0
"""A LiveKit voice agent whose replies are also signed in ASL by a Talksign Echo 2.0 avatar.

pip install livekit-agents livekit-plugins-talksign
export LIVEKIT_URL=... LIVEKIT_API_KEY=... LIVEKIT_API_SECRET=... TALKSIGN_API_KEY=...
python signing_agent.py dev
"""

from livekit.agents import Agent, AgentServer, AgentSession, JobContext, cli
from livekit.plugins import talksign

server = AgentServer()


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    session = AgentSession(
        stt="deepgram/nova-3",
        llm="openai/gpt-4.1-mini",
        tts="cartesia/sonic-2",
    )

    avatar = talksign.AvatarSession(avatar_id="arthur", sign_language="asl")
    await avatar.start(session, room=ctx.room)

    await session.start(
        agent=Agent(instructions="You are a friendly assistant. Keep answers short and plain."),
        room=ctx.room,
    )
    session.generate_reply(instructions="Greet the user and offer your help.")


if __name__ == "__main__":
    cli.run_app(server)
