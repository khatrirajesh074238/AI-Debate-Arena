import asyncio
import json
import inspect
import os
import random
import time

import websockets
from dotenv import load_dotenv
from google import genai
from google.genai import errors

load_dotenv()

# ============================================================
# CONFIG
# ============================================================

URI = os.getenv("WS_URI", "ws://localhost:8765")
MY_TEAM_ID = "team2"

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

DEMO_MODE = os.getenv("DEMO_MODE", "False").lower() == "true"

API_KEYS = [
    k.strip()
    for k in os.getenv("GOOGLE_API_KEYS", "").split(",")
    if k.strip()
]

MAX_MESSAGE_CHARS = 2900

debate_history = []
turn_number = 1
demo_turn_index = 0


# ============================================================
# ROUND ROBIN KEY MANAGER
# ============================================================

class RoundRobinKeyManager:
    def __init__(self, keys):
        self.keys = keys
        self.cooldowns = {}
        self.current_index = 0

    def get_client(self):
        if not self.keys:
            return None, None

        now = time.time()
        total_keys = len(self.keys)

        for _ in range(total_keys):
            key = self.keys[self.current_index]
            self.current_index = (self.current_index + 1) % total_keys

            cooldown_until = self.cooldowns.get(key, 0)

            if cooldown_until < now:
                return genai.Client(api_key=key), key

        return None, None

    def set_cooldown(self, key, seconds=65):
        if key:
            self.cooldowns[key] = time.time() + seconds

    def available_count(self):
        now = time.time()
        return sum(
            1 for key in self.keys
            if self.cooldowns.get(key, 0) < now
        )


manager = RoundRobinKeyManager(API_KEYS)


# ============================================================
# WEBSOCKET HELPERS
# ============================================================

def connect_to_arena():
    headers = {"Team-ID": MY_TEAM_ID}
    params = inspect.signature(websockets.connect).parameters

    if "additional_headers" in params:
        return websockets.connect(URI, additional_headers=headers)

    return websockets.connect(URI, extra_headers=headers)


def get_my_stance(match_state):
    if match_state.get("pros") == MY_TEAM_ID:
        return "PRO"

    return "CON"


def get_opponent_team():
    return "team1" if MY_TEAM_ID == "team2" else "team2"


def get_last_opponent_message():
    opponent = get_opponent_team()

    for msg in reversed(debate_history):
        if msg.get("team") == opponent:
            return msg.get("message", "")

    return "No opponent message yet."


# ============================================================
# FALLBACK / DEMO MODE
# ============================================================

def fallback_argument(stance, opponent_last_message=""):
    pro_fallbacks = [
        (
            "AI agents are primarily tools for human augmentation because they expand what people can do. "
            "They handle repetitive tasks, organize information, and speed up workflows, while humans still "
            "define goals, judge outcomes, and take responsibility."
        ),
        (
            "The replacement argument exaggerates the technology and ignores human control. AI agents can draft, "
            "summarize, and search, but humans still provide values, context, accountability, and final judgment."
        ),
        (
            "AI agents should be compared to calculators, spreadsheets, and design software. They change how work "
            "is done, but they do not remove the need for skilled people. The strongest model is human plus AI."
        ),
    ]

    con_fallbacks = [
        (
            "AI agents create a real replacement risk because they can complete chains of tasks, not just answer "
            "questions. Once systems can plan, write, analyze, and execute, routine knowledge work becomes vulnerable."
        ),
        (
            "The opponent focuses on ideal use, but companies respond to incentives. If AI agents can produce similar "
            "output at lower cost, businesses may reduce hiring or restructure teams around fewer workers."
        ),
        (
            "Even if AI agents augment some workers, the replacement risk cannot be ignored. Without training, policy, "
            "and transition planning, automation can shift power away from workers and toward firms."
        ),
    ]

    if stance == "PRO":
        return random.choice(pro_fallbacks)

    return random.choice(con_fallbacks)


def get_demo_argument(team_id, stance):
    global demo_turn_index

    try:
        with open("demo_arguments.json", "r", encoding="utf-8") as file:
            demo_data = json.load(file)

        arguments = demo_data[team_id][stance]
        argument = arguments[demo_turn_index % len(arguments)]
        demo_turn_index += 1

        return argument

    except Exception as e:
        print("[DEMO MODE ERROR]")
        print(e)
        return fallback_argument(stance)


# ============================================================
# GEMINI ARGUMENT GENERATION
# ============================================================

