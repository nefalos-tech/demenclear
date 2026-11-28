"""DemenClear state: profile, notes, open plans, alerts, timeline, device screen.

Kept in memory and mirrored to server/data/*.json. No database, no auth.
SPEC.md sections 6.2, 6.4, 7.1, 12.
"""
import asyncio
import datetime
import json
import logging
import os
from typing import Any, Awaitable, Callable, Dict, List, Optional

logger = logging.getLogger("uvicorn.error")

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
os.makedirs(DATA_DIR, exist_ok=True)

DEMO_FAST = os.getenv("DEMO_FAST", "0") == "1"
FIRST_DELAY_FAST_S = 30          # 6.4: with DEMO_FAST reminders come due after 30 s
REPEAT_S = 30 if DEMO_FAST else 120  # remind again after 2 minutes
MAX_REMINDERS = 3
LOOP_S = 2 if DEMO_FAST else 5
REMINDER_SCREEN_S = 20
ON_THE_WAY_SCREEN_S = 60

DEFAULT_PROFILE = {
    "wearer_name": "Mr Lim",
    "wearer_short": "Grandpa",
    "place": "the hospital",
    "contact_name": "Mei",
    "contact_relation": "granddaughter",
}
DEFAULT_PEOPLE = [{"name": "Mei", "relation": "granddaughter", "notes": ""}]

# Set by server.py: async fn(text, priority) that makes the live agent speak.
say_hook: Optional[Callable[[str, str], Awaitable[None]]] = None


def _path(name: str) -> str:
    return os.path.join(DATA_DIR, name)


def _load(name: str, default: Any) -> Any:
    try:
        with open(_path(name)) as f:
            return json.load(f)
    except Exception:
        _save(name, default)
        return json.loads(json.dumps(default))


def _save(name: str, value: Any) -> None:
    with open(_path(name), "w") as f:
        json.dump(value, f, indent=2)


def _now() -> datetime.datetime:
    return datetime.datetime.now()


profile: Dict[str, Any] = _load("profile.json", DEFAULT_PROFILE)
people: List[Dict[str, Any]] = _load("people.json", DEFAULT_PEOPLE)
notes: List[Dict[str, Any]] = _load("notes.json", [])
plans: List[Dict[str, Any]] = _load("plans.json", [])
reminders: List[Dict[str, Any]] = _load("reminders.json", [])
timeline: List[Dict[str, Any]] = []
try:
    with open(_path("timeline.jsonl")) as f:
        timeline = [json.loads(line) for line in f if line.strip()][-200:]
except FileNotFoundError:
    pass

state: Dict[str, Any] = {"mode": "NORMAL", "alert_reason": "", "alert_ts": None}
device: Dict[str, Any] = {"screen": "idle", "buzz_seq": 0, "screen_until": None, "title": "", "subtitle": ""}


# ---------- timeline ----------

def log_event(type_: str, text: str) -> None:
    entry = {"ts": _now().isoformat(timespec="seconds"), "type": type_, "text": text}
    timeline.append(entry)
    del timeline[:-200]
    with open(_path("timeline.jsonl"), "a") as f:
        f.write(json.dumps(entry) + "\n")
    logger.info("[TIMELINE] %s: %s", type_, text)


def buzz() -> None:
    device["buzz_seq"] += 1


def set_screen(screen: str, title: str = "", subtitle: str = "", seconds: Optional[int] = None) -> None:
    device["screen"] = screen
    device["title"] = title
    device["subtitle"] = subtitle
    device["screen_until"] = (_now() + datetime.timedelta(seconds=seconds)) if seconds else None


async def say(text: str, priority: str = "APPEND") -> bool:
    text = text.encode("utf-8")[:512].decode("utf-8", "ignore")
    if say_hook is None:
        logger.warning("[SAY] no agent running, dropped: %s", text)
        return False
    try:
        await say_hook(text, priority)
        logger.info("[SAY %s] %s", priority, text)
        return True
    except Exception as exc:
        logger.warning("[SAY] failed: %s (%s)", text, exc)
        return False


# ---------- memory ----------

