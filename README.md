# DemenClear

A chest-worn AI companion for a person living with dementia. It listens all the time, answers the same question calmly as often as it is asked, and **reminds the wearer of a plan he has forgotten, without being asked**.

Built in one day at the Physical AI Hackathon Malaysia 2026. Track: **Social Impact**.

- Demo video: _link added at submission_
- Build spec: [SPEC.md](SPEC.md)

## The problem

A person with dementia often does not know that he has forgotten something. So he cannot press a button for help, and he cannot ask an assistant a question. Mei tells her grandfather "meet me at the counter", he walks to the bathroom, and two minutes later the plan is gone. Nothing he carries today will notice.

Assistants that wait for a wake word or a button do not help here. DemenClear listens to the conversation around the wearer, keeps track of open plans, and speaks first when a plan is running late.

## What it does

| Function | How it works |
|---|---|
| Always-on voice, no button | The board's own microphone and speaker join an Agora channel. A Conversational AI agent stays in that channel with no idle timeout. |
| Reminds without being asked | The agent hears a plan and calls the `remember_plan` tool. The server starts a timer. When it runs out, the server makes the agent speak the reminder, up to three times. |
| Calm repeated answers | The prompt tells the agent to answer every repeat as if it were the first time. |
| Remembers by voice | "Your keys are in the blue bowl" is saved with the `remember` tool and used in later answers. |
| Help by voice | "I don't know where I am. I need help." calls the `call_family` tool. |
| Help by button | A bystander presses the AI Button on the board, or holds the name card on the touchscreen for 2 seconds. |
| Family alert | The family page shows the alert. "On my way" makes the pendant say so and show it on the screen. |
| A screen for bystanders | The touchscreen faces outward: a name card with who to call, the current reminder, and the alert state. The wearer never has to touch it. |
| A nudge for family | If three reminders pass and the plan is still open, the family page shows "He may have forgotten". |

## How it works

```mermaid
flowchart LR
  subgraph Worn["Worn on the chest"]
    B["ESP-Mosaico board<br/>touchscreen, AI Button, vibration motor"]
    P["ESP-Mosaico board<br/>microphone and speaker over RTSA"]
  end
  subgraph Agora["Agora"]
    R["RTC channel"]
    E["Conversational AI Engine<br/>Deepgram STT, OpenAI LLM, MiniMax TTS"]
  end
  S["DemenClear server (FastAPI)<br/>plans, timers, alerts<br/>MCP tools at /mcp"]
  F["Family page<br/>on a relative's phone"]
  P <-->|audio| R
  R <--> E
  E -->|"tool calls over MCP"| S
  S -->|"session.say: speak first"| E
  B -->|"polls state every second,<br/>posts the help button"| S
  F <-->|"state, on my way, contact"| S
```

**The unprompted reminder, step by step**

1. Mei says "Grandpa, meet me at the counter." The agent hears it through the Agora channel.
2. The LLM decides this is a plan and calls `remember_plan(what, who, remind_text, check_after_minutes)`. Agora's cloud delivers that call to our MCP endpoint.
3. The server stores the plan and starts a timer.
4. When the timer ends and nobody has closed the plan, the server calls `session.say("Mei is waiting for you at the counter.")`. The agent speaks first. The board shows the reminder and buzzes.
5. It repeats twice more. If the wearer says "I'm at the counter", the agent calls `plan_done` and the reminders stop. If not, the family page shows a nudge.

## How we use Agora

- **Conversational AI Engine, cascaded pipeline.** Deepgram speech-to-text, an OpenAI LLM and MiniMax text-to-speech, started from Python with the `agora-agents` SDK (`AsyncAgora`, `Agent.with_stt().with_llm().with_tts().with_tools()`).
- **Always on.** The session is created with `idle_timeout=0` and a 24-hour expiry, so the agent stays with the wearer instead of leaving after silence.
- **Speaking first.** `session.say(text, priority, interruptable)` is what makes an unprompted reminder possible. Reminders use `APPEND`, so they wait for a sentence to finish. Alerts use `INTERRUPT`.
- **Tool calling over MCP.** The LLM is given our MCP server (`McpServerConfig`). Agora's cloud calls it directly, so the four tools (`remember`, `remember_plan`, `plan_done`, `call_family`) run on our server with no glue code in the client.
- **Turn detection tuned for slow speech.** Voice activity detection waits 1100 ms of silence before the agent replies.
- **RTC and RTM.** Audio travels over an Agora RTC channel. The voice page shows live transcripts over RTM. Tokens come from `generate_convo_ai_token`.

