"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  AudioLines,
  FileText,
  MessageSquare,
  Mic,
  MicOff,
  MoreHorizontal,
  Phone,
  Upload,
  X,
} from "lucide-react";
import AIAvatarStage, {
  AvatarBgStyle,
  CHARACTER_PRESETS,
  CharacterStyle,
  FacialCues,
} from "@/components/AIAvatarStage";
import { API_URL, WS_URL } from "@/lib/api";

export default function NaimaVideoCallUI() {
  const [menuOpen, setMenuOpen] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [isActive, setIsActive] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [speechPulse, setSpeechPulse] = useState(0);
  const [secondsRemaining, setSecondsRemaining] = useState(1800); // 30:00 session timer
  const [characterStyle, setCharacterStyle] = useState<CharacterStyle>("corporate");
  const [avatarBg, setAvatarBg] = useState<AvatarBgStyle>("wine");
  const [facialCues, setFacialCues] = useState<FacialCues>({ emotion: "warm", energy_level: 0.6 });
  const [mouthYPercent, setMouthYPercent] = useState(45);
  const [showLipOverlay, setShowLipOverlay] = useState(true);
  const [customFaceUrl, setCustomFaceUrl] = useState<string | null>(null);
  const [textMessage, setTextMessage] = useState("");
  const [chatLog, setChatLog] = useState<Array<{ who: string; text: string }>>([]);

  // Admin Menu: Audio (up to 1h 30m), Text, Script
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [scriptTitle, setScriptTitle] = useState("Tanzanian Swahili Show Script");
  const [scriptText, setScriptText] = useState("");
  const [adminStatus, setAdminStatus] = useState("");
  const [learnedProfile, setLearnedProfile] = useState<Record<string, unknown> | null>(null);
  const [musetalkReady, setMusetalkReady] = useState(false);
  const [musetalkDevice, setMusetalkDevice] = useState("mps");
  const [useMuseTalk, setUseMuseTalk] = useState(true);
  const [musetalkVideoUrl, setMusetalkVideoUrl] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const recognitionRef = useRef<{ stop: () => void } | null>(null);
  const micStreamRef = useRef<MediaStream | null>(null);
  const isActiveRef = useRef(false);
  const isSpeakingRef = useRef(false);
  const isMutedRef = useRef(false);

  isMutedRef.current = isMuted;

  useEffect(() => {
    fetch(`${API_URL}/api/avatar/musetalk/status`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d) {
          setMusetalkReady(Boolean(d.ready));
          if (d.device) setMusetalkDevice(String(d.device));
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    try {
      const saved = localStorage.getItem(`sauti_custom_ai_face_${characterStyle}`);
      setCustomFaceUrl(saved || null);
    } catch {
      setCustomFaceUrl(null);
    }
  }, [characterStyle]);

  useEffect(() => {
    if (!isActive) return;
    const timer = setInterval(() => {
      setSecondsRemaining((s) => (s > 0 ? s - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [isActive]);

  useEffect(() => {
    return () => {
      recognitionRef.current?.stop();
      micStreamRef.current?.getTracks().forEach((t) => t.stop());
      wsRef.current?.close();
    };
  }, []);

  const formatTime = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  };

  const speakText = async (text: string) => {
    if (useMuseTalk && musetalkReady) {
      try {
        isSpeakingRef.current = true;
        setIsSpeaking(true);
        const res = await fetch(`${API_URL}/api/avatar/musetalk/generate`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            text,
            character_style: characterStyle,
            avatar_bg: avatarBg,
          }),
        });
        if (res.ok) {
          const data = await res.json();
          if (data?.video_url) {
            setMusetalkVideoUrl(`${API_URL}${data.video_url}`);
            return;
          }
        }
      } catch {
        // Fall through to browser speech synthesis
      }
    }
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      isSpeakingRef.current = false;
      setIsSpeaking(false);
      return;
    }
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
    utter.onboundary = () => setSpeechPulse((p) => p + 1);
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

  const connectSession = async () => {
    const ws = new WebSocket(`${WS_URL}/ws/voice/live-${Date.now()}`);
    wsRef.current = ws;

    ws.onmessage = (ev) => {
      const data = JSON.parse(ev.data);
      if (data.type === "voice_response") {
        setFacialCues({ emotion: data.emotion || "warm", ...(data.facial_cues || {}) });
        setChatLog((prev) => [
          ...prev,
          { who: CHARACTER_PRESETS[characterStyle].name, text: data.ai_reply },
        ]);
        speakText(data.ai_reply);
      }
    };

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      micStreamRef.current = stream;
    } catch {
      // Allow text chat even without mic permission
    }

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
    const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (SpeechRec) {
      const rec = new SpeechRec();
      rec.continuous = true;
      rec.interimResults = true;
      rec.lang = "sw-TZ";
      rec.onresult = (ev) => {
        if (isSpeakingRef.current || isMutedRef.current) return;
        for (let i = ev.resultIndex; i < ev.results.length; i++) {
          const res = ev.results[i];
          const txt = res[0]?.transcript?.trim() || "";
          if (res.isFinal && txt && wsRef.current?.readyState === WebSocket.OPEN) {
            setChatLog((prev) => [...prev, { who: "You", text: txt }]);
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
    setSecondsRemaining(1800);
  };

  const endSession = () => {
    isActiveRef.current = false;
    setIsActive(false);
    isSpeakingRef.current = false;
    setIsSpeaking(false);
    setMusetalkVideoUrl(null);
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    recognitionRef.current?.stop();
    recognitionRef.current = null;
    micStreamRef.current?.getTracks().forEach((t) => t.stop());
    micStreamRef.current = null;
    wsRef.current?.close();
    wsRef.current = null;
  };

  const sendChatText = () => {
    if (!textMessage.trim()) return;
    const msg = textMessage.trim();
    setTextMessage("");
    setChatLog((prev) => [...prev, { who: "You", text: msg }]);
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
      connectSession().then(() => {
        setTimeout(() => {
          wsRef.current?.send(
            JSON.stringify({
              type: "text_turn",
              text: msg,
              language_preference: "sw-TZ",
              character_style: characterStyle,
            })
          );
        }, 350);
      });
    } else {
      wsRef.current.send(
        JSON.stringify({
          type: "text_turn",
          text: msg,
          language_preference: "sw-TZ",
          character_style: characterStyle,
        })
      );
    }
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
    <main className="relative h-screen w-screen overflow-hidden bg-[#16181d]">
      {/* Full-Viewport Video Stage */}
      <AIAvatarStage
        isSpeaking={isSpeaking}
        isListening={isActive && !isSpeaking && !isMuted}
        speechPulse={speechPulse}
        facialCues={facialCues}
        characterStyle={characterStyle}
        avatarBg={avatarBg}
        mouthYPercent={mouthYPercent}
        showLipOverlay={showLipOverlay}
        customFaceUrl={customFaceUrl}
        musetalkVideoUrl={musetalkVideoUrl}
        onVideoEnded={() => {
          setMusetalkVideoUrl(null);
          isSpeakingRef.current = false;
          setIsSpeaking(false);
        }}
      />

      {/* Top-Left Timer Pill (matching screenshot) */}
      <div className="fixed left-5 top-5 z-20 rounded-xl bg-white/75 px-3.5 py-1.5 text-xs font-medium text-zinc-900 shadow-sm backdrop-blur-md">
        Time remaining {formatTime(secondsRemaining)}
      </div>

      {/* Bottom-Left Script / Admin Menu Button (matching screenshot) */}
      <button
        onClick={() => setMenuOpen(true)}
        aria-label="Open Admin & Script Menu"
        className="fixed bottom-5 left-5 z-20 flex h-12 w-12 items-center justify-center rounded-full bg-white text-zinc-900 shadow-lg transition hover:scale-105"
      >
        <FileText className="h-5 w-5" />
      </button>

      {/* Bottom-Center Floating Call Controls (matching screenshot) */}
      <div className="fixed bottom-5 left-1/2 z-20 flex -translate-x-1/2 items-center gap-3">
        <div className="flex items-center gap-1 rounded-full bg-white/30 p-1 shadow-lg backdrop-blur-xl">
          <button
            onClick={() => setMenuOpen(true)}
            aria-label="More Options"
            className="flex h-10 w-10 items-center justify-center rounded-full text-white transition hover:bg-white/20"
          >
            <MoreHorizontal className="h-5 w-5" />
          </button>
          <button
            onClick={() => setIsMuted((m) => !m)}
            aria-label={isMuted ? "Unmute Mic" : "Mute Mic"}
            className={`flex h-10 w-10 items-center justify-center rounded-full shadow transition ${
              isMuted ? "bg-zinc-800 text-rose-400" : "bg-white text-zinc-900"
            }`}
          >
            {isMuted ? <MicOff className="h-5 w-5" /> : <Mic className="h-5 w-5" />}
          </button>
        </div>

        <button
          onClick={isActive ? endSession : connectSession}
          aria-label={isActive ? "End Call" : "Start Call"}
          className={`flex h-12 w-12 items-center justify-center rounded-full text-white shadow-xl transition hover:scale-105 ${
            isActive ? "bg-[#e53935] hover:bg-[#d32f2f]" : "bg-[#10b981] hover:bg-[#059669]"
          }`}
        >
          {isActive ? <X className="h-5 w-5" /> : <Phone className="h-5 w-5" />}
        </button>
      </div>

      {/* Bottom-Right Chat & Voice Mode Pill (matching screenshot) */}
      <div className="fixed bottom-5 right-5 z-20 flex items-center gap-1 rounded-2xl bg-white p-1.5 shadow-xl">
        <button
          onClick={() => setChatOpen((c) => !c)}
          aria-label="Toggle Text Chat"
          className={`flex h-10 w-10 items-center justify-center rounded-xl transition ${
            chatOpen ? "bg-zinc-200 text-zinc-900" : "text-zinc-700 hover:bg-zinc-100"
          }`}
        >
          <MessageSquare className="h-5 w-5" />
        </button>
        <button
          onClick={isActive ? endSession : connectSession}
          aria-label="Voice Mode"
          className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#00a6f4] text-white shadow-sm transition hover:bg-[#0284c7]"
        >
          <AudioLines className="h-5 w-5" />
        </button>
      </div>

      {/* Compact Floating Text Chat Popover (when Chat icon clicked) */}
      {chatOpen && (
        <div className="fixed bottom-20 right-5 z-30 flex w-80 flex-col rounded-2xl border border-white/15 bg-[#191b20]/95 p-3 text-xs text-white shadow-2xl backdrop-blur-xl">
          <div className="mb-2 max-h-48 space-y-1.5 overflow-y-auto">
            {chatLog.length === 0 ? (
              <div className="text-white/50">Type a message in Kiswahili or English...</div>
            ) : (
              chatLog.map((m, i) => (
                <div key={i} className="rounded-lg bg-white/10 px-2.5 py-1.5">
                  <span className="font-semibold text-emerald-300">{m.who}: </span>
                  <span>{m.text}</span>
                </div>
              ))
            )}
          </div>
          <div className="flex gap-1.5">
            <input
              value={textMessage}
              onChange={(e) => setTextMessage(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && sendChatText()}
              placeholder="Andika hapa..."
              className="flex-1 rounded-xl border border-white/15 bg-black/40 px-2.5 py-1.5"
            />
            <button
              onClick={sendChatText}
              className="rounded-xl bg-[#00a6f4] px-3 py-1.5 font-semibold text-white"
            >
              Send
            </button>
          </div>
        </div>
      )}

      {/* Hidden Admin & Training Drawer (opened by bottom-left Script button or •••) */}
      {menuOpen && (
        <div className="fixed inset-0 z-40 flex justify-start bg-black/60 backdrop-blur-sm">
          <aside className="flex h-full w-full max-w-md flex-col gap-5 overflow-y-auto border-r border-white/15 bg-[#191b20] p-6 text-xs text-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-white/10 pb-3">
              <h2 className="text-sm font-semibold">NAIMA AI • Admin & Training Menu</h2>
              <button
                onClick={() => setMenuOpen(false)}
                className="rounded-full p-1.5 text-white/70 hover:bg-white/10"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <section className="space-y-2.5 rounded-2xl border border-white/10 bg-white/[0.03] p-4">
              <div className="font-semibold text-white/80">Character & Studio Wall</div>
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
                      ? "bg-[#4a1020] text-white ring-1 ring-white/25"
                      : "bg-black/35 text-white/70 hover:text-white"
                  }`}
                >
                  Wine Red Wall
                </button>
                <button
                  onClick={() => setAvatarBg("gray")}
                  className={`rounded-xl py-1.5 font-medium transition ${
                    avatarBg === "gray"
                      ? "bg-[#2b2f38] text-white ring-1 ring-white/25"
                      : "bg-black/35 text-white/70 hover:text-white"
                  }`}
                >
                  Gray Wall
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
                    min={30}
                    max={65}
                    value={mouthYPercent}
                    onChange={(e) => setMouthYPercent(Number(e.target.value))}
                    className="w-16 accent-rose-500"
                  />
                </div>
              </div>
              <div className="flex items-center justify-between rounded-xl border border-white/10 bg-black/30 px-3 py-2">
                <div>
                  <div className="font-medium text-white/90">MuseTalk Local Engine ({musetalkDevice.toUpperCase()})</div>
                  <div className="text-[11px] text-white/55">
                    {musetalkReady ? "Weights ready • Neural lip-sync active" : "Weights downloading / Canvas fallback"}
                  </div>
                </div>
                <input
                  type="checkbox"
                  checked={useMuseTalk}
                  onChange={(e) => setUseMuseTalk(e.target.checked)}
                  className="accent-rose-500"
                />
              </div>
            </section>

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
