"use client";

import React, { useEffect, useRef, useState } from "react";

export type CharacterStyle = "corporate" | "pop_culture" | "glam_bold";
export type AvatarBgStyle = "wine" | "gray";

export interface FacialCues {
  emotion?: string;
  smile_intensity?: number;
  eyebrow_raise?: number;
  energy_level?: number;
}

interface AIAvatarStageProps {
  isSpeaking: boolean;
  isListening?: boolean;
  speechPulse?: number;
  facialCues: FacialCues;
  characterStyle: CharacterStyle;
  avatarBg?: AvatarBgStyle;
  mouthYPercent?: number;
  showLipOverlay?: boolean;
  customFaceUrl?: string | null;
}

export const CHARACTER_PRESETS: Record<
  CharacterStyle,
  { name: string; subtitle: string; outfitLabel: string; mouthTop: number; mouthLeft: number }
> = {
  corporate: {
    name: "Nia",
    subtitle: "Corporate",
    outfitLabel: "Corporate",
    mouthTop: 0.25,
    mouthLeft: 0.51,
  },
  pop_culture: {
    name: "Ada",
    subtitle: "Pop Culture",
    outfitLabel: "Pop Culture",
    mouthTop: 0.25,
    mouthLeft: 0.51,
  },
  glam_bold: {
    name: "Mapenzi",
    subtitle: "Glam Style",
    outfitLabel: "Glam Style",
    mouthTop: 0.25,
    mouthLeft: 0.51,
  },
};

export default function AIAvatarStage({
  isSpeaking,
  isListening = false,
  speechPulse = 0,
  facialCues,
  characterStyle,
  avatarBg = "wine",
  mouthYPercent = 25,
  showLipOverlay = true,
  customFaceUrl = null,
}: AIAvatarStageProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);
  const isSpeakingRef = useRef(isSpeaking);
  const isListeningRef = useRef(isListening);
  const facialCuesRef = useRef(facialCues);
  const avatarBgRef = useRef(avatarBg);
  const mouthYRef = useRef(mouthYPercent);
  const showLipRef = useRef(showLipOverlay);
  const wordPulseEnergyRef = useRef(0);

  isSpeakingRef.current = isSpeaking;
  isListeningRef.current = isListening;
  facialCuesRef.current = facialCues;
  avatarBgRef.current = avatarBg;
  mouthYRef.current = mouthYPercent;
  showLipRef.current = showLipOverlay;

  useEffect(() => {
    if (speechPulse > 0) {
      wordPulseEnergyRef.current = 1.0;
    }
  }, [speechPulse]);

  const basePath = process.env.NEXT_PUBLIC_BASE_PATH || "";
  const activeImageSrc = customFaceUrl || `${basePath}/avatars/${characterStyle}.png`;

  useEffect(() => {
    const image = new Image();
    image.crossOrigin = "anonymous";
    image.src = activeImageSrc;
    image.onload = () => {
      imgRef.current = image;
    };
  }, [activeImageSrc]);

  // 60fps LiveAvatar-style rendering: breathing, blinking, head sway, jaw & lip displacement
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

      if (!blinking && now - lastBlink > 3100) {
        blinking = true;
        lastBlink = now;
      } else if (blinking && now - lastBlink > 130) {
        blinking = false;
      }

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
      const tiltRad = speaking
        ? Math.sin(t * 1.9) * (0.018 + energy * 0.014) + Math.cos(t * 0.9) * 0.008
        : listening
        ? Math.sin(t * 1.2) * 0.012
        : Math.sin(t * 0.6) * 0.005;
      const nodY = speaking ? Math.sin(t * 3.6) * (2.2 + browRaise * 2.2) : listening ? Math.sin(t * 2.1) * 1.4 : 0;
      const zoom = speaking ? 1.024 + syllableWave * 0.012 : listening ? 1.018 : 1.01 + Math.sin(t * 1.4) * 0.003;

      ctx.clearRect(0, 0, w, h);

      // Full-frame studio background (Wine Red or Gray) behind transparent avatar
      const bgGrad = ctx.createRadialGradient(w / 2, h * 0.35, 30, w / 2, h / 2, w * 0.85);
      if (avatarBgRef.current === "gray") {
        bgGrad.addColorStop(0, "#3a3f4b");
        bgGrad.addColorStop(1, "#1b1d22");
      } else {
        bgGrad.addColorStop(0, "#68162c");
        bgGrad.addColorStop(1, "#2a0b14");
      }
      ctx.fillStyle = bgGrad;
      ctx.fillRect(0, 0, w, h);

      if (imgRef.current) {
        const img = imgRef.current;
        // Fit full height inside the square so head + full torso/mid-stomach remain visible
        const scale = Math.min(w / img.width, h / img.height);
        const drawW = img.width * scale;
        const drawH = img.height * scale;

        ctx.save();
        ctx.translate(w / 2, h / 2 + breathY + nodY);
        ctx.rotate(tiltRad);
        ctx.scale(zoom, zoom);
        ctx.drawImage(img, -drawW / 2, -drawH / 2, drawW, drawH);

        if (showLipRef.current && speaking && syllableWave > 0.08) {
          const mouthCanvasY = -drawH / 2 + drawH * (mouthYRef.current / 100);
          const jawDrop = syllableWave * 4.0;

          ctx.fillStyle = `rgba(38, 8, 12, ${0.46 * syllableWave})`;
          ctx.beginPath();
          ctx.ellipse(0, mouthCanvasY + 1, 7 + syllableWave * 3, 1.2 + jawDrop * 0.6, 0, 0, Math.PI * 2);
          ctx.fill();

          const srcY = (mouthYRef.current / 100) * img.height;
          const srcH = img.height * 0.075;
          const dstH = drawH * 0.075;
          const sliceW = drawW * 0.28;
          ctx.drawImage(
            img,
            img.width * 0.36,
            srcY,
            img.width * 0.28,
            srcH,
            -sliceW / 2,
            mouthCanvasY + jawDrop,
            sliceW,
            dstH
          );
        }

        if (blinking) {
          ctx.fillStyle = "rgba(45, 22, 12, 0.32)";
          ctx.filter = "blur(3px)";
          ctx.beginPath();
          ctx.ellipse(0, -drawH / 2 + drawH * 0.185, drawW * 0.14, drawH * 0.011, 0, 0, Math.PI * 2);
          ctx.fill();
          ctx.filter = "none";
        }

        ctx.restore();
      } else {
        ctx.fillStyle = "#1c1f26";
        ctx.fillRect(0, 0, w, h);
      }

      rafId = requestAnimationFrame(renderFrame);
    };

    rafId = requestAnimationFrame(renderFrame);
    return () => cancelAnimationFrame(rafId);
  }, []);

  return (
    <div
      className={`relative aspect-square w-[min(460px,90vw)] overflow-hidden rounded-[32px] border transition-all duration-300 shadow-[0_30px_90px_rgba(0,0,0,0.65)] ${
        isSpeaking
          ? "border-rose-400/70 ring-4 ring-rose-500/30"
          : isListening
          ? "border-emerald-400/60 ring-4 ring-emerald-500/20"
          : "border-white/15 bg-[#1b1d22]"
      }`}
    >
      <canvas ref={canvasRef} width={520} height={520} className="h-full w-full block" />
    </div>
  );
}
