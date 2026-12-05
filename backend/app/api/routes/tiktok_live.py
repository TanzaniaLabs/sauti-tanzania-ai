"""TikTok Live Studio Browser Source (/stream) & Control Panel (/admin) routes."""

from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.services.tiktok_cohost import cohost_manager

router = APIRouter(tags=["TikTok Live Co-Host"])


class ConnectRequest(BaseModel):
    username: str


class SimulateRequest(BaseModel):
    kind: str  # "host_mic" | "comment" | "follow" | "gift"
    username: str = "viewer_tz"
    text: str = ""


class MuteRequest(BaseModel):
    muted: bool


class CharacterRequest(BaseModel):
    character_style: str  # "corporate" | "pop_culture" | "glam_bold"


@router.post("/api/tiktok/connect")
async def connect_tiktok_live(payload: ConnectRequest):
    return await cohost_manager.connect_tiktok(payload.username)


@router.post("/api/tiktok/disconnect")
async def disconnect_tiktok_live():
    await cohost_manager.disconnect_tiktok()
    return {"status": "disconnected"}


@router.post("/api/tiktok/simulate")
async def simulate_tiktok_event(payload: SimulateRequest):
    await cohost_manager.enqueue_event(
        kind=payload.kind,
        username=payload.username,
        text=payload.text,
    )
    return {"status": "queued", "kind": payload.kind}


@router.post("/api/tiktok/mute")
async def set_mute(payload: MuteRequest):
    cohost_manager.is_muted = payload.muted
    await cohost_manager.broadcast(cohost_manager._snapshot_state())
    return {"is_muted": cohost_manager.is_muted}


@router.post("/api/tiktok/character")
async def set_character(payload: CharacterRequest):
    if payload.character_style in {"corporate", "pop_culture", "glam_bold"}:
        cohost_manager.character_style = payload.character_style
        await cohost_manager.broadcast(cohost_manager._snapshot_state())
    return {"character_style": cohost_manager.character_style}


@router.websocket("/ws/tiktok-cohost")
async def tiktok_cohost_ws(websocket: WebSocket, role: str = "stream"):
    await websocket.accept()
    if role == "admin":
        cohost_manager.admin_clients.add(websocket)
    else:
        cohost_manager.stream_clients.add(websocket)

    await websocket.send_json(cohost_manager._snapshot_state())

    try:
        while True:
            msg = await websocket.receive_json()
            mtype = msg.get("type")
            if mtype == "speaking_done":
                cohost_manager.mark_speaking_done()
            elif mtype == "host_mic":
                await cohost_manager.enqueue_event(
                    kind="host_mic",
                    username="Host",
                    text=msg.get("text", ""),
                )
            elif mtype == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        cohost_manager.stream_clients.discard(websocket)
        cohost_manager.admin_clients.discard(websocket)


STREAM_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>NAIMA AI — TikTok Live Studio Browser Source</title>
  <style>
    html, body {
      margin: 0;
      padding: 0;
      width: 100%;
      height: 100%;
      background: transparent;
      overflow: hidden;
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", Inter, sans-serif;
    }
    .stage {
      position: relative;
      width: 100%;
      height: 100%;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
    }
    .avatar-wrap {
      position: relative;
      width: 340px;
      height: 595px;
      border-radius: 28px;
      overflow: hidden;
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
    }
    canvas {
      width: 100%;
      height: 100%;
      display: block;
    }
    .emotion-pill {
      position: absolute;
      top: 14px;
      left: 14px;
      padding: 5px 12px;
      border-radius: 999px;
      background: rgba(15, 23, 42, 0.65);
      border: 1px solid rgba(255, 255, 255, 0.2);
      color: #6ee7b7;
      font-size: 12px;
      font-weight: 600;
      backdrop-filter: blur(10px);
    }
  </style>
