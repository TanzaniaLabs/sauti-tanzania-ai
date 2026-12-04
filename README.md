# Sauti Tanzania AI

Production-ready conversational voice AI platform specializing in **Tanzanian Kiswahili** and **Swahili-English code-switching**, built for livestreams (TikTok, Meta), AI-powered interviews, Q&A sessions, and continuous speech dataset curation.

## Architecture

- **Frontend (`frontend/`)**: Next.js, React, TypeScript, Tailwind CSS
- **Backend (`backend/`)**: Python, FastAPI, REST API, WebSocket real-time voice streaming
- **Database & Cache**: PostgreSQL (SQLAlchemy async) + Redis session/rate-limit store (with local SQLite + in-memory fallbacks for rapid local development)
- **Speech & AI Modules**:
  - **ASR (`app/services/asr/`)**: Audio normalization, VAD/silence detection, multi-model benchmarking (Whisper, SAUTI ASR, DVoice Swahili ASR), code-switching & regional vocabulary recognition, uncertainty flagging, human correction workflow
  - **Training (`app/services/training/`)**: Dataset validation, speaker-disjoint train/val/test splitting, Whisper-compatible fine-tuning pipeline, WER/CER/regional/code-switch evaluation, manual model promotion gate
  - **Conversation (`app/services/conversation/`)**: Configurable LLM engine with Tanzanian Kiswahili context, memory, clarification, and code-switching
  - **Interview (`app/services/interview/`)**: Structured & unstructured AI interviewer with consent opening, one-question-at-a-time flow, intelligent follow-ups, repeat/correction support, and human-reviewable reports
  - **TTS (`app/services/tts/`)**: Pluggable Tanzanian Swahili TTS with speed, pause, question intonation, English code-switch pronunciation, streaming chunks, and native speaker evaluation
  - **Reporting (`app/services/reporting/`)**: PDF, CSV, Excel (`.xlsx`), and JSON exports with ASR confidence kept strictly separate from human judgment
  - **Security & PDPA (`app/core/security.py`, `app/services/storage.py`)**: JWT + RBAC, rate limiting, encrypted audio storage, audit logs, consent records, retention & deletion workflows

## Quick Start

### Backend
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

### Tests
```bash
cd backend
.venv/bin/pytest -v
```