def remember(fact: str, source: str = "voice") -> str:
    notes.append({"ts": _now().isoformat(timespec="seconds"), "source": source, "text": fact})
    _save("notes.json", notes)
    log_event("note", f"Remembered: {fact}")
    return f"Okay, I'll remember that {fact}."


def open_plans() -> List[Dict[str, Any]]:
    return [p for p in plans if p["status"] in ("open", "forgotten")]


def remember_plan(what: str, who: str, remind_text: str, check_after_minutes: float = 3) -> str:
    try:
        minutes = float(check_after_minutes or 3)
    except (TypeError, ValueError):
        minutes = 3.0
    delay_s = FIRST_DELAY_FAST_S if DEMO_FAST else max(30, int(minutes * 60))
    plan = {
        "id": max([p["id"] for p in plans] or [0]) + 1,
        "what": what,
        "who": who,
        "remind_text": remind_text or what,
        "created": _now().isoformat(timespec="seconds"),
        "due": (_now() + datetime.timedelta(seconds=delay_s)).isoformat(timespec="seconds"),
        "reminders_sent": 0,
        "status": "open",
    }
    plans.append(plan)
    _save("plans.json", plans)
    log_event("plan", f"New plan: {what}")
    return f"Saved. Now say only: Okay. {what}."


def _match_plan(what: str) -> Optional[Dict[str, Any]]:
    candidates = open_plans()
    if not candidates:
        return None
    w = (what or "").lower().strip()
    if w:
        for p in reversed(candidates):
            if w in p["what"].lower() or p["what"].lower() in w:
                return p
        words = {x for x in w.split() if len(x) > 2}
        best = max(candidates, key=lambda p: len(words & set(p["what"].lower().split())))
        if words & set(best["what"].lower().split()):
            return best
    return candidates[-1]


def plan_done(what: str = "", plan_id: Optional[int] = None, by: str = "voice") -> str:
    plan = None
    if plan_id is not None:
        plan = next((p for p in open_plans() if p["id"] == int(plan_id)), None)
    if plan is None:
        plan = _match_plan(what)
    if plan is None:
        return "There is no open plan right now."
    plan["status"] = "done"
    plan["closed"] = _now().isoformat(timespec="seconds")
    _save("plans.json", plans)
    log_event("plan_done", f"Plan done ({by}): {plan['what']}")
    if device["screen"] == "reminder":
        set_screen("idle")
    return f"Good. {plan['what']} is done."


# ---------- alerts (6.2) ----------

def call_family(reason: str, source: str = "voice") -> str:
    name = profile.get("contact_name", "family")
    state["mode"] = "ALERT"
    state["alert_reason"] = reason or "Asked for help"
    state["alert_ts"] = _now().isoformat(timespec="seconds")
    set_screen("calling", f"Calling {name}", "Help is coming")
    buzz()
    log_event("alert", f"Alert ({source}): {state['alert_reason']}")
    return f"I've told {name}. Stay where you are."


async def ack(action: str) -> Dict[str, Any]:
    name = profile.get("contact_name", "Family")
    action = (action or "").lower().replace(" ", "_").replace("-", "_")
    was_alert = state["mode"] == "ALERT"
    state["mode"] = "NORMAL"
    state["alert_reason"] = ""
    if action in ("false_alarm", "false"):
        set_screen("idle")
        log_event("ack", f"{name}: false alarm")
    else:
        set_screen("on_the_way", f"{name} is on her way", "Please stay here", ON_THE_WAY_SCREEN_S)
        buzz()
        log_event("ack", f"{name} is on her way")
        await say(f"{name} is on her way.", "INTERRUPT")
    return family_state()


# ---------- plan loop (6.4) ----------

