# DemenClear: build spec

Physical AI Hackathon Malaysia, 28 Nov 2026. Track: Social Impact. Submission at 3:30 PM.

**Rev 10.** The board is built with the workshop's first prompt (slide 14) as one IDEA. That keeps the screen, touch and AI button. Voice through the board's microphone and speaker is then added to the same IDEA (9.2). Slide 19's firmware is now the alternative (9.4), because it erases the IDEA.

**Rev 9.** The daily report sent as a message moved from roadmap to should-have (F24).

**Rev 8.** The screen features came back as should-haves: name card, status screens, helper button and the buzz (F9 to F12).

**Rev 7.** Fall detection is cut for today, by your decision. The one kit is the voice unit, so there is no sensor unit, no second kit and no fall check. The family page now sets who is contacted. The AI button is covered in 9.3.

Rev 6 added the board's own microphone and speaker, LLM tool calls, and unprompted reminders for forgotten plans (F20).

## 1. What it is

A chest-worn companion for a person living with dementia. It listens to what is said around him, keeps track of plans and facts, and speaks up when he seems to have forgotten one, even if he never asks. It answers repeated questions calmly. If he says he is lost, hurt or needs help, it alerts the family member chosen on the family page. There is no button to remember.

Users: the wearer ("Grandpa" below) and a family caregiver ("Mei") on her phone. Both names are config values.

## 2. Decisions

Yours:
- A device for elderly people with dementia. Always on, speaks up in real time, no button press.
- It uses the board's own microphone and speaker.
- It works out when he has forgotten something and reminds him unasked.
- The agent acts through LLM tool calls.
- Worn on the chest.
- Fall detection is cut for today.
- Family chooses who is contacted (a daughter, a grandchild) on the family page.
- The touchscreen is for a bystander or family member, never the wearer.
- Family gets a daily report.
- Follow the workshop slides and their prompts.

Mine, change any of them:
- Memory comes from what is said to it, not from face recognition. The camera is out of scope.
- Agora cascaded pipeline (speech-to-text, LLM, text-to-speech), because speaking first with `say` is not available in voice-to-voice (MLLM) mode.
- The server starts from Agora's MCP tools recipe, which already has an agent calling tools.
- The board runs one IDEA, built the way Part 3 of the workshop shows. Voice is added to that IDEA, so nothing on the screen is lost if voice does not work in time.
- A phone page stays ready as the voice fallback until the board is talking.

## 3. Scope

Goal for today: a 2-minute video that shows an unprompted reminder, a calm repeated answer, and a spoken call for help that alerts family.

Not today: fall detection, camera, PIR and light sensor, battery life (use a USB power bank), wake word, languages other than English, accounts, deployment.

Would make it a failure even if it works:
- Presenting it as a medical device.
- Storing audio. Only text is kept.
- Correcting, quizzing or arguing with the wearer.
- Faking a trigger in the video, or hiding which device the voice comes from.

## 4. Functions

M = must, shown in the video. S = should, only after every M works end to end. X = stretch, roadmap only.
"Needs" says what a function depends on: Voice (the board in 9.2, or the phone page in 9.3), IDEA (9.1), Server, Page.

