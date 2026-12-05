"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  Activity,
  BarChart3,
  BookOpenCheck,
  Database,
  FileText,
  MessageSquareHeart,
  Mic,
  MicOff,
  Play,
  Radio,
  ShieldCheck,
  Sparkles,
  Square,
  UserCheck,
  Volume2,
} from "lucide-react";
import AIAvatarStage, { CharacterStyle, FacialCues } from "@/components/AIAvatarStage";
import { API_URL, AuthUser, WS_URL, apiRequest } from "@/lib/api";

type TabKey = "voice" | "interview" | "dataset" | "admin";

interface ChatMessage {
  speaker: "user" | "assistant" | "livestream";
  author?: string;
  text: string;
  emotion?: string;
  confidence?: number;
  latencyMs?: number;
  savedForTraining?: boolean;
}

const TANZANIAN_REGIONS = [
  "Dar es Salaam",
  "Dodoma",
  "Arusha",
  "Mwanza",
  "Mbeya",
  "Tanga",
  "Zanzibar",
  "Morogoro",
];

const SAMPLE_LIVESTREAM_CHATS = [
  { viewer: "@juma_dar", comment: "Mambo vipi Sauti! Leo tunaongelea biashara ya online Dar es Salaam 🔥" },
  { viewer: "@neema_arusha", comment: "Karibu sana! Je, unaweza kufanya interview ya Kiswahili na English?" },
  { viewer: "@asha_zanzibar", comment: "Samahani sijaelewa vizuri, unaweza kurudia kwa polepole?" },
  { viewer: "@baraka_mwanza", comment: "Hongera sana kwa kazi nzuri! Tuna changamoto ya network huku Mwanza." },
];

