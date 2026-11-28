# -*- coding: utf-8 -*-
"""
Agora Agent & Token Service — MCP Recipe

HTTP APIs:
- GET  /get_config     -> Generate connection config
- POST /startAgent     -> Start agent with MCP tool calling
- POST /stopAgent      -> Stop agent
"""
import logging
import os
import random
import time
from typing import Any, Dict, Literal, Optional
from dotenv import load_dotenv

# Load environment variables from .env.local or .env
_base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(_base_dir, '.env.local'), override=True)
load_dotenv(os.path.join(_base_dir, '.env'), override=True)

from fastapi import APIRouter, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from agora_agent.agentkit.token import generate_convo_ai_token
from agent import Agent

logger = logging.getLogger("uvicorn.error")

# --- MCP mount (single-process): serve the FastMCP server in this same uvicorn ---
from contextlib import asynccontextmanager
import mcp_server  # exposes `mcp = FastMCP(...)`
import demen

# FastMCP serves the streamable-HTTP app at its default /mcp path; mounting the app
# at root lands the public endpoint at exactly /mcp (no trailing-slash redirect).
_mcp_asgi = mcp_server.mcp.streamable_http_app()


@asynccontextmanager
async def _lifespan(_app):
    # Starlette mount() does not auto-run a sub-app lifespan, so run the FastMCP
    # session manager here for the life of the server process.
    import asyncio
    loop_task = asyncio.create_task(demen.run_loop())
    async with mcp_server.mcp.session_manager.run():
        yield
    loop_task.cancel()


def _log_route_error(route: str, exc: Exception, **context) -> None:
    """Log route failures with safe request context and a traceback."""
    safe_context = {key: value for key, value in context.items() if value is not None}
    logger.exception(
        "Request failed route=%s context=%s error_type=%s error=%s",
        route,
        safe_context,
        type(exc).__name__,
        exc,
    )


def _to_http_error(exc: Exception) -> HTTPException:
    """Convert SDK exceptions to HTTP errors"""
    if isinstance(exc, ValueError):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, RuntimeError):
        return HTTPException(status_code=500, detail=str(exc))
    return HTTPException(status_code=500, detail=f"Internal error: {exc}")

try:
    agent = Agent()
except ValueError as e:
    logger.exception(
        "Failed to initialize Agent. Check environment variables: %s", e,
    )
    agent = None

if agent is not None:
    demen.say_hook = agent.say