| ID | Function | Tier | Needs |
|---|---|---|---|
| F1 | Always-on voice through the board's own microphone and speaker. No button. | M | Voice, Server |
| F2 | Patient answers. The same question gets the same short, calm answer every time. | M | Voice |
| F3 | Memory by voice. Anyone can tell it a fact and it uses that later. The agent saves it with the `remember` tool. | M | Voice, Server |
| F20 | Unprompted reminders. When someone gives him a plan ("meet me at the counter"), the agent saves it with `remember_plan`. If the plan is still open when its timer ends, the device reminds him without being asked. | M | Voice, Server |
| F6 | Spoken help. Saying he is lost, hurt, has fallen or needs help makes the agent call `call_family` at any time. | M | Voice, Server |
| F7 | Family alert. The contact's phone page rings and shows what happened. | M | Page, Server |
| F22 | Family sets the contact: name and relation of the person who is alerted. The agent uses that name when it speaks. | M | Page, Server |
| F8 | Family voice call. The contact joins the same Agora channel and talks with him. Only possible when the server controls the channel (9.2 or 9.3). | S | Voice, Page |
| F13 | Day log. Every turn is saved with a time and reloaded when the agent restarts. | S | Server |
| F14 | Orientation: day, date, time and place, refreshed every 5 minutes. | S | Server |
| F15 | Timed reminders set by family ("Lunch at one"). | S | Server |
| F16 | Family page forms: notes for today, people, reminders. | S | Page |
| F17 | Timeline for family: plans, reminders, calls for help. | S | Page |
| F19 | Daily report for family, built from the timeline. Events and counts, not a transcript. | S | Server, Page |
| F24 | The daily report is also sent to the contact as a message at a set time each day. | S | Server |
| F9 | Name card on the screen, facing outward for whoever is with him: name, "I have memory loss", who to contact. | S | IDEA |
| F11 | Status screens: "Reminder", "Calling Mei", "Mei is on her way". | S | IDEA |
| F12 | Helper button for a bystander or family member, never the wearer: hold the name card to call the contact. | S | IDEA |
| F10 | Buzz before it speaks first. | S | IDEA |
| F23 | A short press of the AI button calls the contact. | S | IDEA |
| X1 | Reminders that know where he is, for "you are walking away from the counter". | X | |
| X2 | Malay and Mandarin. | X | |
| X3 | Fall check on the same board: the detector merged into the voice firmware. `fall_detector.c` is already written and passes its tests on simulated motion. | X | |

## 5. Architecture

```
 Voice unit                        Agora
 the board: mic and speaker        Conversational AI agent
 (fallback: phone page)            STT -> LLM -> TTS
        |                                 |        |
        | voice, Agora RTC                |        | tool calls (MCP, HTTPS)
        +------->  Agora channel  <-------+        |
                                                   v
                                          Server (FastAPI + MCP tools)
                                          plans, memory, timers, alerts
                                             |              |
                    Agora: start, say, stop <+              v
                                                   Family page on the contact's phone
```

- **Voice unit**: carries the conversation. The board's IDEA once voice is added to it (9.2), or the phone page if that is not talking by 2:00.
- **Agent**: holds the conversation and decides when to call a tool.
- **Server**: owns the tools, the open plans, the timers, the alerts and every call to Agora.
- **Family page**: sets the contact, rings on an alert and shows the timeline.

## 6. Flows

### 6.1 Conversation and memory

1. The voice unit joins the channel and the agent starts with the system prompt in section 8.
2. Anyone speaks. Agora handles turn-taking. The agent answers in one or two short sentences.
3. When someone states a fact worth keeping, the agent calls `remember(fact)`. The server stores it and puts it in the prompt on the next start.

### 6.2 Call for help and family alert

| State | Enter when | Server does | Leave when |
|---|---|---|---|
| NORMAL | Start, alert closed | Runs plan timers | The agent calls `call_family`, goes to ALERT |
| ALERT | `call_family(reason)` | Family status becomes `alert` with the reason. The tool's reply has the agent say "I've told Mei. Stay where you are." | The contact taps "On my way" or "False alarm", goes to NORMAL. S tier: the contact joins the call |

When the contact taps "On my way", the server has the agent say "Mei is on her way."

Fallback if tool calls fail test T3: the server reads the conversation history for help words `help, tolong, lost, fell, fallen, hurt, pain, can't get up`.

Every transition appends one line to the timeline.

### 6.3 Timed reminder set by family (S)

Every 5 s the server checks due reminders. If state is NORMAL: `say(text)` with priority APPEND.

### 6.4 Unprompted reminder for a forgotten plan (F20)

The case: Mei takes her grandfather to the hospital and says "Let's meet at the counter." He goes to the bathroom, forgets the conversation, and never asks.