</head>
<body>
  <div class="stage">
    <div class="avatar-wrap">
      <div id="emotionPill" class="emotion-pill">[warm]</div>
      <canvas id="avatarCanvas" width="340" height="595"></canvas>
    </div>
  </div>
  <audio id="ttsPlayer" crossorigin="anonymous"></audio>

  <script>
    const canvas = document.getElementById("avatarCanvas");
    const ctx = canvas.getContext("2d");
    const emotionPill = document.getElementById("emotionPill");
    const ttsPlayer = document.getElementById("ttsPlayer");

    let characterStyle = "pop_culture";
    let currentEmotion = "warm";
    let isSpeaking = false;
    let wordPulse = 0;
    let img = new Image();
    let analyser = null;
    let audioCtx = null;
    let sourceAttached = false;
    const dataArray = new Uint8Array(128);

    function loadCharacter(style) {
      characterStyle = style || "pop_culture";
      img = new Image();
      img.src = `/static/avatars/${characterStyle}.jpg`;
    }
    loadCharacter(characterStyle);

    const EMO_MAP = {
      happy: "[happy] 😊",
      laugh: "[laugh] 😂",
      curious: "[curious] 🤔",
      surprised: "[surprised] 😮",
      warm: "[warm] 💛",
    };

    function connectWS() {
      const proto = location.protocol === "https:" ? "wss:" : "ws:";
      const ws = new WebSocket(`${proto}//${location.host}/ws/tiktok-cohost?role=stream`);

      ws.onmessage = async (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.type === "state_snapshot") {
          if (msg.character_style && msg.character_style !== characterStyle) {
            loadCharacter(msg.character_style);
          }
        } else if (msg.type === "cohost_speak") {
          currentEmotion = msg.emotion || "warm";
          emotionPill.textContent = EMO_MAP[currentEmotion] || `[${currentEmotion}]`;

          if (msg.audio_base64) {
            try {
              if (!audioCtx) {
                audioCtx = new (window.AudioContext || window.webkitAudioContext)();
                analyser = audioCtx.createAnalyser();
                analyser.fftSize = 256;
              }
              if (audioCtx.state === "suspended") await audioCtx.resume();
              if (!sourceAttached) {
                const src = audioCtx.createMediaElementSource(ttsPlayer);
                src.connect(analyser);
                analyser.connect(audioCtx.destination);
                sourceAttached = true;
              }
              ttsPlayer.src = `data:audio/mp3;base64,${msg.audio_base64}`;
              isSpeaking = true;
              ttsPlayer.onended = () => {
                isSpeaking = false;
                ws.send(JSON.stringify({ type: "speaking_done" }));
              };
              await ttsPlayer.play();
              return;
            } catch (e) {
              // Fall through to speechSynthesis fallback
            }
          }

          // Fallback to browser speechSynthesis if edge-tts audio unavailable
          if ("speechSynthesis" in window) {
            window.speechSynthesis.cancel();
            const utter = new SpeechSynthesisUtterance(msg.spoken_text);
            utter.lang = "sw-KE";
            utter.rate = 1.02;
            utter.onstart = () => { isSpeaking = true; };
            utter.onboundary = () => { wordPulse = 1.0; };
            utter.onend = () => {
              isSpeaking = false;
              ws.send(JSON.stringify({ type: "speaking_done" }));
            };
            window.speechSynthesis.speak(utter);
          } else {
            ws.send(JSON.stringify({ type: "speaking_done" }));
          }
        }
      };

      ws.onclose = () => setTimeout(connectWS, 1500);
    }
    connectWS();

    let lastBlink = performance.now();
    let blinking = false;

    function render(now) {
      const w = canvas.width;
      const h = canvas.height;
      const t = now / 1000;

      if (!blinking && now - lastBlink > 3200) {
        blinking = true;
        lastBlink = now;
      } else if (blinking && now - lastBlink > 130) {
        blinking = false;
      }

      wordPulse *= 0.86;
      let mouthOpen = 0;
      if (isSpeaking) {
        let rms = 0;
        if (analyser) {
          analyser.getByteTimeDomainData(dataArray);
          let sum = 0;
          for (let i = 0; i < dataArray.length; i++) {
            const v = (dataArray[i] - 128) / 128;
            sum += v * v;
          }
          rms = Math.min(1, Math.sqrt(sum / dataArray.length) * 5.2);
        }
        const wave = 0.28 + 0.52 * Math.abs(Math.sin(t * 10.2)) * Math.abs(Math.cos(t * 4.1));
        mouthOpen = Math.max(rms, wordPulse, wave);
      }

      // Expression-driven head/body dynamics
      const laughBounce = currentEmotion === "laugh" && isSpeaking ? Math.sin(t * 14) * 3.5 : 0;
      const surprisedScale = currentEmotion === "surprised" ? 1.03 : 1.0;
      const curiousTilt = currentEmotion === "curious" ? 0.032 : 0;
      const breathY = Math.sin(t * 1.4) * 1.8 + laughBounce;
      const tiltRad = (isSpeaking ? Math.sin(t * 1.9) * 0.022 : Math.sin(t * 0.6) * 0.006) + curiousTilt;
      const zoom = (isSpeaking ? 1.022 + mouthOpen * 0.014 : 1.01) * surprisedScale;

      ctx.clearRect(0, 0, w, h);

      if (img.complete && img.naturalWidth > 0) {
        const scale = Math.max(w / img.width, h / img.height);
        const drawW = img.width * scale;
        const drawH = img.height * scale;

        ctx.save();
        ctx.translate(w / 2, h / 2 + breathY);
        ctx.rotate(tiltRad);
        ctx.scale(zoom, zoom);
        ctx.drawImage(img, -drawW / 2, -h / 2, drawW, drawH);

        if (isSpeaking && mouthOpen > 0.06) {
          const mouthY = -h / 2 + h * 0.25;
          const jawDrop = mouthOpen * 4.5;
          ctx.fillStyle = `rgba(38, 8, 12, ${0.46 * mouthOpen})`;
          ctx.beginPath();
          ctx.ellipse(0, mouthY + 1, 10 + mouthOpen * 4, 1.5 + jawDrop * 0.7, 0, 0, Math.PI * 2);
          ctx.fill();

          const srcY = 0.25 * img.height;
          const srcH = img.height * 0.075;
          const dstH = h * 0.075;
          const sliceW = drawW * 0.28;
          ctx.drawImage(img, img.width * 0.36, srcY, img.width * 0.28, srcH, -sliceW / 2, mouthY + jawDrop, sliceW, dstH);
        }

        if (blinking) {
          ctx.fillStyle = "rgba(45, 22, 12, 0.32)";
          ctx.filter = "blur(3px)";
          ctx.beginPath();
          ctx.ellipse(0, -h / 2 + h * 0.185, w * 0.14, h * 0.011, 0, 0, Math.PI * 2);
          ctx.fill();
          ctx.filter = "none";
        }
        ctx.restore();
      }
      requestAnimationFrame(render);
    }
    requestAnimationFrame(render);
  </script>