async def _tick() -> None:
    now = _now()
    if device["screen_until"] and now >= device["screen_until"] and state["mode"] == "NORMAL":
        set_screen("idle")
    if state["mode"] != "NORMAL":
        return
    await _tick_reminders(now)
    changed = False
    for p in open_plans():
        if p["status"] != "open":
            continue
        if now < datetime.datetime.fromisoformat(p["due"]):
            continue
        if p["reminders_sent"] < MAX_REMINDERS:
            p["reminders_sent"] += 1
            p["due"] = (now + datetime.timedelta(seconds=REPEAT_S)).isoformat(timespec="seconds")
            set_screen("reminder", p["remind_text"], p["what"], REMINDER_SCREEN_S)
            buzz()
            log_event("reminder", f"Reminded him ({p['reminders_sent']}/{MAX_REMINDERS}): {p['remind_text']}")
            await say(p["remind_text"], "APPEND")
        else:
            p["status"] = "forgotten"
            log_event("nudge", f"He may have forgotten: {p['what']}")
        changed = True
    if changed:
        _save("plans.json", plans)


# ---------- timed reminders set by family (F15, 6.3) ----------

def pending_reminders() -> List[Dict[str, Any]]:
    return sorted([r for r in reminders if not r.get("done")], key=lambda r: r["at"])


def add_reminder(text: str, in_minutes: Optional[float] = None, at: str = "") -> Dict[str, Any]:
    text = (text or "").strip()
    if not text:
        raise ValueError("text is required")
    now = _now()
    if in_minutes is not None and str(in_minutes) != "":
        due = now + datetime.timedelta(minutes=max(0.0, float(in_minutes)))
    elif at:
        hh, mm = [int(x) for x in at.strip().split(":")[:2]]
        due = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if due <= now:
            due += datetime.timedelta(days=1)
    else:
        raise ValueError("give in_minutes or at (HH:MM)")
    item = {
        "id": max([r["id"] for r in reminders] or [0]) + 1,
        "at": due.isoformat(timespec="seconds"),
        "text": text,
        "done": False,
    }
    reminders.append(item)
    _save("reminders.json", reminders)
    log_event("reminder_set", f"Reminder set for {due.strftime('%H:%M')}: {text}")
    return item


def delete_reminder(reminder_id: int) -> bool:
    for r in reminders:
        if r["id"] == int(reminder_id) and not r.get("done"):
            reminders.remove(r)
            _save("reminders.json", reminders)
            log_event("reminder_deleted", f"Reminder removed: {r['text']}")
            return True
    return False


def reminders_view() -> List[Dict[str, Any]]:
    return [{"id": r["id"], "text": r["text"], "at": r["at"], "time": _hhmm(r["at"])} for r in pending_reminders()]


async def _tick_reminders(now: datetime.datetime) -> None:
    for r in pending_reminders():
        if now < datetime.datetime.fromisoformat(r["at"]):
            continue
        r["done"] = True
        _save("reminders.json", reminders)
        set_screen("reminder", r["text"], "Reminder", REMINDER_SCREEN_S)
        buzz()
        log_event("timed_reminder", f"Timed reminder: {r['text']}")
        await say(r["text"], "APPEND")


# ---------- daily report (F19), plain counting, no LLM ----------

def daily_report() -> Dict[str, Any]:
    today = _now().date().isoformat()
    events = [e for e in timeline if e["ts"].startswith(today)]
    def count(t: str) -> int:
        return sum(1 for e in events if e["type"] == t)
    lines: List[str] = []
    n = count("reminder")
    if n:
        lines.append(f"He was reminded about plans {n} {'time' if n == 1 else 'times'}.")
    n = count("timed_reminder")
    if n:
        lines.append(f"{n} timed {'reminder was' if n == 1 else 'reminders were'} said to him.")
    made, done, forgot = count("plan"), count("plan_done"), count("nudge")
    if made or done or forgot:
        lines.append(f"Plans: {made} made, {done} done, {forgot} possibly forgotten.")
    # Pair each alert with the next ack to say how it ended.
    alerts = []
    for e in events:
        if e["type"] == "alert":
            alerts.append([e, None])
        elif e["type"] == "ack":
            for pair in alerts:
                if pair[1] is None:
                    pair[1] = e
    for a, end in alerts:
        reason = a["text"].split(": ", 1)[-1].rstrip(".")
        if end is None:
            how = "still open" if state["mode"] == "ALERT" else "closed"
        else:
            how = "false alarm" if "false alarm" in end["text"] else "family went to him"
        lines.append(f"{_hhmm(a['ts'])} alert: {reason} ({how}).")
    facts = [e["text"].replace("Remembered: ", "") for e in events if e["type"] == "note"]
    if facts:
        lines.append(f"Facts remembered ({len(facts)}): " + "; ".join(f.rstrip(".") for f in facts[-5:]) + ".")
    if not lines:
        lines.append("A quiet day. Nothing to report yet.")
    return {"date": _now().strftime("%A %d %B %Y"), "lines": lines}