export default function SautiTanzaniaDashboard() {
  const [activeTab, setActiveTab] = useState<TabKey>("voice");
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<AuthUser | null>(null);

  // Auth form
  const [email, setEmail] = useState("admin@sautitanzania.ai");
  const [password, setPassword] = useState("SautiTZ2026!");
  const [fullName, setFullName] = useState("Amina Hassan");
  const [authStatus, setAuthStatus] = useState("");

  // Voice, Avatar & Livestream state
  const [wsConnected, setWsConnected] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [speechPulse, setSpeechPulse] = useState(0);
  const [liveInterim, setLiveInterim] = useState("");
  const [languagePref, setLanguagePref] = useState("sw-TZ");
  const [channel, setChannel] = useState("livestream_tiktok");
  const [voiceId, setVoiceId] = useState("tz-dar-amina-v1");
  const [characterStyle, setCharacterStyle] = useState<CharacterStyle>("corporate");
  const [voiceInput, setVoiceInput] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [facialCues, setFacialCues] = useState<FacialCues>({ emotion: "warm", smile_intensity: 0.65 });
  const [activeReplyText, setActiveReplyText] = useState("");

  // Livestream Chat Reader state
  const [viewerHandle, setViewerHandle] = useState("@asha_dar");
  const [viewerComment, setViewerComment] = useState("");
  const [autoReadChat, setAutoReadChat] = useState(true);

  const wsRef = useRef<WebSocket | null>(null);
  const recognitionRef = useRef<{ stop: () => void } | null>(null);
  const micStreamRef = useRef<MediaStream | null>(null);
  const isRecordingRef = useRef(false);
  const isSpeakingRef = useRef(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  // Interview state
  const [interviewTitle, setInterviewTitle] = useState("Mahojiano ya Huduma kwa Wateja");
  const [interviewType, setInterviewType] = useState("employment");
  const [interviewQuestions, setInterviewQuestions] = useState(
    "Una uzoefu gani wa kufanya kazi na wateja?\nElezea changamoto kubwa uliyowahi kutatua kazini."
  );
  const [interviewSessionId, setInterviewSessionId] = useState<string | null>(null);
  const [interviewLog, setInterviewLog] = useState<ChatMessage[]>([]);
  const [interviewInput, setInterviewInput] = useState("");

  // Dataset state
  const [speakerId, setSpeakerId] = useState("SPK-TZ-001");
  const [region, setRegion] = useState("Dar es Salaam");
  const [dialect, setDialect] = useState("Standard Tanzanian Kiswahili");
  const [datasetTranscript, setDatasetTranscript] = useState("");
  const [datasetItems, setDatasetItems] = useState<Array<Record<string, unknown>>>([]);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  // Admin state
  const [adminData, setAdminData] = useState<Record<string, unknown> | null>(null);

  const speakWithNaturalVoice = (text: string) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    const voices = window.speechSynthesis.getVoices();
    const preferred = voices.find((v) =>
      /samantha|victoria|karen|zira|aria|google us english|swahili/i.test(v.name)
    );
    if (preferred) utter.voice = preferred;
    utter.lang = languagePref === "en" ? "en-US" : "sw-KE";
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

  const connectWebSocket = () => {
    const sid = `live-${Date.now()}`;
    const ws = new WebSocket(`${WS_URL}/ws/voice/${sid}`);
    ws.onopen = () => setWsConnected(true);
    ws.onclose = () => setWsConnected(false);
    ws.onmessage = (ev) => {
      const data = JSON.parse(ev.data);
      if (data.type === "voice_response") {
        const isLiveChat = data.source_type === "livestream_chat";
        if (data.interview_status) {
          setInterviewLog((prev) => [
            ...prev,
            ...(data.user_transcript
              ? [{ speaker: "user" as const, text: data.user_transcript }]
              : []),
            { speaker: "assistant" as const, text: data.ai_reply, emotion: data.emotion },
          ]);
        }
        setMessages((prev) => [
          ...prev,
          {
            speaker: isLiveChat ? "livestream" : "user",
            author: data.viewer_name || "You",
            text: data.user_transcript,
            confidence: data.asr_confidence,
          },
          {
            speaker: "assistant",
            author: "NAIMA AI",
            text: data.ai_reply,
            emotion: data.emotion,
            latencyMs: data.latency_ms,
          },
        ]);
        setFacialCues({
          emotion: data.emotion || "warm",
          ...(data.facial_cues || {}),
        });
        setActiveReplyText(data.ai_reply);
        speakWithNaturalVoice(data.ai_reply);
      } else if (data.type === "interrupted_ack") {
        isSpeakingRef.current = false;
        setIsSpeaking(false);
        if (typeof window !== "undefined" && "speechSynthesis" in window) {
          window.speechSynthesis.cancel();
        }
      }
    };
    wsRef.current = ws;
  };

  useEffect(() => {
    return () => {
      wsRef.current?.close();
    };
  }, []);

  const ensureWsAndSend = (payload: Record<string, unknown>) => {
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
      connectWebSocket();
      setTimeout(() => {
        wsRef.current?.send(JSON.stringify(payload));
      }, 350);
    } else {
      wsRef.current.send(JSON.stringify(payload));
    }
  };

  const handleAuth = async (mode: "login" | "register") => {
    try {
      setAuthStatus("Connecting...");
      const endpoint = mode === "login" ? "/api/auth/login" : "/api/auth/register";
      const body =
        mode === "login"
          ? { email, password }
          : { email, full_name: fullName, password, role: "super_admin", consent_given: true };
      const res = await apiRequest<{ access_token: string; user: AuthUser }>(endpoint, {
        method: "POST",
        body: JSON.stringify(body),
      });
      setToken(res.access_token);
      setUser(res.user);
      setAuthStatus(`Signed in as ${res.user.full_name}`);
    } catch (err) {
      setAuthStatus(err instanceof Error ? err.message : "Auth failed");
    }
  };

  const sendVoiceTextTurn = () => {
    if (!voiceInput.trim()) return;
    ensureWsAndSend({
      type: "text_turn",
      text: voiceInput,
      language_preference: languagePref,
      voice_id: voiceId,
      character_style: characterStyle,
    });
    setVoiceInput("");
  };

  const sendLivestreamChat = (handle?: string, text?: string) => {
    const vh = (handle ?? viewerHandle).trim() || "@mtazamaji";
    const cm = (text ?? viewerComment).trim();
    if (!cm) return;
    if (autoReadChat) {
      ensureWsAndSend({
        type: "livestream_chat",
        viewer_name: vh,
        comment: cm,
        language_preference: languagePref,
        voice_id: voiceId,
        character_style: characterStyle,
      });
    } else {
      setMessages((prev) => [...prev, { speaker: "livestream", author: vh, text: cm }]);
    }
    if (!text) setViewerComment("");
  };

  const simulateLivestreamChat = () => {
    const pick = SAMPLE_LIVESTREAM_CHATS[Math.floor(Math.random() * SAMPLE_LIVESTREAM_CHATS.length)];
    sendLivestreamChat(pick.viewer, pick.comment);
  };

  const handleBargeIn = () => {
    setIsSpeaking(false);
    if (audioRef.current) audioRef.current.pause();
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    wsRef.current?.send(JSON.stringify({ type: "barge_in" }));
  };

  const toggleMic = async () => {
    if (isRecording) {
      isRecordingRef.current = false;
      recognitionRef.current?.stop();
      recognitionRef.current = null;
      micStreamRef.current?.getTracks().forEach((t) => t.stop());
      micStreamRef.current = null;
      setLiveInterim("");
      setIsRecording(false);
      return;
    }

    const win = window as unknown as {
      SpeechRecognition?: new () => {
        continuous: boolean;
        interimResults: boolean;
        lang: string;
        onresult: ((ev: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null;
        onerror: ((ev: { error: string }) => void) | null;
        onend: (() => void) | null;
        start: () => void;
        stop: () => void;
      };
      webkitSpeechRecognition?: new () => {
        continuous: boolean;
        interimResults: boolean;
        lang: string;
        onresult: ((ev: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null;
        onerror: ((ev: { error: string }) => void) | null;
        onend: (() => void) | null;
        start: () => void;
        stop: () => void;
      };
    };

    const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!SpeechRec) {
      setAuthStatus("Live Speech Recognition requires Chrome or Edge. You can still type below.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      micStreamRef.current = stream;
    } catch {
      setAuthStatus("Microphone permission denied or unavailable.");
      return;
    }

    const rec = new SpeechRec();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = languagePref === "en" ? "en-US" : "sw-TZ";

    rec.onresult = (ev) => {
      if (isSpeakingRef.current) return; // Prevent echo loop while NAIMA speaks
      let interim = "";
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        const res = ev.results[i];
        const txt = res[0]?.transcript?.trim() || "";
        if (res.isFinal && txt) {
          setLiveInterim("");
          ensureWsAndSend({
            type: "text_turn",
            text: txt,
            language_preference: languagePref,
            voice_id: voiceId,
            character_style: characterStyle,
          });
        } else {
          interim += txt + " ";
        }
      }
      if (interim.trim()) setLiveInterim(interim.trim());
    };

    rec.onerror = (ev) => {
      if (ev.error === "not-allowed" || ev.error === "service-not-allowed") {
        setAuthStatus("Microphone permission denied.");
        isRecordingRef.current = false;
        setIsRecording(false);
      }
    };

    rec.onend = () => {
      if (isRecordingRef.current) {
        try {
          rec.start();
        } catch {
          // ignore restart race
        }
      }
    };

    recognitionRef.current = rec;
    isRecordingRef.current = true;
    rec.start();
    setIsRecording(true);
    setAuthStatus("Listening live — speak in Kiswahili or English...");
  };

  const markSavedForTraining = (idx: number) => {
    setMessages((prev) =>
      prev.map((m, i) => (i === idx ? { ...m, savedForTraining: true } : m))
    );
  };

  const startLiveVoiceInterview = () => {
    const questions = interviewQuestions
      .split("\n")
      .map((q) => q.trim())
      .filter(Boolean)
      .map((text, idx) => ({ id: idx + 1, text }));

    setInterviewLog([]);
    ensureWsAndSend({
      type: "start_interview",
      title: interviewTitle,
      interview_type: interviewType,
      questions,
      voice_id: voiceId,
      character_style: characterStyle,
    });
  };
  const startInterview = async () => {
    if (!token) {
      startLiveVoiceInterview();
      return;
    }
    const questions = interviewQuestions
      .split("\n")
      .map((q) => q.trim())
      .filter(Boolean)
      .map((text, idx) => ({ id: idx + 1, text }));

    const cfg = await apiRequest<{ id: string }>(
      "/api/interviews/configs",
      {
        method: "POST",
        body: JSON.stringify({
          title: interviewTitle,
          interview_type: interviewType,
          language: languagePref,
          questions,
        }),
      },
      token
    );
    const sess = await apiRequest<{ session_id: string; opening_message: string }>(
      "/api/interviews/sessions",
      {
        method: "POST",
        body: JSON.stringify({ config_id: cfg.id, participant_id: "TZ-PARTICIPANT-01" }),
      },
      token
    );
    setInterviewSessionId(sess.session_id);
    setInterviewLog([{ speaker: "assistant", text: sess.opening_message }]);
  };

  const sendInterviewTurn = async () => {
    if (!token || !interviewSessionId || !interviewInput.trim()) return;
    const text = interviewInput.trim();
    setInterviewLog((prev) => [...prev, { speaker: "user", text }]);
    setInterviewInput("");
    const res = await apiRequest<{
      ai_message: string;
      emotion?: string;
      facial_cues?: FacialCues;
      tts_audio_base64?: string;
    }>(
      `/api/interviews/sessions/${interviewSessionId}/turn`,
      {
        method: "POST",
        body: JSON.stringify({
          participant_text: text,
          voice_id: voiceId,
          include_tts_audio: true,
        }),
      },
      token
    );
    setInterviewLog((prev) => [...prev, { speaker: "assistant", text: res.ai_message }]);
    setFacialCues({ emotion: res.emotion || "warm", ...(res.facial_cues || {}) });
    setActiveReplyText(res.ai_message);
    speakWithNaturalVoice(res.ai_message);
  };

  const uploadDatasetItem = async () => {
    if (!token || !selectedFile) return;
    const fd = new FormData();
    fd.append("file", selectedFile);
    fd.append("speaker_id", speakerId);
    fd.append("region", region);
    fd.append("dialect_variety", dialect);
    fd.append("transcript", datasetTranscript);
    fd.append("consent_status", "granted");
    await apiRequest("/api/dataset/items", { method: "POST", body: fd }, token);
    const list = await apiRequest<Array<Record<string, unknown>>>("/api/dataset/items", {}, token);
    setDatasetItems(list);
  };

  const loadAdminDashboard = async () => {
    if (!token) return;
    const data = await apiRequest<Record<string, unknown>>("/api/admin/dashboard", {}, token);
    setAdminData(data);
  };

  return (
    <div className="min-h-screen p-3 sm:p-6">
      <audio ref={audioRef} className="hidden" />

      {/* macOS Frosted Glass Window Shell */}
      <div className="mx-auto max-w-7xl overflow-hidden rounded-[32px] border border-white/15 bg-white/[0.04] shadow-[0_30px_90px_rgba(0,0,0,0.7)] backdrop-blur-3xl">
        {/* macOS Titlebar */}
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-white/10 bg-white/[0.03] px-6 py-4">
          <div className="flex items-center gap-4">
            {/* macOS Traffic Lights */}
            <div className="hidden items-center gap-2 sm:flex">
              <span className="h-3 w-3 rounded-full bg-[#ff5f57]" />
              <span className="h-3 w-3 rounded-full bg-[#febc2e]" />
              <span className="h-3 w-3 rounded-full bg-[#28c840]" />
            </div>
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-gradient-to-br from-emerald-400 to-sky-500 text-slate-950 shadow-lg">
                <Radio className="h-4 w-4" />
              </div>
              <div>
                <h1 className="text-sm font-semibold tracking-tight text-white">
                  NAIMA AI
                </h1>
                <p className="text-[11px] text-white/55">
                  Sauti Tanzania • Live Kiswahili Voice, Avatar & Livestream Studio
                </p>
              </div>
            </div>
          </div>

          {/* Apple-style Segmented Control Tabs */}
          <div className="flex flex-wrap items-center gap-1 rounded-2xl border border-white/10 bg-black/30 p-1">
            {[
              { key: "voice", label: "Live Studio", icon: Volume2 },
              { key: "interview", label: "AI Interview", icon: FileText },
              { key: "dataset", label: "Train & Dataset", icon: Database },
              { key: "admin", label: "Analytics", icon: BarChart3 },
            ].map((tab) => {
              const Icon = tab.icon;
              const active = activeTab === tab.key;
              return (
                <button
                  key={tab.key}
                  onClick={() => {
                    setActiveTab(tab.key as TabKey);
                    if (tab.key === "admin") loadAdminDashboard();
                  }}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-xs font-medium transition-all ${
                    active
                      ? "bg-white text-slate-950 shadow-sm"
                      : "text-white/70 hover:text-white"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {tab.label}
                </button>
              );
            })}
          </div>

          {/* Compact Auth Pill */}
          <div className="flex flex-wrap items-center gap-2">
            {user ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/30 bg-emerald-500/15 px-3 py-1 text-[11px] text-emerald-200">
                <UserCheck className="h-3.5 w-3.5" />
                {user.full_name}
              </span>
            ) : (
              <div className="flex items-center gap-1.5">
                <input
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="Email"
                  className="w-36 rounded-full border border-white/15 bg-black/30 px-3 py-1 text-[11px] text-white placeholder:text-white/40"
                />
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Password"
                  className="w-24 rounded-full border border-white/15 bg-black/30 px-3 py-1 text-[11px] text-white placeholder:text-white/40"
                />
                <button
                  onClick={() => handleAuth("register")}
                  className="rounded-full bg-emerald-500 px-3 py-1 text-[11px] font-semibold text-slate-950 transition hover:bg-emerald-400"
                >
                  Join
                </button>
                <button
                  onClick={() => handleAuth("login")}
                  className="rounded-full border border-white/15 bg-white/10 px-3 py-1 text-[11px] font-medium text-white hover:bg-white/20"
                >
                  Sign In
                </button>
              </div>
            )}
          </div>
        </header>

        {authStatus && (
          <div className="border-b border-white/10 bg-emerald-500/10 px-6 py-1.5 text-[11px] text-emerald-300">
            {authStatus}
          </div>
        )}

        <main className="p-5 sm:p-6">
          {activeTab === "voice" && (
            <div className="grid gap-6 lg:grid-cols-12">
              {/* Left Column: Expressive AI Face + Voice Controls */}
              <div className="space-y-4 lg:col-span-5">
                <AIAvatarStage
                  isSpeaking={isSpeaking}
                  isListening={isRecording}
                  speechPulse={speechPulse}
                  audioElement={audioRef.current}
                  facialCues={facialCues}
                  activeReplyText={liveInterim || activeReplyText}
                  characterStyle={characterStyle}
                  onChangeCharacterStyle={setCharacterStyle}
                />

                {/* iOS Control Center Card */}
                <section className="rounded-[24px] border border-white/15 bg-white/[0.05] p-4 backdrop-blur-xl">
                  <div className="mb-3 grid grid-cols-3 gap-2 text-[11px]">
                    <div>
                      <label className="mb-1 block text-white/50">Language</label>
                      <select
                        value={languagePref}
                        onChange={(e) => setLanguagePref(e.target.value)}
                        className="w-full rounded-xl border border-white/15 bg-black/40 p-2 text-white"
                      >
                        <option value="sw-TZ">Kiswahili (TZ)</option>
                        <option value="sw-en">Swahili-English</option>
                        <option value="en">English</option>
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-white/50">Channel</label>
                      <select
                        value={channel}
                        onChange={(e) => setChannel(e.target.value)}
                        className="w-full rounded-xl border border-white/15 bg-black/40 p-2 text-white"
                      >
                        <option value="livestream_tiktok">TikTok Live</option>
                        <option value="livestream_meta">Meta Live</option>
                        <option value="web">Live Training</option>
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-white/50">Voice</label>
                      <select
                        value={voiceId}
                        onChange={(e) => setVoiceId(e.target.value)}
                        className="w-full rounded-xl border border-white/15 bg-black/40 p-2 text-white"
                      >
                        <option value="tz-dar-amina-v1">Amina (Dar)</option>
                        <option value="tz-zanzibar-juma-v1">Juma (ZNZ)</option>
                        <option value="tz-arusha-neema-v1">Neema (Arusha)</option>
                      </select>
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <button
                      onClick={connectWebSocket}
                      className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-2xl px-3 py-2.5 text-xs font-semibold transition ${
                        wsConnected
                          ? "border border-emerald-400/30 bg-emerald-500/20 text-emerald-200"
                          : "bg-sky-500 text-slate-950 hover:bg-sky-400"
                      }`}
                    >
                      <Activity className="h-4 w-4" />
                      {wsConnected ? "Live Connected" : "Connect Live"}
                    </button>
                    <button
                      onClick={toggleMic}
                      className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-2xl px-3 py-2.5 text-xs font-semibold transition ${
                        isRecording
                          ? "bg-rose-500 text-white hover:bg-rose-400"
                          : "bg-emerald-500 text-slate-950 hover:bg-emerald-400"
                      }`}
                    >
                      {isRecording ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                      {isRecording ? "Stop Mic" : "Speak Live"}
                    </button>
                    <button
                      onClick={handleBargeIn}
                      className="inline-flex items-center justify-center gap-1.5 rounded-2xl border border-amber-400/30 bg-amber-500/15 px-3 py-2.5 text-xs font-medium text-amber-200 hover:bg-amber-500/25"
                    >
                      <Square className="h-3.5 w-3.5" />
                      Interrupt
                    </button>
                  </div>
                </section>
              </div>

              {/* Right Column: Live Conversation + Livestream Chat Reader + Live Training */}
              <div className="flex flex-col gap-4 lg:col-span-7">
                {/* Conversation & Live Training Feed */}
                <section className="flex flex-1 flex-col rounded-[28px] border border-white/15 bg-white/[0.05] p-5 backdrop-blur-2xl">
                  <div className="mb-3 flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <Sparkles className="h-4 w-4 text-emerald-400" />
                      <h2 className="text-xs font-semibold uppercase tracking-wider text-white/80">
                        Live Conversation & Training Stream
                      </h2>
                    </div>
                    <span className="rounded-full border border-white/10 bg-black/30 px-2.5 py-0.5 text-[10px] text-white/60">
                      {channel}
                    </span>
                  </div>

                  <div className="mb-4 flex-1 space-y-2.5 overflow-y-auto rounded-2xl border border-white/10 bg-black/35 p-4 min-h-[260px] max-h-[340px]">
                    {messages.length === 0 ? (
                      <p className="text-xs text-white/50">
                        Speak into your mic, type in Tanzanian Kiswahili below, or send a Livestream Chat comment to watch the AI respond with human emotion and facial movement.
                      </p>
                    ) : (
                      messages.map((m, i) => (
                        <div
                          key={i}
                          className={`group rounded-2xl p-3 text-xs ${
                            m.speaker === "assistant"
                              ? "mr-6 border border-emerald-400/25 bg-emerald-500/10 text-emerald-50"
                              : m.speaker === "livestream"
                              ? "ml-6 border border-sky-400/25 bg-sky-500/10 text-sky-50"
                              : "ml-6 bg-white/10 text-white"
                          }`}
                        >
                          <div className="mb-1 flex items-center justify-between text-[10px] text-white/55">
                            <span className="font-medium">
                              {m.author || (m.speaker === "assistant" ? "Sauti Tanzania AI" : "You")}
                              {m.emotion ? ` • ${m.emotion}` : ""}
                            </span>
                            <div className="flex items-center gap-2">
                              {m.latencyMs !== undefined && <span>{m.latencyMs} ms</span>}
                              <button
                                onClick={() => markSavedForTraining(i)}
                                className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] transition ${
                                  m.savedForTraining
                                    ? "bg-emerald-500/30 text-emerald-200"
                                    : "bg-white/10 text-white/70 hover:bg-white/20"
                                }`}
                              >
                                <BookOpenCheck className="h-3 w-3" />
                                {m.savedForTraining ? "Saved to Train" : "Train AI"}
                              </button>
                            </div>
                          </div>
                          {m.text}
                        </div>
                      ))
                    )}
                  </div>

                  {/* Text Turn Input */}
                  <div className="flex gap-2">
                    <input
                      value={voiceInput}
                      onChange={(e) => setVoiceInput(e.target.value)}
                      onKeyDown={(e) => e.key === "Enter" && sendVoiceTextTurn()}
                      placeholder="Train with text or Kiswahili conversation..."
                      className="flex-1 rounded-2xl border border-white/15 bg-black/40 px-4 py-2.5 text-xs text-white placeholder:text-white/40"
                    />
                    <button
                      onClick={sendVoiceTextTurn}
                      className="inline-flex items-center gap-1.5 rounded-2xl bg-white px-4 py-2.5 text-xs font-semibold text-slate-950 transition hover:bg-white/90"
                    >
                      <Play className="h-3.5 w-3.5" />
                      Send
                    </button>
                  </div>
                </section>

                {/* Livestream Chat Reader (TikTok / Meta Live) */}
                <section className="rounded-[24px] border border-white/15 bg-white/[0.05] p-4 backdrop-blur-xl">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <MessageSquareHeart className="h-4 w-4 text-sky-400" />
                      <h3 className="text-xs font-semibold text-white">
                        Livestream Chat Reader (TikTok / Meta Live)
                      </h3>
                    </div>
                    <div className="flex items-center gap-3 text-[11px]">
                      <label className="flex items-center gap-1.5 text-white/75">
                        <input
                          type="checkbox"
                          checked={autoReadChat}
                          onChange={(e) => setAutoReadChat(e.target.checked)}
                          className="accent-emerald-500"
                        />
                        <span>Auto-Read & React Aloud</span>
                      </label>
                      <button
                        onClick={simulateLivestreamChat}
                        className="rounded-full border border-sky-400/30 bg-sky-500/15 px-3 py-1 text-[11px] font-medium text-sky-200 hover:bg-sky-500/25"
                      >
                        Simulate Viewer Chat
                      </button>
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <input
                      value={viewerHandle}
                      onChange={(e) => setViewerHandle(e.target.value)}
                      placeholder="@viewer"
                      className="w-32 rounded-xl border border-white/15 bg-black/40 px-3 py-2 text-xs text-white"
                    />
                    <input
                      value={viewerComment}
                      onChange={(e) => setViewerComment(e.target.value)}
                      onKeyDown={(e) => e.key === "Enter" && sendLivestreamChat()}
                      placeholder="Paste or type live viewer comment..."
                      className="flex-1 rounded-xl border border-white/15 bg-black/40 px-3 py-2 text-xs text-white"
                    />
                    <button
                      onClick={() => sendLivestreamChat()}
                      className="rounded-xl bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400"
                    >
                      Read Chat
                    </button>
                  </div>
                </section>
              </div>
            </div>
          )}

          {activeTab === "interview" && (
            <div className="grid gap-6 lg:grid-cols-12">
              <div className="space-y-4 lg:col-span-4">
                <AIAvatarStage
                  isSpeaking={isSpeaking}
                  isListening={isRecording}
                  speechPulse={speechPulse}
                  audioElement={audioRef.current}
                  facialCues={facialCues}
                  activeReplyText={
                    liveInterim ||
                    (interviewLog[interviewLog.length - 1]?.speaker === "assistant"
                      ? interviewLog[interviewLog.length - 1].text
                      : activeReplyText)
                  }
                  characterStyle={characterStyle}
                  onChangeCharacterStyle={setCharacterStyle}
                />
              </div>
              <section className="space-y-3 rounded-[24px] border border-white/15 bg-white/[0.05] p-5 text-xs backdrop-blur-xl lg:col-span-3">
                <h2 className="text-sm font-semibold">Configure AI Interview</h2>
                <input
                  value={interviewTitle}
                  onChange={(e) => setInterviewTitle(e.target.value)}
                  className="w-full rounded-xl border border-white/15 bg-black/40 p-2.5"
                  placeholder="Interview Title"
                />
                <select
                  value={interviewType}
                  onChange={(e) => setInterviewType(e.target.value)}
                  className="w-full rounded-xl border border-white/15 bg-black/40 p-2.5"
                >
                  <option value="employment">Employment Interview</option>
                  <option value="customer_research">Customer Research</option>
                  <option value="market_research">Market Research</option>
                  <option value="academic_research">Academic Research</option>
                  <option value="survey">Survey</option>
                  <option value="customer_service">Customer Service</option>
                  <option value="training_assessment">Training Assessment</option>
                  <option value="general">General Conversation</option>
                </select>
                <textarea
                  rows={4}
                  value={interviewQuestions}
                  onChange={(e) => setInterviewQuestions(e.target.value)}
                  className="w-full rounded-xl border border-white/15 bg-black/40 p-2.5"
                />
                <button
                  onClick={startLiveVoiceInterview}
                  className="w-full rounded-2xl bg-sky-500 py-2.5 font-semibold text-slate-950 hover:bg-sky-400"
                >
                  Start Real-Time Video Interview
                </button>
                <button
                  onClick={startInterview}
                  className="w-full rounded-2xl border border-emerald-400/30 bg-emerald-500/20 py-2.5 font-semibold text-emerald-200 hover:bg-emerald-500/30"
                >
                  Start Saved Report Interview
                </button>
                {interviewSessionId && (
                  <div className="flex flex-wrap gap-2 pt-2">
                    {["json", "csv", "excel", "pdf"].map((fmt) => (
                      <a
                        key={fmt}
                        href={`${API_URL}/api/interviews/sessions/${interviewSessionId}/report?format=${fmt}`}
                        target="_blank"
                        rel="noreferrer"
                        className="rounded-xl border border-white/15 bg-white/10 px-2.5 py-1 text-[11px] uppercase hover:bg-white/20"
                      >
                        Export {fmt}
                      </a>
                    ))}
                  </div>
                )}
              </section>

              <section className="flex flex-col rounded-[24px] border border-white/15 bg-white/[0.05] p-5 backdrop-blur-xl lg:col-span-5">
                <h2 className="mb-3 text-sm font-semibold">Interview Transcript & Consent Flow</h2>
                <div className="mb-4 flex-1 space-y-2 overflow-y-auto rounded-2xl border border-white/10 bg-black/35 p-4 min-h-[260px]">
                  {interviewLog.map((m, idx) => (
                    <div
                      key={idx}
                      className={`rounded-2xl p-3 text-xs ${
                        m.speaker === "user"
                          ? "ml-8 bg-white/10"
                          : "mr-8 border border-emerald-400/25 bg-emerald-500/10"
                      }`}
                    >
                      {m.text}
                    </div>
                  ))}
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={toggleMic}
                    className={`inline-flex items-center gap-1.5 rounded-2xl px-3.5 py-2.5 text-xs font-semibold transition ${
                      isRecording
                        ? "bg-rose-500 text-white hover:bg-rose-400"
                        : "bg-sky-500 text-slate-950 hover:bg-sky-400"
                    }`}
                  >
                    {isRecording ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                    {isRecording ? "Stop" : "Speak"}
                  </button>
                  <input
                    value={interviewInput}
                    onChange={(e) => setInterviewInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        if (interviewSessionId && token) sendInterviewTurn();
                        else {
                          if (!interviewInput.trim()) return;
                          ensureWsAndSend({
                            type: "text_turn",
                            text: interviewInput,
                            language_preference: languagePref,
                            voice_id: voiceId,
                            character_style: characterStyle,
                          });
                          setInterviewLog((prev) => [...prev, { speaker: "user", text: interviewInput }]);
                          setInterviewInput("");
                        }
                      }
                    }}
                    placeholder="Speak or type your answer (e.g., Ndiyo, niko tayari)..."
                    className="flex-1 rounded-2xl border border-white/15 bg-black/40 px-4 py-2.5 text-xs"
                  />
                  <button
                    onClick={() => {
                      if (interviewSessionId && token) sendInterviewTurn();
                      else if (interviewInput.trim()) {
                        ensureWsAndSend({
                          type: "text_turn",
                          text: interviewInput,
                          language_preference: languagePref,
                          voice_id: voiceId,
                          character_style: characterStyle,
                        });
                        setInterviewLog((prev) => [...prev, { speaker: "user", text: interviewInput }]);
                        setInterviewInput("");
                      }
                    }}
                    className="rounded-2xl bg-emerald-500 px-4 py-2.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
                  >
                    Submit
                  </button>
                </div>
              </section>
            </div>
          )}

          {activeTab === "dataset" && (
            <div className="grid gap-6 lg:grid-cols-3">
              <section className="space-y-3 rounded-[24px] border border-white/15 bg-white/[0.05] p-5 text-xs backdrop-blur-xl">
                <h2 className="text-sm font-semibold">Upload Tanzanian Speech Sample</h2>
                <input
                  type="file"
                  accept=".wav,.mp3,.ogg,.m4a,.webm"
                  onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                  className="w-full text-xs text-white/80"
                />
                <input
                  value={speakerId}
                  onChange={(e) => setSpeakerId(e.target.value)}
                  placeholder="Pseudonymous Speaker ID"
                  className="w-full rounded-xl border border-white/15 bg-black/40 p-2.5"
                />
                <select
                  value={region}
                  onChange={(e) => setRegion(e.target.value)}
                  className="w-full rounded-xl border border-white/15 bg-black/40 p-2.5"
                >
                  {TANZANIAN_REGIONS.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
                <input
                  value={dialect}
                  onChange={(e) => setDialect(e.target.value)}
                  placeholder="Dialect / Speech Variety"
                  className="w-full rounded-xl border border-white/15 bg-black/40 p-2.5"
                />
                <textarea
                  rows={3}
                  value={datasetTranscript}
                  onChange={(e) => setDatasetTranscript(e.target.value)}
                  placeholder="Correct Kiswahili transcript..."
                  className="w-full rounded-xl border border-white/15 bg-black/40 p-2.5"
                />
                <button
                  onClick={uploadDatasetItem}
                  className="w-full rounded-2xl bg-emerald-500 py-2.5 font-semibold text-slate-950 hover:bg-emerald-400"
                >
                  Upload & Encrypt Sample
                </button>
              </section>

              <section className="rounded-[24px] border border-white/15 bg-white/[0.05] p-5 backdrop-blur-xl lg:col-span-2">
                <h2 className="mb-3 text-sm font-semibold">Dataset Items ({datasetItems.length})</h2>
                <div className="space-y-2 text-xs">
                  {datasetItems.map((item, idx) => (
                    <div
                      key={idx}
                      className="flex items-center justify-between rounded-2xl border border-white/10 bg-black/35 p-3"
                    >
                      <div>
                        <div className="font-medium text-emerald-300">
                          {String(item.audio_id)} • {String(item.region)}
                        </div>
                        <div className="text-white/65">{String(item.transcript)}</div>
                      </div>
                      <span className="rounded-full bg-white/10 px-2.5 py-1 text-[10px] uppercase">
                        {String(item.reviewer_status)}
                      </span>
                    </div>
                  ))}
                </div>
              </section>
            </div>
          )}

          {activeTab === "admin" && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-sm font-semibold">
                  <ShieldCheck className="h-4 w-4 text-emerald-400" />
                  Platform Metrics & Tanzanian PDPA Compliance
                </h2>
                <button
                  onClick={loadAdminDashboard}
                  className="rounded-full border border-white/15 bg-white/10 px-4 py-1.5 text-xs hover:bg-white/20"
                >
                  Refresh Metrics
                </button>
              </div>
              <pre className="overflow-x-auto rounded-[24px] border border-white/15 bg-black/40 p-5 text-xs text-emerald-300">
                {adminData
                  ? JSON.stringify(adminData, null, 2)
                  : "Sign in as an administrator to view live dashboard metrics."}
              </pre>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