1. **Capture.** The agent hears the plan and calls `remember_plan` with `what` ("Meet Mei at the counter"), `who` ("Mei"), `remind_text` ("Mei is waiting for you at the counter.") and `check_after_minutes` (its own estimate, 3 by default). It confirms in one short sentence.
2. **Watch.** The server keeps the plan open. A reminder is due when the timer ends.
3. **Remind.** The server calls `say(remind_text)` with priority APPEND. He did not have to ask.
4. **Repeat, then tell family.** If the plan is still open, remind again after 2 minutes, three times at most. After that the family page shows "He may have forgotten: Meet Mei at the counter."
5. **Close.** The agent calls `plan_done` when it hears the plan was completed or cancelled, for example Mei greeting him at the counter. Mei can also tap "Done" on her page.

Open plans are also written into the prompt, so "What am I supposed to do?" gets the right answer.

For the video set `DEMO_FAST=1`: reminders come due after 30 s. Say so in a caption.

## 7. Interfaces

### 7.1 Family page and server

| Call | Purpose |
|---|---|
| `GET /api/family/state`, once per second | `{ "status": "ok", "headline": "...", "open_plans": [...], "timeline": [{ "ts": "14:02", "text": "..." }] }`. Status is `ok`, `nudge`, `alert` or `in_call` |
| `GET` and `POST /api/family/contact` | The contact: `{ "name": "Mei", "relation": "granddaughter" }` (F22) |
| `GET /api/device/state` and `POST /api/device/event` | The board's screen state, and its AI button and helper button (9.1) |
| `GET /api/device/config` | App ID, channel, UID and a token for the board's voice (9.2) |
| `POST /api/family/ack` | "On my way" or "False alarm". Back to NORMAL |
| `POST /api/family/plan_done` | Closes an open plan |
| S: `POST /api/family/join` and `/api/family/leave` | The voice call (F8) |
| S: `GET` and `POST /api/memory/notes`, `/api/memory/people`, `/api/reminders` | Typed memory and reminders |
| S: `GET /api/family/report` | The daily report (F19) as `{ "date": "...", "lines": ["..."] }` |

### 7.2 Server and Agora

The recipe's backend uses the Python Agents SDK. The session operations below are the ones this spec needs. Their TypeScript names were checked against Agora's SDK reference today. Confirm the Python names in the recipe's code.

| Operation | Use |
|---|---|
| Create session with `remoteUids: [VOICE_UID]`, `idleTimeout: 0`, `expiresIn: 86400` | The agent listens to one UID only. `idleTimeout: 0` turns off the auto-exit on silence. This is the always-on switch |
| `start()` and `stop()` | Start, and step aside for a family call |
| `say(text, { priority, interruptable })` | Speak first. Text is limited to 512 bytes. Priority is INTERRUPT, APPEND or IGNORE. Not available in MLLM mode |
| Tools: `withTools(true)` and `mcpServers` on the LLM | Lets the agent call the MCP tools in 7.3. The recipe already does this |

REST equivalent of `say`: `POST https://api.agora.io/api/conversational-ai-agent/v2/projects/{appid}/agents/{agentId}/speak` with `{ "text", "priority", "interruptable" }`.

### 7.3 MCP tools

Defined in the recipe's `server/src/mcp_server.py`, one `@mcp.tool()` function each. Agora's cloud calls them at the public `MCP_ENDPOINT`. Each returns one short sentence for the agent to say.

| Tool | The agent calls it when | Server does |
|---|---|---|
| `remember(fact)` | Someone states a fact worth keeping | Saves it to notes |
| `remember_plan(what, who, remind_text, check_after_minutes)` | Someone tells the wearer to do something later, to meet somewhere, to wait, or says when they will be back | Saves an open plan and starts its timer (6.4) |
| `plan_done(what)` | It hears the plan was completed or cancelled | Closes the plan |
| `call_family(reason)` | The wearer is lost, hurt, has fallen or asks for help, or anyone asks it to call family | Goes to ALERT (6.2) |

## 8. Agent configuration

