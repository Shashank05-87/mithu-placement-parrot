"""HTTP routes. Conversations live in memory; only approved questions are saved."""
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, llm, store

load_dotenv()
app = FastAPI(title="Placement Debrief")
app.mount("/static", StaticFiles(directory="static"), name="static")
sessions: dict[str, agent.Debrief] = {}
MAX_AUDIO = 10 * 1024 * 1024


@app.exception_handler(llm.LLMError)
def llm_failed(_: Request, e: llm.LLMError):
    return JSONResponse({"detail": str(e)}, status_code=502)


def _get(sid: str) -> agent.Debrief:
    if sid not in sessions:
        raise HTTPException(404, "This conversation has ended. Start a new one.")
    return sessions[sid]


class Start(BaseModel):
    name: str = Field(min_length=1, max_length=30, pattern=r"\S")


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    topic: str = Field("Other", max_length=30)


class Approved(BaseModel):
    company: str = Field(min_length=1, max_length=100, pattern=r"\S")
    role: str = Field("", max_length=100)
    round: str = Field("", max_length=100)
    show_name: bool = False
    questions: list[Question] = Field(min_length=1, max_length=50)


@app.get("/")
def home():
    return FileResponse("static/index.html")


@app.get("/senior")
def senior():
    return FileResponse("static/senior.html")


@app.get("/junior")
def junior():
    return FileResponse("static/junior.html")


@app.post("/session")
def start(body: Start):
    sid = uuid4().hex
    sessions[sid] = agent.Debrief(name=" ".join(body.name.split()))
    return {"id": sid, "reply": sessions[sid].line}


@app.post("/session/{sid}/turn")
def turn(sid: str, audio: UploadFile = File(...)):
    d = _get(sid)
    data = audio.file.read(MAX_AUDIO + 1)
    if len(data) > MAX_AUDIO:
        raise HTTPException(413, "That recording is too long.")
    text = llm.transcribe(data, audio.filename or "turn.webm", audio.content_type or "audio/webm")
    if not text:
        d.line = "Sorry, I didn't catch that. Could you repeat it?"
        return {"heard": "", "reply": d.line, "done": False, **d.notes()}
    reply, done = agent.next_reply(d, text)
    return {"heard": text, "reply": reply, "done": done, **d.notes()}


@app.get("/session/{sid}/voice")
def voice(sid: str):
    """Audio for the agent's latest line. 204 tells the page to use the browser's voice instead."""
    text = _get(sid).line
    if not text.isascii() and any("\u0900" <= ch <= "\u097f" for ch in text) or len(text) > 200:
        return Response(status_code=204)
    return Response(llm.speak(text), media_type="audio/wav")


@app.post("/session/{sid}/save")
def save(sid: str, a: Approved):
    d = _get(sid)
    count = store.save(a.company, a.role, a.round, d.name if a.show_name else "",
                       [q.model_dump() for q in a.questions])
    del sessions[sid]  # the transcript is not kept, and the same debrief cannot be saved twice
    return {"saved": count}


@app.get("/companies")
def companies():
    return store.companies()


@app.get("/companies/questions")
def company_questions(name: str):
    return store.for_company(name)
