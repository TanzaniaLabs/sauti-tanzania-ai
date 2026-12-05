"use client";

import React, { useEffect, useRef, useState } from "react";
import { ImagePlus, RotateCcw, Sparkles, Video, Volume2 } from "lucide-react";

export type CharacterStyle = "corporate" | "pop_culture" | "glam_bold";

export interface FacialCues {
  emotion?: string;
  smile_intensity?: number;
  eyebrow_raise?: number;
  energy_level?: number;
}

interface AIAvatarStageProps {
  isSpeaking: boolean;
  isListening?: boolean;
  speechPulse?: number; // Increments on every spoken word boundary for realistic lip-sync
  audioElement: HTMLAudioElement | null;
  facialCues: FacialCues;
  activeReplyText: string;
  characterStyle: CharacterStyle;
  onChangeCharacterStyle: (style: CharacterStyle) => void;
}

export const CHARACTER_PRESETS: Record<
  CharacterStyle,
  { name: string; subtitle: string; outfitLabel: string; accent: string; ring: string; mouthTop: number; mouthLeft: number }
> = {
  corporate: {
    name: "Nia",
    subtitle: "Corporate Interviewer",
    outfitLabel: "Corporate",
    accent: "from-slate-700 to-slate-900",
    ring: "ring-sky-400/50",
    mouthTop: 0.25,
    mouthLeft: 0.51,
  },
  pop_culture: {
    name: "Ada",
    subtitle: "Pop Culture & Live",
    outfitLabel: "Pop Culture",
    accent: "from-fuchsia-600/40 to-amber-500/30",
    ring: "ring-fuchsia-400/60",
    mouthTop: 0.25,
    mouthLeft: 0.51,
  },
  glam_bold: {
    name: "Mapenzi",
    subtitle: "Glam & Bold Studio",
    outfitLabel: "Glam Style",
    accent: "from-rose-600/40 to-emerald-500/30",
    ring: "ring-rose-400/60",
    mouthTop: 0.25,
    mouthLeft: 0.51,
  },
};

const EMOTION_BADGES: Record<string, { label: string; emoji: string; color: string }> = {
  warm: { label: "Warm & Friendly", emoji: "😊", color: "bg-emerald-500/20 text-emerald-300 border-emerald-400/30" },
  excited: { label: "Excited", emoji: "🤩", color: "bg-amber-500/20 text-amber-300 border-amber-400/30" },
  empathetic: { label: "Empathetic", emoji: "💛", color: "bg-rose-500/20 text-rose-300 border-rose-400/30" },
  curious: { label: "Curious", emoji: "🤔", color: "bg-sky-500/20 text-sky-300 border-sky-400/30" },
  thoughtful: { label: "Thoughtful", emoji: "✨", color: "bg-violet-500/20 text-violet-300 border-violet-400/30" },
};

