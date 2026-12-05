from flask import Flask, jsonify, render_template_string, request

from contracts import RoverCommand
from monitor import RoverMonitor
from sources import MqttRoverSource, SimulatedRoverSource

MQTT_BROKER = "broker.hivemq.com"  # Igualar con firmware/config.py
MQTT_PORT = 1883

app = Flask(__name__)
monitor = RoverMonitor(SimulatedRoverSource())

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
      --accent: #e4e7ec;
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

    /* Barra superior técnica */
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
      gap: 16px;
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

    /* Layout principal */
    main {
      max-width: 1080px;
      margin: 20px auto;
      padding: 0 16px;
      display: grid;
      grid-template-columns: 1.15fr 1fr;
      gap: 16px;
    }

    @media (max-width: 820px) {
      main { grid-template-columns: 1fr; }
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
    }

    .panel-body {
      padding: 16px;
    }

    /* Bloque de Meta y Comandos */
    .goal-form {
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 10px;
      margin-bottom: 18px;
    }

    .field-label {
      display: block;
      font-size: 0.78rem;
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
      padding: 9px 12px;
      font-family: var(--mono);
      font-size: 1rem;
      outline: none;
    }

    .input-wrap .unit {
      padding: 0 12px;
      color: var(--muted);
      font-family: var(--mono);
      font-size: 0.85rem;
      border-left: 1px solid var(--border);
    }

    .btn {
      border: 1px solid var(--border);
      background: #23272f;
      color: var(--text);
      padding: 9px 16px;
      font-family: var(--mono);
      font-size: 0.82rem;
      font-weight: 600;
      cursor: pointer;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }

    .btn:hover { background: #2d323c; }
    .btn:active { transform: translateY(1px); }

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
      margin-bottom: 20px;
    }

    /* Barra de progreso técnica */
    .progress-box {
      border: 1px solid var(--border);
      background: var(--bg);
      padding: 14px;
    }

    .progress-meta {
      display: flex;
      justify-content: space-between;
      font-family: var(--mono);
      font-size: 0.85rem;
      margin-bottom: 8px;
    }

    .track {
      height: 14px;
      background: #1f2228;
      border: 1px solid var(--border);
      position: relative;
    }

    .track-fill {
      height: 100%;
      width: 0%;
      background: var(--ok);
      transition: width 0.25s linear;
    }

    .ticks {
      display: flex;
      justify-content: space-between;
      font-family: var(--mono);
      font-size: 0.7rem;
      color: var(--muted);
      margin-top: 6px;
    }

    /* Tabla de telemetría */
    .telemetry-table {
      width: 100%;
      border-collapse: collapse;
      font-family: var(--mono);
    }

    .telemetry-table tr {
      border-bottom: 1px solid var(--border);
    }

    .telemetry-table tr:last-child {
      border-bottom: none;
    }

    .telemetry-table td {
      padding: 10px 4px;
    }

    .telemetry-table td.k {
      color: var(--muted);
      font-size: 0.8rem;
    }

    .telemetry-table td.v {
      text-align: right;
      font-size: 0.98rem;
      font-weight: 700;
    }

    .state-tag {
      display: inline-block;
      padding: 2px 8px;
      border: 1px solid var(--border);
      background: var(--bg);
    }

    /* Consola de eventos */
    .log-box {
      margin-top: 16px;
      border: 1px solid var(--border);
      background: var(--bg);
      height: 130px;
      overflow-y: auto;
      padding: 8px 10px;
      font-family: var(--mono);
      font-size: 0.76rem;
      color: var(--muted);
      line-height: 1.5;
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

  <main>
    <!-- Panel izquierdo: Misión y control -->
    <section class="panel">
      <div class="panel-header">
        <span>Control de Misión</span>
        <span id="modeLabel">MODO: SIMULADO</span>
      </div>
      <div class="panel-body">
        <label class="field-label" for="goalInput">Definir distancia de meta</label>
        <div class="goal-form">
          <div class="input-wrap">
            <input id="goalInput" type="number" value="150" min="20" max="1000" step="10" />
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
            <span>RECORRIDO</span>
            <span id="mProg">0.0 / 150.0 cm (0%)</span>
          </div>
          <div class="track">
            <div id="progBar" class="track-fill"></div>
          </div>
          <div class="ticks">
            <span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span>
          </div>
        </div>
      </div>
    </section>

    <!-- Panel derecho: Telemetría y registro -->
    <section class="panel">
      <div class="panel-header">
        <span>Telemetría en Vivo</span>
        <span>400 ms</span>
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
  </main>

  <script>
    let lastState = null;
    let lastOnline = null;

    function addLog(msg) {
      const box = document.getElementById('logBox');
      const now = new Date().toTimeString().slice(0, 8);
      const line = document.createElement('div');
      line.innerHTML = `<span class="t">[${now}]</span>${msg}`;
      box.appendChild(line);
      box.scrollTop = box.scrollHeight;
      if (box.children.length > 40) box.removeChild(box.firstChild);
    }

    async function refresh() {
      try {
        const res = await fetch('/api/status');
        const d = await res.json();

        const connBox = document.getElementById('connBox');
        const connText = document.getElementById('connText');
        if (d.online) {
          connBox.className = 'conn-indicator online';
          connText.textContent = 'EN LÍNEA';
        } else {
          connBox.className = 'conn-indicator offline';
          connText.textContent = 'DESCONECTADO';
        }

        document.getElementById('modeLabel').textContent = 'MODO: ' + d.mode;
        document.getElementById('btnSim').className = d.mode === 'SIMULADO' ? 'active' : '';
        document.getElementById('btnReal').className = d.mode === 'REAL' ? 'active' : '';

        document.getElementById('mState').textContent = d.state;
        document.getElementById('mDist').textContent = Number(d.distance_cm).toFixed(1) + ' cm';
        document.getElementById('mEv').textContent = d.evasiones;
        document.getElementById('mRssi').textContent = d.rssi + ' dBm';

        const pct = d.meta_cm > 0 ? Math.min(100, Math.round((d.progreso_cm / d.meta_cm) * 100)) : 0;
        document.getElementById('mProg').textContent = `${Number(d.progreso_cm).toFixed(1)} / ${Number(d.meta_cm).toFixed(1)} cm (${pct}%)`;
        document.getElementById('progBar').style.width = pct + '%';

        if (lastOnline !== d.online) {
          addLog(d.online ? 'Enlace establecido: EN LÍNEA' : 'Sin señal: DESCONECTADO');
          lastOnline = d.online;
        }
        if (lastState !== d.state) {
          addLog('Estado FSM -> ' + d.state);
          lastState = d.state;
        }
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
      const meta_cm = parseFloat(document.getElementById('goalInput').value) || 150;
      await fetch('/api/command', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action: 'SET_GOAL', meta_cm})
      });
      addLog(`Nueva meta fijada: ${meta_cm} cm`);
    }

    async function switchMode(mode) {
      await fetch('/api/mode', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({mode})
      });
      addLog('Fuente cambiada a -> ' + (mode === 'real' ? 'ESP32 REAL' : 'SIMULADO'));
    }

    setInterval(refresh, 400);
    refresh();
  </script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(HTML_PAGE)


@app.route("/api/status")
def api_status():
    return jsonify(monitor.get_snapshot())


@app.route("/api/command", methods=["POST"])
def api_command():
    body = request.get_json(force=True)
    cmd = RoverCommand(
        action=body.get("action", "STOP"),
        meta_cm=float(body.get("meta_cm", 150.0)),
        speed_pct=int(body.get("speed_pct", 75)),
    )
    monitor.send_command(cmd)
    return jsonify({"ok": True})


@app.route("/api/mode", methods=["POST"])
def api_mode():
    mode = request.get_json(force=True).get("mode", "sim")
    if mode == "real":
        monitor.set_source(MqttRoverSource(MQTT_BROKER, MQTT_PORT))
    else:
        monitor.set_source(SimulatedRoverSource())
    return jsonify({"ok": True, "mode": mode})


if __name__ == "__main__":
    try:
        app.run(host="0.0.0.0", port=5000, debug=False)
    finally:
        monitor.shutdown()