</body>
</html>
"""


ADMIN_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>NAIMA AI — TikTok Live Co-Host Admin</title>
  <style>
    body {
      margin: 0;
      padding: 24px;
      background: #070b12;
      color: #f8fafc;
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", Inter, sans-serif;
    }
    .container { max-width: 1080px; margin: 0 auto; display: grid; gap: 18px; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); }
    .card {
      background: rgba(255, 255, 255, 0.05);
      border: 1px solid rgba(255, 255, 255, 0.12);
      border-radius: 22px;
      padding: 20px;
      backdrop-filter: blur(16px);
    }
    h1 { margin: 0 0 6px; font-size: 20px; }
    h2 { margin: 0 0 12px; font-size: 14px; text-transform: uppercase; letter-spacing: 0.06em; color: #94a3b8; }
    input, select, button {
      border-radius: 12px;
      border: 1px solid rgba(255, 255, 255, 0.16);
      background: rgba(0, 0, 0, 0.35);
      color: #fff;
      padding: 10px 12px;
      font-size: 13px;
    }
    button { cursor: pointer; font-weight: 600; }
    .btn-primary { background: #10b981; color: #052e16; border: none; }
    .btn-sky { background: #38bdf8; color: #082f49; border: none; }
    .btn-rose { background: #f43f5e; color: #fff; border: none; }
    .row { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 10px; }
    .log-item {
      padding: 10px;
      border-radius: 12px;
      background: rgba(0, 0, 0, 0.35);
      border: 1px solid rgba(255, 255, 255, 0.08);
      margin-bottom: 8px;
      font-size: 12px;
    }
    .tag { color: #34d399; font-weight: 700; }
  </style>
</head>
<body>
  <div style="max-width:1080px;margin:0 auto 18px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
    <div>
      <h1>NAIMA AI — TikTok Live Co-Host Control Panel</h1>
      <div style="font-size:12px;color:#94a3b8;">Priority Queue: (1) Host Mic → (2) Viewer Comments/Gifts → (3) Batched Followers • Voice: sw-TZ-RehemaNeural</div>
    </div>
    <a href="/stream" target="_blank" style="color:#38bdf8;font-size:13px;font-weight:600;text-decoration:none;border:1px solid rgba(56,189,248,0.4);padding:8px 14px;border-radius:999px;">Open /stream Browser Source ↗</a>
  </div>

  <div class="container">
    <section class="card">
      <h2>1. TikTok Live Connection</h2>
      <div class="row">
        <input id="tiktokUser" placeholder="@username" style="flex:1;" />
        <button id="connectBtn" class="btn-primary" onclick="connectTikTok()">Connect to Live</button>
        <button onclick="disconnectTikTok()">Disconnect</button>
      </div>
      <div id="tiktokStatus" style="font-size:12px;color:#38bdf8;margin-bottom:14px;">Status: disconnected</div>

      <h2>2. Avatar & Audio Controls</h2>
      <div class="row">
        <select id="charSelect" onchange="setCharacter()">
          <option value="corporate">Nia (Corporate)</option>
          <option value="pop_culture" selected>Ada (Pop Culture)</option>
          <option value="glam_bold">Mapenzi (Glam Style)</option>
        </select>
        <button id="muteBtn" onclick="toggleMute()">Mute AI</button>
      </div>

      <h2>3. Live Host Microphone</h2>
      <div class="row">
        <button id="micBtn" class="btn-sky" onclick="toggleMic()">Start VAD Mic</button>
        <input id="hostSpeechInput" placeholder="Or type host speech..." style="flex:1;" />
        <button class="btn-primary" onclick="sendHostSpeech()">Speak</button>
      </div>
      <div id="micStatus" style="font-size:12px;color:#94a3b8;">Mic: off</div>
    </section>

    <section class="card">
      <h2>4. Test TikTok Events & Priority Queue</h2>
      <div class="row">
        <input id="simUser" value="asha_dar" placeholder="Viewer username" style="width:130px;" />
        <input id="simText" value="Mambo vipi! Leo mnaongelea nini live?" placeholder="Comment or gift" style="flex:1;" />
      </div>
      <div class="row">
        <button class="btn-sky" onclick="simEvent('comment')">Simulate Comment</button>
        <button class="btn-primary" onclick="simEvent('follow')">Simulate 1 Follower</button>
        <button class="btn-primary" onclick="simFollowerBurst()">Simulate 3 Followers (Batch)</button>
        <button class="btn-rose" onclick="simEvent('gift', 'Simba')">Simulate Gift</button>
      </div>

      <h2 style="margin-top:16px;">Live Queue & Co-Host Replies</h2>
      <div id="queueMeta" style="font-size:12px;color:#94a3b8;margin-bottom:8px;">Queue: 0 | Follower buffer: 0</div>
      <div id="logs" style="max-height:300px;overflow-y:auto;"></div>
    </section>
  </div>

  <script>
    let isMuted = false;
    let micActive = false;
    let recognition = null;
    let ws = null;

    function connectWS() {
      const proto = location.protocol === "https:" ? "wss:" : "ws:";
      ws = new WebSocket(`${proto}//${location.host}/ws/tiktok-cohost?role=admin`);
      ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.type === "state_snapshot") {
          document.getElementById("tiktokStatus").textContent =
            `Status: ${msg.tiktok_status}${msg.tiktok_username ? " (@" + msg.tiktok_username + ")" : ""}`;
          isMuted = msg.is_muted;
          document.getElementById("muteBtn").textContent = isMuted ? "Unmute AI" : "Mute AI";
          document.getElementById("queueMeta").textContent =
            `Queue: ${msg.queue_size} | Follower buffer: ${(msg.follower_buffer || []).length} | Speaking: ${msg.is_speaking}`;
          const logsEl = document.getElementById("logs");
          logsEl.innerHTML = (msg.recent_logs || []).slice().reverse().map((l) => `
            <div class="log-item">
              <div><span class="tag">[${l.emotion}]</span> <strong>P${l.priority} • ${l.kind}</strong> (@${l.username})</div>
              <div style="color:#94a3b8;margin:3px 0;">Input: ${l.input_text}</div>
              <div>${l.reply_tagged}</div>
            </div>
          `).join("");
        }
      };
      ws.onclose = () => setTimeout(connectWS, 1500);
    }
    connectWS();

    async function connectTikTok() {
      const username = document.getElementById("tiktokUser").value;
      await fetch("/api/tiktok/connect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username }),
      });
    }

    async function disconnectTikTok() {
      await fetch("/api/tiktok/disconnect", { method: "POST" });
    }

    async function toggleMute() {
      await fetch("/api/tiktok/mute", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ muted: !isMuted }),
      });
    }

    async function setCharacter() {
      const character_style = document.getElementById("charSelect").value;
      await fetch("/api/tiktok/character", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ character_style }),
      });
    }

    async function simEvent(kind, overrideText) {
      const username = document.getElementById("simUser").value || "viewer_tz";
      const text = overrideText || document.getElementById("simText").value;
      await fetch("/api/tiktok/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind, username, text }),
      });
    }

    async function simFollowerBurst() {
      for (const u of ["juma_dar", "neema_arusha", "baraka_mwanza"]) {
        await fetch("/api/tiktok/simulate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ kind: "follow", username: u, text: "" }),
        });
      }
    }

    async function sendHostSpeech() {
      const text = document.getElementById("hostSpeechInput").value.trim();
      if (!text) return;
      document.getElementById("hostSpeechInput").value = "";
      await fetch("/api/tiktok/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind: "host_mic", username: "Host", text }),
      });
    }

    function toggleMic() {
      if (micActive) {
        micActive = false;
        recognition?.stop();
        document.getElementById("micBtn").textContent = "Start VAD Mic";
        document.getElementById("micStatus").textContent = "Mic: off";
        return;
      }
      const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!Rec) {
        document.getElementById("micStatus").textContent = "Web Speech API requires Chrome/Edge. Use the text input above.";
        return;
      }
      recognition = new Rec();
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.lang = "sw-TZ";
      recognition.onresult = (ev) => {
        for (let i = ev.resultIndex; i < ev.results.length; i++) {
          const r = ev.results[i];
          if (r.isFinal && r[0]?.transcript?.trim()) {
            const txt = r[0].transcript.trim();
            ws?.send(JSON.stringify({ type: "host_mic", text: txt }));
            document.getElementById("micStatus").textContent = `Heard: "${txt}"`;
          }
        }
      };
      recognition.start();
      micActive = true;
      document.getElementById("micBtn").textContent = "Stop Mic";
      document.getElementById("micStatus").textContent = "Mic: listening live (sw-TZ)...";
    }
  </script>
</body>
</html>
"""


@router.get("/stream", response_class=HTMLResponse)
async def stream_overlay():
    return HTMLResponse(content=STREAM_HTML)


@router.get("/admin", response_class=HTMLResponse)
async def admin_control_panel():
    return HTMLResponse(content=ADMIN_HTML)
