"use client";

import React, { useEffect, useRef, useState } from "react";
import { ImagePlus, RotateCcw, Sparkles, Volume2 } from "lucide-react";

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
}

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

  // Load saved custom AI face from localStorage
  useEffect(() => {
    try {
      const saved = localStorage.getItem("sauti_custom_ai_face");
      if (saved) setCustomFaceUrl(saved);
    } catch {
      // ignore storage errors
    }
  }, []);

  // Natural human-like blinking every 3-5 seconds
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

  // Audio-driven lip-sync & subtle head movement while speaking
  useEffect(() => {
    if (!isSpeaking) {
      setMouthOpen(0);
      setHeadTilt(0);
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      return;
    }

    // Connect Web Audio Analyser if possible
    if (audioElement && !sourceConnectedRef.current) {
      try {
        const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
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
        // Fallback to prosody oscillator if MediaElementSource already attached or blocked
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

      // Blend with natural syllabic modulation so mouth movement always looks fluid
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
        localStorage.setItem("sauti_custom_ai_face", dataUrl);
      } catch {
        // ignore if image is larger than localStorage quota
      }
    };
    reader.readAsDataURL(file);
  };

  const resetFace = () => {
    setCustomFaceUrl(null);
    try {
      localStorage.removeItem("sauti_custom_ai_face");
    } catch {
      // ignore
    }
  };

  const emotionKey = facialCues.emotion || "warm";
  const badge = EMOTION_BADGES[emotionKey] || EMOTION_BADGES.warm;
  const smile = facialCues.smile_intensity ?? 0.6;
  const browLift = (facialCues.eyebrow_raise ?? 0.3) * 5;

  return (
    <div className="relative flex flex-col items-center rounded-[28px] border border-white/15 bg-white/[0.06] p-5 shadow-2xl backdrop-blur-2xl">
      {/* Dynamic Island Emotion & Live Status Pill */}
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
            <span>Upload Your AI Face</span>
            <input type="file" accept="image/*" onChange={handleFaceUpload} className="hidden" />
          </label>
          {customFaceUrl && (
            <button
              onClick={resetFace}
              title="Reset to default avatar"
              className="rounded-full border border-white/15 bg-white/10 p-1.5 text-white/75 hover:bg-white/20"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Animated Portrait Frame */}
      <div
        className="relative flex h-64 w-64 items-center justify-center overflow-hidden rounded-full border border-white/20 bg-gradient-to-b from-slate-800/80 to-slate-950/90 shadow-[0_20px_60px_rgba(0,0,0,0.65)] transition-transform duration-150"
        style={{
          transform: `rotate(${headTilt}deg) scale(${isSpeaking ? 1.015 + mouthOpen * 0.02 : 1})`,
        }}
      >
        {/* Speaking Aura */}
        {isSpeaking && (
          <div
            className="pointer-events-none absolute inset-0 rounded-full ring-4 ring-emerald-400/50 transition-opacity"
            style={{ opacity: 0.35 + mouthOpen * 0.6 }}
          />
        )}

        {customFaceUrl ? (
          <div className="relative h-full w-full">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={customFaceUrl}
              alt="Custom Sauti Tanzania AI Face"
              className="h-full w-full object-cover"
              style={{
                transform: `scale(${1 + mouthOpen * 0.025}) translateY(${-mouthOpen * 1.5}px)`,
              }}
            />
            {/* Subtle Blink / Expression Shadow & Lip-Sync Aperture Overlay */}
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
          /* Default Expressive Human-like SVG Face */
          <svg viewBox="0 0 200 200" className="h-full w-full">
            <defs>
              <radialGradient id="skinGrad" cx="50%" cy="42%" r="55%">
                <stop offset="0%" stopColor="#9c6644" />
                <stop offset="100%" stopColor="#6f452c" />
              </radialGradient>
            </defs>
            <rect width="200" height="200" fill="#0f172a" />
            {/* Neck & Shoulders */}
            <path d="M55,200 C60,165 140,165 145,200 Z" fill="#1e293b" />
            <rect x="84" y="142" width="32" height="30" rx="12" fill="#6f452c" />
            {/* Head */}
            <ellipse cx="100" cy="96" rx="48" ry="58" fill="url(#skinGrad)" />
            {/* Eyebrows */}
            <path
              d={`M68,${72 - browLift} Q78,${66 - browLift} 88,${72 - browLift}`}
              stroke="#1c1917"
              strokeWidth="3.5"
              fill="none"
              strokeLinecap="round"
            />
            <path
              d={`M112,${72 - browLift} Q122,${66 - browLift} 132,${72 - browLift}`}
              stroke="#1c1917"
              strokeWidth="3.5"
              fill="none"
              strokeLinecap="round"
            />
            {/* Eyes */}
            <ellipse cx="78" cy="84" rx="7.5" ry={isBlinking ? 1 : 5.5} fill="#ffffff" />
            <ellipse cx="122" cy="84" rx="7.5" ry={isBlinking ? 1 : 5.5} fill="#ffffff" />
            {!isBlinking && (
              <>
                <circle cx="78" cy="84" r="3.4" fill="#111827" />
                <circle cx="122" cy="84" r="3.4" fill="#111827" />
                <circle cx="79.5" cy="82.5" r="1.1" fill="#ffffff" />
                <circle cx="123.5" cy="82.5" r="1.1" fill="#ffffff" />
              </>
            )}
            {/* Nose */}
            <path d="M100,88 Q96,104 100,108 Q104,104 100,88" stroke="#4a2c1a" strokeWidth="2" fill="none" />
            {/* Expressive Mouth */}
            <path
              d={`M82,${124} Q100,${124 + smile * 10 + mouthOpen * 16} 118,${124}`}
              fill={mouthOpen > 0.12 ? "#3b0a0a" : "none"}
              stroke="#3b0a0a"
              strokeWidth="3"
              strokeLinecap="round"
            />
          </svg>
        )}
      </div>

      {/* Custom Face Lip-Sync Alignment Slider (shown when user uploads their own face) */}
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
              <span>Speaking Tanzanian Kiswahili...</span>
            </>
          ) : (
            <>
              <Sparkles className="h-3.5 w-3.5" />
              <span>Ready to Listen & Learn</span>
            </>
          )}
        </div>
        <p className="line-clamp-2 text-xs text-white/85">
          {activeReplyText || "Habari! Sauti Tanzania AI ipo tayari kuzungumza na kujifunza nawe."}
        </p>
      </div>
    </div>
  );
}
