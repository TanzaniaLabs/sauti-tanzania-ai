"""Real-Time Voice Conversation WebSocket endpoint (Phase 8)."""

import base64
import json
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.asr.asr_engine import asr_registry
from app.services.conversation.engine import generate_conversational_reply, infer_emotion_and_cues
from app.services.interview.engine import DEFAULT_TZ_OPENING, process_interview_turn
from app.services.tts.tts_engine import synthesize_wav_bytes

router = APIRouter(tags=["Real-Time Voice"])


@router.websocket("/ws/voice/{session_id}")
async def voice_websocket(websocket: WebSocket, session_id: str):
    """
    Real-time bidirectional voice protocol:
    Client sends JSON frames:
      - {"type": "ping"} -> {"type": "pong"}
      - {"type": "barge_in"} -> {"type": "interrupted_ack", ...}
      - {"type": "audio_chunk", "audio_base64": "...", "file_ext": "wav", "hint_text": "...", "language_preference": "sw-TZ", "voice_id": "tz-dar-amina-v1"}
      - {"type": "text_turn", "text": "...", "language_preference": "sw-TZ", "voice_id": "tz-dar-amina-v1"}
    Server responds with ASR transcript, AI reply, TTS audio base64, and measured latency_ms.
    """
    await websocket.accept()
    session_context = {}
    history = []
    interview_state = None
    interview_config = None

    await websocket.send_json(
        {
            "type": "session_ready",
            "session_id": session_id,
            "message": "Sauti Tanzania AI imeunganishwa. Unaweza kuanza kuzungumza.",
        }
    )

    try:
        while True:
            raw_msg = await websocket.receive_text()
            try:
                msg = json.loads(raw_msg)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "detail": "Invalid JSON frame"})
                continue

            msg_type = msg.get("type")
            if msg_type == "ping":
                await websocket.send_json({"type": "pong", "session_id": session_id})
                continue

            if msg_type == "barge_in":
                await websocket.send_json(
                    {
                        "type": "interrupted_ack",
                        "session_id": session_id,
                        "status": "playback_stopped",
                    }
                )
                continue

            if msg_type == "start_interview":
                interview_config = {
                    "title": msg.get("title", "Real-Time AI Interview"),
                    "interview_type": msg.get("interview_type", "employment"),
                    "questions_json": msg.get("questions", []),
                    "follow_up_rules_json": msg.get("follow_up_rules", {"min_words": 6}),
                }
                interview_state = {
                    "status": "awaiting_consent",
                    "consent_granted": False,
                    "current_question_index": 0,
                    "answers_json": [],
                }
                voice_id = msg.get("voice_id", "tz-dar-amina-v1")
                opening_wav = synthesize_wav_bytes(DEFAULT_TZ_OPENING, voice_id=voice_id)
                facial = infer_emotion_and_cues("", DEFAULT_TZ_OPENING, False)
                await websocket.send_json(
                    {
                        "type": "voice_response",
                        "session_id": session_id,
                        "source_type": "interview_opening",
                        "user_transcript": "",
                        "asr_confidence": 1.0,
                        "ai_reply": DEFAULT_TZ_OPENING,
                        "language": "sw-TZ",
                        "needs_clarification": False,
                        "emotion": facial["emotion"],
                        "facial_cues": facial,
                        "interview_status": "awaiting_consent",
                        "tts_audio_base64": base64.b64encode(opening_wav).decode("ascii"),
                        "latency_ms": 0.0,
                    }
                )
                continue

            t_start = time.perf_counter()
            lang_pref = msg.get("language_preference", "sw-TZ")
            voice_id = msg.get("voice_id", "tz-dar-amina-v1")

            if msg_type == "audio_chunk":
                audio_b64 = msg.get("audio_base64", "")
                if not audio_b64:
                    await websocket.send_json(
                        {"type": "error", "detail": "Empty audio_base64"}
                    )
                    continue
                audio_bytes = base64.b64decode(audio_b64)
                asr_res = asr_registry.transcribe_bytes(
                    audio_bytes,
                    file_ext=msg.get("file_ext", "wav"),
                    engine=msg.get("engine", "whisper"),
                    hint_text=msg.get("hint_text"),
                )
                user_text = asr_res.transcript
                asr_conf = asr_res.confidence
                if asr_res.uncertain_warning and not user_text:
                    await websocket.send_json(
                        {
                            "type": "silence_detected",
                            "session_id": session_id,
                            "snr_db": asr_res.snr_db,
                        }
                    )
                    continue
            elif msg_type == "text_turn":
                user_text = (msg.get("text") or "").strip()
                asr_conf = 1.0
                if not user_text:
                    continue
            elif msg_type == "livestream_chat":
                viewer = (msg.get("viewer_name") or "Mtazamaji").strip()
                comment = (msg.get("comment") or "").strip()
                if not comment:
                    continue
                user_text = f"{viewer} anasema kwenye chat: {comment}"
                asr_conf = 1.0
            else:
                await websocket.send_json(
                    {"type": "error", "detail": f"Unsupported frame type: {msg_type}"}
                )
                continue

            if interview_state is not None and interview_config is not None:
                iv_out = process_interview_turn(
                    session_state=interview_state,
                    config=interview_config,
                    participant_text=user_text,
                )
                interview_state = {
                    "status": iv_out["status"],
                    "consent_granted": iv_out["consent_granted"],
                    "current_question_index": iv_out["current_question_index"],
                    "answers_json": iv_out["answers_json"],
                }
                reply_text = iv_out["ai_message"]
                facial = infer_emotion_and_cues(user_text, reply_text, False)
                ai_out = {
                    "reply": reply_text,
                    "language": lang_pref,
                    "needs_clarification": False,
                    "emotion": facial["emotion"],
                    "facial_cues": facial,
                }
                iv_status = iv_out["status"]
            else:
                ai_out = await generate_conversational_reply(
                    user_text=user_text,
                    language_preference=lang_pref,
                    session_context=session_context,
                    history=history,
                    viewer_name=msg.get("viewer_name") if msg_type == "livestream_chat" else None,
                    character_style=msg.get("character_style", "corporate"),
                )
                session_context = ai_out["updated_context"]
                iv_status = None

            history.append({"role": "user", "content": user_text})
            history.append({"role": "assistant", "content": ai_out["reply"]})

            tts_wav = synthesize_wav_bytes(ai_out["reply"], voice_id=voice_id)
            total_latency_ms = round((time.perf_counter() - t_start) * 1000, 2)

            await websocket.send_json(
                {
                    "type": "voice_response",
                    "session_id": session_id,
                    "source_type": msg_type,
                    "viewer_name": msg.get("viewer_name"),
                    "user_transcript": user_text,
                    "asr_confidence": asr_conf,
                    "ai_reply": ai_out["reply"],
                    "language": ai_out["language"],
                    "needs_clarification": ai_out["needs_clarification"],
                    "emotion": ai_out.get("emotion", "warm"),
                    "facial_cues": ai_out.get("facial_cues", {}),
                    "interview_status": iv_status,
                    "tts_audio_base64": base64.b64encode(tts_wav).decode("ascii"),
                    "latency_ms": total_latency_ms,
                }
            )
    except WebSocketDisconnect:
        return
