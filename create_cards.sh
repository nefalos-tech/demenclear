#!/usr/bin/env bash
# Creates the DemenClear cards as GitHub issues in nefalos-tech/demenclear.
# Run it once from any folder, signed in with: gh auth login
# To put them straight onto a GitHub Projects board, set PROJECT to the board's
# exact title, for example:  PROJECT="DemenClear" ./create_cards.sh
set -euo pipefail

REPO="nefalos-tech/demenclear"
PROJECT="${PROJECT:-}"

card() {
  local title="$1" body="$2"
  if [ -n "$PROJECT" ]; then
    gh issue create --repo "$REPO" --title "$title" --body "$body" --project "$PROJECT"
  else
    gh issue create --repo "$REPO" --title "$title" --body "$body"
  fi
}

# ---- Kyu: must-haves -------------------------------------------------------
card "[server] Scaffold the mcp-tools recipe (T1)" \
"Owner: Kyu. Column: Doing.
SPEC.md section 10. Done when the agent answers \"What time is it?\" through the sample tool."

card "[server] Make the agent speak without being asked (T2)" \
"Owner: Kyu. Column: Doing.
SPEC.md sections 7.2 and 14. Done when a debug route makes the agent say a test sentence. Without this there is no F20."

card "[board] Voice on the board with slide 19's prompt (T4, F1)" \
"Owner: Kyu, with a mentor. Column: Doing.
SPEC.md section 9.1. Done when V1, V2 and V3 pass. If not by 2:00, switch to the phone page."

card "[server] Four tools: remember, remember_plan, plan_done, call_family (F3, F20, F6)" \
"Owner: Kyu. Column: To do.
SPEC.md section 7.3. Done when saying \"Meet me at the counter\" logs remember_plan and \"I need help\" logs call_family (T3)."

card "[server] System prompt from section 8 (F2)" \
"Owner: Kyu. Column: To do.
Done when the same question asked twice gets the same calm answer, with no \"as I said\"."

card "[server] Open plans and timers, with DEMO_FAST=1 (F20)" \
"Owner: Kyu. Column: To do.
SPEC.md section 6.4. Done when an open plan is spoken as a reminder after 30 s without anyone asking, repeats at most three times, then shows as a nudge for family."

card "[server] Alert state and the \"I've told Mei\" reply (F6, F7)" \
"Owner: Kyu. Column: To do.
SPEC.md section 6.2. Done when call_family sets status to alert, and \"On my way\" makes the device say the contact is coming."

card "[server] Family API routes (F7, F22)" \
"Owner: Kyu. Column: To do.
SPEC.md section 7.1. The JSON shapes there are agreed and fixed. Done when /api/family/state, /contact, /ack and /plan_done return real data."

card "[server] Phone page /pendant as the voice fallback (F1)" \
"Owner: Kyu. Column: To do.
SPEC.md section 9.2. Done when a phone can hold the whole conversation in place of the board."

# ---- Friend: family page ---------------------------------------------------
card "[family page] Layout with fake data (F7, F22)" \
"Owner: friend. Column: Doing.
SPEC.md section 11. Build against the JSON shapes in section 7.1 with fake data. Done when the contact card, open plans, timeline, amber nudge card and red alert card render on a phone."

card "[family page] Wire to the real routes, ringtone and Start monitoring tap (F7)" \
"Owner: friend. Column: To do.
Poll /api/family/state once per second. The first tap unlocks sound. Done when an alert rings the phone."

card "[family page] Contact card saves name and relation (F22)" \
"Owner: friend. Column: To do.
POST /api/family/contact. Done when changing the contact changes the name the agent says."

card "[family page] On my way, False alarm and Done buttons (F7, F20)" \
"Owner: friend. Column: To do.
POST /api/family/ack and /api/family/plan_done. Done when each button changes the state on the server."

# ---- Both ------------------------------------------------------------------
card "[both] Two full runs of the video script" \
"Owner: both. Column: To do.
SPEC.md section 13. Due 2:35. All seven must-haves in one take, twice."

card "[both] Film, then README, architecture overview and Agora explanation" \
"Owner: both. Column: To do.
SPEC.md sections 15 and 16. Film 2:35 to 2:55. Submit by 3:20. Track: Social Impact."

echo "Created 15 cards in $REPO."
