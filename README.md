# Mithu, the placement parrot

A voice agent that talks to a student right after a placement interview, in Hindi or English, and turns what they remember into a wall of question cards for juniors. Like a parrot, Mithu repeats only what he was told.

## Run
```bash
python -m venv .venv
.venv\Scripts\activate          # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # Mac/Linux: cp .env.example .env, then add your Groq key
python -m uvicorn app.main:app --reload
```
Open http://localhost:8000 in Chrome and allow the microphone. Run the tests with `python -m pytest -q` (no key needed).

## Two sides
- **Senior** (`/senior`): talks to Mithu after an interview and approves the cards.
- **Junior** (`/junior`): picks a company and sees its questions by round, filters by topic and marks what they have practised. Each company has its own link, such as `/junior#Capgemini`.

## How it works
1. The page records until you stop talking (volume-based silence check).
2. Groq Whisper turns the audio into text.
3. One chat call returns Mithu's next question, plus new or changed cards with the student's exact words as evidence.
4. Code ignores any card whose evidence is not in the student's words. The model can add or edit cards, never delete them.
5. Groq speaks English replies, and the beak follows the real loudness. Hindi, or a failed voice call, uses the browser's voice.
6. The student edits and approves the cards. Only then are they saved to SQLite. Their name is saved only if they tick the box.

| File | Job |
|---|---|
| `app/prompts.py` | All prompts |
| `app/llm.py` | Calls to Groq: speech to text, chat, text to speech |
| `app/agent.py` | Conversation, cards and evidence check |
| `app/store.py` | SQLite |
| `app/main.py` | Routes |
| `static/senior.js` | Microphone, voice, turn-taking, live cards |
| `static/junior.js` | Companies, rounds, topic filter, practised ticks |
| `static/common.js` | Shared by both pages |
| `static/style.css` | Design and animation |

## Left out on purpose
Login, merging questions that are worded differently (only identical wording is counted as a repeat), interrupting by voice (tap Mithu instead), and storing transcripts. Conversations are lost if the server restarts.

## Failure log
| Seen in a real test | Change |
|---|---|
| The speaker could not tell when it was their turn | Panel colour, label, chime and microphone meter |
| The voice sounded robotic | Groq voice for English, best available browser voice for Hindi |
| Mithu accepted "writing an essay" without asking the topic | The prompt now treats a category as not yet a question |
| The round was saved as "0" | The prompt asks for a short label |

Fonts: Baloo 2 and Hind, both under the SIL Open Font License (see `static/fonts`).
