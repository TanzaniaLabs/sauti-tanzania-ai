"""Local MuseTalk neural talking-head engine for NAIMA AI.

Runs 100% locally on Apple Silicon (MPS), CUDA, or CPU without paid third-party APIs.
Supports MuseTalk v1.5 / v1.0 latent-space lip-syncing using the cloned MuseTalk repo,
with pure-PyTorch/OpenCV face detection fallback so MMLab (mmcv/mmpose) is not required.
"""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Workspace paths
BACKEND_DIR = Path(__file__).resolve().parents[3]
PROJECT_ROOT = BACKEND_DIR.parent
NAIMA_ROOT = PROJECT_ROOT.parent
MUSETALK_REPO = NAIMA_ROOT / "MuseTalk"
MUSETALK_MODELS_DIR = MUSETALK_REPO / "models"
AVATARS_PUBLIC_DIR = PROJECT_ROOT / "frontend" / "public" / "avatars"
GENERATED_VIDEOS_DIR = BACKEND_DIR / "generated_videos"

BG_COLORS: Dict[str, Tuple[int, int, int]] = {
    "wine": (74, 16, 32),   # #4a1020 RGB
    "gray": (43, 47, 56),   # #2b2f38 RGB
}


def _ensure_musetalk_on_path() -> bool:
    if MUSETALK_REPO.exists():
        repo_str = str(MUSETALK_REPO)
        if repo_str not in sys.path:
            sys.path.insert(0, repo_str)
        return True
    return False


def _detect_device() -> str:
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
        if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            return "mps"
    except Exception:
        pass
    return "cpu"


def _check_deps() -> Dict[str, bool]:
    deps: Dict[str, bool] = {}
    for mod in ("torch", "diffusers", "transformers", "cv2", "librosa", "einops", "omegaconf", "huggingface_hub"):
        try:
            __import__(mod)
            deps[mod] = True
        except Exception:
            deps[mod] = False
    deps["ffmpeg"] = shutil.which("ffmpeg") is not None
    return deps


def _required_weights_status() -> Tuple[bool, List[str], str]:
    """Check whether MuseTalk v1.5 (preferred) or v1.0 weights exist locally."""
    v15_unet = MUSETALK_MODELS_DIR / "musetalkV15" / "unet.pth"
    v15_cfg = MUSETALK_MODELS_DIR / "musetalkV15" / "musetalk.json"
    v10_unet = MUSETALK_MODELS_DIR / "musetalk" / "pytorch_model.bin"
    v10_cfg = MUSETALK_MODELS_DIR / "musetalk" / "musetalk.json"

    version = "v15" if (v15_unet.exists() and v15_cfg.exists()) else ("v1" if (v10_unet.exists() and v10_cfg.exists()) else "none")

    missing: List[str] = []
    if version == "none":
        missing.extend([
            "models/musetalkV15/unet.pth",
            "models/musetalkV15/musetalk.json",
        ])

    vae_dir = MUSETALK_MODELS_DIR / "sd-vae"
    if not (vae_dir / "config.json").exists() or not (
        (vae_dir / "diffusion_pytorch_model.bin").exists()
        or (vae_dir / "diffusion_pytorch_model.safetensors").exists()
    ):
        missing.extend(["models/sd-vae/config.json", "models/sd-vae/diffusion_pytorch_model.bin"])

    whisper_dir = MUSETALK_MODELS_DIR / "whisper"
    if not (whisper_dir / "config.json").exists() or not (
        (whisper_dir / "pytorch_model.bin").exists()
        or (whisper_dir / "model.safetensors").exists()
    ):
        missing.extend(["models/whisper/config.json", "models/whisper/pytorch_model.bin"])

    return len(missing) == 0, missing, version


