"""
main.py — FastAPI application with all API endpoints for MeetWise AI.
"""

import os
import random
import string

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel

import room_manager as rm
from gemini_service import process_meeting

app = FastAPI(title="MeetWise AI", description="Meetings end. Clarity begins.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

AUDIO_STORE = "audio_store"
SUMMARIES_DIR = "summaries"
os.makedirs(AUDIO_STORE, exist_ok=True)
os.makedirs(SUMMARIES_DIR, exist_ok=True)


# ──────────── Helpers ────────────

def _room_code(length: int = 6) -> str:
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=length))


def _summary_id() -> str:
    return rm._gen_id("sum")


# ──────────── Request Models ────────────

class WorkspaceCreate(BaseModel):
    name: str

class WorkspaceJoin(BaseModel):
    workspace_id: str
    user_name: str

class TeamCreate(BaseModel):
    workspace_id: str
    team_name: str

class RoomCreate(BaseModel):
    workspace_id: str
    team_id: str
    meeting_type: str  # standup | planning | review | general
    host_name: str

class RoomJoin(BaseModel):
    room_code: str
    participant_name: str


# ──────────── Workspace Endpoints ────────────

@app.post("/api/workspace/create")
def create_workspace(body: WorkspaceCreate):
    result = rm.create_workspace(body.name)
    print(f"[api] workspace created: {result}")
    return result


@app.post("/api/workspace/join")
def join_workspace(body: WorkspaceJoin):
    result = rm.join_workspace(body.workspace_id, body.user_name)
    if result is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return result


# ──────────── Team Endpoints ────────────

@app.post("/api/teams/create")
def create_team(body: TeamCreate):
    result = rm.create_team(body.workspace_id, body.team_name)
    if result is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return result


@app.get("/api/teams/{workspace_id}")
def get_teams(workspace_id: str):
    teams_list = rm.get_teams_for_workspace(workspace_id)
    return {"teams": teams_list}


# ──────────── Room Endpoints ────────────

@app.post("/api/rooms/create")
def create_room(body: RoomCreate):
    code = _room_code()
    result = rm.create_room(code, body.workspace_id, body.team_id,
                            body.meeting_type, body.host_name)
    if result is None:
        raise HTTPException(status_code=404, detail="Team not found")
    print(f"[api] room created: {code} by {body.host_name}")
    return result


@app.post("/api/rooms/join")
def join_room(body: RoomJoin):
    result = rm.join_room(body.room_code, body.participant_name)
    if result is None:
        raise HTTPException(status_code=404, detail="Room not found or inactive")
    print(f"[api] {body.participant_name} joined room {body.room_code}")
    return result


@app.get("/api/rooms/{room_code}/status")
def room_status(room_code: str):
    status = rm.get_room_status(room_code)
    if status is None:
        raise HTTPException(status_code=404, detail="Room not found")
    return status


# ──────────── Audio Upload ────────────

@app.post("/api/audio/upload")
async def upload_audio(
    room_code: str = Form(...),
    participant_id: str = Form(...),
    audio: UploadFile = File(...),
):
    room = rm.get_room(room_code)
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found")

    # Find participant name from ID
    participant = room["participants"].get(participant_id)
    if participant is None:
        raise HTTPException(status_code=404, detail="Participant not found in room")

    participant_name = participant["name"]

    # Save audio file
    room_dir = os.path.join(AUDIO_STORE, room_code)
    os.makedirs(room_dir, exist_ok=True)
    save_path = os.path.join(room_dir, f"{participant_name}.webm")

    contents = await audio.read()
    with open(save_path, "wb") as f:
        f.write(contents)

    # Track upload count
    count = rm.record_upload(room_code)
    print(f"[api] audio uploaded: {participant_name} in room {room_code} ({len(contents)} bytes) — upload {count}/{len(room['participants'])}")

    return {
        "status": "uploaded",
        "filename": f"{participant_name}.webm",
    }


# ──────────── End Meeting + Summarization ────────────

@app.post("/api/rooms/{room_code}/end")
async def end_meeting(room_code: str):
    room = rm.get_room(room_code)
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found")

    # Mark room as ended
    rm.end_room(room_code)
    print(f"[api] room {room_code} ended, starting Gemini pipeline...")

    # Run the Gemini pipeline (blocking for hackathon)
    try:
        summary_data = await process_meeting(room_code, room)
    except Exception as e:
        print(f"[api] Gemini pipeline failed: {e}")
        raise HTTPException(status_code=500, detail=f"AI processing failed: {str(e)}")

    # Save the summary
    sum_id = _summary_id()
    rm.save_summary(
        summary_id=sum_id,
        team_id=room["team_id"],
        workspace_id=room["workspace_id"],
        room_code=room_code,
        summary_data=summary_data,
    )

    print(f"[api] summary saved: {sum_id}")
    return {
        "status": "complete",
        "summary_id": sum_id,
        "summary": summary_data,
    }


# ──────────── Summary Endpoints ────────────

@app.get("/api/summaries/{summary_id}")
def get_summary(summary_id: str):
    s = rm.get_summary(summary_id)
    if s is None:
        raise HTTPException(status_code=404, detail="Summary not found")
    return s


@app.get("/api/summaries/team/{team_id}")
def get_team_summaries(team_id: str):
    return rm.get_summaries_for_team(team_id)


@app.get("/api/summaries/workspace/{workspace_id}")
def get_workspace_summaries(workspace_id: str):
    return rm.get_summaries_for_workspace(workspace_id)


@app.get("/api/summaries/{summary_id}/download")
def download_summary(summary_id: str):
    md = rm.get_summary_as_markdown(summary_id)
    if md is None:
        raise HTTPException(status_code=404, detail="Summary not found")
    return PlainTextResponse(
        content=md,
        media_type="text/markdown",
        headers={
            "Content-Disposition": f'attachment; filename="meeting-summary-{summary_id}.md"'
        },
    )


# ──────────── Serve Frontend ────────────

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")


# Serve index.html at root
@app.get("/")
def serve_index():
    return FileResponse("static/index.html")