async def run_loop() -> None:
    logger.info("[DEMEN] plan loop every %ss, DEMO_FAST=%s", LOOP_S, DEMO_FAST)
    while True:
        try:
            await _tick()
        except Exception:
            logger.exception("[DEMEN] tick failed")
        await asyncio.sleep(LOOP_S)


# ---------- views ----------

def _hhmm(iso: str) -> str:
    try:
        return datetime.datetime.fromisoformat(iso).strftime("%H:%M")
    except Exception:
        return iso


def family_state() -> Dict[str, Any]:
    name = profile.get("wearer_short", "He")
    forgotten = [p for p in open_plans() if p["status"] == "forgotten"]
    if state["mode"] == "ALERT":
        status = "alert"
        headline = f"{name} needs help: {state['alert_reason']}"
    elif forgotten:
        status = "nudge"
        headline = f"He may have forgotten: {forgotten[-1]['what']}"
    else:
        status = "ok"
        headline = f"{name} is okay"
    return {
        "status": status,
        "headline": headline,
        "alert_reason": state["alert_reason"],
        "contact": contact(),
        "open_plans": [
            {"id": p["id"], "what": p["what"], "who": p["who"], "remind_text": p["remind_text"],
             "due": p["due"], "reminders_sent": p["reminders_sent"], "status": p["status"]}
            for p in open_plans()
        ],
        "timeline": [{"ts": _hhmm(e["ts"]), "type": e["type"], "text": e["text"]} for e in reversed(timeline[-50:])],
    }


def contact() -> Dict[str, str]:
    return {"name": profile.get("contact_name", ""), "relation": profile.get("contact_relation", "")}


def set_contact(name: str, relation: str) -> Dict[str, str]:
    if name:
        profile["contact_name"] = name
    if relation:
        profile["contact_relation"] = relation
    _save("profile.json", profile)
    log_event("contact", f"Contact set: {profile['contact_name']} ({profile['contact_relation']})")
    return contact()


def device_state() -> Dict[str, Any]:
    screen = device["screen"]
    title, subtitle = device["title"], device["subtitle"]
    if screen == "idle":
        title = profile.get("wearer_name", "")
        subtitle = f"If I seem lost, please call {profile.get('contact_name', 'my family')}"
    if screen not in ("idle", "reminder", "calling", "on_the_way"):
        screen = "idle"
    return {"screen": screen, "title": _ascii(title)[:120], "subtitle": _ascii(subtitle)[:160], "buzz_seq": int(device["buzz_seq"])}


def _ascii(text: str) -> str:
    text = (text or "").replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return "".join(c for c in text if 32 <= ord(c) < 127)


def build_prompt(template: str) -> str:
    now = _now()
    def fmt_plan(p: Dict[str, Any]) -> str:
        return f"{p['what']} (with {p['who']})" if p.get("who") else p["what"]
    values = {
        "WEARER_NAME": profile.get("wearer_name", ""),
        "WEARER_SHORT": profile.get("wearer_short", ""),
        "CONTACT_NAME": profile.get("contact_name", ""),
        "CONTACT_RELATION": profile.get("contact_relation", ""),
        "PLACE": profile.get("place", ""),
        "WEEKDAY": now.strftime("%A"),
        "DATE": now.strftime("%d %B %Y"),
        "TIME": now.strftime("%H:%M"),
        "PEOPLE": "; ".join(f"{x['name']} ({x['relation']})" + (f": {x['notes']}" if x.get("notes") else "") for x in people) or "none",
        "NOTES": "; ".join(n["text"] for n in notes[-30:]) or "none",
        "OPEN_PLANS": "; ".join(fmt_plan(p) for p in open_plans()) or "none",
    }
    out = template
    for k, v in values.items():
        out = out.replace("{" + k + "}", v)
    return out