- STT, LLM and TTS: keep the recipe's keyless defaults (Deepgram, `gpt-4o-mini`, MiniMax).
- LLM options: the system prompt below, greeting "Hello. I'm here with you.", history length 64, tools on.
- Turn detection: lengthen the end-of-speech silence to about 1100 ms so slow speech with pauses is not cut off.

System prompt. Curly names are filled by the server.

```
You are DemenClear, a small voice companion worn on the chest by {WEARER_NAME}, who has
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
- When you hear that a plan was completed or cancelled, call plan_done.
- If he seems unsure what he should be doing, tell him the open plan.

Safety
- If he says he is lost, hurt, has fallen, cannot get up, or asks for help, or if
  anyone asks you to call family, call call_family and tell him {CONTACT_NAME} has
  been told.

Now: {WEEKDAY}, {DATE}, {TIME}. Place: {PLACE}.
Contact: {CONTACT_NAME}, his {CONTACT_RELATION}.
People: {PEOPLE}
Facts: {NOTES}
Open plans: {OPEN_PLANS}
```

## 9. Worn unit

One kit, worn in a pouch taped over the shirt at the breastbone, screen facing out, microphone and speaker uncovered, cable taped down and a power bank in a pocket.

The board runs one IDEA. Build it in two steps: screens first (9.1), then voice (9.2). If voice is not working by 2:00, the phone page carries it (9.3) and the board keeps its screens and AI button.

### 9.1 The IDEA: workshop slides 13 to 16, as written

The prompts below are the slides' own words. The only change is the idea placeholder in the first prompt.

1. **Before you start.** Put the board in Vibe Mode: with the device off, press and hold the Power Button. Connect it to the laptop with a USB data cable. The laptop needs a coding agent (Codex, Claude Code, OpenCode or Trae), Python 3.10 or newer and Git 2.28 or newer. If Vibe Mode has no Download button, update the firmware first at mosaico.ai/en/firmware (slide 9).
2. **Create an empty folder** on the laptop and start the coding agent in it.
3. **Send the first prompt.**

```
Download the code from https://github.com/esp-mosaico/esp-mosaico-vibe and set up the
development environment. Then build this IDEA: DemenClear pendant, a chest-worn
companion for a person with dementia. The screen faces outward for a bystander or
family member, in large high-contrast text. It joins Wi-Fi and every second requests
BASE_URL/api/device/state, which returns JSON with screen, title, subtitle and
buzz_seq. It shows the screen named there: idle is a name card with the title and
subtitle; reminder; calling; on_the_way. It runs the vibration motor for 300 ms when
buzz_seq goes up. A short press of the AI Button sends an HTTP POST with
{"device_id":"pendant-1","type":"help_button"} to BASE_URL/api/device/event. Holding
the name card on the touchscreen for 2 seconds sends the same event. BASE_URL and the
Wi-Fi name and password sit in one config header.
```

4. **Approve the permissions** it needs. Confirm the install location and network access. If an error appears, send the complete error message to the agent. Wait until it confirms that the environment checks passed.
5. **Ask for a plan first** and confirm it before the agent builds. The plan should include: build the .irisfw file, install the IDEA on the device, validate it on the device.
6. **Refine it in the simulator.** The agent should open the simulator when the first version is ready. If it does not, send:

```
Open the simulator. I want to preview the screens.
```

   Check the layout and tell the agent what to change in plain words. Fix problems in the simulator first, then test on the device.
7. **Install and test on the device.** Send:

```
Follow the esp-mosaico-vibe documentation to build, check and install the IDEA on my
device. Report what passed, and what I still need to test on the device.
```

8. **Test on the real device** and tell the agent what to fix. If the build fails, give it the complete build log. If installation fails, check that the device is in Vibe Mode and still connected.

The wearer never has to read or touch the screen. He uses voice only.

### 9.2 Add voice to the IDEA

This step is not from the slides, and nothing here has been tried on the kit. Give it until 2:00.

Espressif's open-source `agora_demo` connects an ESP-Mosaico's microphone and speaker to an Agora channel. Because this server starts the agent in that channel, tool calls and speaking first work exactly as they do with the phone page.

