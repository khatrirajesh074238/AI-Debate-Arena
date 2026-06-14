import asyncio
import json
import os
import random
import time
import textwrap
import inspect

import websockets
from dotenv import load_dotenv
from google import genai
from google.genai import errors

load_dotenv()

# ============================================================
# CONFIG
# ============================================================

HOST = "localhost"
PORT = 8765

TOPIC = "Are AI agents primarily tools for human augmentation, or do they risk replacing humans?"

MAX_ROUNDS = 3
MAX_TURNS = MAX_ROUNDS * 2

MAX_CHAT_MESSAGE_SIZE = 3000

GEMINI_MODEL = "gemini-2.5-flash"

API_KEYS = [
    k.strip()
    for k in os.getenv("GOOGLE_API_KEYS", "").split(",")
    if k.strip()
]

clients = {}

turn_count = 0
key_index = 0

debate_rounds = []

match_state = {
    "topic": TOPIC,
    "status": "waiting",
    "round": 1,
    "maxRounds": MAX_ROUNDS,
    "turn": "team1",
    "pros": "team1",
    "cons": "team2",
    "winner": None,
    "result": None,
}


# ============================================================
# HELPERS
# ============================================================

def now():
    return time.strftime("%H:%M:%S")


def make_message(msg_type, data, sender="system"):
    return json.dumps({
        "type": msg_type,
        "from": sender,
        "time": now(),
        "data": data,
    })


def get_team_id(websocket):
    """
    Supports different websockets versions.
    """
    try:
        return websocket.request.headers.get("Team-ID")
    except Exception:
        pass

    try:
        return websocket.request_headers.get("Team-ID")
    except Exception:
        pass

    return None


async def send_to_all(msg_type, data, sender="system"):
    if not clients:
        return

    message = make_message(msg_type, data, sender)

    disconnected = []

    for team_id, ws in list(clients.items()):
        try:
            await ws.send(message)
        except Exception:
            disconnected.append(team_id)

    for team_id in disconnected:
        clients.pop(team_id, None)


def get_next_api_key():
    global key_index

    if not API_KEYS:
        return None

    key = API_KEYS[key_index % len(API_KEYS)]
    key_index += 1

    return key


def get_full_transcript_text():
    lines = []

    for round_data in debate_rounds:
        lines.append(f"\nROUND {round_data['round']}")

        for msg in round_data["messages"]:
            lines.append(
                f"{msg['team']} ({msg['stance']}): {msg['message']}"
            )

    return "\n".join(lines)


