import os
import random
import string

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from room_manager import create_room, join_room, get_room, end_room

app = FastAPI(title="MeetWise Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

AUDIO_STORE = "audio_store"
os.makedirs(AUDIO_STORE, exist_ok=True)
print(f"[startup] audio_store directory ready at: {os.path.abspath(AUDIO_STORE)}")


# ---------- helpers ----------

def generate_room_code(length: int = 6) -> str:
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=length))


# ---------- request bodies ----------

class CreateRoomRequest(BaseModel):
    host_name: str

class JoinRoomRequest(BaseModel):
    room_code: str
    name: str

class EndRoomRequest(BaseModel):
    room_code: str


# ---------- endpoints ----------

@app.get("/")
def root():
    print("[GET /] health check")
    return {"message": "Backend running"}


@app.post("/create-room")
def create_room_endpoint(request: CreateRoomRequest):
    room_code = generate_room_code()
    create_room(room_code, request.host_name)
    print(f"[POST /create-room] room '{room_code}' created by host '{request.host_name}'")
    return {"room_code": room_code}


@app.post("/join-room")
def join_room_endpoint(request: JoinRoomRequest):
    success = join_room(request.room_code, request.name)
    if not success:
        print(f"[POST /join-room] failed — room '{request.room_code}' not found or inactive")
        raise HTTPException(status_code=404, detail="Room not found or is no longer active")
    print(f"[POST /join-room] '{request.name}' joined room '{request.room_code}'")
    return {"success": True, "message": f"{request.name} joined room {request.room_code}"}


@app.get("/room/{room_code}")
def get_room_endpoint(room_code: str):
    room = get_room(room_code)
    if room is None:
        print(f"[GET /room/{room_code}] not found")
        raise HTTPException(status_code=404, detail="Room not found")
    print(f"[GET /room/{room_code}] returning details: {room}")
    return room


@app.post("/end-room")
def end_room_endpoint(request: EndRoomRequest):
    room = get_room(request.room_code)
    if room is None:
        print(f"[POST /end-room] room '{request.room_code}' not found")
        raise HTTPException(status_code=404, detail="Room not found")
    end_room(request.room_code)
    print(f"[POST /end-room] room '{request.room_code}' marked inactive")
    return {"success": True, "message": f"Room {request.room_code} ended"}


@app.post("/upload-audio")
async def upload_audio(
    room_code: str = Form(...),
    name: str = Form(...),
    file: UploadFile = File(...),
):
    room = get_room(room_code)
    if room is None:
        print(f"[POST /upload-audio] room '{room_code}' not found")
        raise HTTPException(status_code=404, detail="Room not found")

    room_dir = os.path.join(AUDIO_STORE, room_code)
    os.makedirs(room_dir, exist_ok=True)

    save_path = os.path.join(room_dir, f"{name}.webm")
    contents = await file.read()

    with open(save_path, "wb") as f:
        f.write(contents)

    print(f"[POST /upload-audio] saved audio for '{name}' in room '{room_code}' → {save_path} ({len(contents)} bytes)")
    return {"success": True, "saved_to": save_path}

# ── Summaries ──
summaries = {}

def save_summary(room_code: str, summary_data: dict) -> str:
    import uuid
    summary_id = "sum_" + uuid.uuid4().hex[:8]
    summaries[summary_id] = {
        "summary_id": summary_id,
        "room_code": room_code,
        **summary_data
    }
    room = get_room(room_code)
    if room:
        room["summary_id"] = summary_id
    return summary_id

def get_summary(summary_id: str):
    return summaries.get(summary_id)