Send this once the screens work:

```
Now add voice to this IDEA. Use solutions/agora_demo in
https://github.com/espressif/esp-webrtc-solution as the reference. Send the board's
microphone to an Agora channel and play the remote audio through the speaker. Get the
App ID, channel, UID and token from BASE_URL/api/device/config. Join when the IDEA
starts, with no button, and rejoin if the connection drops. Keep the screens, the AI
Button and the polling working. Tell me what you could not verify.
```

Done when the board holds a conversation with the agent and the reminder in 6.4 comes out of the board's speaker unasked.

### 9.3 Voice fallback: phone page

Route `/pendant`, the recipe's browser client reduced to one screen. Build it first, because the whole server can be tested with it before the board talks.

- One "Start" tap: asks for the microphone, unlocks audio, joins the channel as `VOICE_UID`.
- Requests a screen wake lock so the phone does not sleep. Rejoins if the connection drops.

### 9.4 Alternative for voice: workshop slide 19

Slide 19 puts Agora voice on the board with a separate firmware. Slide 20 warns that it replaces the ESP-Mosaico firmware, and that Vibe Mode and Idea Run do not work while it is installed. So it erases the IDEA from 9.1: no name card, no status screens, and the AI button becomes a maintenance control. Use it only if a mentor can get it running quickly and 9.2 has failed.

```
Help me set up an ESP-Mosaico CoreBoard V1.2 with an Agora Agent Studio voice assistant
using RTSA and Signaling. Use these three repositories as references:
https://github.com/AgoraIO-Community/agent-studio-device-firmware
https://github.com/AgoraIO-Community/agora-esp32-devkit
https://github.com/junlon2006/mybot-esp32s31
First inspect my kit and explain the installation and flashing steps. Back up its
existing firmware before making changes, and help me connect it to my own Agent Studio
bot.
```

With this firmware the agent is your Agent Studio bot, not a session this server starts. Check with a mentor, in order: the board talks to the bot (V1), the bot can call the tools in 7.3 at the server's public `/mcp` URL (V2), and the server can make the bot speak first through the REST `speak` call (V3). Without V3 there are no unprompted reminders from the board.

To go back: flash the official firmware at mosaico.ai/en/firmware (slide 20).

### 9.5 The AI button (F23)

In the IDEA, a short press of the AI button posts `help_button`, which alerts the contact exactly as "I need help" does. It is for a bystander or family member, and for the wearer if he remembers it. Voice stays the main way to call.

## 10. Server

#### Setup: Agora's MCP tools recipe

The handbook's Node.js quickstart has no tools. This recipe comes from the same Agora CLI and already has an agent calling tools on an MCP server, so start from it.

```
agora init demenclear --recipe mcp-tools
cd demenclear
bun run setup
agora login
agora project env write server/.env.local
ngrok http 8000
```

Put the tunnel address in `server/.env.local` as `MCP_ENDPOINT=https://<your-tunnel>/mcp`, then:

```
bun run dev
```

Open localhost:3000, start a conversation and ask "What time is it?". The agent should answer through the sample tool. That proves tool calls work before you change anything.

The recipe gives a Next.js `web/` on port 3000 and a Python FastAPI `server/` on port 8000 that also serves the MCP tools at `/mcp`. The same tunnel is `BASE_URL` for the board. The phone pages need HTTPS for the microphone, so expose port 3000 as well.

#### Prompt for the coding agent

The slides have no prompt for this part, so this one is not from the workshop.

```
Read SPEC.md in this folder, then read this project (Agora's mcp-tools recipe).
First tell me in 5 lines: where the agent session is created, which channel and
UIDs it uses, where the MCP tools are defined, and where the browser client joins.

Then build from SPEC.md in this order, running the app after each step:
1. Replace the sample tool with the four tools in section 7.3. Log every call.
2. Agent config: the system prompt in section 8 and the session options in
   section 7.2 (one remote UID, idle timeout off).
3. Open plans and their timers (section 6.4), with a debug route that makes the
   agent say a test sentence so I can check speaking first.
4. Alerts (section 6.2).
5. The family routes in section 7.1, including the contact setting. The /family
   page itself is being built by someone else against those JSON shapes.
6. The /pendant page (section 9.3).
7. The three device routes in section 7.1 for the board.

Keep state in memory and in data/*.json. No database, no auth. Support
DEMO_FAST=1.
```