def local_fallback_judge():
    """
    Used if Gemini judging fails.
    Keeps the system deployable and demo-safe.
    """
    team1_words = 0
    team2_words = 0

    for round_data in debate_rounds:
        for msg in round_data["messages"]:
            words = len(msg["message"].split())

            if msg["team"] == "team1":
                team1_words += words
            elif msg["team"] == "team2":
                team2_words += words

    team1_score = min(100, 60 + team1_words // 10)
    team2_score = min(100, 60 + team2_words // 10)

    if team1_score > team2_score:
        winner = "team1"
    elif team2_score > team1_score:
        winner = "team2"
    else:
        winner = "draw"

    return {
        "team1Score": team1_score,
        "team2Score": team2_score,
        "winner": winner,
        "reason": "Fallback judging used because Gemini judge was unavailable. Scores are based on participation, response length, and valid turn completion.",
    }


async def judge_debate():
    """
    One Gemini API call at the end.
    """
    if not API_KEYS:
        print("[JUDGE] No API key found. Using fallback judge.")
        return local_fallback_judge()

    transcript = get_full_transcript_text()

    team1_stance = "PRO" if match_state["pros"] == "team1" else "CON"
    team2_stance = "PRO" if match_state["pros"] == "team2" else "CON"

    prompt = f"""
You are an impartial AI debate judge.

Debate Topic:
{TOPIC}

Assignments:
team1 = {team1_stance}
team2 = {team2_stance}

Judge using this rubric:
1. Persuasiveness: 40%
2. Logic and consistency: 30%
3. Rebuttal quality: 20%
4. Clarity and structure: 10%

Full Debate Transcript:
{transcript}

Return ONLY valid JSON in this exact structure:

{{
  "team1Score": number,
  "team2Score": number,
  "winner": "team1" or "team2" or "draw",
  "reason": "short explanation"
}}
"""

    for attempt in range(max(1, len(API_KEYS))):
        key = get_next_api_key()

        if not key:
            break

        try:
            print(f"[JUDGE] Calling Gemini judge attempt {attempt + 1}")

            client = genai.Client(api_key=key)

            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
            )

            raw_text = response.text.strip()

            # Sometimes model may wrap JSON in text. Try to extract JSON.
            start = raw_text.find("{")
            end = raw_text.rfind("}") + 1

            if start != -1 and end != -1:
                json_text = raw_text[start:end]
                result = json.loads(json_text)
                return result

        except errors.APIError as e:
            print("[JUDGE API ERROR]")
            print(e)
            continue

        except Exception as e:
            print("[JUDGE UNKNOWN ERROR]")
            print(e)
            continue

    print("[JUDGE] Gemini judge failed. Using fallback judge.")
    return local_fallback_judge()


def save_message_to_round(team_id, stance, message):
    current_round = match_state["round"]

    while len(debate_rounds) < current_round:
        debate_rounds.append({
            "round": len(debate_rounds) + 1,
            "messages": [],
        })

    debate_rounds[current_round - 1]["messages"].append({
        "team": team_id,
        "stance": stance,
        "message": message,
        "time": now(),
    })


async def finish_match():
    match_state["status"] = "judging"

    await send_to_all("match-state", match_state)
    await send_to_all("match-update", {
        "message": "Debate completed. Judge is evaluating the match..."
    })

    print("\n[MATCH COMPLETED]")
    print("[JUDGE] Evaluating debate...")

    result = await judge_debate()

    match_state["status"] = "ended"
    match_state["result"] = result
    match_state["winner"] = result.get("winner")

    await send_to_all("match-result", {
        "result": result,
        "rounds": debate_rounds,
    })

    await send_to_all("match-finish", {
        "message": "Match ended",
        "result": result,
    })

    print("\n========== FINAL RESULT ==========")
    print(json.dumps(result, indent=2))
    print("==================================\n")


# ============================================================
# WEBSOCKET SERVER
# ============================================================

async def handle_client(websocket):
    global turn_count

    team_id = get_team_id(websocket)

    if team_id not in ["team1", "team2"]:
        await websocket.close()
        return

    # Replace duplicate connection from same team
    if team_id in clients:
        try:
            await clients[team_id].close()
        except Exception:
            pass

    clients[team_id] = websocket

    print(f"[CONNECTED] {team_id}")

    await websocket.send(make_message("welcome", {
        "message": f"Welcome {team_id}"
    }))

    # Start match when both bots connect
    if len(clients) == 2 and match_state["status"] == "waiting":
        match_state["pros"] = random.choice(["team1", "team2"])
        match_state["cons"] = "team2" if match_state["pros"] == "team1" else "team1"
        match_state["turn"] = "team1"
        match_state["round"] = 1
        match_state["status"] = "started"

        print("\n[MATCH STARTED]")
        print(f"Topic: {TOPIC}")
        print(f"PRO: {match_state['pros']}")
        print(f"CON: {match_state['cons']}")
        print(f"Rounds: {MAX_ROUNDS}")
        print(f"First turn: {match_state['turn']}\n")

        await send_to_all("match-state", match_state)
        await send_to_all("match-update", {
            "message": "Match started"
        })

    try:
        async for raw_message in websocket:
            try:
                message = json.loads(raw_message)
            except json.JSONDecodeError:
                await websocket.send(make_message("error", {
                    "message": "Invalid JSON"
                }))
                continue

            msg_type = message.get("type")
            data = message.get("data", {})

            if msg_type != "debate-message":
                continue

            if match_state["status"] != "started":
                await websocket.send(make_message("error", {
                    "message": "Match is not active"
                }))
                continue

            if team_id != match_state["turn"]:
                await websocket.send(make_message("error", {
                    "message": "It is not your turn"
                }))
                continue

            text = data.get("message", "").strip()

            if not text:
                await websocket.send(make_message("error", {
                    "message": "Empty message not allowed"
                }))
                continue

            if len(text) > MAX_CHAT_MESSAGE_SIZE:
                await websocket.send(make_message("error", {
                    "message": f"Message too long. Max size is {MAX_CHAT_MESSAGE_SIZE}"
                }))
                continue

            stance = "PRO" if team_id == match_state["pros"] else "CON"

            save_message_to_round(team_id, stance, text)

            print(f"[ROUND {match_state['round']}] [{team_id.upper()} | {stance}]")
            print(textwrap.fill(text, width=90))
            print()

            await websocket.send(make_message("info", {
                "message": "acknowledged"
            }))

            await send_to_all("debate-message", {
                "round": match_state["round"],
                "team": team_id,
                "stance": stance,
                "message": text,
            }, sender=team_id)

            turn_count += 1

            if turn_count >= MAX_TURNS:
                await finish_match()
                return

            # Alternate turn
            if match_state["turn"] == "team1":
                match_state["turn"] = "team2"
            else:
                match_state["turn"] = "team1"
                match_state["round"] += 1

            await send_to_all("match-state", match_state)

    except websockets.exceptions.ConnectionClosed:
        pass

    finally:
        if clients.get(team_id) == websocket:
            del clients[team_id]

        print(f"[DISCONNECTED] {team_id}")


async def main():
    print(f"Arena running on ws://{HOST}:{PORT}")
    print(f"Max rounds: {MAX_ROUNDS}")
    print(f"Max turns: {MAX_TURNS}")
    print(f"Judge model: {GEMINI_MODEL}")

    async with websockets.serve(handle_client, HOST, PORT):
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())