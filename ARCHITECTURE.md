# Sauti Tanzania AI — System Architecture & Pipeline Teardown

This document maps every module in the **Sauti Tanzania AI** repository (`TanzaniaLabs/sauti-tanzania-ai`), showing how the real-time voice, emotion, livestream chat, AI interview, and expressive avatar pipeline works end-to-end.

## 1. Real-Time Voice & Avatar Pipeline

```text
Microphone / Livestream Chat
        │
        ▼
[1] Audio Normalization & VAD (backend/app/services/asr/audio_processor.py)
        │  16kHz mono float32, energy-based silence separation, SNR & speed estimate
        ▼
[2] Tanzanian Swahili ASR (backend/app/services/asr/asr_engine.py + tanzanian_lexicon.py)
        │  Whisper / SAUTI ASR / DVoice Swahili adapters, code-switching & regional tags,
        │  uncertainty flagging (never invents words on unclear/noisy audio)
        ▼
[3] Conversational Intelligence + Emotion Engine (backend/app/services/conversation/engine.py)
        │  Tanzanian Kiswahili + Swahili-English context memory, clarification detection,
        │  character_style (corporate | pop_culture | glam_bold),
        │  infer_emotion_and_cues -> emotion, smile_intensity, eyebrow_raise, energy_level
        ▼
[4] Tanzanian Swahili TTS (backend/app/services/tts/tts_engine.py)
        │  Voice selection (Amina, Juma, Neema), prosody & question intonation, WAV streaming
        ▼
[5] WebSocket Protocol (/ws/voice/{session_id} in backend/app/api/routes/ws.py)
        │  Supports: audio_chunk, text_turn, livestream_chat, barge_in (interruption), ping
        ▼
[6] Expressive Avatar Stage (frontend/src/components/AIAvatarStage.tsx)
           3 character presets (Corporate, Pop Culture, Glam/Bold) + Custom Face Upload,
           Web Audio API AnalyserNode lip-sync, eye blinking, head tilt, emotion pill
```

## 2. Core Modules

- **Foundation & Security**:
  - `backend/app/core/config.py` — Environment-driven configuration
  - `backend/app/core/database.py` — Async SQLAlchemy (PostgreSQL/Supabase or SQLite fallback)
  - `backend/app/core/security.py` — JWT auth, 5-role RBAC, Fernet encryption at rest
  - `backend/app/core/cache.py` — Redis session/rate-limit store with in-memory fallback
  - `backend/app/services/storage.py` — Encrypted audio storage
- **AI Interview & Reporting**:
  - `backend/app/services/interview/engine.py` — Consent opening, one-question-at-a-time flow, follow-ups, repeat/correction, human-reviewable summaries
  - `backend/app/services/reporting/exporter.py` — PDF, CSV, Excel (`.xlsx`), JSON exports
- **Dataset & Fine-Tuning**:
  - `backend/app/api/routes/dataset.py` — Admin dataset upload, metadata, reviewer approval, consented export
  - `backend/app/services/training/pipeline.py` — Consent gate, speaker-disjoint split, WER/CER & regional evaluation, manual promotion gate
- **Frontend**:
  - `frontend/src/app/page.tsx` — Apple macOS/iOS frosted-glass dashboard, Live Studio, Livestream Chat Reader, AI Interview, Dataset & Analytics
  - `frontend/src/components/AIAvatarStage.tsx` — 3 character presets, custom face upload, audio-driven facial movement
