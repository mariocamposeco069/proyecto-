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
  <title>RoverScan Dashboard</title>
  <style>
    body { font-family: system-ui, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 20px; }
    .container { max-width: 960px; margin: auto; display: grid; gap: 18px; }
    .card { background: #1e293b; border-radius: 12px; padding: 18px; box-shadow: 0 4px 16px rgba(0,0,0,.3); }
    h1, h2 { margin-top: 0; }
    .row { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; margin-bottom: 12px; }
    button { border: none; padding: 10px 14px; border-radius: 8px; cursor: pointer; font-weight: 600; color: #fff; background: #3b82f6; }
    button.danger { background: #ef4444; }
    button.success { background: #10b981; }
    button.secondary { background: #475569; }
    input[type="number"] { padding: 9px; border-radius: 8px; border: 1px solid #475569; background: #0f172a; color: #fff; width: 100px; }
    .badge { padding: 4px 10px; border-radius: 999px; font-size: 0.85rem; font-weight: 700; }
    .ok { background: #065f46; color: #a7f3d0; }
    .off { background: #7f1d1d; color: #fecaca; }
    .metrics { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 14px; }
    .metric { background: #0f172a; padding: 12px; border-radius: 8px; text-align: center; }
    .metric .val { font-size: 1.5rem; font-weight: 700; margin-top: 4px; }
    .bar-bg { background: #0f172a; border-radius: 999px; height: 18px; overflow: hidden; margin-top: 8px; }
    .bar-fill { background: #10b981; height: 100%; width: 0%; transition: width 0.3s; }
  </style>
</head>
<body>
  <div class="container">
    <div class="card">
      <div class="row" style="justify-content: space-between;">
        <h1>RoverScan Monitor</h1>
        <div>
          <span id="modeBadge" class="badge secondary">SIMULADO</span>
          <span id="onlineBadge" class="badge off">DESCONECTADO</span>
        </div>
      </div>

      <div class="row">
        <button class="secondary" onclick="switchMode('sim')">Modo Simulado</button>
        <button onclick="switchMode('real')">Usar ESP32 Real (MQTT)</button>
        <button class="success" onclick="sendCmd('START')">Iniciar / Reanudar</button>
        <button class="danger" onclick="sendCmd('STOP')">Paro de Emergencia</button>
      </div>

      <div class="row">
        <label for="goalInput">Meta (cm):</label>
        <input id="goalInput" type="number" value="150" min="20" max="1000" step="10" />
        <button class="success" onclick="setGoal()">Nueva Misión</button>
      </div>
    </div>

    <div class="card">
      <div class="metrics">
        <div class="metric"><div>Estado</div><div id="mState" class="val">--</div></div>
        <div class="metric"><div>Distancia</div><div id="mDist" class="val">0 cm</div></div>
        <div class="metric"><div>Evasiones</div><div id="mEv" class="val">0</div></div>
        <div class="metric"><div>Señal WiFi</div><div id="mRssi" class="val">-- dBm</div></div>
      </div>

      <div>
        <strong>Progreso hacia la meta: <span id="mProg">0 / 150 cm (0%)</span></strong>
        <div class="bar-bg"><div id="progBar" class="bar-fill"></div></div>
      </div>
    </div>
  </div>

  <script>
    async function refresh() {
      const res = await fetch('/api/status');
      const d = await res.json();
      document.getElementById('modeBadge').textContent = d.mode;
      const ob = document.getElementById('onlineBadge');
      ob.textContent = d.online ? 'EN LÍNEA' : 'DESCONECTADO';
      ob.className = 'badge ' + (d.online ? 'ok' : 'off');

      document.getElementById('mState').textContent = d.state;
      document.getElementById('mDist').textContent = d.distance_cm + ' cm';
      document.getElementById('mEv').textContent = d.evasiones;
      document.getElementById('mRssi').textContent = d.rssi + ' dBm';

      const pct = d.meta_cm > 0 ? Math.min(100, Math.round((d.progreso_cm / d.meta_cm) * 100)) : 0;
      document.getElementById('mProg').textContent = `${d.progreso_cm} / ${d.meta_cm} cm (${pct}%)`;
      document.getElementById('progBar').style.width = pct + '%';
    }

    async function sendCmd(action) {
      await fetch('/api/command', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action})
      });
    }

    async function setGoal() {
      const meta_cm = parseFloat(document.getElementById('goalInput').value) || 150;
      await fetch('/api/command', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action: 'SET_GOAL', meta_cm})
      });
    }

    async function switchMode(mode) {
      await fetch('/api/mode', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({mode})
      });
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