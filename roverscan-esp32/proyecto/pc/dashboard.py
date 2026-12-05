import json
from pathlib import Path
from flask import Flask, jsonify, render_template_string, request

from contracts import RoverCommand
from excepciones import ValorInvalidoError
from monitor import RoverMonitor
from sources import MqttRoverSource, SimulatedRoverSource

CONFIG = json.loads((Path(__file__).resolve().parent / "config.json").read_text(encoding="utf-8"))
MQTT_BROKER = CONFIG["broker"]
MQTT_PORT = int(CONFIG["puerto"])

app = Flask(__name__)

fuente_inicial = (
    MqttRoverSource(MQTT_BROKER, MQTT_PORT)
    if CONFIG.get("modo") == "real"
    else SimulatedRoverSource(meta_cm=float(CONFIG["meta_cm"]))
)
monitor = RoverMonitor(
    fuente_inicial,
    timeout_s=float(CONFIG["timeout_s"]),
    umbral_alarma_cm=float(CONFIG["umbral_alarma_cm"]),
)

HTML_PAGE = """<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>RoverScan // HMI</title>
  <style>
    :root {
      --bg: #121315;
      --panel: #191b1f;
      --panel-alt: #141619;
      --border: #2c3038;
      --text: #e4e7ec;
      --muted: #8a92a0;
      --ok: #22c55e;
      --err: #ef4444;
      --warn: #eab308;
      --mono: "Cascadia Code", "JetBrains Mono", Consolas, monospace;
      --sans: "Segoe UI", system-ui, -apple-system, sans-serif;
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: var(--sans);
      font-size: 14px;
    }

    header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 12px 20px;
      background: var(--panel);
      border-bottom: 1px solid var(--border);
      flex-wrap: wrap;
      gap: 12px;
    }

    .brand {
      display: flex;
      align-items: baseline;
      gap: 10px;
    }

    .brand h1 {
      margin: 0;
      font-family: var(--mono);
      font-size: 1rem;
      letter-spacing: 0.08em;
      font-weight: 700;
    }

    .brand span {
      font-family: var(--mono);
      font-size: 0.78rem;
      color: var(--muted);
    }

    .status-bar {
      display: flex;
      align-items: center;
      gap: 14px;
    }

    .conn-indicator {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 5px 10px;
      border: 1px solid var(--border);
      background: var(--panel-alt);
      font-family: var(--mono);
      font-size: 0.82rem;
      font-weight: 700;
      letter-spacing: 0.05em;
    }

    .led {
      width: 9px;
      height: 9px;
      border-radius: 50%;
      background: var(--err);
    }

    .conn-indicator.online {
      border-color: #1f4d2e;
      color: var(--ok);
    }

    .conn-indicator.online .led {
      background: var(--ok);
      box-shadow: 0 0 6px var(--ok);
    }

    .conn-indicator.offline {
      border-color: #522020;
      color: var(--err);
    }

    .mode-switch {
      display: inline-flex;
      border: 1px solid var(--border);
    }

    .mode-switch button {
      border: none;
      background: var(--panel-alt);
      color: var(--muted);
      padding: 6px 12px;
      font-family: var(--mono);
      font-size: 0.78rem;
      cursor: pointer;
    }

    .mode-switch button.active {
      background: #2b303a;
      color: var(--text);
      font-weight: 700;
    }

    .alarm-banner {
      display: none;
      max-width: 1180px;
      margin: 14px auto 0;
      padding: 10px 16px;
      background: #451212;
      border: 1px solid var(--err);
      color: #fecaca;
      font-family: var(--mono);
      font-weight: 700;
      letter-spacing: 0.04em;
    }

    .alarm-banner.active {
      display: block;
    }

    main {
      max-width: 1180px;
      margin: 16px auto;
      padding: 0 16px;
      display: grid;
      grid-template-columns: 1.25fr 1fr;
      gap: 16px;
      align-items: start;
    }

    @media (max-width: 900px) {
      main { grid-template-columns: 1fr; }
    }

    .col-stack {
      display: grid;
      gap: 16px;
    }

    .panel {
      background: var(--panel);
      border: 1px solid var(--border);
    }

    .panel-header {
      padding: 9px 14px;
      border-bottom: 1px solid var(--border);
      background: var(--panel-alt);
      font-family: var(--mono);
      font-size: 0.78rem;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.08em;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }

    .panel-body {
      padding: 14px;
    }

    .map-wrap {
      background: #0d0f12;
      border: 1px solid var(--border);
      position: relative;
      width: 100%;
      height: 430px;
    }

    #navMap {
      display: block;
      width: 100%;
      height: 100%;
    }

    .map-legend {
      display: flex;
      flex-wrap: wrap;
      gap: 14px;
      margin-top: 10px;
      font-family: var(--mono);
      font-size: 0.74rem;
      color: var(--muted);
      align-items: center;
    }

    .leg-item {
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }

    .swatch {
      width: 10px;
      height: 10px;
      display: inline-block;
    }

    .goal-form {
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 10px;
      margin-bottom: 14px;
    }

    .field-label {
      display: block;
      font-size: 0.76rem;
      color: var(--muted);
      margin-bottom: 6px;
      font-family: var(--mono);
      text-transform: uppercase;
    }

    .input-wrap {
      display: flex;
      align-items: center;
      border: 1px solid var(--border);
      background: var(--bg);
    }

    .input-wrap input {
      width: 100%;
      border: none;
      background: transparent;
      color: var(--text);
      padding: 8px 12px;
      font-family: var(--mono);
      font-size: 0.98rem;
      outline: none;
    }

    .input-wrap .unit {
      padding: 0 10px;
      color: var(--muted);
      font-family: var(--mono);
      font-size: 0.82rem;
      border-left: 1px solid var(--border);
    }

    .btn {
      border: 1px solid var(--border);
      background: #23272f;
      color: var(--text);
      padding: 8px 14px;
      font-family: var(--mono);
      font-size: 0.8rem;
      font-weight: 600;
      cursor: pointer;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }

    .btn:hover { background: #2d323c; }
    .btn:active { transform: translateY(1px); }

    .btn-sm {
      padding: 3px 8px;
      font-size: 0.7rem;
    }

    .btn-primary {
      background: #e4e7ec;
      color: #121315;
      border-color: #e4e7ec;
    }
    .btn-primary:hover { background: #ffffff; }

    .btn-danger {
      background: #3a1818;
      border-color: #7f1d1d;
      color: #fca5a5;
    }
    .btn-danger:hover { background: #4c1d1d; }

    .controls-row {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
      margin-bottom: 14px;
    }

    .progress-box {
      border: 1px solid var(--border);
      background: var(--bg);
      padding: 12px;
    }

    .progress-meta {
      display: flex;
      justify-content: space-between;
      font-family: var(--mono);
      font-size: 0.82rem;
      margin-bottom: 7px;
    }

    .track {
      height: 12px;
      background: #1f2228;
      border: 1px solid var(--border);
    }

    .track-fill {
      height: 100%;
      width: 0%;
      background: var(--ok);
      transition: width 0.2s linear;
    }

    .telemetry-table {
      width: 100%;
      border-collapse: collapse;
      font-family: var(--mono);
    }

    .telemetry-table tr {
      border-bottom: 1px solid var(--border);
    }

    .telemetry-table tr:last-child { border-bottom: none; }

    .telemetry-table td { padding: 8px 4px; }
    .telemetry-table td.k { color: var(--muted); font-size: 0.78rem; }
    .telemetry-table td.v { text-align: right; font-size: 0.92rem; font-weight: 700; }

    .state-tag {
      display: inline-block;
      padding: 2px 8px;
      border: 1px solid var(--border);
      background: var(--bg);
    }

    .log-box {
      margin-top: 12px;
      border: 1px solid var(--border);
      background: var(--bg);
      height: 110px;
      overflow-y: auto;
      padding: 8px 10px;
      font-family: var(--mono);
      font-size: 0.74rem;
      color: var(--muted);
      line-height: 1.45;
    }

    .log-box div { white-space: nowrap; }
    .log-box .t { color: #5c6470; margin-right: 6px; }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <h1>ROVERSCAN // HMI</h1>
      <span>ESP32-WROVER · MQTT</span>
    </div>

    <div class="status-bar">
      <div id="connBox" class="conn-indicator offline">
        <span class="led"></span>
        <span id="connText">DESCONECTADO</span>
      </div>

      <div class="mode-switch">
        <button id="btnSim" class="active" onclick="switchMode('sim')">SIMULADO</button>
        <button id="btnReal" onclick="switchMode('real')">ESP32 REAL</button>
      </div>
    </div>
  </header>

  <div id="alarmBanner" class="alarm-banner">
    ALARMA: OBSTÁCULO DETECTADO EN RUTA · MANIOBRA DE RODEO ACTIVA
  </div>

  <main>
    <section class="panel">
      <div class="panel-header">
        <span>Mapa de Trayectoria (2D)</span>
        <div>
          <span id="coordLabel" style="margin-right:10px;">X: 0.0 · Y: 0.0 cm</span>
          <button class="btn btn-sm" onclick="clearMap()">Limpiar</button>
        </div>
      </div>
      <div class="panel-body">
        <div class="map-wrap">
          <canvas id="navMap"></canvas>
        </div>
        <div class="map-legend">
          <span class="leg-item"><span class="swatch" style="background:#525a66;"></span>Ruta directa</span>
          <span class="leg-item"><span class="swatch" style="background:#22c55e;"></span>Trayectoria rover</span>
          <span class="leg-item"><span class="swatch" style="background:#ef4444;"></span>Obstáculo detectado</span>
          <span class="leg-item"><span class="swatch" style="background:#38bdf8;"></span>Meta</span>
        </div>
      </div>
    </section>

    <div class="col-stack">
      <section class="panel">
        <div class="panel-header">
          <span>Control de Misión</span>
          <span id="modeLabel">MODO: SIMULADO</span>
        </div>
        <div class="panel-body">
          <label class="field-label" for="goalInput">Definir distancia de meta (20 - 1000 cm)</label>
          <div class="goal-form">
            <div class="input-wrap">
              <input id="goalInput" type="number" value="{{ meta_inicial }}" min="20" max="1000" step="10" />
              <span class="unit">cm</span>
            </div>
            <button class="btn btn-primary" onclick="setGoal()">Enviar Meta</button>
          </div>

          <div class="controls-row">
            <button class="btn" onclick="sendCmd('START')">Iniciar / Reanudar</button>
            <button class="btn btn-danger" onclick="sendCmd('STOP')">Paro de Emergencia</button>
          </div>

          <div class="progress-box">
            <div class="progress-meta">
              <span>PROGRESO A META</span>
              <span id="mProg">0.0 / {{ meta_inicial }}.0 cm (0%)</span>
            </div>
            <div class="track">
              <div id="progBar" class="track-fill"></div>
            </div>
          </div>
        </div>
      </section>

      <section class="panel">
        <div class="panel-header">
          <span>Telemetría en Vivo</span>
          <span>250 ms</span>
        </div>
        <div class="panel-body">
          <table class="telemetry-table">
            <tr>
              <td class="k">ESTADO FSM</td>
              <td class="v"><span id="mState" class="state-tag">--</span></td>
            </tr>
            <tr>
              <td class="k">DISTANCIA FRONTAL</td>
              <td class="v" id="mDist">0.0 cm</td>
            </tr>
            <tr>
              <td class="k">EVASIONES</td>
              <td class="v" id="mEv">0</td>
            </tr>
            <tr>
              <td class="k">SEÑAL WIFI (RSSI)</td>
              <td class="v" id="mRssi">-- dBm</td>
            </tr>
          </table>

          <div class="log-box" id="logBox"></div>
        </div>
      </section>
    </div>
  </main>

  <script>
    let lastState = null;
    let lastOnline = null;
    let lastEvasiones = 0;
    let lastY = 0;
    let latestData = {
      x_cm: 0, progreso_cm: 0, meta_cm: {{ meta_inicial }}, heading_deg: 0,
      distance_cm: 50, state: "DESCONECTADO", online: false, alarma: false
    };

    let trail = [{x: 0, y: 0}];
    let obstacles = [];

    function addLog(msg) {
      const box = document.getElementById('logBox');
      const now = new Date().toTimeString().slice(0, 8);
      const line = document.createElement('div');
      line.innerHTML = `<span class="t">[${now}]</span>${msg}`;
      box.appendChild(line);
      box.scrollTop = box.scrollHeight;
      if (box.children.length > 40) box.removeChild(box.firstChild);
    }

    function clearMap() {
      trail = [{x: Number(latestData.x_cm) || 0, y: Number(latestData.progreso_cm) || 0}];
      obstacles = [];
      drawMap(latestData);
    }

    function drawMap(d) {
      const canvas = document.getElementById('navMap');
      const rect = canvas.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;

      if (canvas.width !== Math.round(rect.width * dpr) || canvas.height !== Math.round(rect.height * dpr)) {
        canvas.width = Math.round(rect.width * dpr);
        canvas.height = Math.round(rect.height * dpr);
      }

      const ctx = canvas.getContext('2d');
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const w = rect.width;
      const h = rect.height;
      ctx.clearRect(0, 0, w, h);

      const padTop = 36, padBottom = 34, padLeft = 48, padRight = 24;
      const usableW = w - padLeft - padRight;
      const usableH = h - padTop - padBottom;

      const metaY = Math.max(40, Number(d.meta_cm) || 150);
      const maxXNeeded = Math.max(
        60,
        ...trail.map(p => Math.abs(p.x) + 25),
        ...obstacles.map(o => Math.abs(o.x) + 25)
      );

      const pxPerCm = Math.min(usableH / metaY, usableW / (maxXNeeded * 2));
      const originX = padLeft + usableW / 2;
      const originY = h - padBottom;

      const toX = x => originX + x * pxPerCm;
      const toY = y => originY - y * pxPerCm;

      // 1. Cuadrícula en cm
      const step = metaY <= 200 ? 25 : (metaY <= 450 ? 50 : 100);
      ctx.strokeStyle = '#1b1f26';
      ctx.lineWidth = 1;
      ctx.font = '10px Consolas, monospace';
      ctx.fillStyle = '#5f6875';

      for (let y = 0; y <= metaY + step; y += step) {
        const sy = toY(y);
        if (sy < padTop - 10) break;
        ctx.beginPath();
        ctx.moveTo(padLeft, sy);
        ctx.lineTo(w - padRight, sy);
        ctx.stroke();
        ctx.textAlign = 'right';
        ctx.fillText(y + 'cm', padLeft - 6, sy + 3);
      }

      const maxGridX = Math.ceil((usableW / 2) / (step * pxPerCm)) * step;
      for (let x = -maxGridX; x <= maxGridX; x += step) {
        const sx = toX(x);
        if (sx < padLeft || sx > w - padRight) continue;
        ctx.beginPath();
        ctx.moveTo(sx, padTop);
        ctx.lineTo(sx, originY);
        ctx.stroke();
      }

      // 2. Ruta directa ideal
      ctx.save();
      ctx.setLineDash([5, 5]);
      ctx.strokeStyle = '#47505e';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(toX(0), toY(0));
      ctx.lineTo(toX(0), toY(metaY));
      ctx.stroke();
      ctx.restore();

      // 3. Inicio
      ctx.fillStyle = '#8a92a0';
      ctx.beginPath();
      ctx.arc(toX(0), toY(0), 4, 0, Math.PI * 2);
      ctx.fill();
      ctx.textAlign = 'center';
      ctx.fillText('INICIO (0,0)', toX(0), toY(0) + 16);

      // 4. Meta
      const gx = toX(0), gy = toY(metaY);
      ctx.strokeStyle = '#38bdf8';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(gx, gy, 8, 0, Math.PI * 2);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(gx - 12, gy); ctx.lineTo(gx + 12, gy);
      ctx.moveTo(gx, gy - 12); ctx.lineTo(gx, gy + 12);
      ctx.stroke();
      ctx.fillStyle = '#38bdf8';
      ctx.font = 'bold 11px Consolas, monospace';
      ctx.fillText(`META (${metaY} cm)`, gx, gy - 15);

      // 5. Obstáculos
      obstacles.forEach((o, idx) => {
        const ox = toX(o.x);
        const oy = toY(o.y);
        const bw = Math.max(18, 16 * pxPerCm);
        const bh = Math.max(12, 12 * pxPerCm);

        ctx.fillStyle = 'rgba(239, 68, 68, 0.22)';
        ctx.strokeStyle = '#ef4444';
        ctx.lineWidth = 1.5;
        ctx.fillRect(ox - bw / 2, oy - bh / 2, bw, bh);
        ctx.strokeRect(ox - bw / 2, oy - bh / 2, bw, bh);

        ctx.fillStyle = '#fca5a5';
        ctx.font = 'bold 10px Consolas, monospace';
        ctx.textAlign = 'center';
        ctx.fillText('OBS ' + (idx + 1), ox, oy + 3);
      });

      // 6. Trayectoria recorrida
      if (trail.length > 1) {
        ctx.strokeStyle = '#22c55e';
        ctx.lineWidth = 2.5;
        ctx.lineJoin = 'round';
        ctx.beginPath();
        ctx.moveTo(toX(trail[0].x), toY(trail[0].y));
        for (let i = 1; i < trail.length; i++) {
          ctx.lineTo(toX(trail[i].x), toY(trail[i].y));
        }
        ctx.stroke();
      }

      // 7. Carrito + cono ultrasónico
      const rx = toX(Number(d.x_cm) || 0);
      const ry = toY(Number(d.progreso_cm) || 0);
      const rad = (Number(d.heading_deg) || 0) * Math.PI / 180;

      ctx.save();
      ctx.translate(rx, ry);
      ctx.rotate(rad);

      const coneLen = Math.min(55, Math.max(10, Number(d.distance_cm) || 30)) * pxPerCm;
      ctx.fillStyle = d.alarma ? 'rgba(239, 68, 68, 0.28)' : 'rgba(56, 189, 248, 0.14)';
      ctx.beginPath();
      ctx.moveTo(0, -8);
      ctx.lineTo(-coneLen * 0.28, -8 - coneLen);
      ctx.lineTo(coneLen * 0.28, -8 - coneLen);
      ctx.closePath();
      ctx.fill();

      ctx.fillStyle = d.state === 'META_ALCANZADA' ? '#22c55e' : (d.alarma ? '#ef4444' : '#e4e7ec');
      ctx.strokeStyle = '#0d0f12';
      ctx.lineWidth = 1.5;
      ctx.fillRect(-8, -10, 16, 20);
      ctx.strokeRect(-8, -10, 16, 20);

      ctx.fillStyle = '#0d0f12';
      ctx.beginPath();
      ctx.moveTo(0, -8);
      ctx.lineTo(-4, -2);
      ctx.lineTo(4, -2);
      ctx.closePath();
      ctx.fill();

      ctx.restore();
    }

    async function refresh() {
      try {
        const res = await fetch('/api/status');
        const d = await res.json();
        latestData = d;

        const connBox = document.getElementById('connBox');
        const connText = document.getElementById('connText');
        if (d.online) {
          connBox.className = 'conn-indicator online';
          connText.textContent = 'EN LÍNEA';
        } else {
          connBox.className = 'conn-indicator offline';
          connText.textContent = 'DESCONECTADO';
        }

        const alarmBanner = document.getElementById('alarmBanner');
        if (d.alarma) {
          alarmBanner.className = 'alarm-banner active';
          alarmBanner.textContent = `ALARMA: OBSTÁCULO A ${Number(d.distance_cm).toFixed(1)} cm (UMBRAL ${d.umbral_alarma_cm} cm) · RODEANDO`;
        } else {
          alarmBanner.className = 'alarm-banner';
        }

        document.getElementById('modeLabel').textContent = 'MODO: ' + d.mode;
        document.getElementById('btnSim').className = d.mode === 'SIMULADO' ? 'active' : '';
        document.getElementById('btnReal').className = d.mode === 'REAL' ? 'active' : '';

        document.getElementById('mState').textContent = d.state;
        document.getElementById('mDist').textContent = Number(d.distance_cm).toFixed(1) + ' cm';
        document.getElementById('mEv').textContent = d.evasiones;
        document.getElementById('mRssi').textContent = d.rssi + ' dBm';
        document.getElementById('coordLabel').textContent =
          `X: ${Number(d.x_cm).toFixed(1)} · Y: ${Number(d.progreso_cm).toFixed(1)} cm`;

        const pct = d.meta_cm > 0 ? Math.min(100, Math.round((d.progreso_cm / d.meta_cm) * 100)) : 0;
        document.getElementById('mProg').textContent = `${Number(d.progreso_cm).toFixed(1)} / ${Number(d.meta_cm).toFixed(1)} cm (${pct}%)`;
        document.getElementById('progBar').style.width = pct + '%';

        if (d.progreso_cm < lastY - 10 || d.evasiones < lastEvasiones) {
          trail = [{x: 0, y: 0}];
          obstacles = [];
        }

        const lastPt = trail[trail.length - 1];
        if (Math.hypot(d.x_cm - lastPt.x, d.progreso_cm - lastPt.y) >= 1.0) {
          trail.push({x: d.x_cm, y: d.progreso_cm});
        }

        if (d.evasiones > lastEvasiones && d.obs_x !== null && d.obs_y !== null) {
          obstacles.push({x: d.obs_x, y: d.obs_y});
          addLog(`Obstáculo en (${d.obs_x}, ${d.obs_y}) cm -> Rodeando`);
        }

        lastY = d.progreso_cm;
        lastEvasiones = d.evasiones;

        if (lastOnline !== d.online) {
          addLog(d.online ? 'Enlace establecido: EN LÍNEA' : 'Sin señal: DESCONECTADO');
          lastOnline = d.online;
        }
        if (lastState !== d.state) {
          addLog('Estado FSM -> ' + d.state);
          lastState = d.state;
        }

        drawMap(d);
      } catch (e) {
        document.getElementById('connBox').className = 'conn-indicator offline';
        document.getElementById('connText').textContent = 'DESCONECTADO';
      }
    }

    async function sendCmd(action) {
      await fetch('/api/command', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action})
      });
      addLog('Comando enviado -> ' + action);
    }

    async function setGoal() {
      const meta_cm = parseFloat(document.getElementById('goalInput').value);
      const res = await fetch('/api/command', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action: 'SET_GOAL', meta_cm})
      });
      const data = await res.json();
      if (!res.ok) {
        addLog('ERROR: ' + (data.error || 'Meta inválida'));
        return;
      }
      trail = [{x: 0, y: 0}];
      obstacles = [];
      lastEvasiones = 0;
      lastY = 0;
      addLog(`Nueva meta fijada: ${meta_cm} cm`);
    }

    async function switchMode(mode) {
      trail = [{x: 0, y: 0}];
      obstacles = [];
      lastEvasiones = 0;
      lastY = 0;
      await fetch('/api/mode', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({mode})
      });
      addLog('Fuente cambiada a -> ' + (mode === 'real' ? 'ESP32 REAL' : 'SIMULADO'));
    }

    window.addEventListener('resize', () => drawMap(latestData));
    setInterval(refresh, 250);
    refresh();
  </script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(HTML_PAGE, meta_inicial=int(CONFIG["meta_cm"]))


@app.route("/api/status")
def api_status():
    return jsonify(monitor.get_snapshot())


@app.route("/api/command", methods=["POST"])
def api_command():
    body = request.get_json(force=True)
    try:
        cmd = RoverCommand(
            action=body.get("action", "STOP"),
            meta_cm=body.get("meta_cm", CONFIG["meta_cm"]),
            speed_pct=body.get("speed_pct", 75),
        )
        monitor.send_command(cmd)
        return jsonify({"ok": True})
    except (ValorInvalidoError, ValueError, TypeError) as err:
        return jsonify({"ok": False, "error": str(err)}), 400


@app.route("/api/mode", methods=["POST"])
def api_mode():
    mode = request.get_json(force=True).get("mode", "sim")
    if mode == "real":
        monitor.set_source(MqttRoverSource(MQTT_BROKER, MQTT_PORT))
    else:
        monitor.set_source(SimulatedRoverSource(meta_cm=float(CONFIG["meta_cm"])))
    return jsonify({"ok": True, "mode": mode})


if __name__ == "__main__":
    try:
        app.run(host="0.0.0.0", port=5000, debug=False)
    finally:
        monitor.shutdown()