#### Modules

- Tools: section 7.3, in `server/src/mcp_server.py`.
- Plans: open plans, timers, repeat and hand-off to family (6.4).
- Alerts: the two states in 6.2 and the timeline.
- Memory: builds the system prompt from `data/profile.json`, people, notes and open plans.
- Device: screen state for the board, the `help_button` event, and the voice config in 9.2.
- Loops: plan and reminder check (5 s), prompt refresh (5 min, S tier).
- Daily report (S tier): built from the timeline with plain counting, no extra LLM call. Events and counts only.
- Daily report message (S tier, F24): at `REPORT_TIME` the server sends the same lines to the contact. A Telegram bot is the quickest route, one HTTPS call with `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. Add a "Send report now" button on the family page so it can be shown without waiting for the time.
- Env: the recipe's `AGORA_APP_ID`, `AGORA_APP_CERTIFICATE`, `MCP_ENDPOINT`, plus `VOICE_UID` and `DEMO_FAST`.

## 11. Family page

Route `/family`, built for a phone. Built by a second person against the JSON shapes in 7.1, which are agreed and fixed.

- A "Start monitoring" button on load. Browsers block sound until the first tap, so this unlocks the ringtone.
- **Contact card** at the top: the name and relation of the person who is alerted (F22). Whoever has this page open gets the ring.
- `ok`: green card, open plans with a "Done" button each, then the timeline. S tier: a "Today" card with the daily report (F19).
- `nudge`: amber card, "He may have forgotten: Meet Mei at the counter."
- `alert`: full-screen red card, ringtone on loop, phone vibration, the last timeline line, and two buttons: "On my way" and "False alarm".
- S tier, `in_call`: joins the channel with the Agora Web SDK, microphone on. "End call" leaves.

## 12. Data

```
data/profile.json   { "wearer_name": "Mr Lim", "wearer_short": "Grandpa", "place": "the hospital",
                      "contact_name": "Mei", "contact_relation": "granddaughter" }
data/people.json    [ { "name": "Mei", "relation": "granddaughter", "notes": "" } ]
data/notes.json     [ { "ts": "...", "source": "voice", "text": "The appointment is at 3" } ]
data/plans.json     [ { "id": 1, "what": "Meet Mei at the counter", "who": "Mei",
                        "remind_text": "Mei is waiting for you at the counter.",
                        "due": "...", "reminders_sent": 0, "status": "open" } ]
