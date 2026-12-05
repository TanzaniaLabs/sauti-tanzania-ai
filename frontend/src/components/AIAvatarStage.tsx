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
  { name: string; subtitle: string; outfitLabel: string; accent: string; ring: string }
> = {
  corporate: {
    name: "Amina",
    subtitle: "Corporate Executive",
    outfitLabel: "Tailored Blazer",
    accent: "from-slate-700 to-slate-900",
    ring: "ring-sky-400/50",
  },
  pop_culture: {
    name: "Neema",
    subtitle: "Pop Culture & Live",
    outfitLabel: "Streetwear Jacket",
    accent: "from-fuchsia-600/40 to-amber-500/30",
    ring: "ring-fuchsia-400/60",
  },
  glam_bold: {
    name: "Zuri",
    subtitle: "Glam & Bold Studio",
    outfitLabel: "Evening Fashion",
    accent: "from-rose-600/40 to-emerald-500/30",
    ring: "ring-rose-400/60",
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
  const [isBlinking, setIsBlinking] = useState(false);
  const [headTilt, setHeadTilt] = useState(0);
  const [showLipOverlay, setShowLipOverlay] = useState(true);
  const [mouthYPercent, setMouthYPercent] = useState(72);

  const analyserRef = useRef<AnalyserNode | null>(null);
  const ctxRef = useRef<AudioContext | null>(null);
  const sourceConnectedRef = useRef(false);
  const rafRef = useRef<number | null>(null);

  useEffect(() => {
    try {
      const saved = localStorage.getItem(`sauti_custom_ai_face_${characterStyle}`);
      setCustomFaceUrl(saved || null);
    } catch {
      setCustomFaceUrl(null);
    }
  }, [characterStyle]);

  useEffect(() => {
    let timeoutId: ReturnType<typeof setTimeout>;
    const scheduleBlink = () => {
      const delay = 2800 + Math.random() * 2600;
      timeoutId = setTimeout(() => {
        setIsBlinking(true);
        setTimeout(() => {
          setIsBlinking(false);
          scheduleBlink();
        }, 140);
      }, delay);
    };
    scheduleBlink();
    return () => clearTimeout(timeoutId);
  }, []);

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
      setHeadTilt(Math.sin(t * 0.45) * (1.8 + (facialCues.energy_level ?? 0.6) * 2.0));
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
  const smile = facialCues.smile_intensity ?? 0.6;
  const browLift = (facialCues.eyebrow_raise ?? 0.3) * 5;
  const preset = CHARACTER_PRESETS[characterStyle];

  return (
    <div className="relative flex flex-col items-center rounded-[28px] border border-white/15 bg-white/[0.06] p-5 shadow-2xl backdrop-blur-2xl">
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
      <div className="mb-4 flex w-full items-center justify-between gap-2">
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-medium backdrop-blur-md transition-all ${badge.color}`}
        >
          <span>{badge.emoji}</span>
          <span>{badge.label}</span>
        </span>

        <div className="flex items-center gap-1.5">
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-[11px] font-medium text-white/90 transition hover:bg-white/20">
            <ImagePlus className="h-3.5 w-3.5" />
            <span>Upload AI Face</span>
            <input type="file" accept="image/*" onChange={handleFaceUpload} className="hidden" />
          </label>
          {customFaceUrl && (
            <button
              onClick={resetFace}
              title="Reset to default character avatar"
              className="rounded-full border border-white/15 bg-white/10 p-1.5 text-white/75 hover:bg-white/20"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Animated Portrait Frame */}
      <div
        className={`relative flex h-64 w-64 items-center justify-center overflow-hidden rounded-full border border-white/20 bg-gradient-to-b ${preset.accent} shadow-[0_20px_60px_rgba(0,0,0,0.65)] transition-transform duration-150`}
        style={{
          transform: `rotate(${headTilt}deg) scale(${isSpeaking ? 1.015 + mouthOpen * 0.02 : 1})`,
        }}
      >
        {isSpeaking && (
          <div
            className={`pointer-events-none absolute inset-0 rounded-full ring-4 ${preset.ring} transition-opacity`}
            style={{ opacity: 0.35 + mouthOpen * 0.6 }}
          />
        )}

        {customFaceUrl ? (
          <div className="relative h-full w-full">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={customFaceUrl}
              alt={`${preset.name} AI Face`}
              className="h-full w-full object-cover"
              style={{
                transform: `scale(${1 + mouthOpen * 0.025}) translateY(${-mouthOpen * 1.5}px)`,
              }}
            />
            {showLipOverlay && (
              <div
                className="pointer-events-none absolute left-1/2 -translate-x-1/2 rounded-full bg-rose-950/85 shadow-inner transition-all duration-75"
                style={{
                  top: `${mouthYPercent}%`,
                  width: `${28 + mouthOpen * 14}px`,
                  height: `${Math.max(3, mouthOpen * 18)}px`,
                  opacity: isSpeaking ? 0.85 : 0.0,
                }}
              />
            )}
          </div>
        ) : (
          <svg viewBox="0 0 200 200" className="h-full w-full">
            <defs>
              <radialGradient id="skinGrad" cx="50%" cy="42%" r="55%">
                <stop offset="0%" stopColor="#9c6644" />
                <stop offset="100%" stopColor="#6f452c" />
              </radialGradient>
            </defs>
            <rect width="200" height="200" fill="#0f172a" />

            {/* Character Outfit Variations */}
            {characterStyle === "corporate" && (
              <g>
                {/* Tailored Navy Blazer & Crisp White Collar */}
                <path d="M40,200 C48,158 152,158 160,200 Z" fill="#1e293b" />
                <path d="M84,158 L100,190 L116,158 Z" fill="#f8fafc" />
                <path d="M72,158 L88,195 L84,158 Z" fill="#0f172a" />
                <path d="M128,158 L112,195 L116,158 Z" fill="#0f172a" />
              </g>
            )}
            {characterStyle === "pop_culture" && (
              <g>
                {/* Streetwear Bomber Jacket & Neon Hoodie Accent */}
                <path d="M38,200 C46,156 154,156 162,200 Z" fill="#701a75" />
                <path d="M76,160 Q100,178 124,160 L124,200 L76,200 Z" fill="#f59e0b" />
                <circle cx="100" cy="182" r="4" fill="#0f172a" />
              </g>
            )}
            {characterStyle === "glam_bold" && (
              <g>
                {/* Glam Evening Fashion Silhouette & Gold Necklace */}
                <path d="M44,200 C54,166 146,166 156,200 Z" fill="#881337" />
                <path d="M78,158 Q100,174 122,158" stroke="#fbbf24" strokeWidth="2.5" fill="none" />
                <circle cx="100" cy="166" r="3" fill="#fde68a" />
              </g>
            )}

            {/* Neck */}
            <rect x="85" y="138" width="30" height="28" rx="12" fill="#6f452c" />
            {/* Head */}
            <ellipse cx="100" cy="94" rx="46" ry="55" fill="url(#skinGrad)" />

            {/* Hair / Style */}
            <path d="M52,86 C52,40 148,40 148,86 C142,54 58,54 52,86 Z" fill="#1c1917" />

            {/* Pop Culture Stylish Glasses */}
            {characterStyle === "pop_culture" && (
              <g stroke="#fbbf24" strokeWidth="2.2" fill="rgba(255,255,255,0.08)">
                <rect x="64" y="75" width="28" height="16" rx="5" />
                <rect x="108" y="75" width="28" height="16" rx="5" />
                <line x1="92" y1="82" x2="108" y2="82" />
              </g>
            )}

            {/* Eyebrows */}
            <path
              d={`M68,${70 - browLift} Q78,${64 - browLift} 88,${70 - browLift}`}
              stroke="#1c1917"
              strokeWidth="3.5"
              fill="none"
              strokeLinecap="round"
            />
            <path
              d={`M112,${70 - browLift} Q122,${64 - browLift} 132,${70 - browLift}`}
              stroke="#1c1917"
              strokeWidth="3.5"
              fill="none"
              strokeLinecap="round"
            />
            {/* Eyes */}
            <ellipse cx="78" cy="83" rx="7.5" ry={isBlinking ? 1 : 5.5} fill="#ffffff" />
            <ellipse cx="122" cy="83" rx="7.5" ry={isBlinking ? 1 : 5.5} fill="#ffffff" />
            {!isBlinking && (
              <>
                <circle cx="78" cy="83" r="3.4" fill="#111827" />
                <circle cx="122" cy="83" r="3.4" fill="#111827" />
                <circle cx="79.5" cy="81.5" r="1.1" fill="#ffffff" />
                <circle cx="123.5" cy="81.5" r="1.1" fill="#ffffff" />
              </>
            )}
            {/* Nose */}
            <path d="M100,87 Q96,102 100,106 Q104,102 100,87" stroke="#4a2c1a" strokeWidth="2" fill="none" />
            {/* Expressive Mouth */}
            <path
              d={`M82,${122} Q100,${122 + smile * 10 + mouthOpen * 16} 118,${122}`}
              fill={mouthOpen > 0.12 ? "#3b0a0a" : "none"}
              stroke="#3b0a0a"
              strokeWidth="3"
              strokeLinecap="round"
            />
          </svg>
        )}
      </div>

      {customFaceUrl && (
        <div className="mt-3 flex w-full items-center justify-between gap-3 rounded-2xl border border-white/10 bg-black/25 px-3 py-2 text-[11px] text-white/75">
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={showLipOverlay}
              onChange={(e) => setShowLipOverlay(e.target.checked)}
              className="accent-emerald-500"
            />
            <span>Lip-Sync Overlay</span>
          </label>
          <div className="flex items-center gap-2">
            <span>Mouth Y</span>
            <input
              type="range"
              min={55}
              max={85}
              value={mouthYPercent}
              onChange={(e) => setMouthYPercent(Number(e.target.value))}
              className="w-20 accent-emerald-500"
            />
          </div>
        </div>
      )}

      {/* Live Speech Subtitle Pill */}
      <div className="mt-4 w-full rounded-2xl border border-white/10 bg-black/30 px-4 py-3 text-center">
        <div className="mb-1 flex items-center justify-center gap-1.5 text-[10px] font-medium uppercase tracking-wider text-emerald-400">
          {isSpeaking ? (
            <>
              <Volume2 className="h-3.5 w-3.5 animate-pulse" />
              <span>{preset.name} ({preset.subtitle}) Speaking...</span>
            </>
          ) : (
            <>
              <Sparkles className="h-3.5 w-3.5" />
              <span>{preset.name} • {preset.subtitle}</span>
            </>
          )}
        </div>
        <p className="line-clamp-2 text-xs text-white/85">
          {activeReplyText || `Habari! Mimi ni ${preset.name}, nipo tayari kuzungumza nawe.`}
        </p>
      </div>
    </div>
  );
}
