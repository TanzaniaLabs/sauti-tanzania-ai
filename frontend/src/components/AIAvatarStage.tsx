"use client";

import React, { useEffect, useRef, useState } from "react";
import { ImagePlus, RotateCcw, Sparkles, Volume2 } from "lucide-react";

export type CharacterStyle = "corporate" | "pop_culture" | "glam_bold";

export interface FacialCues {
  emotion?: string;
  smile_intensity?: number;
  eyebrow_raise?: number;
  energy_level?: number;
}

interface AIAvatarStageProps {
  isSpeaking: boolean;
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
    name: "NAIMA AI",
    subtitle: "Corporate Executive",
    outfitLabel: "Corporate",
    accent: "from-slate-700 to-slate-900",
    ring: "ring-sky-400/50",
    mouthTop: 29,
    mouthLeft: 51,
  },
  pop_culture: {
    name: "NAIMA AI",
    subtitle: "Pop Culture & Live",
    outfitLabel: "Pop Culture",
    accent: "from-fuchsia-600/40 to-amber-500/30",
    ring: "ring-fuchsia-400/60",
    mouthTop: 29,
    mouthLeft: 51,
  },
  glam_bold: {
    name: "NAIMA AI",
    subtitle: "Glam & Bold Studio",
    outfitLabel: "Glam Style",
    accent: "from-rose-600/40 to-emerald-500/30",
    ring: "ring-rose-400/60",
    mouthTop: 29,
    mouthLeft: 51,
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
  audioElement,
  facialCues,
  activeReplyText,
  characterStyle,
  onChangeCharacterStyle,
}: AIAvatarStageProps) {
  const [customFaceUrl, setCustomFaceUrl] = useState<string | null>(null);
  const [mouthOpen, setMouthOpen] = useState(0);
  const [breathOffset, setBreathOffset] = useState(0);
  const [isBlinking, setIsBlinking] = useState(false);
  const [headTilt, setHeadTilt] = useState(0);
  const [showLipOverlay, setShowLipOverlay] = useState(true);
  const [mouthYPercent, setMouthYPercent] = useState(CHARACTER_PRESETS[characterStyle].mouthTop);

  const analyserRef = useRef<AnalyserNode | null>(null);
  const ctxRef = useRef<AudioContext | null>(null);
  const sourceConnectedRef = useRef(false);
  const rafRef = useRef<number | null>(null);

  const basePath = process.env.NEXT_PUBLIC_BASE_PATH || "";
  const preset = CHARACTER_PRESETS[characterStyle];
  const activeImageSrc = customFaceUrl || `${basePath}/avatars/${characterStyle}.jpg`;

  useEffect(() => {
    setMouthYPercent(CHARACTER_PRESETS[characterStyle].mouthTop);
    try {
      const saved = localStorage.getItem(`sauti_custom_ai_face_${characterStyle}`);
      setCustomFaceUrl(saved || null);
    } catch {
      setCustomFaceUrl(null);
    }
  }, [characterStyle]);

  // Natural human-like blinking & subtle idle breathing
  useEffect(() => {
    let blinkTimeout: ReturnType<typeof setTimeout>;
    const scheduleBlink = () => {
      const delay = 2600 + Math.random() * 2400;
      blinkTimeout = setTimeout(() => {
        setIsBlinking(true);
        setTimeout(() => {
          setIsBlinking(false);
          scheduleBlink();
        }, 130);
      }, delay);
    };
    scheduleBlink();

    const breathInterval = setInterval(() => {
      const now = Date.now() / 1000;
      setBreathOffset(Math.sin(now * 1.4) * 1.8);
    }, 50);

    return () => {
      clearTimeout(blinkTimeout);
      clearInterval(breathInterval);
    };
  }, []);

  // Audio-driven lip-sync & human head movement while talking
  useEffect(() => {
    if (!isSpeaking) {
      setMouthOpen(0);
      setHeadTilt(0);
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      return;
    }

    if (audioElement && !sourceConnectedRef.current) {
      try {
        const AudioCtx =
          window.AudioContext ||
          (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        const ctx = new AudioCtx();
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 256;
        const src = ctx.createMediaElementSource(audioElement);
        src.connect(analyser);
        analyser.connect(ctx.destination);
        ctxRef.current = ctx;
        analyserRef.current = analyser;
        sourceConnectedRef.current = true;
      } catch {
        // fallback oscillator below
      }
    }

    if (ctxRef.current && ctxRef.current.state === "suspended") {
      ctxRef.current.resume().catch(() => {});
    }

    const dataArray = new Uint8Array(128);
    let t = 0;

    const tick = () => {
      t += 0.14;
      let level = 0;
      if (analyserRef.current) {
        analyserRef.current.getByteTimeDomainData(dataArray);
        let sum = 0;
        for (let i = 0; i < dataArray.length; i++) {
          const v = (dataArray[i] - 128) / 128;
          sum += v * v;
        }
        const rms = Math.sqrt(sum / dataArray.length);
        level = Math.min(1, rms * 5.2);
      }

      const syllabic = 0.35 + 0.45 * Math.abs(Math.sin(t * 1.9)) * Math.abs(Math.cos(t * 0.7));
      const blended = level > 0.05 ? level : syllabic;
      setMouthOpen(blended);
      setHeadTilt(Math.sin(t * 0.45) * (1.2 + (facialCues.energy_level ?? 0.6) * 1.6));
      rafRef.current = requestAnimationFrame(tick);
    };

    rafRef.current = requestAnimationFrame(tick);
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, [isSpeaking, audioElement, facialCues.energy_level]);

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
        // ignore quota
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
      {/* 3 Character Style Switcher */}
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

      {/* FaceTime / Livestream Mid-Stomach-Up Portrait Frame */}
      <div
        className={`relative aspect-[3/4] w-full max-w-[300px] overflow-hidden rounded-[24px] border border-white/20 bg-gradient-to-b ${preset.accent} shadow-[0_20px_60px_rgba(0,0,0,0.65)] transition-transform duration-150`}
        style={{
          transform: `rotate(${headTilt * 0.6}deg) translateY(${breathOffset}px) scale(${
            isSpeaking ? 1.012 + mouthOpen * 0.015 : 1
          })`,
        }}
      >
        {isSpeaking && (
          <div
            className={`pointer-events-none absolute inset-0 z-10 rounded-[24px] ring-4 ${preset.ring} transition-opacity`}
            style={{ opacity: 0.35 + mouthOpen * 0.6 }}
          />
        )}

        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={activeImageSrc}
          alt={`${preset.name} (${preset.outfitLabel})`}
          className="h-full w-full object-cover object-top transition-transform duration-100"
          style={{
            transform: `scale(${1 + mouthOpen * 0.018}) translateY(${-mouthOpen * 1.2}px)`,
          }}
        />

        {/* Subtle Natural Blink Overlay */}
        {isBlinking && (
          <div
            className="pointer-events-none absolute left-1/2 -translate-x-1/2 rounded-full bg-amber-950/25 blur-[2px]"
            style={{ top: "21%", width: "26%", height: "2.5%" }}
          />
        )}

        {/* Audio-Driven Lip-Sync Mouth Movement */}
        {showLipOverlay && (
          <div
            className="pointer-events-none absolute -translate-x-1/2 rounded-full bg-rose-950/80 shadow-inner transition-all duration-75"
            style={{
              left: `${preset.mouthLeft}%`,
              top: `${mouthYPercent}%`,
              width: `${16 + mouthOpen * 10}px`,
              height: `${Math.max(2, mouthOpen * 11)}px`,
              opacity: isSpeaking ? 0.8 : 0.0,
            }}
          />
        )}

        {/* Live Pill Overlay inside Video Frame */}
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
          <span>Lip-Sync</span>
        </label>
        <div className="flex items-center gap-2">
          <span>Mouth Y</span>
          <input
            type="range"
            min={20}
            max={80}
            value={mouthYPercent}
            onChange={(e) => setMouthYPercent(Number(e.target.value))}
            className="w-24 accent-emerald-500"
          />
        </div>
      </div>
    </div>
  );
}