data/reminders.json [ { "id": 1, "at": "13:00", "text": "Lunch is ready.", "done": false } ]
data/timeline.jsonl { "ts": "...", "type": "reminder", "text": "Reminded him to meet Mei at the counter." }
```

## 13. Demo video, 2:00

| Time | Shot |
|---|---|
| 0:00 to 0:15 | The problem in one line: people with dementia often do not know they have forgotten, so they never ask |
| 0:15 to 0:35 | At the "hospital". Mei: "Grandpa, I'll get the forms. Meet me at the counter." DemenClear: "Okay. I'll remind him to meet you at the counter." |
| 0:35 to 1:05 | He wanders off the other way and says nothing. Then the device speaks up: "Mei is waiting for you at the counter." He turns back. Caption: timer shortened for the demo |
| 1:05 to 1:20 | He asks "Where's Mei?" twice and gets the same calm answer both times |
| 1:20 to 1:45 | He looks around: "I don't know where I am. I need help." DemenClear: "I've told Mei. Stay where you are." Mei's phone rings with what he said. She taps "On my way" and the device tells him |
| 1:45 to 2:00 | One frame of the architecture. Name the Agora parts: Conversational AI with tool calls, and `say` for speaking first. Say which device carries the voice |

Film in a quiet room.

## 14. Test first

Do these before building anything else. Each has a fallback.

| # | Test | If it fails |
|---|---|---|
| T1 | The recipe runs and answers "What time is it?" through its sample tool | `MCP_ENDPOINT` must be the public tunnel address ending in `/mcp` |
| T2 | The server can make the agent say a sentence without being asked | Without this there is no F20. Ask a mentor straight away |
| T3 | Say "Meet me at the counter" and see `remember_plan` in the server log. Say "I need help" and see `call_family` | Tighten the prompt. Last resort: the keyword fallback in 6.2, and plans typed on the family page |
| T4 | The Vibe workspace is ready and the IDEA from 9.1 installs and shows the name card | Give the coding agent the full error. The video can run without the board's screen |
| T5 | Board voice from 9.2: the board holds a conversation and speaks a reminder unasked | Phone page (9.3) at 2:00. Ask a mentor whether slide 19 (9.4) is quicker |

## 15. Schedule and cut order

| Time | Work |
|---|---|
| Now to 1:45 | Two tracks at once. A: server, T1 to T3. B: the IDEA with the workshop's first prompt, T4 |
| 1:45 to 2:15 | Build the M functions: tools, plans, alerts, family routes, phone page. In parallel, try board voice (9.2) |
| 2:00 | Decide the voice unit: the board if T5 passes, otherwise the phone page |
| 2:15 to 2:35 | Full runs of the video script. Fix what breaks |
| 2:35 to 2:55 | Film. Two takes |
| 2:55 to 3:20 | README, architecture overview, Agora explanation |
| 3:20 | Submit. Track: Social Impact |

If the M functions do not pass one full run by 2:15, cut in this order:
1. F22 becomes a value in `data/profile.json`.
2. F6 falls back to the keyword list.
3. Never cut F20. It is the scene the video leads with.

Skip the S functions unless every M function passes a full run by 2:00. The board's screens in 9.1 are the exception, since they come out of the first prompt.

## 16. Submission checklist

From the handbook: repository, README, demo video of at most 2 minutes, architecture overview, Agora explanation, and exactly one track. The track cannot be changed after the deadline.

## 17. Approaches considered

| Approach | Outcome |
|---|---|
| One IDEA from the workshop's first prompt, with voice added to it from Espressif's `agora_demo` | Chosen. It keeps the screen, touch and AI button, and the server keeps control of the agent. The voice step is untested, so the phone page backs it up |
| Voice on the board with the workshop's Agora firmware (slide 19) | Alternative. It erases the IDEA, and it is not confirmed that an Agent Studio bot can call this server's tools or be made to speak first |
| Voice on a paired phone | Kept as the fallback. Everything on the server works with it today |
| Fixed marker sentences to signal "fine" or "help" | Replaced by tool calls. The keyword list remains only as a fallback |
| Reminders only when he asks | Replaced by F20. He often does not know he forgot, so he does not ask |
| Fall detection with the IMU | Cut for today, by your decision. The detector code is written and kept for later (X3) |
| Face recognition with the camera (the first idea) | Dropped. The idea has been built many times, and it records people who never agreed |
| Voice-to-voice (MLLM) pipeline | Dropped. It cannot speak first with `say` |

## 18. Privacy and safety

- Text of what is said to it is stored on the server. Audio is not.
- It listens to everyone nearby. The outward screen tells visitors what it is.
- It escalates to family, not to emergency services.
- It is a prototype and not a medical device.
- The README and the video say plainly which device carries the voice.

## 19. Where this spec goes beyond the slides

- **Slides 13 to 16** are used as written in 9.1. The idea text is the only change.
- **Adding voice to the IDEA** (9.2) is not in the slides. It uses Espressif's open-source `agora_demo` as the reference.
- **Slide 19's prompt** is kept as written in 9.4, as the alternative.
- **The server** starts from Agora's `mcp-tools` recipe instead of the handbook's Node.js quickstart, because the quickstart has no tool calls. The prompt in section 10 is this spec's own.
