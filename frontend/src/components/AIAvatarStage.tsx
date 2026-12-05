"use client";

import React, { useEffect, useRef } from "react";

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
  musetalkVideoUrl?: string | null;
  onVideoEnded?: () => void;
}

export const CHARACTER_PRESETS: Record<
  CharacterStyle,
  { name: string; subtitle: string; outfitLabel: string; mouthTop: number; mouthLeft: number }
> = {
  corporate: {
    name: "Nia",
    subtitle: "Corporate",
    outfitLabel: "Corporate",
    mouthTop: 0.45,
    mouthLeft: 0.51,
  },
  pop_culture: {
    name: "Ada",
    subtitle: "Pop Culture",
    outfitLabel: "Pop Culture",
    mouthTop: 0.45,
    mouthLeft: 0.51,
  },
  glam_bold: {
    name: "Mapenzi",
    subtitle: "Glam Style",
    outfitLabel: "Glam Style",
    mouthTop: 0.45,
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
  musetalkVideoUrl = null,
  onVideoEnded,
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

      const breathY = Math.sin(t * 1.3) * 0.6;

      ctx.clearRect(0, 0, w, h);

      // Full-screen flat studio wall (Wine Red or Gray)
      ctx.fillStyle = avatarBgRef.current === "gray" ? "#2b2f38" : "#4a1020";
      ctx.fillRect(0, 0, w, h);

      if (imgRef.current) {
        const img = imgRef.current;
        // Scale portrait to ~88% of viewport height so her torso sits naturally above the bottom desk line
        const targetH = h * 0.92;
        const scale = targetH / img.height;
        const drawW = img.width * scale;
        const drawH = targetH;
        const topY = h * 0.02;

        ctx.save();
        ctx.translate(w / 2, topY + drawH / 2 + breathY);
        ctx.drawImage(img, -drawW / 2, -drawH / 2, drawW, drawH);

        if (showLipRef.current && speaking && syllableWave > 0.08) {
          const mouthCanvasY = -drawH / 2 + drawH * (mouthYRef.current / 100);
          const jawDrop = syllableWave * 4.2;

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
          ctx.ellipse(0, -drawH / 2 + drawH * 0.31, drawW * 0.16, drawH * 0.013, 0, 0, Math.PI * 2);
          ctx.fill();
          ctx.filter = "none";
        }

        ctx.restore();
      }

      // Subtle studio desk bar at the bottom (matching the screenshot's clean video-call framing)
      const deskH = h * 0.10;
      const deskGrad = ctx.createLinearGradient(0, h - deskH, 0, h);
      deskGrad.addColorStop(0, "rgba(18, 14, 14, 0.72)");
      deskGrad.addColorStop(1, "rgba(10, 10, 12, 0.92)");
      ctx.fillStyle = deskGrad;
      ctx.fillRect(0, h - deskH, w, deskH);

      rafId = requestAnimationFrame(renderFrame);
    };

    rafId = requestAnimationFrame(renderFrame);
    return () => cancelAnimationFrame(rafId);
  }, []);

  return (
    <div className="relative h-full w-full overflow-hidden">
      <canvas
        ref={canvasRef}
        width={1280}
        height={720}
        className="h-full w-full object-cover block"
      />
      {musetalkVideoUrl && (
        <video
          key={musetalkVideoUrl}
          src={musetalkVideoUrl}
          autoPlay
          playsInline
          onEnded={onVideoEnded}
          onError={onVideoEnded}
          className="absolute inset-0 h-full w-full object-contain block"
        />
      )}
    </div>
  );
}