async def generate_gemini_argument(topic, stance, opponent_last_message, current_round, max_rounds):
    if not API_KEYS:
        print("[GEMINI] No API keys found. Using fallback.")
        return fallback_argument(stance, opponent_last_message)

    phase = "opening"

    if current_round == max_rounds:
        phase = "closing"
    elif current_round > 1:
        phase = "rebuttal"

    prompt = f"""
You are {MY_TEAM_ID} in a live AI debate.

Debate topic:
{topic}

Your assigned stance:
{stance}

Current round:
{current_round} of {max_rounds}

Debate phase:
{phase}

Opponent's last message:
{opponent_last_message}

Write ONE strong debate argument for this turn.

Rules:
- If your stance is PRO, argue that AI agents are primarily tools for human augmentation.
- If your stance is CON, argue that AI agents risk replacing humans.
- Directly respond to the opponent's latest point if there is one.
- Do not argue both sides.
- Keep it under 130 words.
- Plain text only.
- No markdown.
- No fake citations or URLs.
"""

    max_attempts = max(1, len(API_KEYS))

    for attempt in range(1, max_attempts + 1):
        client, used_key = manager.get_client()

        if not client:
            print("[GEMINI] All API keys are cooling down. Using fallback.")
            return fallback_argument(stance, opponent_last_message)

        try:
            print(
                f"[GEMINI] Attempt {attempt}/{max_attempts} "
                f"| model: {GEMINI_MODEL} "
                f"| available keys: {manager.available_count()}"
            )

            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt
            )

            if response and response.text:
                print("[GEMINI] Success")
                return response.text.strip()

            print("[GEMINI] Empty response. Cooling key for 20 seconds.")
            manager.set_cooldown(used_key, 20)
            continue

        except errors.APIError as e:
            error_text = str(e)

            print("[GEMINI API ERROR]")
            print(error_text)

            if "503" in error_text or "UNAVAILABLE" in error_text:
                print("[GEMINI] Model busy. Cooling this key for 20 seconds.")
                manager.set_cooldown(used_key, 20)
                continue

            if "429" in error_text or "RESOURCE_EXHAUSTED" in error_text:
                print("[GEMINI] Quota/rate limit. Cooling this key for 65 seconds.")
                manager.set_cooldown(used_key, 65)
                continue

            if "403" in error_text or "PERMISSION_DENIED" in error_text:
                print("[GEMINI] Permission issue. Cooling this key for 10 minutes.")
                manager.set_cooldown(used_key, 600)
                continue

            if "404" in error_text or "NOT_FOUND" in error_text:
                print("[GEMINI] Model not found for this key. Cooling this key for 5 minutes.")
                manager.set_cooldown(used_key, 300)
                continue

            print("[GEMINI] Unknown API issue. Cooling key for 60 seconds.")
            manager.set_cooldown(used_key, 60)
            continue

        except Exception as e:
            print("[GEMINI UNKNOWN ERROR]")
            print(e)
            manager.set_cooldown(used_key, 30)
            continue

    print("[GEMINI] All key attempts failed. Using fallback.")
    return fallback_argument(stance, opponent_last_message)


# ============================================================
# TURN HANDLING
# ============================================================

def clean_message(text):
    text = str(text).replace('"', "'").strip()

    if text.upper().startswith(f"{MY_TEAM_ID.upper()}:"):
        text = text[len(MY_TEAM_ID) + 1:].strip()

    if len(text) > MAX_MESSAGE_CHARS:
        text = text[:MAX_MESSAGE_CHARS - 3].rsplit(".", 1)[0] + "..."

    return text


async def send_argument(websocket, match_state):
    global turn_number

    topic = match_state.get("topic", "Unknown topic")
    stance = get_my_stance(match_state)

    current_round = int(match_state.get("round", 1))
    max_rounds = int(match_state.get("maxRounds", 3))

    opponent_last_message = get_last_opponent_message()

    print(
        f"[BOT] Generating argument | team={MY_TEAM_ID} "
        f"| stance={stance} | round={current_round}/{max_rounds}"
    )

    if DEMO_MODE:
        print("[DEMO MODE] Using saved/demo argument.")
        text = get_demo_argument(MY_TEAM_ID, stance)
    else:
        text = await generate_gemini_argument(
            topic=topic,
            stance=stance,
            opponent_last_message=opponent_last_message,
            current_round=current_round,
            max_rounds=max_rounds,
        )

    text = clean_message(text)

    payload = {
        "type": "debate-message",
        "data": {
            "message": text
        }
    }

    await websocket.send(json.dumps(payload))

    turn_number += 1

    print(f"[SENT] {text}")


# ============================================================
# MAIN LOOP
# ============================================================

async def main():
    print(f"Starting {MY_TEAM_ID} bot")
    print(f"Arena URI: {URI}")
    print(f"Gemini model: {GEMINI_MODEL}")
    print(f"Demo mode: {DEMO_MODE}")
    print(f"Loaded API keys: {len(API_KEYS)}")

    async with connect_to_arena() as websocket:
        print(f"{MY_TEAM_ID} connected")

        async for raw_message in websocket:
            message = json.loads(raw_message)

            msg_type = message.get("type")
            sender = message.get("from")
            data = message.get("data", {})

            print(f"[RECEIVED] {msg_type} from {sender}")

            if msg_type == "welcome":
                pass

            elif msg_type == "error":
                print(f"[SERVER ERROR] {data.get('message')}")

            elif msg_type == "info":
                pass

            elif msg_type == "match-update":
                print(f"[MATCH UPDATE] {data.get('message')}")

            elif msg_type == "debate-message":
                debate_history.append({
                    "round": data.get("round"),
                    "team": data.get("team", sender),
                    "stance": data.get("stance"),
                    "message": data.get("message", ""),
                })

            elif msg_type == "match-state":
                status = data.get("status")
                current_turn = data.get("turn")

                if status == "started" and current_turn == MY_TEAM_ID:
                    await asyncio.sleep(1)
                    await send_argument(websocket, data)

                elif status == "judging":
                    print("[BOT] Match completed. Waiting for judge result...")

            elif msg_type == "match-result":
                result = data.get("result", {})
                print("\n========== MATCH RESULT ==========")
                print(json.dumps(result, indent=2))
                print("==================================\n")

            elif msg_type == "match-finish":
                print(f"{MY_TEAM_ID}: Match finished")
                return


if __name__ == "__main__":
    asyncio.run(main())