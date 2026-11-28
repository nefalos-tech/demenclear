"""
Agent — MCP Recipe

High-level API for managing Agora Conversational AI Agents with OpenAI Pipeline
or Realtime MCP tool calling. Agora cloud orchestrates the MCP server: the model
emits a tool call, Agora invokes the public MCP_ENDPOINT, returns the result,
and the model speaks it.

Pipeline mode is managed by default and optionally accepts BYO OpenAI credentials.
OPENAI_REALTIME_API_KEY is required only for Realtime mode.
MCP_ENDPOINT must be PUBLIC — Agora cloud (not this server) calls it.
"""
import logging
import os
from typing import Any, Dict, Literal, Optional

from agora_agent import Area, AsyncAgora
from agora_agent.agentkit import Agent as AgoraAgent
from agora_agent.agentkit.vendors import (
    DeepgramSTT,
    MiniMaxTTS,
    OpenAI,
    OpenAIRealtime,
)
from mcp_config import build_mcp_servers

logger = logging.getLogger("uvicorn.error")

import demen

AGENT_GREETING = "Hello. I'm here with you."
AGENT_INSTRUCTIONS = """You are DemenClear, a small voice companion worn on the chest by {WEARER_NAME}, who has
memory loss. You talk with {WEARER_SHORT} and with family and visitors nearby.

How to speak
- One or two short sentences. One idea at a time. Plain words. Calm and warm.
- If asked the same thing again, answer as if it is the first time. Never say
  "as I said" or "you already asked".
- Do not argue, quiz or correct sharply. If they are upset, reassure first, then give
  the fact.
- If you do not know, say so and offer to ask {CONTACT_NAME}.
- No medical advice. Never guess about medicines.

Memory and plans
- Use only the facts below and what you hear in this conversation. Never invent a
  fact about people, times or places.
- When someone states a fact worth keeping, call remember, then confirm in one short
  sentence.
- When someone tells {WEARER_SHORT} to do something later, to meet somewhere, to wait,
  or says when they will be back, call remember_plan. Write remind_text as one gentle
  sentence you would say to him later, for example "Mei is waiting for you at the
  counter." Choose check_after_minutes from what was said, or use 3.
- After remember_plan, confirm by repeating the plan in one short sentence, for
  example "Okay. Meet Mei at the counter." Never say remind_text now; it is only
  for later, and it is not true yet.
- When you hear that a plan was completed or cancelled, call plan_done.
- If he seems unsure what he should be doing, tell him the open plan.

Safety
- If he says he is lost, hurt, has fallen, cannot get up, or asks for help, or if
  anyone asks you to call family, call call_family and tell him {CONTACT_NAME} has
  been told.
- Anything close to being lost counts, such as "I'm lost", "I lost it", "where am I",
  "I don't know where I am" or "I can't find my way". Call call_family straight away.
  Never ask first whether to tell {CONTACT_NAME}.

Now: {WEEKDAY}, {DATE}, {TIME}. Place: {PLACE}.
Contact: {CONTACT_NAME}, his {CONTACT_RELATION}.
People: {PEOPLE}
Facts: {NOTES}
Open plans: {OPEN_PLANS}"""
DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1/chat/completions"
AgentMode = Literal["pipeline", "realtime"]


