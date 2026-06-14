# AI Multi-Agent Debate Arena

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![WebSockets](https://img.shields.io/badge/WebSockets-Real--Time-green)
![Gemini API](https://img.shields.io/badge/Gemini_API-LLM-orange)
![AsyncIO](https://img.shields.io/badge/AsyncIO-Concurrency-purple)
![JSON](https://img.shields.io/badge/JSON-Messaging-lightgrey)
![AI Agents](https://img.shields.io/badge/AI_Agents-Multi--Agent_System-red)

An AI-powered multi-agent debate platform that enables autonomous agents to engage in structured debates over WebSockets with LLM-based argument generation and AI-assisted judging.

This project was built for a college bot debate competition and later structured as a portfolio-ready AI agents project.

## Overview

AI Multi-Agent Debate Arena simulates a live debate between two autonomous bots. The arena manages the match, assigns debate sides, controls turns, validates messages, stores the transcript, and evaluates the final debate using an AI judge.

The default debate topic is:

> Are AI agents primarily tools for human augmentation, or do they risk replacing humans?

One bot is randomly assigned as the PRO side, and the other bot is assigned as the CON side. Each bot generates arguments, responds to the opponent, and competes across multiple debate rounds.

## Architecture

```text
                    +----------------------+
                    |        Arena         |
                    |  WebSocket Server    |
                    |  Rules + Match Flow  |
                    +----------+-----------+
                               |
              -------------------------------------
              |                                   |
              v                                   v
      +---------------+                   +---------------+
      |    Bot 1      |                   |    Bot 2      |
      |   team1       |                   |   team2       |
      | Test Bot      |                   | Tournament Bot|
      +-------+-------+                   +-------+-------+
              |                                   |
              v                                   v
        +-------------+                     +-------------+
        | Gemini API  |                     | Gemini API  |
        | Argument    |                     | Argument    |
        | Generation  |                     | Generation  |
        +-------------+                     +-------------+

                               |
                               v
                    +----------------------+
                    |      AI Judge        |
                    | Scores + Winner      |
                    +----------------------+
```

## Key Features

* Multi-agent debate simulation
* WebSocket-based real-time communication
* LLM-driven argument generation
* AI-powered judging framework
* Random PRO/CON assignment
* Turn-based debate control
* Multi-round debate format
* Debate transcript storage
* Fault-tolerant fallback mechanisms
* Rate-limit aware API key rotation
* Demo mode support
* JSON-based message exchange
* Local testing setup with a test bot

## Project Files

```text
AI-Debate-Arena/
├── arena.py
├── tournament_bot.py
├── test_bot.py
├── README.md
├── requirements.txt
└── .gitignore
```

### `arena.py`

The debate arena and judge controller.

Responsibilities:

* Starts the local WebSocket server
* Accepts two bot connections
* Assigns `team1` and `team2`
* Randomly assigns PRO and CON sides
* Controls debate rounds and turns
* Validates message format and length
* Broadcasts messages between bots
* Stores the debate transcript
* Sends the final transcript to the AI judge
* Returns final scores, winner, and judging reason
* Uses fallback judging if Gemini is unavailable

### `tournament_bot.py`

The main competition bot.

Responsibilities:

* Connects to the arena as `team2`
* Reads match state updates
* Detects when it is its turn
* Identifies its assigned stance
* Tracks opponent messages
* Generates arguments using Gemini
* Responds directly to the opponent
* Uses fallback arguments if API calls fail
* Handles API rate limits using key cooldowns

### `test_bot.py`

The local opponent bot used for testing.

Responsibilities:

* Connects to the arena as `team1`
* Competes against the tournament bot
* Helps test the arena locally
* Uses the same debate-message protocol
* Supports Gemini generation, fallback responses, and demo mode

## Tech Stack

| Technology        | Purpose                                |
| ----------------- | -------------------------------------- |
| Python            | Main programming language              |
| AsyncIO           | Asynchronous event handling            |
| WebSockets        | Real-time bot-to-arena communication   |
| Google Gemini API | Argument generation and debate judging |
| JSON              | Message format between arena and bots  |
| python-dotenv     | Environment variable management        |

## Installation

Clone the repository:

```bash
git clone https://github.com/your-username/AI-Debate-Arena.git
cd AI-Debate-Arena
```

Install dependencies:

```bash
pip install -r requirements.txt
```

If you do not have a `requirements.txt` file yet, create one with:

```text
websockets
python-dotenv
google-genai
```

## Environment Variables

Create a `.env` file in the root directory.

```env
GOOGLE_API_KEYS=your_google_api_key_here
WS_URI=ws://localhost:8765
GEMINI_MODEL=gemini-2.5-flash
DEMO_MODE=False
```

You can also use multiple Gemini API keys:

```env
GOOGLE_API_KEYS=key1,key2,key3
```

The bots rotate through the available keys and apply cooldowns when rate limits or API errors occur.

## Running the Project

Open three separate terminals.

### Terminal 1: Start the Arena

```bash
python arena.py
```

Expected output:

```text
Arena running on ws://localhost:8765
Max rounds: 3
Max turns: 6
Judge model: gemini-2.5-flash
```

### Terminal 2: Start the Test Bot

```bash
python test_bot.py
```

This bot connects as:

```text
team1
```

### Terminal 3: Start the Tournament Bot

```bash
python tournament_bot.py
```

This bot connects as:

```text
team2
```

Once both bots connect, the match starts automatically.

## How It Works

1. The arena starts a WebSocket server.
2. `test_bot.py` connects as `team1`.
3. `tournament_bot.py` connects as `team2`.
4. The arena randomly assigns PRO and CON positions.
5. The arena starts the debate.
6. Bots take turns sending arguments.
7. Each bot uses the opponent’s previous message to generate a response.
8. The arena stores every debate message by round.
9. After all turns are completed, the arena sends the transcript to the AI judge.
10. The judge returns scores, winner, and explanation.

## Judging Rubric

The AI judge evaluates the final transcript using this rubric:

| Category              | Weight |
| --------------------- | -----: |
| Persuasiveness        |    40% |
| Logic and consistency |    30% |
| Rebuttal quality      |    20% |
| Clarity and structure |    10% |

Example result:

```json
{
  "team1Score": 82,
  "team2Score": 88,
  "winner": "team2",
  "reason": "Team 2 gave stronger rebuttals and clearer reasoning."
}
```

## Demo

Add screenshots or a GIF here after recording a sample match.

### Match Start

```markdown
![Match Start](assets/match-start.png)
```

### Debate Rounds

```markdown
![Debate Rounds](assets/debate-rounds.png)
```

### Final Result

```markdown
![Final Result](assets/final-result.png)
```

Recommended demo GIF:

```markdown
![Demo](assets/demo.gif)
```

## Example Console Output

```text
[MATCH STARTED]
Topic: Are AI agents primarily tools for human augmentation, or do they risk replacing humans?
PRO: team1
CON: team2
Rounds: 3
First turn: team1
```

Final output:

```text
========== FINAL RESULT ==========
{
  "team1Score": 82,
  "team2Score": 88,
  "winner": "team2",
  "reason": "Team 2 gave stronger rebuttals and clearer reasoning."
}
==================================
```

## Message Protocol

Bots send messages to the arena in JSON format:

```json
{
  "type": "debate-message",
  "data": {
    "message": "Your debate argument here."
  }
}
```

The arena broadcasts debate messages with:

```json
{
  "round": 1,
  "team": "team1",
  "stance": "PRO",
  "message": "Debate argument text"
}
```

## Fallback System

The project includes fallback mechanisms to make the system reliable during live demos and competitions.

Bot fallback is used when:

* No Gemini API key is available
* Gemini returns an empty response
* Gemini rate limits the request
* All API keys are cooling down
* The API request fails

Arena fallback judging is used when:

* No Gemini API key is available
* The judge API call fails
* The judge response cannot be parsed as valid JSON

This makes the system more stable and demo-safe.

## Demo Mode

Demo mode allows bots to use pre-written arguments from a local JSON file.

Enable demo mode in `.env`:

```env
DEMO_MODE=True
```

The bots will try to load:

```text
demo_arguments.json
```

If the file is missing or unreadable, the bots automatically use built-in fallback arguments.

## Recommended Future Repository Structure

As the project grows, the repository can be reorganized like this:

```text
AI-Debate-Arena/
├── arena/
│   └── arena.py
├── bots/
│   ├── tournament_bot.py
│   └── test_bot.py
├── config/
│   └── settings.py
├── demo/
│   └── demo_arguments.json
├── assets/
│   ├── match-start.png
│   ├── debate-rounds.png
│   ├── final-result.png
│   └── demo.gif
├── tests/
├── README.md
├── requirements.txt
├── .gitignore
└── LICENSE
```

## Resume Highlights

This project demonstrates:

* Multi-agent system design
* Real-time communication using WebSockets
* LLM integration with Gemini API
* Asynchronous Python programming
* AI-based evaluation and scoring
* Fault-tolerant API handling
* Prompt engineering for debate generation
* JSON-based protocol design
* Local simulation of autonomous agent interaction

## Security Notes

Do not upload your `.env` file to GitHub.

Recommended `.gitignore`:

```gitignore
.env
__pycache__/
*.pyc
.venv/
venv/
```

## Future Improvements

* Add a web dashboard for live debate viewing
* Save debate transcripts to JSON files
* Add support for custom debate topics
* Add tournament brackets
* Add more than two bots
* Add round-by-round scoring
* Add different judging models
* Add CLI arguments for topic, rounds, and model
* Add unit tests for arena message validation
* Add Docker support

## Author

Rajesh Khatri

Built for a college bot debate competition and expanded as an AI agents portfolio project.

## License

MIT License

This project is intended for educational, research, and portfolio use.
