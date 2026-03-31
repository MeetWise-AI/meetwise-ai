# gemini_service.py
import os
import json
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

model = genai.GenerativeModel("gemini-1.5-flash")


def transcribe_audio(audio_path: str, speaker_name: str) -> str:
    """Send an audio file to Gemini and get back a transcription."""
    print(f"[gemini] transcribing audio for '{speaker_name}' from {audio_path}")

    audio_file = genai.upload_file(audio_path)

    prompt = f"""You are a meeting transcription engine optimized for Indian English speakers.

Transcribe the following audio. The speaker's name is {speaker_name}.

Rules:
- Transcribe exactly what is said
- If the speaker uses Hindi or Hinglish words, write them in Roman script
  and add an English translation in parentheses if the meaning is not obvious
- Handle Indian English accents and pronunciations accurately
- Keep meaningful filler words like "accha", "haan", "theek hai"
- Remove pure noise, ums, uhs
- Do NOT add timestamps

Return ONLY the transcription text. No headers, no labels, no explanations."""

    response = model.generate_content([prompt, audio_file])
    transcript = response.text.strip()
    print(f"[gemini] transcription done for '{speaker_name}': {len(transcript)} chars")
    return transcript


def merge_transcripts(transcripts: dict[str, str]) -> str:
    """Combine per-speaker transcripts into one block."""
    merged = ""
    for speaker, text in transcripts.items():
        merged += f"=== {speaker.upper()} ===\n{text}\n\n"
    return merged.strip()


def summarize_meeting(merged_transcript: str, meeting_type: str, participants: list[str]) -> dict:
    """Send merged transcript to Gemini and get a structured summary."""
    print(f"[gemini] summarizing meeting ({meeting_type}, {len(participants)} participants)")

    participant_list = ", ".join(participants)

    prompt = f"""You are a meeting summarization engine for Indian tech teams.

Below is a transcript from a {meeting_type} meeting.
Participants: {participant_list}

This summary will be shared with OTHER teams who were NOT in this meeting.
Write it so that someone reading this for the first time can fully understand
what was discussed and decided without needing to ask anyone.

Be specific:
- Don't say "discussed the design" — say "decided on card-based layout inspired by Stripe"
- Don't say "someone will handle it" — say "Sneha will handle mobile responsiveness"
- Include context for WHY decisions were made, not just WHAT

Meeting type context:
- standup: focus on blockers, today's priorities, help needed
- planning: focus on scope, ownership, timelines
- review: focus on feedback, approvals, changes requested
- general: balanced coverage of all topics

Respond ONLY with valid JSON. No markdown backticks, no explanation outside the JSON.
Use this exact format:

{{
    "meeting_title": "Auto-generated descriptive title",
    "meeting_type": "{meeting_type}",
    "participants": {json.dumps(participants)},
    "executive_summary": "3-5 sentences. A busy person reads ONLY this.",
    "key_decisions": [
        {{
            "decision": "What was decided",
            "context": "Why or what alternatives were discussed",
            "decided_by": "Who proposed or decided"
        }}
    ],
    "action_items": [
        {{
            "task": "Specific actionable task",
            "owner": "Person responsible",
            "deadline": "If mentioned, else Not set",
            "priority": "high / medium / low"
        }}
    ],
    "cross_team_dependencies": [
        {{
            "dependency": "What is needed from another team",
            "team_needed": "Which team if identifiable",
            "urgency": "blocking / needed soon / nice to have"
        }}
    ],
    "unresolved_items": [
        "Topics raised but not concluded"
    ],
    "detailed_notes": "Longer narrative for those who want full depth"
}}"""

    response = model.generate_content(prompt + "\n\nTRANSCRIPT:\n" + merged_transcript)
    raw = response.text.strip()

    # Strip markdown backticks if Gemini wraps the JSON
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
    if raw.endswith("```"):
        raw = raw.rsplit("```", 1)[0]
    raw = raw.strip()

    try:
        summary = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"[gemini] JSON parse error: {e}")
        print(f"[gemini] raw response: {raw[:500]}")
        # Return a fallback structure so the app doesn't crash
        summary = {
            "meeting_title": "Meeting Summary",
            "meeting_type": meeting_type,
            "participants": participants,
            "executive_summary": raw[:500],
            "key_decisions": [],
            "action_items": [],
            "cross_team_dependencies": [],
            "unresolved_items": [],
            "detailed_notes": raw
        }

    print(f"[gemini] summary generated: {summary.get('meeting_title', 'untitled')}")
    return summary


def process_meeting(room_code: str, room_data: dict) -> dict:
    """
    Full pipeline: transcribe each participant → merge → summarize.
    Called by the end-meeting endpoint in main.py.
    """
    print(f"[gemini] processing meeting for room {room_code}")

    participants = room_data.get("participants", [])
    meeting_type = room_data.get("meeting_type", "general")

    # Step 1: Transcribe each participant's audio
    transcripts = {}
    for name in participants:
        audio_path = os.path.join("audio_store", room_code, f"{name}.webm")
        if os.path.exists(audio_path):
            transcript = transcribe_audio(audio_path, name)
            transcripts[name] = transcript
        else:
            print(f"[gemini] WARNING: no audio file for '{name}' at {audio_path}")

    if not transcripts:
        return {
            "meeting_title": "Empty Meeting",
            "meeting_type": meeting_type,
            "participants": participants,
            "executive_summary": "No audio was recorded for this meeting.",
            "key_decisions": [],
            "action_items": [],
            "cross_team_dependencies": [],
            "unresolved_items": [],
            "detailed_notes": ""
        }

    # Step 2: Merge transcripts
    merged = merge_transcripts(transcripts)
    print(f"[gemini] merged transcript: {len(merged)} chars")

    # Step 3: Summarize
    summary = summarize_meeting(merged, meeting_type, list(transcripts.keys()))

    return summary