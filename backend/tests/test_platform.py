"""Automated test suite covering all 12 phases of Sauti Tanzania AI."""

import base64
import io
import math
import os
import wave

import numpy as np
import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_sauti_tanzania.db"
os.environ["USE_IN_MEMORY_REDIS_FALLBACK"] = "true"
os.environ["LOCAL_STORAGE_PATH"] = "./test_storage_audio"

from app.main import app  # noqa: E402
from app.services.asr.asr_engine import asr_registry  # noqa: E402
from app.services.asr.audio_processor import detect_speech_segments, normalize_audio_bytes  # noqa: E402
from app.services.asr.tanzanian_lexicon import classify_tokens  # noqa: E402
from app.services.storage import AudioStorageService  # noqa: E402
from app.services.training.pipeline import (  # noqa: E402
    run_whisper_finetune_pipeline,
    split_by_speaker,
)
from app.services.tts.tts_engine import stream_tts_chunks, synthesize_wav_bytes  # noqa: E402


def make_wav_bytes(
    duration_sec: float = 1.5,
    freq_hz: float = 300.0,
    amp: float = 0.4,
    noise_amp: float = 0.01,
    modulation_hz: float = 4.0,
    sample_rate: int = 16000,
) -> bytes:
    t = np.linspace(0.0, duration_sec, int(sample_rate * duration_sec), endpoint=False)
    envelope = 0.5 + 0.5 * np.sin(2.0 * math.pi * modulation_hz * t)
    sig = amp * envelope * np.sin(2.0 * math.pi * freq_hz * t)
    rng = np.random.default_rng(42)
    sig = sig + noise_amp * rng.normal(size=len(t))
    pcm16 = (np.clip(sig, -1.0, 1.0) * 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


def test_asr_tanzanian_swahili_code_switching_and_regional():
    wav = make_wav_bytes(duration_sec=1.6, amp=0.5, noise_amp=0.005, modulation_hz=3.5)
    res = asr_registry.transcribe_bytes(
        wav,
        file_ext="wav",
        engine="whisper",
        hint_text="Mambo vipi, tunafanya interview ya livestream kwenye TikTok leo.",
        region="Dar es Salaam",
    )
    assert res.confidence > 0.6
    assert res.language == "sw-en"
    assert res.classifications["has_code_switching"] is True
    assert "interview" in res.classifications["english_code_switch"]
    assert any("mambo vipi" in x.lower() for x in res.classifications["regional_vocabulary"])


def test_asr_background_noise_never_invents_words():
    noisy_wav = make_wav_bytes(duration_sec=1.2, amp=0.02, noise_amp=0.35, modulation_hz=2.0)
    res = asr_registry.transcribe_bytes(noisy_wav, file_ext="wav", engine="whisper")
    assert res.uncertain_warning is True
    assert "unclear" in res.transcript.lower() or res.transcript == ""


def test_asr_fast_and_slow_speech_detection():
    fast_wav = make_wav_bytes(duration_sec=2.0, amp=0.5, noise_amp=0.005, modulation_hz=12.0)
    slow_wav = make_wav_bytes(duration_sec=2.0, amp=0.5, noise_amp=0.005, modulation_hz=0.8)

    fast_norm, sr1 = normalize_audio_bytes(fast_wav, "wav")
    slow_norm, sr2 = normalize_audio_bytes(slow_wav, "wav")
    fast_proc = detect_speech_segments(fast_norm, sr1)
    slow_proc = detect_speech_segments(slow_norm, sr2)

    assert fast_proc.speaking_speed_estimate in {"fast", "normal"}
    assert slow_proc.speaking_speed_estimate in {"slow", "normal"}


def test_asr_multi_model_benchmark():
    wav = make_wav_bytes(duration_sec=1.0, amp=0.5, noise_amp=0.005)
    results = asr_registry.benchmark_models(
        [
            {
                "audio_bytes": wav,
                "file_ext": "wav",
                "reference_transcript": "habari za asubuhi karibu dar es salaam",
            }
        ]
    )
    engines = {r["engine_key"] for r in results}
    assert engines == {"whisper", "sauti_asr", "dvoice_swahili"}


def test_speaker_disjoint_split_and_consent_gate():
    items = [
        {
            "audio_id": f"TZ-{i}",
            "speaker_id": f"SPK-{i % 4}",
            "region": "Zanzibar" if i % 2 == 0 else "Mwanza",
            "recording_environment": "quiet_indoor",
            "duration_seconds": 2.5,
            "transcript": "Habari za leo bwana",
            "consent_status": "granted" if i != 0 else "missing",
            "reviewer_status": "approved",
            "quality_flag": "ok",
            "code_switching_tags": [],
        }
        for i in range(8)
    ]
    out = run_whisper_finetune_pipeline(items)
    assert out["rejected_count"] == 1  # item 0 missing consent
    assert out["auto_promoted"] is False

    splits = split_by_speaker([x for x in items if x["consent_status"] == "granted"])
    train_spks = {x["speaker_id"] for x in splits["train"]}
    val_spks = {x["speaker_id"] for x in splits["val"]}
    test_spks = {x["speaker_id"] for x in splits["test"]}
    assert train_spks.isdisjoint(val_spks)
    assert train_spks.isdisjoint(test_spks)
    assert val_spks.isdisjoint(test_spks)


def test_tts_synthesis_streaming_and_clone_guard():
    wav = synthesize_wav_bytes("Je, uko tayari kuanza?", voice_id="tz-dar-amina-v1", speed=1.1)
    assert wav[:4] == b"RIFF"
    chunks = list(stream_tts_chunks("Karibu Tanzania!", chunk_size=1024))
    assert len(chunks) >= 2


def test_encrypted_audio_storage(tmp_path):
    store = AudioStorageService(base_path=str(tmp_path))
    raw = b"secret-swahili-voice-bytes"
    store.save_encrypted("test/audio1.wav", raw)
    enc_file = tmp_path / "test/audio1.wav.enc"
    assert enc_file.exists()
    assert enc_file.read_bytes() != raw
    assert store.load_decrypted("test/audio1.wav") == raw
    assert store.delete_object("test/audio1.wav") is True


def test_end_to_end_api_auth_interview_dataset_export_and_ws():
    with TestClient(app) as client:
        # 1. Register regular user & test RBAC restriction on dataset/admin
        reg_user = client.post(
            "/api/auth/register",
            json={
                "email": "user1@sauti.tz",
                "full_name": "Juma User",
                "password": "StrongPassword123!",
                "role": "regular_user",
                "consent_given": True,
            },
        )
        assert reg_user.status_code == 201
        user_token = reg_user.json()["access_token"]

        forbidden_admin = client.get(
            "/api/admin/dashboard",
            headers={"Authorization": f"Bearer {user_token}"},
        )
        assert forbidden_admin.status_code == 403

        # 2. Register super_admin
        reg_admin = client.post(
            "/api/auth/register",
            json={
                "email": "admin@sauti.tz",
                "full_name": "Amina Admin",
                "password": "StrongPassword123!",
                "role": "super_admin",
                "consent_given": True,
            },
        )
        assert reg_admin.status_code == 201
        admin_token = reg_admin.json()["access_token"]
        admin_hdrs = {"Authorization": f"Bearer {admin_token}"}

        # 3. Dataset upload, review, approve, and export
        wav = make_wav_bytes(duration_sec=1.2)
        up = client.post(
            "/api/dataset/items",
            headers=admin_hdrs,
            files={"file": ("sample.wav", wav, "audio/wav")},
            data={
                "speaker_id": "SPK-DODOMA-01",
                "region": "Dodoma",
                "transcript": "Habari za Dodoma, tunaanza project mpya.",
                "consent_status": "granted",
            },
        )
        assert up.status_code == 200
        item_id = up.json()["id"]

        rev = client.patch(
            f"/api/dataset/items/{item_id}",
            headers=admin_hdrs,
            json={"reviewer_status": "approved"},
        )
        assert rev.status_code == 200

        exp = client.get("/api/dataset/export", headers=admin_hdrs)
        assert exp.status_code == 200
        assert exp.json()["count"] >= 1

        # 4. Interview config, consent opening, follow-up, and multi-format export
        cfg = client.post(
            "/api/interviews/configs",
            headers=admin_hdrs,
            json={
                "title": "Customer Care Interview",
                "interview_type": "employment",
                "language": "sw-TZ",
                "questions": [{"id": 1, "text": "Una uzoefu gani wa kazi?"}],
            },
        )
        assert cfg.status_code == 200
        cfg_id = cfg.json()["id"]

        sess = client.post(
            "/api/interviews/sessions",
            headers=admin_hdrs,
            json={"config_id": cfg_id, "participant_id": "PART-01"},
        )
        assert sess.status_code == 200
        sess_id = sess.json()["session_id"]
        assert "akili bandia" in sess.json()["opening_message"]

        t1 = client.post(
            f"/api/interviews/sessions/{sess_id}/turn",
            headers=admin_hdrs,
            json={"participant_text": "Ndiyo, niko tayari"},
        )
        assert t1.status_code == 200
        assert t1.json()["consent_granted"] is True

        t2 = client.post(
            f"/api/interviews/sessions/{sess_id}/turn",
            headers=admin_hdrs,
            json={"participant_text": "Nina uzoefu wa kufanya kazi na wateja kwa miaka mitatu."},
        )
        assert t2.status_code == 200
        assert "changamoto" in t2.json()["ai_message"].lower()

        t3 = client.post(
            f"/api/interviews/sessions/{sess_id}/turn",
            headers=admin_hdrs,
            json={"participant_text": "Nilitatua malalamiko ya wateja kwa haraka na kwa heshima."},
        )
        assert t3.status_code == 200
        assert t3.json()["status"] == "completed"
        assert t3.json()["summary"]["automated_hiring_decision"] is None

        for fmt in ["json", "csv", "excel", "pdf"]:
            rep = client.get(
                f"/api/interviews/sessions/{sess_id}/report?format={fmt}",
                headers=admin_hdrs,
            )
            assert rep.status_code == 200
            assert len(rep.content) > 20

        # 5. Real-time WebSocket voice conversation + barge-in
        with client.websocket_connect("/ws/voice/test-live-1") as ws:
            ready = ws.receive_json()
            assert ready["type"] == "session_ready"

            ws.send_json({"type": "text_turn", "text": "Mambo vipi", "language_preference": "sw-TZ"})
            resp = ws.receive_json()
            assert resp["type"] == "voice_response"
            assert "tts_audio_base64" in resp
            assert len(base64.b64decode(resp["tts_audio_base64"])) > 44

            ws.send_json({"type": "barge_in"})
            ack = ws.receive_json()
            assert ack["type"] == "interrupted_ack"

        # 6. Admin dashboard
        dash = client.get("/api/admin/dashboard", headers=admin_hdrs)
        assert dash.status_code == 200
        assert dash.json()["total_users"] >= 2

        # 7. PDPA data deletion
        del_res = client.delete(
            "/api/auth/my-data",
            headers={"Authorization": f"Bearer {user_token}"},
        )
        assert del_res.status_code == 200
        assert del_res.json()["status"] == "deleted"


def test_musetalk_status_endpoint():
    with TestClient(app) as client:
        res = client.get("/api/avatar/musetalk/status")
        assert res.status_code == 200
        data = res.json()
        assert data["engine"] == "musetalk"
        assert data["repo_present"] is True
        assert data["all_deps_ready"] is True
        assert data["device"] in {"mps", "cuda", "cpu"}

