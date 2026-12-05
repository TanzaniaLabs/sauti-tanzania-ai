"use client";

import React, { useEffect, useRef, useState } from "react";
import { Menu, Upload, X } from "lucide-react";
import AIAvatarStage, {
  AvatarBgStyle,
  CHARACTER_PRESETS,
  CharacterStyle,
  FacialCues,
} from "@/components/AIAvatarStage";
import { API_URL, WS_URL } from "@/lib/api";

export default function NaimaSquareStudio() {
  const [menuOpen, setMenuOpen] = useState(false);
  const [isActive, setIsActive] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [speechPulse, setSpeechPulse] = useState(0);
  const [characterStyle, setCharacterStyle] = useState<CharacterStyle>("corporate");
  const [avatarBg, setAvatarBg] = useState<AvatarBgStyle>("wine");
  const [facialCues, setFacialCues] = useState<FacialCues>({ emotion: "warm", energy_level: 0.6 });
  const [mouthYPercent, setMouthYPercent] = useState(25);
  const [showLipOverlay, setShowLipOverlay] = useState(true);
  const [customFaceUrl, setCustomFaceUrl] = useState<string | null>(null);

  // Admin Menu: Audio (up to 1h 30m), Text, Script
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [scriptTitle, setScriptTitle] = useState("Tanzanian Swahili Show Script");
  const [scriptText, setScriptText] = useState("");
  const [adminStatus, setAdminStatus] = useState("");
  const [learnedProfile, setLearnedProfile] = useState<Record<string, unknown> | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const recognitionRef = useRef<{ stop: () => void } | null>(null);
  const micStreamRef = useRef<MediaStream | null>(null);
  const isActiveRef = useRef(false);
  const isSpeakingRef = useRef(false);

  useEffect(() => {
    try {
      const saved = localStorage.getItem(`sauti_custom_ai_face_${characterStyle}`);
      setCustomFaceUrl(saved || null);
    } catch {
      setCustomFaceUrl(null);
    }
  }, [characterStyle]);

  useEffect(() => {
    return () => {
      recognitionRef.current?.stop();
      micStreamRef.current?.getTracks().forEach((t) => t.stop());
      wsRef.current?.close();
    };
  }, []);

  const speakText = (text: string) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    const voices = window.speechSynthesis.getVoices();
    const preferred = voices.find((v) =>
      /samantha|victoria|karen|zira|aria|google us english|swahili/i.test(v.name)
    );
    if (preferred) utter.voice = preferred;
    utter.lang = "sw-KE";
    utter.rate = 0.98;
    utter.pitch = 1.05;
    utter.onstart = () => {
      isSpeakingRef.current = true;
      setIsSpeaking(true);
    };
    utter.onboundary = () => {
      setSpeechPulse((p) => p + 1);
    };
    utter.onend = () => {
      isSpeakingRef.current = false;
      setIsSpeaking(false);
    };
    utter.onerror = () => {
      isSpeakingRef.current = false;
      setIsSpeaking(false);
    };
    window.speechSynthesis.speak(utter);
  };

  const handleStartStop = async () => {
    if (isActive) {
      isActiveRef.current = false;
      setIsActive(false);
      isSpeakingRef.current = false;
      setIsSpeaking(false);
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
      recognitionRef.current?.stop();
      recognitionRef.current = null;
      micStreamRef.current?.getTracks().forEach((t) => t.stop());
      micStreamRef.current = null;
      wsRef.current?.close();
      wsRef.current = null;
      return;
    }

    const ws = new WebSocket(`${WS_URL}/ws/voice/live-${Date.now()}`);
    wsRef.current = ws;

    ws.onmessage = (ev) => {
      const data = JSON.parse(ev.data);
      if (data.type === "voice_response") {
        setFacialCues({ emotion: data.emotion || "warm", ...(data.facial_cues || {}) });
        speakText(data.ai_reply);
      }
    };

    const win = window as unknown as {
      SpeechRecognition?: new () => {
        continuous: boolean;
        interimResults: boolean;
        lang: string;
        onresult: ((ev: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null;
        onend: (() => void) | null;
        start: () => void;
        stop: () => void;
      };
      webkitSpeechRecognition?: new () => {
        continuous: boolean;
        interimResults: boolean;
        lang: string;
        onresult: ((ev: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null;
        onend: (() => void) | null;
        start: () => void;
        stop: () => void;
      };
    };

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      micStreamRef.current = stream;
    } catch {
      // Allow WS connection even if mic permission is unavailable
    }

    const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (SpeechRec) {
      const rec = new SpeechRec();
      rec.continuous = true;
      rec.interimResults = true;
      rec.lang = "sw-TZ";
      rec.onresult = (ev) => {
        if (isSpeakingRef.current) return;
        for (let i = ev.resultIndex; i < ev.results.length; i++) {
          const res = ev.results[i];
          const txt = res[0]?.transcript?.trim() || "";
          if (res.isFinal && txt && wsRef.current?.readyState === WebSocket.OPEN) {
            wsRef.current.send(
              JSON.stringify({
                type: "text_turn",
                text: txt,
                language_preference: "sw-TZ",
                character_style: characterStyle,
              })
            );
          }
        }
      };
      rec.onend = () => {
        if (isActiveRef.current) {
          try {
            rec.start();
          } catch {
            // ignore
          }
        }
      };
      recognitionRef.current = rec;
      try {
        rec.start();
      } catch {
        // ignore
      }
    }

    isActiveRef.current = true;
    setIsActive(true);
  };

  const handleFaceUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const url = String(reader.result);
      setCustomFaceUrl(url);
      try {
        localStorage.setItem(`sauti_custom_ai_face_${characterStyle}`, url);
      } catch {
        // ignore
      }
    };
    reader.readAsDataURL(file);
  };

  const handleAnalyzeLongAudio = async () => {
    if (!audioFile) return;
    setAdminStatus("Analyzing audio tone, pace & pauses...");
    try {
      const fd = new FormData();
      fd.append("file", audioFile);
      fd.append("script_text", scriptText);
      const res = await fetch(`${API_URL}/api/dataset/analyze-long-audio`, {
        method: "POST",
        body: fd,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Upload failed");
      setLearnedProfile(data.learned_profile);
      setAdminStatus(`Learned from ${data.duration_formatted} audio (${data.learned_profile.tone})`);
    } catch (err) {
      setAdminStatus(err instanceof Error ? err.message : "Audio analysis failed");
    }
  };

  const handleUploadScript = async () => {
    if (!scriptText.trim()) return;
    setAdminStatus("Saving script & tone...");
    try {
      const res = await fetch(`${API_URL}/api/dataset/upload-script`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: scriptTitle, script_text: scriptText }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Script save failed");
      setLearnedProfile(data.learned_profile);
      setAdminStatus(`Script saved (${data.total_scripts} total)`);
    } catch (err) {
      setAdminStatus(err instanceof Error ? err.message : "Script upload failed");
    }
  };

  return (
    <main className="relative flex min-h-screen flex-col items-center justify-center p-6">
      {/* Subtle Top-Right Menu Trigger */}
      <button
        onClick={() => setMenuOpen(true)}
        aria-label="Open Admin Menu"
        className="fixed right-5 top-5 z-30 inline-flex items-center gap-2 rounded-full border border-white/15 bg-black/35 px-3.5 py-2 text-xs font-medium text-white/85 backdrop-blur-xl transition hover:bg-black/55"
      >
        <Menu className="h-4 w-4" />
        <span>Menu</span>
      </button>

      {/* Clean Square Avatar + Single Start Button */}
      <div className="flex flex-col items-center gap-7">
        <AIAvatarStage
          isSpeaking={isSpeaking}
          isListening={isActive && !isSpeaking}
          speechPulse={speechPulse}
          facialCues={facialCues}
          characterStyle={characterStyle}
          avatarBg={avatarBg}
          mouthYPercent={mouthYPercent}
          showLipOverlay={showLipOverlay}
          customFaceUrl={customFaceUrl}
        />

        <button
          onClick={handleStartStop}
          className={`min-w-[180px] rounded-full px-10 py-3.5 text-sm font-semibold tracking-wide shadow-2xl transition ${
            isActive
              ? "bg-zinc-200 text-zinc-950 hover:bg-white"
              : "bg-[#7f1d36] text-white ring-1 ring-white/20 hover:bg-[#992241]"
          }`}
        >
          {isActive ? "End" : "Start"}
        </button>
      </div>

      {/* Hidden Admin Menu Drawer */}
      {menuOpen && (
        <div className="fixed inset-0 z-40 flex justify-end bg-black/60 backdrop-blur-sm">
          <aside className="flex h-full w-full max-w-md flex-col gap-5 overflow-y-auto border-l border-white/15 bg-[#191b20] p-6 text-xs text-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-white/10 pb-3">
              <h2 className="text-sm font-semibold">NAIMA AI • Admin & Training Menu</h2>
              <button
                onClick={() => setMenuOpen(false)}
                className="rounded-full p-1.5 text-white/70 hover:bg-white/10"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {/* Character & Face Calibration */}
            <section className="space-y-2.5 rounded-2xl border border-white/10 bg-white/[0.03] p-4">
              <div className="font-semibold text-white/80">Character Persona</div>
              <div className="grid grid-cols-3 gap-2">
                {(Object.keys(CHARACTER_PRESETS) as CharacterStyle[]).map((key) => (
                  <button
                    key={key}
                    onClick={() => setCharacterStyle(key)}
                    className={`rounded-xl py-2 font-medium transition ${
                      characterStyle === key
                        ? "bg-[#7f1d36] text-white"
                        : "bg-black/35 text-white/70 hover:text-white"
                    }`}
                  >
                    {CHARACTER_PRESETS[key].name}
                  </button>
                ))}
              </div>
              <div className="grid grid-cols-2 gap-2 pt-1">
                <button
                  onClick={() => setAvatarBg("wine")}
                  className={`rounded-xl py-1.5 font-medium transition ${
                    avatarBg === "wine"
                      ? "bg-[#68162c] text-white ring-1 ring-white/25"
                      : "bg-black/35 text-white/70 hover:text-white"
                  }`}
                >
                  Wine Red Bg
                </button>
                <button
                  onClick={() => setAvatarBg("gray")}
                  className={`rounded-xl py-1.5 font-medium transition ${
                    avatarBg === "gray"
                      ? "bg-[#3a3f4b] text-white ring-1 ring-white/25"
                      : "bg-black/35 text-white/70 hover:text-white"
                  }`}
                >
                  Gray Bg
                </button>
              </div>
              <div className="flex items-center justify-between pt-1">
                <label className="cursor-pointer rounded-xl border border-white/15 bg-black/35 px-3 py-1.5 hover:bg-black/55">
                  Upload Custom Face
                  <input type="file" accept="image/*" onChange={handleFaceUpload} className="hidden" />
                </label>
                <label className="flex items-center gap-1.5 text-white/75">
                  <input
                    type="checkbox"
                    checked={showLipOverlay}
                    onChange={(e) => setShowLipOverlay(e.target.checked)}
                    className="accent-rose-500"
                  />
                  Lip-Sync
                </label>
                <div className="flex items-center gap-1.5">
                  <span className="text-white/60">Y</span>
                  <input
                    type="range"
                    min={18}
                    max={45}
                    value={mouthYPercent}
                    onChange={(e) => setMouthYPercent(Number(e.target.value))}
                    className="w-16 accent-rose-500"
                  />
                </div>
              </div>
            </section>

            {/* Long-Form Audio Upload (up to 1hr 30min) */}
            <section className="space-y-3 rounded-2xl border border-white/10 bg-white/[0.03] p-4">
              <div className="font-semibold text-white/80">
                Upload Audio for Tone & Style Learning (up to 1hr 30min)
              </div>
              <input
                type="file"
                accept=".wav,.mp3,.ogg,.m4a,.webm"
                onChange={(e) => setAudioFile(e.target.files?.[0] || null)}
                className="w-full text-white/75"
              />
              <button
                onClick={handleAnalyzeLongAudio}
                className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#7f1d36] py-2.5 font-semibold text-white hover:bg-[#992241]"
              >
                <Upload className="h-3.5 w-3.5" />
                Analyze Audio & Learn Tone
              </button>
            </section>

            {/* Script & Text Upload */}
            <section className="space-y-2.5 rounded-2xl border border-white/10 bg-white/[0.03] p-4">
              <div className="font-semibold text-white/80">Upload Text / Script</div>
              <input
                value={scriptTitle}
                onChange={(e) => setScriptTitle(e.target.value)}
                placeholder="Script title"
                className="w-full rounded-xl border border-white/15 bg-black/40 px-3 py-2"
              />
              <textarea
                rows={4}
                value={scriptText}
                onChange={(e) => setScriptText(e.target.value)}
                placeholder="Paste Kiswahili / Swahili-English script or training text..."
                className="w-full rounded-xl border border-white/15 bg-black/40 p-3"
              />
              <button
                onClick={handleUploadScript}
                className="w-full rounded-xl border border-white/15 bg-white/10 py-2 font-semibold hover:bg-white/20"
              >
                Save Script & Text
              </button>
            </section>

            {adminStatus && (
              <div className="rounded-xl border border-rose-400/30 bg-rose-500/10 p-3 text-rose-200">
                {adminStatus}
              </div>
            )}

            {learnedProfile && (
              <pre className="overflow-x-auto rounded-xl border border-white/10 bg-black/40 p-3 text-[11px] text-emerald-300">
                {JSON.stringify(learnedProfile, null, 2)}
              </pre>
            )}

            {/* TikTok Live Studio Links */}
            <section className="flex gap-2 pt-1">
              <a
                href={`${API_URL}/admin`}
                target="_blank"
                rel="noreferrer"
                className="flex-1 rounded-xl border border-white/15 bg-black/35 py-2 text-center font-medium hover:bg-black/55"
              >
                TikTok Live Admin ↗
              </a>
              <a
                href={`${API_URL}/stream`}
                target="_blank"
                rel="noreferrer"
                className="flex-1 rounded-xl border border-white/15 bg-black/35 py-2 text-center font-medium hover:bg-black/55"
              >
                Browser Source /stream ↗
              </a>
            </section>
          </aside>
        </div>
      )}
    </main>
  );
}