class MuseTalkEngine:
    """Singleton wrapper around local MuseTalk inference."""

    def __init__(self) -> None:
        self._loaded = False
        self._device_name = _detect_device()
        self._vae = None
        self._unet = None
        self._pe = None
        self._whisper = None
        self._audio_processor = None
        self._version = "v15"
        GENERATED_VIDEOS_DIR.mkdir(parents=True, exist_ok=True)

    def get_status(self) -> Dict[str, Any]:
        repo_present = MUSETALK_REPO.exists()
        deps = _check_deps()
        weights_ready, missing_weights, version = _required_weights_status()
        all_deps = all(deps.values())
        return {
            "engine": "musetalk",
            "repo_present": repo_present,
            "repo_path": str(MUSETALK_REPO),
            "device": self._device_name,
            "deps_installed": deps,
            "all_deps_ready": all_deps,
            "weights_ready": weights_ready,
            "model_version": version,
            "missing_weights": missing_weights,
            "loaded": self._loaded,
            "ready": repo_present and all_deps and weights_ready,
        }

    def download_weights(self) -> Dict[str, Any]:
        """Download required MuseTalk v1.5, sd-vae-ft-mse, and whisper-tiny weights from HuggingFace."""
        os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
        from huggingface_hub import hf_hub_download

        MUSETALK_MODELS_DIR.mkdir(parents=True, exist_ok=True)
        targets = [
            ("TMElyralab/MuseTalk", "musetalkV15/musetalk.json", MUSETALK_MODELS_DIR),
            ("TMElyralab/MuseTalk", "musetalkV15/unet.pth", MUSETALK_MODELS_DIR),
            ("stabilityai/sd-vae-ft-mse", "config.json", MUSETALK_MODELS_DIR / "sd-vae"),
            ("stabilityai/sd-vae-ft-mse", "diffusion_pytorch_model.bin", MUSETALK_MODELS_DIR / "sd-vae"),
            ("openai/whisper-tiny", "config.json", MUSETALK_MODELS_DIR / "whisper"),
            ("openai/whisper-tiny", "pytorch_model.bin", MUSETALK_MODELS_DIR / "whisper"),
            ("openai/whisper-tiny", "preprocessor_config.json", MUSETALK_MODELS_DIR / "whisper"),
        ]
        downloaded: List[str] = []
        for repo_id, filename, local_dir in targets:
            local_dir.mkdir(parents=True, exist_ok=True)
            hf_hub_download(
                repo_id=repo_id,
                filename=filename,
                local_dir=str(local_dir),
            )
            downloaded.append(f"{repo_id}/{filename}")
        return {"ok": True, "downloaded": downloaded, "status": self.get_status()}

    def _load_models(self) -> None:
        if self._loaded:
            return
        if not _ensure_musetalk_on_path():
            raise RuntimeError(f"MuseTalk repository not found at {MUSETALK_REPO}")

        weights_ready, missing, version = _required_weights_status()
        if not weights_ready:
            raise RuntimeError(f"MuseTalk weights missing: {', '.join(missing)}")

        import torch
        from transformers import WhisperModel
        from musetalk.models.vae import VAE
        from musetalk.models.unet import UNet, PositionalEncoding
        from musetalk.utils.audio_processor import AudioProcessor

        device = torch.device(self._device_name)
        self._version = version

        if version == "v15":
            unet_cfg = str(MUSETALK_MODELS_DIR / "musetalkV15" / "musetalk.json")
            unet_weights = str(MUSETALK_MODELS_DIR / "musetalkV15" / "unet.pth")
        else:
            unet_cfg = str(MUSETALK_MODELS_DIR / "musetalk" / "musetalk.json")
            unet_weights = str(MUSETALK_MODELS_DIR / "musetalk" / "pytorch_model.bin")

        vae_path = str(MUSETALK_MODELS_DIR / "sd-vae")
        whisper_path = str(MUSETALK_MODELS_DIR / "whisper")

        vae = VAE(model_path=vae_path, use_float16=False)
        vae.device = device
        vae.vae = vae.vae.to(device).eval()

        unet = UNet(unet_config=unet_cfg, model_path=unet_weights, use_float16=False, device=device)
        unet.model = unet.model.to(device).eval()

        pe = PositionalEncoding(d_model=384).to(device).eval()

        audio_processor = AudioProcessor(feature_extractor_path=whisper_path)
        whisper = WhisperModel.from_pretrained(whisper_path).to(device).eval()
        whisper.requires_grad_(False)

        self._vae = vae
        self._unet = unet
        self._pe = pe
        self._audio_processor = audio_processor
        self._whisper = whisper
        self._loaded = True
        logger.info("MuseTalk %s loaded on device=%s", version, self._device_name)

    def _prepare_avatar_frame(self, character_style: str, avatar_bg: str) -> Path:
        """Composite transparent character PNG onto studio background (or use JPG) into a 720p canvas."""
        import cv2
        import numpy as np
        from PIL import Image

        out_path = GENERATED_VIDEOS_DIR / f"ref_{character_style}_{avatar_bg}.png"
        png_path = AVATARS_PUBLIC_DIR / f"{character_style}.png"
        jpg_path = AVATARS_PUBLIC_DIR / f"{character_style}.jpg"
        src_path = png_path if png_path.exists() else jpg_path
        if not src_path.exists():
            raise FileNotFoundError(f"Avatar image not found for style '{character_style}' in {AVATARS_PUBLIC_DIR}")

        target_w, target_h = 720, 720
        bg_rgb = BG_COLORS.get(avatar_bg, BG_COLORS["wine"])
        canvas = Image.new("RGB", (target_w, target_h), bg_rgb)

        fg = Image.open(src_path).convert("RGBA")
        scale = (target_h * 0.94) / fg.height
        new_w = int(fg.width * scale)
        new_h = int(fg.height * scale)
        fg_resized = fg.resize((new_w, new_h), Image.Resampling.LANCZOS)
        offset_x = (target_w - new_w) // 2
        offset_y = target_h - new_h
        canvas.paste(fg_resized, (offset_x, offset_y), fg_resized)
        canvas.save(out_path)
        return out_path

    def _detect_face_bbox(self, frame_bgr) -> Tuple[int, int, int, int]:
        """Detect face bounding box using bundled MuseTalk FaceAlignment or OpenCV Haar cascade."""
        import cv2
        import numpy as np

        h, w = frame_bgr.shape[:2]
        try:
            _ensure_musetalk_on_path()
            from musetalk.utils.face_detection import FaceAlignment, LandmarksType

            fa_device = "cuda" if self._device_name == "cuda" else "cpu"
            fa = FaceAlignment(LandmarksType._2D, flip_input=False, device=fa_device)
            preds = fa.get_detections_for_batch(np.asarray([frame_bgr]))
            if preds and preds[0] is not None:
                x1, y1, x2, y2 = [int(v) for v in preds[0]]
                return (max(0, x1), max(0, y1), min(w, x2), min(h, y2))
        except Exception as exc:
            logger.warning("FaceAlignment fallback to Haar cascade: %s", exc)

        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(80, 80))
        if len(faces) > 0:
            x, y, fw, fh = max(faces, key=lambda b: b[2] * b[3])
            return (int(x), int(y), int(x + fw), int(y + fh))

        # Portrait center fallback
        return (int(w * 0.28), int(h * 0.14), int(w * 0.72), int(h * 0.58))

    def _blend_face(self, body_bgr, face_bgr, bbox: Tuple[int, int, int, int]):
        """Smoothly blend the generated lower-face/jaw region onto the reference frame."""
        import cv2
        import numpy as np

        x1, y1, x2, y2 = bbox
        fw, fh = max(1, x2 - x1), max(1, y2 - y1)
        resized_face = cv2.resize(face_bgr, (fw, fh), interpolation=cv2.INTER_LANCZOS4)

        mask = np.zeros((fh, fw), dtype=np.float32)
        cx, cy = fw // 2, int(fh * 0.62)
        rx, ry = max(1, int(fw * 0.42)), max(1, int(fh * 0.34))
        cv2.ellipse(mask, (cx, cy), (rx, ry), 0, 0, 360, 1.0, -1)
        mask = cv2.GaussianBlur(mask, (21, 21), 0)
        mask_3 = np.repeat(mask[:, :, None], 3, axis=2)

        out = body_bgr.copy()
        roi = out[y1:y2, x1:x2].astype(np.float32)
        blended = resized_face.astype(np.float32) * mask_3 + roi * (1.0 - mask_3)
        out[y1:y2, x1:x2] = np.clip(blended, 0, 255).astype(np.uint8)
        return out

    async def synthesize_speech_audio(self, text: str, out_wav: Path, voice: str = "sw-TZ-RehemaNeural") -> Path:
        """Synthesize Swahili/English speech locally using edge-tts + ffmpeg (no paid API)."""
        import edge_tts

        mp3_tmp = out_wav.with_suffix(".mp3")
        communicate = edge_tts.Communicate(text=text, voice=voice)
        await communicate.save(str(mp3_tmp))
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(mp3_tmp), "-ar", "16000", "-ac", "1", str(out_wav)],
            check=True,
            capture_output=True,
        )
        if mp3_tmp.exists():
            mp3_tmp.unlink()
        return out_wav

    def generate_talking_video(
        self,
        audio_path: Path,
        character_style: str = "corporate",
        avatar_bg: str = "wine",
        fps: int = 25,
    ) -> Path:
        """Run local MuseTalk inference and return the generated MP4 path."""
        import cv2
        import numpy as np
        import torch

        self._load_models()
        device = torch.device(self._device_name)

        ref_img_path = self._prepare_avatar_frame(character_style, avatar_bg)
        frame_bgr = cv2.imread(str(ref_img_path))
        bbox = self._detect_face_bbox(frame_bgr)
        x1, y1, x2, y2 = bbox

        crop_bgr = frame_bgr[y1:y2, x1:x2]
        crop_resized = cv2.resize(crop_bgr, (256, 256), interpolation=cv2.INTER_LANCZOS4)

        input_latent = self._vae.get_latents_for_unet(crop_resized)
        input_latent = input_latent.to(device=device, dtype=self._unet.model.dtype)

        whisper_input_features, librosa_length = self._audio_processor.get_audio_feature(str(audio_path))
        whisper_chunks = self._audio_processor.get_whisper_chunk(
            whisper_input_features,
            device,
            self._unet.model.dtype,
            self._whisper,
            librosa_length,
            fps=fps,
            audio_padding_length_left=2,
            audio_padding_length_right=2,
        )

        cache_key = hashlib.sha256(
            f"{character_style}:{avatar_bg}:{audio_path.stat().st_mtime_ns}:{audio_path.stat().st_size}".encode()
        ).hexdigest()[:16]
        final_mp4 = GENERATED_VIDEOS_DIR / f"musetalk_{character_style}_{avatar_bg}_{cache_key}.mp4"
        if final_mp4.exists():
            return final_mp4

        with tempfile.TemporaryDirectory() as tmp_dir:
            raw_mp4 = Path(tmp_dir) / "silent.mp4"
            h, w = frame_bgr.shape[:2]
            writer = cv2.VideoWriter(str(raw_mp4), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))

            timesteps = torch.tensor([0], device=device)
            batch_size = 4
            with torch.no_grad():
                for start in range(0, len(whisper_chunks), batch_size):
                    w_batch = whisper_chunks[start : start + batch_size]
                    if isinstance(w_batch, list):
                        w_batch = torch.stack(w_batch)
                    w_batch = w_batch.to(device=device, dtype=self._unet.model.dtype)
                    b = w_batch.shape[0]
                    latents = input_latent.repeat(b, 1, 1, 1)
                    audio_feat = self._pe(w_batch)
                    pred_latents = self._unet.model(latents, timesteps, encoder_hidden_states=audio_feat).sample
                    recon_faces = self._vae.decode_latents(pred_latents)
                    for face_bgr in recon_faces:
                        composited = self._blend_face(frame_bgr, face_bgr, bbox)
                        writer.write(composited)
            writer.release()

            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(raw_mp4),
                    "-i",
                    str(audio_path),
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-shortest",
                    str(final_mp4),
                ],
                check=True,
                capture_output=True,
            )
        return final_mp4


musetalk_engine = MuseTalkEngine()
