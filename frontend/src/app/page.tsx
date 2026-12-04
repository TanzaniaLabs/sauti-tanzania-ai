"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  Activity,
  BarChart3,
  Database,
  FileText,
  Mic,
  MicOff,
  Play,
  Radio,
  ShieldCheck,
  Square,
  UserCheck,
  Volume2,
} from "lucide-react";
import { API_URL, AuthUser, WS_URL, apiRequest } from "@/lib/api";

type TabKey = "voice" | "interview" | "dataset" | "admin";

interface ChatMessage {
  speaker: "user" | "assistant";
  text: string;
  confidence?: number;
  latencyMs?: number;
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

export default function SautiTanzaniaDashboard() {
  const [activeTab, setActiveTab] = useState<TabKey>("voice");
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<AuthUser | null>(null);

  // Auth form
  const [email, setEmail] = useState("admin@sautitanzania.ai");
  const [password, setPassword] = useState("SautiTZ2026!");
  const [fullName, setFullName] = useState("Amina Hassan");
  const [authRole, setAuthRole] = useState("super_admin");
  const [authStatus, setAuthStatus] = useState("");

  // Voice & Livestream state
  const [wsConnected, setWsConnected] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [languagePref, setLanguagePref] = useState("sw-TZ");
  const [channel, setChannel] = useState("livestream_tiktok");
  const [voiceId, setVoiceId] = useState("tz-dar-amina-v1");
  const [voiceInput, setVoiceInput] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const wsRef = useRef<WebSocket | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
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

  const connectWebSocket = () => {
    const sid = `live-${Date.now()}`;
    const ws = new WebSocket(`${WS_URL}/ws/voice/${sid}`);
    ws.onopen = () => setWsConnected(true);
    ws.onclose = () => setWsConnected(false);
    ws.onmessage = (ev) => {
      const data = JSON.parse(ev.data);
      if (data.type === "voice_response") {
        setMessages((prev) => [
          ...prev,
          { speaker: "user", text: data.user_transcript, confidence: data.asr_confidence },
          { speaker: "assistant", text: data.ai_reply, latencyMs: data.latency_ms },
        ]);
        if (data.tts_audio_base64 && audioRef.current) {
          audioRef.current.src = `data:audio/wav;base64,${data.tts_audio_base64}`;
          audioRef.current.play().catch(() => {});
        }
      } else if (data.type === "interrupted_ack") {
        if (audioRef.current) {
          audioRef.current.pause();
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

  const handleAuth = async (mode: "login" | "register") => {
    try {
      setAuthStatus("Inaunganisha...");
      const endpoint = mode === "login" ? "/api/auth/login" : "/api/auth/register";
      const body =
        mode === "login"
          ? { email, password }
          : { email, full_name: fullName, password, role: authRole, consent_given: true };
      const res = await apiRequest<{ access_token: string; user: AuthUser }>(endpoint, {
        method: "POST",
        body: JSON.stringify(body),
      });
      setToken(res.access_token);
      setUser(res.user);
      setAuthStatus(`Karibu, ${res.user.full_name} (${res.user.role})`);
    } catch (err) {
      setAuthStatus(err instanceof Error ? err.message : "Auth failed");
    }
  };

  const sendVoiceTextTurn = () => {
    if (!voiceInput.trim()) return;
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
      connectWebSocket();
      setTimeout(() => {
        wsRef.current?.send(
          JSON.stringify({
            type: "text_turn",
            text: voiceInput,
            language_preference: languagePref,
            voice_id: voiceId,
          })
        );
      }, 300);
    } else {
      wsRef.current.send(
        JSON.stringify({
          type: "text_turn",
          text: voiceInput,
          language_preference: languagePref,
          voice_id: voiceId,
        })
      );
    }
    setVoiceInput("");
  };

  const handleBargeIn = () => {
    if (audioRef.current) audioRef.current.pause();
    wsRef.current?.send(JSON.stringify({ type: "barge_in" }));
  };

  const toggleMic = async () => {
    if (isRecording) {
      mediaRecorderRef.current?.stop();
      setIsRecording(false);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      const chunks: BlobPart[] = [];
      mr.ondataavailable = (e) => chunks.push(e.data);
      mr.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunks, { type: "audio/webm" });
        const reader = new FileReader();
        reader.onloadend = () => {
          const b64 = String(reader.result).split(",")[1] || "";
          wsRef.current?.send(
            JSON.stringify({
              type: "audio_chunk",
              audio_base64: b64,
              file_ext: "webm",
              language_preference: languagePref,
              voice_id: voiceId,
            })
          );
        };
        reader.readAsDataURL(blob);
      };
      mr.start();
      mediaRecorderRef.current = mr;
      setIsRecording(true);
    } catch {
      setAuthStatus("Microphone permission denied or unavailable.");
    }
  };

  const startInterview = async () => {
    if (!token) return;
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
    const res = await apiRequest<{ ai_message: string }>(
      `/api/interviews/sessions/${interviewSessionId}/turn`,
      {
        method: "POST",
        body: JSON.stringify({ participant_text: text }),
      },
      token
    );
    setInterviewLog((prev) => [...prev, { speaker: "assistant", text: res.ai_message }]);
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
    <div className="min-h-screen bg-[#0b1117] text-slate-100">
      <audio ref={audioRef} className="hidden" />
      <header className="border-b border-slate-800 bg-[#101822]/90 px-6 py-4">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-500/20 text-emerald-400">
              <Radio className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-lg font-semibold tracking-tight">Sauti Tanzania AI</h1>
              <p className="text-xs text-slate-400">
                Tanzanian Kiswahili Voice AI • Livestreams (TikTok / Meta) • AI Interviews
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {user ? (
              <span className="inline-flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs text-emerald-300">
                <UserCheck className="h-4 w-4" />
                {user.full_name} ({user.role})
              </span>
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                <input
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="Email"
                  className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs"
                />
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Password"
                  className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs"
                />
                <button
                  onClick={() => handleAuth("register")}
                  className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium hover:bg-emerald-500"
                >
                  Register
                </button>
                <button
                  onClick={() => handleAuth("login")}
                  className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium hover:bg-slate-700"
                >
                  Login
                </button>
              </div>
            )}
          </div>
        </div>
        {authStatus && (
          <div className="mx-auto mt-2 max-w-7xl text-xs text-emerald-400">{authStatus}</div>
        )}
      </header>

      <nav className="border-b border-slate-800 bg-[#0e151e] px-6">
        <div className="mx-auto flex max-w-7xl gap-2 py-2">
          {[
            { key: "voice", label: "Live Voice & Livestream", icon: Volume2 },
            { key: "interview", label: "AI Interview Engine", icon: FileText },
            { key: "dataset", label: "Swahili Dataset & Training", icon: Database },
            { key: "admin", label: "Admin & PDPA Analytics", icon: BarChart3 },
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
                className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition ${
                  active
                    ? "bg-emerald-600 text-white"
                    : "text-slate-400 hover:bg-slate-800 hover:text-slate-200"
                }`}
              >
                <Icon className="h-4 w-4" />
                {tab.label}
              </button>
            );
          })}
        </div>
      </nav>

      <main className="mx-auto max-w-7xl p-6">
        {activeTab === "voice" && (
          <div className="grid gap-6 lg:grid-cols-3">
            <section className="rounded-2xl border border-slate-800 bg-[#121a24] p-5">
              <h2 className="mb-4 text-sm font-semibold text-slate-200">
                Real-Time Voice Controls
              </h2>
              <div className="space-y-4 text-xs">
                <div>
                  <label className="mb-1 block text-slate-400">Language Mode</label>
                  <select
                    value={languagePref}
                    onChange={(e) => setLanguagePref(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 p-2"
                  >
                    <option value="sw-TZ">Tanzanian Kiswahili (Default)</option>
                    <option value="sw-en">Swahili-English Bilingual</option>
                    <option value="en">English</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-slate-400">Channel</label>
                  <select
                    value={channel}
                    onChange={(e) => setChannel(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 p-2"
                  >
                    <option value="livestream_tiktok">TikTok Livestream</option>
                    <option value="livestream_meta">Meta / Instagram Live</option>
                    <option value="web">Web Voice Session</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-slate-400">Tanzanian TTS Voice</label>
                  <select
                    value={voiceId}
                    onChange={(e) => setVoiceId(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-900 p-2"
                  >
                    <option value="tz-dar-amina-v1">Amina (Dar es Salaam)</option>
                    <option value="tz-zanzibar-juma-v1">Juma (Zanzibar)</option>
                    <option value="tz-arusha-neema-v1">Neema (Arusha)</option>
                  </select>
                </div>
                <div className="flex flex-wrap gap-2 pt-2">
                  <button
                    onClick={connectWebSocket}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-2 font-medium hover:bg-sky-500"
                  >
                    <Activity className="h-4 w-4" />
                    {wsConnected ? "Connected" : "Connect WS"}
                  </button>
                  <button
                    onClick={toggleMic}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-2 font-medium ${
                      isRecording ? "bg-rose-600 hover:bg-rose-500" : "bg-emerald-600 hover:bg-emerald-500"
                    }`}
                  >
                    {isRecording ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                    {isRecording ? "Stop Mic" : "Start Mic"}
                  </button>
                  <button
                    onClick={handleBargeIn}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-amber-300 hover:bg-amber-500/20"
                  >
                    <Square className="h-4 w-4" />
                    Interrupt
                  </button>
                </div>
              </div>
            </section>

            <section className="flex flex-col rounded-2xl border border-slate-800 bg-[#121a24] p-5 lg:col-span-2">
              <h2 className="mb-3 text-sm font-semibold text-slate-200">
                Live Conversation Transcript ({channel})
              </h2>
              <div className="mb-4 flex-1 space-y-3 overflow-y-auto rounded-xl border border-slate-800 bg-[#0b1117] p-4 min-h-[280px]">
                {messages.length === 0 ? (
                  <p className="text-xs text-slate-500">
                    Connect WebSocket and speak or type in Tanzanian Kiswahili (e.g., &ldquo;Mambo vipi, naitwa Juma kutoka Dar es Salaam&rdquo;).
                  </p>
                ) : (
                  messages.map((m, i) => (
                    <div
                      key={i}
                      className={`rounded-xl p-3 text-xs ${
                        m.speaker === "user"
                          ? "ml-8 bg-slate-800 text-slate-100"
                          : "mr-8 border border-emerald-500/30 bg-emerald-950/30 text-emerald-100"
                      }`}
                    >
                      <div className="mb-1 flex justify-between text-[10px] text-slate-400">
                        <span>{m.speaker === "user" ? "Speaker" : "Sauti Tanzania AI"}</span>
                        {m.latencyMs !== undefined && <span>{m.latencyMs} ms</span>}
                      </div>
                      {m.text}
                    </div>
                  ))
                )}
              </div>
              <div className="flex gap-2">
                <input
                  value={voiceInput}
                  onChange={(e) => setVoiceInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && sendVoiceTextTurn()}
                  placeholder="Andika ujumbe wa Kiswahili au Swahili-English..."
                  className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs"
                />
                <button
                  onClick={sendVoiceTextTurn}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium hover:bg-emerald-500"
                >
                  <Play className="h-3.5 w-3.5" />
                  Send
                </button>
              </div>
            </section>
          </div>
        )}

        {activeTab === "interview" && (
          <div className="grid gap-6 lg:grid-cols-3">
            <section className="space-y-3 rounded-2xl border border-slate-800 bg-[#121a24] p-5 text-xs">
              <h2 className="text-sm font-semibold">Configure AI Interview</h2>
              <input
                value={interviewTitle}
                onChange={(e) => setInterviewTitle(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-900 p-2"
                placeholder="Interview Title"
              />
              <select
                value={interviewType}
                onChange={(e) => setInterviewType(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-900 p-2"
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
                className="w-full rounded-lg border border-slate-700 bg-slate-900 p-2"
              />
              <button
                onClick={startInterview}
                className="w-full rounded-lg bg-emerald-600 py-2 font-medium hover:bg-emerald-500"
              >
                Start AI Interview Session
              </button>
              {interviewSessionId && (
                <div className="flex flex-wrap gap-2 pt-2">
                  {["json", "csv", "excel", "pdf"].map((fmt) => (
                    <a
                      key={fmt}
                      href={`${API_URL}/api/interviews/sessions/${interviewSessionId}/report?format=${fmt}`}
                      target="_blank"
                      rel="noreferrer"
                      className="rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] uppercase hover:bg-slate-700"
                    >
                      Export {fmt}
                    </a>
                  ))}
                </div>
              )}
            </section>

            <section className="flex flex-col rounded-2xl border border-slate-800 bg-[#121a24] p-5 lg:col-span-2">
              <h2 className="mb-3 text-sm font-semibold">Interview Transcript & Consent Flow</h2>
              <div className="mb-4 flex-1 space-y-2 overflow-y-auto rounded-xl border border-slate-800 bg-[#0b1117] p-4 min-h-[260px]">
                {interviewLog.map((m, idx) => (
                  <div
                    key={idx}
                    className={`rounded-lg p-3 text-xs ${
                      m.speaker === "user"
                        ? "ml-8 bg-slate-800"
                        : "mr-8 border border-emerald-500/30 bg-emerald-950/30"
                    }`}
                  >
                    {m.text}
                  </div>
                ))}
              </div>
              <div className="flex gap-2">
                <input
                  value={interviewInput}
                  onChange={(e) => setInterviewInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && sendInterviewTurn()}
                  placeholder="Jibu la mshiriki (e.g., Ndiyo, niko tayari)..."
                  className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs"
                />
                <button
                  onClick={sendInterviewTurn}
                  className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium hover:bg-emerald-500"
                >
                  Submit Answer
                </button>
              </div>
            </section>
          </div>
        )}

        {activeTab === "dataset" && (
          <div className="grid gap-6 lg:grid-cols-3">
            <section className="space-y-3 rounded-2xl border border-slate-800 bg-[#121a24] p-5 text-xs">
              <h2 className="text-sm font-semibold">Upload Tanzanian Speech Sample</h2>
              <input
                type="file"
                accept=".wav,.mp3,.ogg,.m4a,.webm"
                onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                className="w-full text-xs text-slate-300"
              />
              <input
                value={speakerId}
                onChange={(e) => setSpeakerId(e.target.value)}
                placeholder="Pseudonymous Speaker ID"
                className="w-full rounded-lg border border-slate-700 bg-slate-900 p-2"
              />
              <select
                value={region}
                onChange={(e) => setRegion(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-900 p-2"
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
                className="w-full rounded-lg border border-slate-700 bg-slate-900 p-2"
              />
              <textarea
                rows={3}
                value={datasetTranscript}
                onChange={(e) => setDatasetTranscript(e.target.value)}
                placeholder="Correct Kiswahili transcript..."
                className="w-full rounded-lg border border-slate-700 bg-slate-900 p-2"
              />
              <button
                onClick={uploadDatasetItem}
                className="w-full rounded-lg bg-emerald-600 py-2 font-medium hover:bg-emerald-500"
              >
                Upload & Encrypt Sample
              </button>
            </section>

            <section className="rounded-2xl border border-slate-800 bg-[#121a24] p-5 lg:col-span-2">
              <h2 className="mb-3 text-sm font-semibold">Dataset Items ({datasetItems.length})</h2>
              <div className="space-y-2 text-xs">
                {datasetItems.map((item, idx) => (
                  <div
                    key={idx}
                    className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#0b1117] p-3"
                  >
                    <div>
                      <div className="font-medium text-emerald-300">
                        {String(item.audio_id)} • {String(item.region)}
                      </div>
                      <div className="text-slate-400">{String(item.transcript)}</div>
                    </div>
                    <span className="rounded bg-slate-800 px-2 py-1 text-[10px] uppercase">
                      {String(item.reviewer_status)}
                    </span>
                  </div>
                ))}
              </div>
            </section>
          </div>
        )}

        {activeTab === "admin" && (
          <div className="space-y-6">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold">
                <ShieldCheck className="h-4 w-4 text-emerald-400" />
                Platform Metrics & Tanzanian PDPA Compliance
              </h2>
              <button
                onClick={loadAdminDashboard}
                className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs hover:bg-slate-700"
              >
                Refresh Metrics
              </button>
            </div>
            <pre className="overflow-x-auto rounded-2xl border border-slate-800 bg-[#121a24] p-5 text-xs text-emerald-300">
              {adminData
                ? JSON.stringify(adminData, null, 2)
                : "Login as an administrator to view live dashboard metrics."}
            </pre>
          </div>
        )}
      </main>
    </div>
  );
}
