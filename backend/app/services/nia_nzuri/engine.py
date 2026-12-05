"""Integration wrapper for the NIA NZURI Swahili Speech-to-Speech (S2S) PyTorch model."""

import os
from pathlib import Path
from typing import Any, Dict, Optional

import torch

from app.services.nia_nzuri.tokenizer import SwahiliAudioCodec
from app.services.nia_nzuri.transformer import SwahiliS2STransformer


class NiaNzuriS2SEngine:
    def __init__(self) -> None:
        if torch.cuda.is_available():
            self.device = torch.device("cuda")
        elif torch.backends.mps.is_available():
            self.device = torch.device("mps")
        else:
            self.device = torch.device("cpu")

        self.codec: Optional[SwahiliAudioCodec] = None
        self.model: Optional[SwahiliS2STransformer] = None
        self.active_checkpoint: str = "Uninitialized (no .pt checkpoint found)"
        self._loaded = False

    def load(self) -> None:
        if self._loaded:
            return
        self.codec = SwahiliAudioCodec().to(self.device).eval()
        self.model = SwahiliS2STransformer(num_tokens=1024, num_codebooks=4).to(self.device)

        # Look for trained checkpoints in both local ./checkpoints and ~/Downloads/NIA NZURI/checkpoints
        search_dirs = [
            Path(__file__).resolve().parents[3] / "checkpoints",
            Path("/Users/newholland/Downloads/NIA NZURI/checkpoints"),
        ]
        found_pt: Optional[Path] = None
        for d in search_dirs:
            if d.exists():
                pts = sorted(d.glob("*.pt"))
                if pts:
                    found_pt = pts[-1]
                    break

        if found_pt is not None:
            ckpt = torch.load(str(found_pt), map_location=self.device)
            self.model.load_state_dict(ckpt["model_state_dict"])
            self.active_checkpoint = str(found_pt)

        self.model.eval()
        self._loaded = True

    def status(self) -> Dict[str, Any]:
        self.load()
        return {
            "engine": "NIA NZURI SwahiliS2STransformer + SwahiliAudioCodec",
            "device": str(self.device).upper(),
            "torch_version": torch.__version__,
            "checkpoint": self.active_checkpoint,
            "num_tokens": 1024,
            "num_codebooks": 4,
            "d_model": 256,
        }

    def run_s2s_forward_test(self, duration_sec: float = 1.0) -> Dict[str, Any]:
        """Run a live PyTorch forward pass through SwahiliAudioCodec + SwahiliS2STransformer."""
        self.load()
        assert self.codec is not None and self.model is not None
        n_samples = max(1600, int(16000 * duration_sec))
        waveform = torch.randn(1, n_samples, device=self.device)
        with torch.no_grad():
            tokens = self.codec.encode_to_tokens(waveform)
            src = tokens[:, : max(2, tokens.shape[1] // 2), :]
            tgt = tokens[:, : max(2, tokens.shape[1] // 2), :]
            logits = self.model(src, tgt)
        return {
            "device": str(self.device).upper(),
            "checkpoint": self.active_checkpoint,
            "input_waveform_shape": list(waveform.shape),
            "audio_tokens_shape": list(tokens.shape),
            "codebook_heads": len(logits),
            "logits_shape_per_head": list(logits[0].shape),
        }


nia_nzuri_engine = NiaNzuriS2SEngine()