export default function AIAvatarStage({
  isSpeaking,
  isListening = false,
  speechPulse = 0,
  facialCues,
  activeReplyText,
  characterStyle,
  onChangeCharacterStyle,
}: AIAvatarStageProps) {
  const [customFaceUrl, setCustomFaceUrl] = useState<string | null>(null);
  const [showLipOverlay, setShowLipOverlay] = useState(true);
  const [mouthYPercent, setMouthYPercent] = useState(25);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);
  const isSpeakingRef = useRef(isSpeaking);
  const isListeningRef = useRef(isListening);
  const facialCuesRef = useRef(facialCues);
  const mouthYRef = useRef(mouthYPercent);
  const showLipRef = useRef(showLipOverlay);
  const wordPulseEnergyRef = useRef(0);

  isSpeakingRef.current = isSpeaking;
  isListeningRef.current = isListening;
  facialCuesRef.current = facialCues;
  mouthYRef.current = mouthYPercent;
  showLipRef.current = showLipOverlay;

  // Spike mouth/jaw energy on every spoken word boundary
  useEffect(() => {
    if (speechPulse > 0) {
      wordPulseEnergyRef.current = 1.0;
    }
  }, [speechPulse]);

  const basePath = process.env.NEXT_PUBLIC_BASE_PATH || "";
  const preset = CHARACTER_PRESETS[characterStyle];
  const activeImageSrc = customFaceUrl || `${basePath}/avatars/${characterStyle}.jpg`;

  useEffect(() => {
    setMouthYPercent(Math.round(CHARACTER_PRESETS[characterStyle].mouthTop * 100));
    try {
      const saved = localStorage.getItem(`sauti_custom_ai_face_${characterStyle}`);
      setCustomFaceUrl(saved || null);
    } catch {
      setCustomFaceUrl(null);
    }
  }, [characterStyle]);

  useEffect(() => {
    const image = new Image();
    image.crossOrigin = "anonymous";
    image.src = activeImageSrc;
    image.onload = () => {
      imgRef.current = image;
    };
  }, [activeImageSrc]);

  // Real-time 60fps AI Video Persona Canvas Renderer (jaw/lip displacement + head nod/tilt + blinks)
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let rafId = 0;
    let lastBlink = performance.now();
    let blinking = false;

    const renderFrame = (now: number) => {
      const w = canvas.width;
      const h = canvas.height;
      const t = now / 1000;
      const speaking = isSpeakingRef.current;
      const listening = isListeningRef.current;

      // Natural blink every ~3.2s
      if (!blinking && now - lastBlink > 3200) {
        blinking = true;
        lastBlink = now;
      } else if (blinking && now - lastBlink > 130) {
        blinking = false;
      }

      // Decay word-boundary pulse smoothly for natural syllable cadence
      wordPulseEnergyRef.current *= 0.86;
      const syllableWave = speaking
        ? Math.max(
            wordPulseEnergyRef.current,
            0.25 + 0.55 * Math.abs(Math.sin(t * 10.5)) * Math.abs(Math.cos(t * 4.1))
          )
        : 0;

      const breathY = Math.sin(t * 1.4) * 1.8;
      const energy = facialCuesRef.current.energy_level ?? 0.6;
      const browRaise = facialCuesRef.current.eyebrow_raise ?? 0.35;

      // Head & upper-body movement matching 52.mov / 052.mov:
      // expressive side tilt + emphasis nod while talking, attentive lean/nod while listening
      const tiltRad = speaking
        ? Math.sin(t * 1.9) * (0.018 + energy * 0.014) + Math.cos(t * 0.9) * 0.008
        : listening
        ? Math.sin(t * 1.2) * 0.012
        : Math.sin(t * 0.6) * 0.005;

      const nodY = speaking
        ? Math.sin(t * 3.6) * (2.2 + browRaise * 2.2)
        : listening
        ? Math.sin(t * 2.1) * 1.4
        : 0;

      const zoom = speaking
        ? 1.024 + syllableWave * 0.012
        : listening
        ? 1.018
        : 1.01 + Math.sin(t * 1.4) * 0.003;

      ctx.clearRect(0, 0, w, h);

      if (imgRef.current) {
        const img = imgRef.current;
        const scale = Math.max(w / img.width, h / img.height);
        const drawW = img.width * scale;
        const drawH = img.height * scale;

        ctx.save();
        ctx.translate(w / 2, h / 2 + breathY + nodY);
        ctx.rotate(tiltRad);
        ctx.scale(zoom, zoom);

        // Draw full portrait
        ctx.drawImage(img, -drawW / 2, -h / 2, drawW, drawH);

        // Realistic jaw/lower-lip displacement when speaking (moves her actual chin/lower lip down slightly)
        if (showLipRef.current && speaking && syllableWave > 0.08) {
          const mouthCanvasY = -h / 2 + h * (mouthYRef.current / 100);
          const jawDrop = syllableWave * 4.5;

          // Subtle inner mouth opening shadow between parted lips
          ctx.fillStyle = `rgba(38, 8, 12, ${0.45 * syllableWave})`;
          ctx.beginPath();
          ctx.ellipse(0, mouthCanvasY + 1, 10 + syllableWave * 4, 1.5 + jawDrop * 0.7, 0, 0, Math.PI * 2);
          ctx.fill();

          // Displace lower-lip/chin slice downward so her real face moves naturally
          const srcY = (mouthYRef.current / 100) * img.height;
          const srcH = img.height * 0.075;
          const dstH = h * 0.075;
          const sliceW = drawW * 0.28;
          const srcSliceW = img.width * 0.28;
          ctx.drawImage(
            img,
            img.width * 0.36,
            srcY,
            srcSliceW,
            srcH,
            -sliceW / 2,
            mouthCanvasY + jawDrop,
            sliceW,
            dstH
          );
        }

        // Subtle eye-blink lid shadow
        if (blinking) {
          ctx.fillStyle = "rgba(45, 22, 12, 0.32)";
          ctx.filter = "blur(3px)";
          ctx.beginPath();
          ctx.ellipse(0, -h / 2 + h * 0.185, w * 0.14, h * 0.011, 0, 0, Math.PI * 2);
          ctx.fill();
          ctx.filter = "none";
        }

        ctx.restore();
      } else {
        ctx.fillStyle = "#0f172a";
        ctx.fillRect(0, 0, w, h);
      }

      // Live audio waveform bars at bottom of video frame while speaking
      if (speaking) {
        ctx.save();
        const barCount = 18;
        const startX = w * 0.22;
        const barSpacing = (w * 0.56) / barCount;
        for (let i = 0; i < barCount; i++) {
          const bh = 4 + Math.abs(Math.sin(t * 11 + i * 0.7)) * (14 * syllableWave + 4);
          ctx.fillStyle = "rgba(52, 211, 153, 0.85)";
          ctx.fillRect(startX + i * barSpacing, h - 18 - bh, 3, bh);
        }
        ctx.restore();
      }

      rafId = requestAnimationFrame(renderFrame);
    };

    rafId = requestAnimationFrame(renderFrame);
    return () => cancelAnimationFrame(rafId);
  }, []);

  const handleFaceUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result);
      setCustomFaceUrl(dataUrl);
      try {
        localStorage.setItem(`sauti_custom_ai_face_${characterStyle}`, dataUrl);
      } catch {
        // ignore
      }
    };
    reader.readAsDataURL(file);
  };

  const resetFace = () => {
    setCustomFaceUrl(null);
    try {
      localStorage.removeItem(`sauti_custom_ai_face_${characterStyle}`);
    } catch {
      // ignore
    }
  };

  const emotionKey = facialCues.emotion || "warm";
  const badge = EMOTION_BADGES[emotionKey] || EMOTION_BADGES.warm;

  return (
    <div className="relative flex flex-col items-center rounded-[28px] border border-white/15 bg-white/[0.06] p-4 shadow-2xl backdrop-blur-2xl">
      {/* 3 Character Switcher: Nia, Ada, Mapenzi */}
      <div className="mb-3 grid w-full grid-cols-3 gap-1.5 rounded-2xl border border-white/10 bg-black/35 p-1">
        {(Object.keys(CHARACTER_PRESETS) as CharacterStyle[]).map((key) => {
          const item = CHARACTER_PRESETS[key];
          const active = characterStyle === key;
          return (
            <button
              key={key}
              onClick={() => onChangeCharacterStyle(key)}
              className={`rounded-xl px-2 py-1.5 text-center transition ${
                active ? "bg-white text-slate-950 shadow-sm" : "text-white/70 hover:text-white"
              }`}
            >
              <div className="text-[11px] font-semibold">{item.name}</div>
              <div className={`text-[9px] ${active ? "text-slate-600" : "text-white/45"}`}>
                {item.outfitLabel}
              </div>
            </button>
          );
        })}
      </div>

      {/* Emotion & Upload Row */}
      <div className="mb-3 flex w-full items-center justify-between gap-2">
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-medium backdrop-blur-md transition-all ${badge.color}`}
        >
          <span>{badge.emoji}</span>
          <span>{badge.label}</span>
        </span>

        <div className="flex items-center gap-1.5">
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-[11px] font-medium text-white/90 transition hover:bg-white/20">
            <ImagePlus className="h-3.5 w-3.5" />
            <span>Custom Face</span>
            <input type="file" accept="image/*" onChange={handleFaceUpload} className="hidden" />
          </label>
          {customFaceUrl && (
            <button
              onClick={resetFace}
              title="Reset to built-in character"
              className="rounded-full border border-white/15 bg-white/10 p-1.5 text-white/75 hover:bg-white/20"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Real-Time AI Video Persona Canvas (Mid-Stomach Up) */}
      <div
        className={`relative aspect-[4/7] w-full max-w-[290px] overflow-hidden rounded-[24px] border border-white/20 bg-gradient-to-b ${preset.accent} shadow-[0_20px_60px_rgba(0,0,0,0.65)]`}
      >
        {isSpeaking && (
          <div className={`pointer-events-none absolute inset-0 z-10 rounded-[24px] ring-4 ${preset.ring}`} />
        )}

        {/* Live Video Badge */}
        <div className="pointer-events-none absolute left-3 top-3 z-10 inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-black/55 px-2.5 py-0.5 text-[10px] font-medium text-white backdrop-blur-md">
          <span className="h-2 w-2 animate-pulse rounded-full bg-rose-500" />
          <Video className="h-3 w-3 text-emerald-400" />
          <span>{isSpeaking ? "SPEAKING LIVE" : isListening ? "LISTENING" : "LIVE AI VIDEO"}</span>
        </div>

        <canvas
          ref={canvasRef}
          width={320}
          height={560}
          className="h-full w-full object-cover"
        />

        {/* Subtitle Bar */}
        <div className="pointer-events-none absolute bottom-2.5 left-2.5 right-2.5 z-10 rounded-2xl border border-white/15 bg-black/55 px-3 py-2 backdrop-blur-md">
          <div className="flex items-center justify-between text-[10px] font-medium text-emerald-300">
            <span className="flex items-center gap-1">
              {isSpeaking ? (
                <>
                  <Volume2 className="h-3 w-3 animate-pulse" />
                  <span>{preset.name} Speaking...</span>
                </>
              ) : (
                <>
                  <Sparkles className="h-3 w-3" />
                  <span>{preset.name} • {preset.subtitle}</span>
                </>
              )}
            </span>
          </div>
          <p className="mt-0.5 line-clamp-2 text-[11px] text-white/90">
            {activeReplyText || `Habari! Mimi ni ${preset.name}, nipo tayari kuzungumza nawe.`}
          </p>
        </div>
      </div>

      {/* Lip-Sync Calibration Controls */}
      <div className="mt-3 flex w-full items-center justify-between gap-3 rounded-2xl border border-white/10 bg-black/25 px-3 py-2 text-[11px] text-white/75">
        <label className="flex items-center gap-1.5">
          <input
            type="checkbox"
            checked={showLipOverlay}
            onChange={(e) => setShowLipOverlay(e.target.checked)}
            className="accent-emerald-500"
          />
          <span>Jaw & Lip-Sync</span>
        </label>
        <div className="flex items-center gap-2">
          <span>Mouth Y</span>
          <input
            type="range"
            min={18}
            max={45}
            value={mouthYPercent}
            onChange={(e) => setMouthYPercent(Number(e.target.value))}
            className="w-24 accent-emerald-500"
          />
        </div>
      </div>
    </div>
  );
}