The agent setup is in [`demenclear-app/server/src/agent.py`](demenclear-app/server/src/agent.py), the tools in [`mcp_server.py`](demenclear-app/server/src/mcp_server.py), and the plans, timers and alerts in [`demen.py`](demenclear-app/server/src/demen.py).

## How we use the ESP-Mosaico board

| Part of the board | Used for |
|---|---|
| Microphone and speaker | Always-on voice. The board joins the Agora channel over RTSA and talks to the agent directly. |
| 480x480 touchscreen | Name card, reminder, "calling" and "on the way" screens. A 2-second hold on the name card asks for help. |
| AI Button | One press asks for help and alerts the family contact. |
| Vibration motor | A short buzz with every reminder and alert. |
| Wi-Fi | Polls the server once per second and posts button events. |

There are two firmwares today, and one board runs one of them at a time:

- **Voice firmware.** Built from the workshop's `mybot-esp32s31` firmware for this board, changed to skip Agent Studio pairing and join our own Agora channel with a token from our server. This is what the demo video shows.
- **Pendant firmware.** An IDEA built in Vibe Mode with the workshop's workflow: the screens, the help button and the buzz. Source and build steps: [`firmware/demenclear_pendant`](firmware/demenclear_pendant).

## What is real today, and what is not

- **Voice and screens are two firmwares.** The board's microphone and speaker work with our agent over Agora, and that is what the video shows. The name card, reminder screen and help button are in the pendant firmware. Merging the two into one firmware is the next step.
- **The demo timer is shortened.** Reminders come after 30 seconds (`DEMO_FAST=1`). The normal setting is the delay the agent estimates, 3 minutes by default.
- **One wearer, no login.** Data lives in JSON files on the server. The routes are open to anyone with the address.
- **The microphone hears the whole room.** In a loud place the agent sometimes answers other people.
- **Not used:** camera, motion sensor and fall detection. This is not a medical device.

## Run it

Server and voice page (needs [Bun](https://bun.sh), Python 3 and the Agora CLI):

```sh
cd demenclear-app
bun run setup
agora login
agora project env write server/.env.local

# Agora's cloud must reach the MCP endpoint, so open a tunnel to port 8000
cloudflared tunnel --url http://localhost:8000
# put <tunnel address>/mcp in server/.env.local as MCP_ENDPOINT, and add DEMO_FAST=1

bun run dev
```

To try it without a board, open `http://localhost:3000`, choose **Pipeline**, start the conversation and say "Let's meet at the counter. Mei will be there." Wait 30 seconds.

Board: set `PENDANT_BASE_URL` to the tunnel address, then follow [`firmware/demenclear_pendant/README.md`](firmware/demenclear_pendant/README.md).

Useful while testing: `POST /api/debug/reset` clears open plans and alerts. `GET /api/family/state` shows what the family page sees.

## Repository layout

```
SPEC.md                         the build spec the coding agents worked from
demenclear-app/server/          FastAPI server, Agora agent, MCP tools, plans and alerts
demenclear-app/web/             voice page (Next.js, Agora RTC and RTM)
firmware/demenclear_pendant/    ESP-Mosaico IDEA: screens, AI Button, buzz, polling
```

## Next

1. Voice and screens in one firmware.
2. A daily report for the family, sent as a message at a set time.
3. Malay and Mandarin.
4. Fall check with the board's motion sensor.

## Team

Team nefalos-tech: Kyu ([kyusuku](https://github.com/kyusuku)) built the server, the agent and the board firmware. Felix ([fetalos](https://github.com/fetalos)) built the family page.
