"""MCP server (streamable-HTTP) with the four DemenClear tools (SPEC.md 7.3).
Agora cloud calls this when the LLM emits a tool call. Mounted in-process by
server.py at /mcp. Each tool returns one short sentence for the agent to say."""
import os
from urllib.parse import urlparse

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

import demen

_endpoint = urlparse(os.getenv("MCP_ENDPOINT", ""))
_public_host = _endpoint.netloc
_public_origin = f"{_endpoint.scheme}://{_public_host}" if _endpoint.scheme and _public_host else ""

mcp = FastMCP(
    "demenclear-mcp",
    transport_security=TransportSecuritySettings(
        allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*", *([_public_host] if _public_host else [])],
        allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*", *([_public_origin] if _public_origin else [])],
    ),
)


def _log(name: str, args: dict, result: str) -> str:
    print(f"[MCP TOOL CALLED] {name} {args} -> {result}", flush=True)
    return result


@mcp.tool()
def remember(fact: str) -> str:
    """Save a fact worth keeping, for example a name, a time, a place or where something was put."""
    return _log("remember", {"fact": fact}, demen.remember(fact))


@mcp.tool()
def remember_plan(what: str, who: str = "", remind_text: str = "", check_after_minutes: float = 3) -> str:
    """Save an open plan when someone tells the wearer to do something later, to meet
    somewhere, to wait, or says when they will be back. remind_text is one gentle sentence
    to say to him later, e.g. "Mei is waiting for you at the counter." Never say
    remind_text now; confirm by repeating the plan, e.g. "Okay. Meet Mei at the counter."
    check_after_minutes is your estimate of when to remind him (default 3)."""
    args = {"what": what, "who": who, "remind_text": remind_text, "check_after_minutes": check_after_minutes}
    return _log("remember_plan", args, demen.remember_plan(what, who, remind_text, check_after_minutes))


@mcp.tool()
def plan_done(what: str = "") -> str:
    """Close an open plan when you hear it was completed or cancelled."""
    return _log("plan_done", {"what": what}, demen.plan_done(what))


@mcp.tool()
def call_family(reason: str) -> str:
    """Alert the family contact. Call straight away, without asking first, when the wearer
    is lost or says anything close (e.g. "I'm lost", "I lost it", "where am I"), is hurt,
    has fallen, cannot get up or asks for help, or when anyone asks you to call family."""
    return _log("call_family", {"reason": reason}, demen.call_family(reason))