# FastAPI application
app = FastAPI(
    title="Agora MCP Recipe Service",
    version="1.0.0",
    description="Agora Conversational AI with MCP tool calling",
    lifespan=_lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

router = APIRouter()


# Request models
class StartAgentRequest(BaseModel):
    """Request body for POST /startAgent"""
    channelName: str
    rtcUid: int
    userUid: int
    parameters: Optional[Dict[str, Any]] = None
    agentMode: Literal["pipeline", "realtime"] = "pipeline"


class StopAgentRequest(BaseModel):
    """Request body for POST /stopAgent"""
    agentId: str


# API endpoints
def _generate_channel_name() -> str:
    return f"mcp-{int(time.time())}-{random.randint(1000, 9999)}"


@router.get("/get_config")
async def get_config(
    channel: Optional[str] = Query(default=None),
    uid: Optional[int] = Query(default=None),
):
    """Generate connection configuration"""
    if agent is None:
        raise HTTPException(
            status_code=500,
            detail="Service not properly configured. Please check environment variables.",
        )

    try:
        user_uid = random.randint(1000, 9999999) if uid is None or uid <= 0 else uid
        agent_uid = str(random.randint(10000000, 99999999))
        channel_name = channel or _generate_channel_name()

        app_id = os.getenv("AGORA_APP_ID")
        app_certificate = os.getenv("AGORA_APP_CERTIFICATE")

        token = generate_convo_ai_token(
            app_id=app_id,
            app_certificate=app_certificate,
            channel_name=channel_name,
            uid=user_uid,
            token_expire=3600,
        )

        config_data = {
            "app_id": app_id,
            "token": token,
            "uid": str(user_uid),
            "channel_name": channel_name,
            "agent_uid": agent_uid,
        }

        return {
            "code": 0,
            "data": config_data,
            "msg": "success",
        }
    except Exception as e:
        _log_route_error("/get_config", e, channel=channel, uid=uid)
        raise _to_http_error(e)


@router.post("/startAgent")
async def start_agent(request: StartAgentRequest):
    """Start agent with MCP tool calling in a channel"""
    if agent is None:
        raise HTTPException(
            status_code=500,
            detail="Service not properly configured. Please check environment variables.",
        )

    try:
        output_audio_codec = None
        if request.parameters:
            output_audio_codec = request.parameters.get("output_audio_codec")

        result = await agent.start(
            channel_name=request.channelName,
            agent_uid=request.rtcUid,
            user_uid=request.userUid,
            output_audio_codec=output_audio_codec,
            agent_mode=request.agentMode,
        )
        return {"code": 0, "msg": "success", "data": result}
    except Exception as e:
        _log_route_error(
            "/startAgent",
            e,
            channelName=request.channelName,
            rtcUid=request.rtcUid,
            userUid=request.userUid,
        )
        raise _to_http_error(e)


@router.post("/stopAgent")
async def stop_agent(request: StopAgentRequest):
    """Stop agent by ID"""
    if agent is None:
        raise HTTPException(
            status_code=500,
            detail="Service not properly configured. Please check environment variables.",
        )

    try:
        await agent.stop(request.agentId)
        return {"code": 0, "msg": "success"}
    except Exception as e:
        _log_route_error("/stopAgent", e, agentId=request.agentId)
        raise _to_http_error(e)


# ---------- DemenClear routes (SPEC 7.1) ----------

VOICE_UID = int(os.getenv("VOICE_UID", "1001"))
DEVICE_CHANNEL = os.getenv("DEVICE_CHANNEL", "demenclear")
_device_agent: Dict[str, Any] = {"agent_id": None}


class ContactBody(BaseModel):
    name: str = ""
    relation: str = ""


class AckBody(BaseModel):
    action: str = "on_my_way"


class PlanDoneBody(BaseModel):
    id: Optional[int] = None
    what: str = ""


class DeviceEvent(BaseModel):
    device_id: str = "pendant-1"
    type: str = ""


@router.get("/api/family/state")
async def family_state():
    return demen.family_state()


@router.get("/api/family/contact")
async def get_contact():
    return demen.contact()


@router.post("/api/family/contact")
async def post_contact(body: ContactBody):
    return demen.set_contact(body.name.strip(), body.relation.strip())


@router.post("/api/family/ack")
async def family_ack(body: AckBody):
    return await demen.ack(body.action)


@router.post("/api/family/plan_done")
async def family_plan_done(body: PlanDoneBody):
    msg = demen.plan_done(body.what, plan_id=body.id, by="family")
    return {"msg": msg, **demen.family_state()}


class ReminderBody(BaseModel):
    text: str
    in_minutes: Optional[float] = None
    at: str = ""


@router.get("/api/family/report")
async def family_report():
    return demen.daily_report()


@router.get("/api/family/reminders")
async def family_reminders():
    return {"reminders": demen.reminders_view()}


@router.post("/api/family/reminder")
async def family_add_reminder(body: ReminderBody):
    try:
        item = demen.add_reminder(body.text, body.in_minutes, body.at)
    except (ValueError, TypeError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"reminder": item, "reminders": demen.reminders_view()}


@router.delete("/api/family/reminder/{reminder_id}")
async def family_delete_reminder(reminder_id: int):
    if not demen.delete_reminder(reminder_id):
        raise HTTPException(status_code=404, detail="No such pending reminder")
    return {"reminders": demen.reminders_view()}


@router.get("/api/device/state")
async def device_state():
    return demen.device_state()


@router.post("/api/device/event")
async def device_event(body: DeviceEvent):
    if body.type == "help_button":
        if demen.state["mode"] != "ALERT":
            demen.call_family("Help button pressed", source="button")
            await demen.say(f"I've told {demen.profile.get('contact_name', 'your family')}. Stay where you are.", "INTERRUPT")
    else:
        demen.log_event("device", f"Device event: {body.type}")
    return {"ok": True, "state": demen.device_state()}


async def _ensure_device_agent() -> Optional[str]:
    if agent is None:
        return None
    aid = _device_agent["agent_id"]
    if aid and aid in agent._sessions:
        return aid
    result = await agent.start(
        channel_name=DEVICE_CHANNEL,
        agent_uid=random.randint(10000000, 99999999),
        user_uid=VOICE_UID,
        string_uid=os.getenv("DEVICE_STRING_UID", "0") == "1",
        output_audio_codec=os.getenv("DEVICE_AUDIO_CODEC") or None,
    )
    _device_agent["agent_id"] = result["agent_id"]
    demen.log_event("agent", f"Agent started for the pendant in {DEVICE_CHANNEL}")
    return result["agent_id"]


@router.get("/api/device/config")
async def device_config(start: int = Query(default=1)):
    if agent is None:
        raise HTTPException(status_code=500, detail="Service not configured")
    token = generate_convo_ai_token(
        app_id=os.getenv("AGORA_APP_ID"),
        app_certificate=os.getenv("AGORA_APP_CERTIFICATE"),
        channel_name=DEVICE_CHANNEL,
        uid=VOICE_UID,
        token_expire=86400,
    )
    agent_id = None
    if start:
        try:
            agent_id = await _ensure_device_agent()
        except Exception as e:
            _log_route_error("/api/device/config", e)
    return {"app_id": os.getenv("AGORA_APP_ID"), "channel": DEVICE_CHANNEL, "uid": VOICE_UID,
            "token": token, "agent_id": agent_id,
            "whip_url": f"{WHIP_BASE}/pub/{DEVICE_CHANNEL}?stringuid={VOICE_UID}&duplex=true",
            "whip_token": _whip_token()}


WHIP_BASE = os.getenv("WHIP_BASE", "https://ap-webrtc-whip.ap.sd-rtn.com").rstrip("/")


def _whip_token() -> str:
    import base64, hashlib, hmac, json as _json
    def b64(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"version": "1.0", "appID": os.getenv("AGORA_APP_ID"), "streamID": DEVICE_CHANNEL,
               "exp": int(time.time()) + 3600, "action": "pub", "enableSubAuth": True}
    signing = b64(_json.dumps(header, separators=(",", ":")).encode()) + "." + \
        b64(_json.dumps(payload, separators=(",", ":")).encode())
    sig = hmac.new(os.getenv("AGORA_APP_CERTIFICATE", "").encode(), signing.encode(), hashlib.sha256).digest()
    return signing + "." + b64(sig)


@router.api_route("/api/debug/say", methods=["GET", "POST"])
async def debug_say(text: str = Query(default="This is a test. I can speak first."),
                    priority: str = Query(default="INTERRUPT")):
    ok = await demen.say(text, priority.upper())
    return {"ok": ok, "text": text, "agent_id": getattr(agent, "current_agent_id", None)}


@router.get("/api/debug/bot")
async def debug_bot():
    try:
        return {"bot": await agent.find_bot()}
    except Exception as e:
        return {"bot": None, "error": str(e)}


@router.post("/api/debug/reset")
async def debug_reset():
    demen.state.update({"mode": "NORMAL", "alert_reason": ""})
    for p in demen.open_plans():
        p["status"] = "cancelled"
    demen._save("plans.json", demen.plans)
    demen.set_screen("idle")
    return demen.family_state()


app.include_router(router)

# Mount the FastMCP streamable-HTTP server in-process (serves its own /mcp path).
# Agora cloud reaches it at <public-url>/mcp — same process, same port as the
# token endpoints. Mounted last, so the server's own routes match first.
app.mount("/", _mcp_asgi)


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)