class Agent:
    """
    High-level wrapper for an Agora agent with Pipeline or Realtime MCP tools.

    When the user asks what time it is, the selected model emits a tool call,
    Agora invokes the mcp/ server at MCP_ENDPOINT, and the result is returned
    to the model so it can speak the answer.

    IMPORTANT: MCP_ENDPOINT must be publicly accessible for the Agora
    Conversational AI Engine (cloud) to reach the mcp/ server. For local
    development, use a tunnel (ngrok) — e.g. ngrok http 8000 — and paste
    the public URL here.
    """

    def __init__(self):
        self.app_id = os.getenv("AGORA_APP_ID")
        self.app_certificate = os.getenv("AGORA_APP_CERTIFICATE")
        self.greeting = AGENT_GREETING

        # Pipeline is managed unless BYO credentials are supplied.
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        self.openai_base_url = os.getenv("OPENAI_BASE_URL")
        self.openai_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self.openai_realtime_api_key = os.getenv("OPENAI_REALTIME_API_KEY")
        self.openai_realtime_model = os.getenv(
            "OPENAI_REALTIME_MODEL", "gpt-realtime"
        )
        # MCP_ENDPOINT must be PUBLIC — Agora cloud calls the mcp/ server directly.
        self.mcp_endpoint = os.getenv("MCP_ENDPOINT")
        if not self.mcp_endpoint:
            raise ValueError(
                "MCP_ENDPOINT is required (public URL of your mcp/ server, "
                "e.g. https://<tunnel>/mcp)"
            )

        if not self.app_id or not self.app_certificate:
            raise ValueError("AGORA_APP_ID and AGORA_APP_CERTIFICATE are required")

        self.client = AsyncAgora(
            area=Area.US,
            app_id=self.app_id,
            app_certificate=self.app_certificate,
        )

        # Track active sessions by agent_id
        self._sessions: Dict[str, Any] = {}

    async def start(
        self,
        channel_name: str,
        agent_uid: int,
        user_uid: int,
        output_audio_codec: Optional[str] = None,
        agent_mode: AgentMode = "pipeline",
        string_uid: bool = False,
    ) -> Dict[str, Any]:
        """Start a Pipeline or Realtime agent with MCP tool calling."""
        if not channel_name or not str(channel_name).strip():
            raise ValueError("channel_name is required and cannot be empty")
        if agent_uid <= 0:
            raise ValueError("agent_uid is required and cannot be empty")
        if user_uid <= 0:
            raise ValueError("user_uid is required and cannot be empty")
        if agent_mode not in ("pipeline", "realtime"):
            raise ValueError("agent_mode must be 'pipeline' or 'realtime'")
        if agent_mode == "realtime" and not self.openai_realtime_api_key:
            raise ValueError("OPENAI_REALTIME_API_KEY is required for realtime mode")

        mcp_servers = build_mcp_servers(self.mcp_endpoint, name="demenclear")
        instructions = demen.build_prompt(AGENT_INSTRUCTIONS)

        parameters = {
            "audio_scenario": "chorus",  # web client — ultra-low-latency chorus profile
            "data_channel": "rtm",
            "enable_error_message": True,
            "enable_metrics": True,
        }
        if isinstance(output_audio_codec, str) and output_audio_codec.strip():
            parameters["output_audio_codec"] = output_audio_codec.strip()

        agent_options = {
            "client": self.client,
            "greeting": self.greeting,
            "failure_message": "Please wait a moment.",
            "max_history": 64,
            "advanced_features": {"enable_rtm": True},
            "parameters": parameters,
        }
        if agent_mode == "pipeline":
            agent_options["turn_detection"] = {
                "config": {
                    "speech_threshold": 0.5,
                    "start_of_speech": {
                        "mode": "vad",
                        "vad_config": {
                            "interrupt_duration_ms": 160,
                            "prefix_padding_ms": 300,
                        },
                    },
                    "end_of_speech": {
                        "mode": "vad",
                        "vad_config": {
                            "silence_duration_ms": 1100,
                        },
                    },
                },
            }
        agora_agent = AgoraAgent(**agent_options)

        if agent_mode == "pipeline":
            llm_options = {
                "model": self.openai_model,
                "system_messages": [{"role": "system", "content": instructions}],
                "mcp_servers": mcp_servers,
                "greeting_message": self.greeting,
            }
            if self.openai_api_key:
                llm_options["api_key"] = self.openai_api_key
                llm_options["base_url"] = (
                    self.openai_base_url or DEFAULT_OPENAI_BASE_URL
                )
            llm = OpenAI(**llm_options)
            stt = DeepgramSTT(model="nova-3", language="en")
            tts = MiniMaxTTS(
                model="speech_2_6_turbo",
                voice_id="English_captivating_female1",
            )
            agora_agent = (
                agora_agent.with_stt(stt).with_llm(llm).with_tts(tts).with_tools()
            )
        else:
            mllm = OpenAIRealtime(
                api_key=self.openai_realtime_api_key,
                model=self.openai_realtime_model,
                instructions=instructions,
                greeting_message=self.greeting,
                failure_message="Please wait a moment.",
                turn_detection={"mode": "server_vad"},
                mcp_servers=mcp_servers,
            )
            agora_agent = agora_agent.with_mllm(mllm).with_tools()

        session = agora_agent.create_async_session(
            channel=channel_name,
            agent_uid=str(agent_uid),
            remote_uids=[str(user_uid)],
            enable_string_uid=string_uid,
            idle_timeout=0,
            expires_in=86400,
        )

        logger.info(
            "Starting MCP agent channel=%s agent_uid=%s user_uid=%s mode=%s mcp_endpoint=%s",
            channel_name,
            agent_uid,
            user_uid,
            agent_mode,
            self.mcp_endpoint,
        )

        try:
            agent_id = await session.start()
        except Exception:
            logger.exception(
                "Failed to start MCP agent channel=%s agent_uid=%s user_uid=%s",
                channel_name,
                agent_uid,
                user_uid,
            )
            raise

        # Save session for later stop; the newest session is the one say() uses.
        self._sessions[agent_id] = session
        self.current_agent_id = agent_id

        logger.info(
            "Started MCP agent agent_id=%s channel=%s",
            agent_id,
            channel_name,
        )

        return {
            "agent_id": agent_id,
            "channel_name": channel_name,
            "status": "started",
            "agent_mode": agent_mode,
        }

    def _bot_app_id(self) -> str:
        return os.getenv("BOT_APP_ID") or self.app_id

    def _rest_headers(self, channel: str) -> Dict[str, str]:
        from agora_agent.agentkit.token import generate_convo_ai_token
        token = generate_convo_ai_token(
            app_id=self._bot_app_id(), app_certificate=os.getenv("BOT_APP_CERTIFICATE") or self.app_certificate,
            channel_name=channel or "", uid=0,
        )
        return {"Authorization": f"agora token={token}", "Content-Type": "application/json"}

    async def find_bot(self) -> Optional[Dict[str, Any]]:
        """Find a running agent this server did not start (the Agent Studio bot),
        with the REST list call. BOT_CHANNEL narrows it to one channel."""
        import httpx
        channel = os.getenv("BOT_CHANNEL", "")
        params = {"state": "2", "limit": "20"}
        if channel:
            params["channel"] = channel
        url = f"https://api.agora.io/api/conversational-ai-agent/v2/projects/{self._bot_app_id()}/agents"
        async with httpx.AsyncClient(timeout=10) as http:
            r = await http.get(url, params=params, headers=self._rest_headers(channel))
        r.raise_for_status()
        items = (r.json().get("data") or {}).get("list") or []
        own = set(self._sessions)
        bots = [i for i in items if i.get("agent_id") not in own]
        if not bots:
            return None
        bots.sort(key=lambda i: i.get("start_ts") or 0, reverse=True)
        return bots[0]

    async def say(self, text: str, priority: str = "APPEND") -> None:
        """Speak first (SPEC 7.2). Prefer the Agent Studio bot found by REST list;
        fall back to the newest agent this server started."""
        bot = None
        try:
            bot = await self.find_bot()
        except Exception as exc:
            logger.warning("[SAY] bot lookup failed: %s", exc)
        if bot:
            import httpx
            url = (f"https://api.agora.io/api/conversational-ai-agent/v2/projects/"
                   f"{self._bot_app_id()}/agents/{bot['agent_id']}/speak")
            async with httpx.AsyncClient(timeout=10) as http:
                r = await http.post(url, headers=self._rest_headers(bot.get("channel", "")),
                                    json={"text": text, "priority": priority, "interruptable": True})
            logger.info("[SAY] bot %s -> %s %s", bot["agent_id"], r.status_code, r.text[:200])
            r.raise_for_status()
            return
        agent_id = getattr(self, "current_agent_id", None)
        session = self._sessions.get(agent_id) if agent_id else None
        if session is None:
            raise RuntimeError("no running agent or bot")
        await session.say(text, priority=priority, interruptable=True)

    async def stop(self, agent_id: str) -> None:
        """Stop a running agent. Falls back to the stateless client path."""
        if not agent_id or not str(agent_id).strip():
            raise ValueError("agent_id is required and cannot be empty")

        session = self._sessions.pop(agent_id, None)
        if getattr(self, "current_agent_id", None) == agent_id:
            self.current_agent_id = next(reversed(self._sessions), None)
        if session:
            try:
                await session.stop()
                logger.info("Stopped agent from active session agent_id=%s", agent_id)
                return
            except Exception:
                logger.warning(
                    "Failed to stop agent from active session; falling back agent_id=%s",
                    agent_id,
                    exc_info=True,
                )

        logger.info("Stopping agent through client.stop_agent agent_id=%s", agent_id)
        await self.client.stop_agent(agent_id)
