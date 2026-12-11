import atexit
from flask import Flask, jsonify, render_template_string, request

from excepciones import ConfiguracionError, DesconexionError, RoverScanError, ValorInvalidoError
from monitor import RoverMonitor, load_config
from sources import MQTTRoverSource, SimulatedRoverSource

HTML_PAGE = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RoverScan HMI 3D</title>
<style>
  :root{--bg:#0d1117;--card:#161b22;--line:#30363d;--txt:#e6edf3;--mut:#8b949e;--ok:#2ea043;--warn:#d29922;--err:#f85149;--acc:#58a6ff}
  *{box-sizing:border-box;font-family:system-ui,sans-serif}
  body{margin:0;background:var(--bg);color:var(--txt);padding:14px}
  header,.row,.badges{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
  header{justify-content:space-between;margin-bottom:12px}
  h1{margin:0;font-size:1.2rem;color:var(--acc)}
  .grid{display:grid;grid-template-columns:1.6fr 1fr;gap:12px}
  @media(max-width:900px){.grid{grid-template-columns:1fr}}
  .card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px}
  #viewport{width:100%;height:420px;border-radius:8px;overflow:hidden;background:#090d12}
  .metrics{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:10px 0}
  .m{background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:8px 10px}
  .m small{color:var(--mut);display:block;font-size:.75rem}
  .m strong{font-size:1.05rem}
  .badge{padding:4px 10px;border-radius:999px;font-size:.78rem;font-weight:600;background:#21262d;border:1px solid var(--line)}
  .ok{background:rgba(46,160,67,.18);border-color:var(--ok);color:#7ee787}
  .err{background:rgba(248,81,73,.18);border-color:var(--err);color:#ff7b72}
  .warn{background:rgba(210,153,34,.18);border-color:var(--warn);color:#f2cc60}
  button{cursor:pointer;border:1px solid var(--line);background:#21262d;color:var(--txt);padding:7px 12px;border-radius:6px;font-weight:600}
  button.primary{background:var(--ok);border-color:var(--ok)}
  button.danger{background:var(--err);border-color:var(--err)}
  input{background:var(--bg);color:var(--txt);border:1px solid var(--line);border-radius:6px;padding:6px 8px;width:86px}
  #alerts{min-height:22px;margin-top:8px;font-size:.84rem;color:#ff7b72}
  #logs{max-height:130px;overflow-y:auto;font:12px monospace;color:var(--mut);background:var(--bg);padding:8px;border-radius:6px;border:1px solid var(--line);margin-top:8px}
</style>
</head>
<body>
<header>
  <h1>RoverScan 3D HUD &mdash; Telemetria y Sensores</h1>
  <div class="row">
    <span id="b-link" class="badge warn">ENLACE: ESPERANDO</span>
    <span id="b-state" class="badge">ESTADO: --</span>
    <button onclick="post('/api/mode',{mode:'mqtt'})">Modo MQTT</button>
    <button onclick="post('/api/mode',{mode:'sim'})">Modo Simulador</button>
  </div>
</header>
<div class="grid">
  <div class="card"><div id="viewport"></div><div id="alerts"></div><div id="logs"></div></div>
  <div class="card">
    <div class="badges">
      <span id="b-sonar" class="badge">HC-SR04: --</span>
      <span id="b-dht" class="badge">DHT11: --</span>
      <span id="b-mode" class="badge">FUENTE: --</span>
    </div>
    <div class="metrics">
      <div class="m"><small>Distancia HC-SR04</small><strong id="v-dist">-- cm</strong></div>
      <div class="m"><small>Progreso / Meta</small><strong id="v-prog">-- / -- cm</strong></div>
      <div class="m"><small>Temperatura DHT11</small><strong id="v-temp">-- &deg;C</strong></div>
      <div class="m"><small>Humedad DHT11</small><strong id="v-hum">-- %</strong></div>
      <div class="m"><small>Posicion X / Rumbo</small><strong id="v-pos">0 cm / 0&deg;</strong></div>
      <div class="m"><small>Evasiones / RSSI</small><strong id="v-evas">0 / -- dBm</strong></div>
    </div>
    <div class="row">
      <button class="primary" onclick="sendCmd('START')">START</button>
      <button class="danger" onclick="sendCmd('STOP')">STOP</button>
    </div>
    <div class="row" style="margin-top:8px">
      <label>Meta (cm):</label><input id="i-goal" type="number" min="20" max="1000" value="150">
      <button onclick="sendCmd('SET_GOAL')">Aplicar</button>
    </div>
    <div class="row" style="margin-top:8px">
      <label>Velocidad (%):</label><input id="i-speed" type="number" min="30" max="100" value="90">
      <button onclick="sendCmd('SET_SPEED')">Aplicar</button>
    </div>
    <div id="sim-box" style="display:none;margin-top:12px;padding-top:10px;border-top:1px solid var(--line)">
      <small style="color:var(--mut);display:block;margin-bottom:6px">Pruebas de desconexion (simulador):</small>
      <div class="row">
        <button onclick="toggleFault('sonar')">HC-SR04 ON/OFF</button>
        <button onclick="toggleFault('dht')">DHT11 ON/OFF</button>
      </div>
    </div>
  </div>
</div>
<script src="https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.min.js"></script>
<script>
const $ = id => document.getElementById(id);
let rover, obs, goal, trail, simSonar = true, simDht = true;

function init3D() {
  const el = $("viewport");
  if (typeof THREE === "undefined") { el.innerHTML = "<p style='padding:14px;color:#8b949e'>Sin internet para Three.js (controles activos).</p>"; return; }
  const scene = new THREE.Scene();
  const cam = new THREE.PerspectiveCamera(50, el.clientWidth / el.clientHeight, 1, 1000);
  cam.position.set(0, 140, 130); cam.lookAt(0, 0, -60);
  const ren = new THREE.WebGLRenderer({ antialias: true });
  ren.setSize(el.clientWidth, el.clientHeight); el.appendChild(ren.domElement);

  scene.add(new THREE.AmbientLight(0xffffff, 0.7));
  const dl = new THREE.DirectionalLight(0xffffff, 0.8); dl.position.set(60, 120, 60); scene.add(dl);
  scene.add(new THREE.GridHelper(300, 30, 0x30363d, 0x1b222c));

  rover = new THREE.Mesh(new THREE.BoxGeometry(13, 8, 22), new THREE.MeshStandardMaterial({ color: 0x58a6ff }));
  rover.position.set(0, 4, 0); scene.add(rover);
  obs = new THREE.Mesh(new THREE.BoxGeometry(20, 16, 20), new THREE.MeshStandardMaterial({ color: 0xf85149 }));
  obs.visible = false; scene.add(obs);
  goal = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(-80,.5,-150), new THREE.Vector3(80,.5,-150)]), new THREE.LineBasicMaterial({ color: 0x2ea043 }));
  scene.add(goal);
  trail = new THREE.Line(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: 0x7ee787 }));
  scene.add(trail);
  (function loop(){ requestAnimationFrame(loop); ren.render(scene, cam); })();
}

const badge = (id, txt, cls) => { $(id).textContent = txt; $(id).className = "badge " + cls; };

async function post(url, body) {
  const r = await fetch(url, { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body) });
  const d = await r.json();
  if (!r.ok) alert("Error: " + (d.error || "Solicitud rechazada"));
}

function sendCmd(action) {
  const b = { action };
  if (action === "SET_GOAL") b.meta_cm = $("i-goal").value;
  if (action === "SET_SPEED") b.speed_pct = $("i-speed").value;
  post("/api/command", b);
}

const toggleFault = s => post("/api/sim/fault", { sensor: s, ok: s === "sonar" ? !simSonar : !simDht });

async function poll() {
  try {
    const d = await (await fetch("/api/status")).json();
    badge("b-mode", "FUENTE: " + d.mode.toUpperCase(), "ok");
    badge("b-link", d.connected ? "ENLACE: OK" : "ENLACE: SIN SENAL", d.connected ? "ok" : "err");
    $("sim-box").style.display = d.mode === "sim" ? "block" : "none";
    const t = d.telemetry;
    if (t) {
      simSonar = t.sonar_ok; simDht = t.dht_ok;
      badge("b-state", "ESTADO: " + t.state, t.state === "META_ALCANZADA" ? "ok" : (t.state === "EVADIENDO" ? "warn" : ""));
      badge("b-sonar", "HC-SR04: " + (t.sonar_ok ? "OK" : "DESCONECTADO"), t.sonar_ok ? "ok" : "err");
      badge("b-dht", "DHT11: " + (t.dht_ok ? "OK" : "DESCONECTADO"), t.dht_ok ? "ok" : "err");
      $("v-dist").textContent = t.sonar_ok ? t.distance_cm + " cm" : "OFF";
      $("v-prog").textContent = t.progreso_cm + " / " + t.meta_cm + " cm";
      $("v-temp").textContent = (t.dht_ok && t.temp_c !== null) ? t.temp_c + " °C" : "OFF";
      $("v-hum").textContent = (t.dht_ok && t.hum_pct !== null) ? t.hum_pct + " %" : "OFF";
      $("v-pos").textContent = t.x_cm + " cm / " + t.heading_deg + "°";
      $("v-evas").textContent = t.evasiones + " / " + t.rssi + " dBm";
      if (rover) {
        rover.position.set(t.x_cm, 4, -t.progreso_cm);
        rover.rotation.y = -(t.heading_deg * Math.PI) / 180;
        goal.position.z = -(t.meta_cm - 150);
        obs.visible = t.obs_x !== null && t.obs_y !== null;
        if (obs.visible) obs.position.set(t.obs_x, 8, -t.obs_y);
        if (d.trail.length > 1) {
          trail.geometry.dispose();
          trail.geometry = new THREE.BufferGeometry().setFromPoints(d.trail.map(p => new THREE.Vector3(p.x, 1, -p.y)));
        }
      }
    }
    $("alerts").textContent = d.alerts.join(" | ");
    $("logs").innerHTML = d.logs.map(l => "<div>" + l + "</div>").join("");
  } catch (e) { badge("b-link", "SERVIDOR OFF", "err"); }
}

init3D(); poll(); setInterval(poll, 350);
</script>
</body></html>
"""

app = Flask(__name__)
cfg = load_config("config.json")


def build_source(mode):
    if mode == "sim":
        return SimulatedRoverSource()
    if mode == "mqtt":
        return MQTTRoverSource(
            cfg["mqtt_broker"], cfg["mqtt_port"], cfg["mqtt_client_id"],
            cfg["topic_telemetry"], cfg["topic_command"],
        )
    raise ValorInvalidoError(f"Modo desconocido: {mode}")


monitor = RoverMonitor(build_source(cfg["mode"]), cfg)
monitor.start()
atexit.register(monitor.stop)


@app.route("/")
def index():
    return render_template_string(HTML_PAGE)


@app.route("/api/status")
def api_status():
    return jsonify(monitor.snapshot())


@app.route("/api/command", methods=["POST"])
def api_command():
    d = request.get_json(silent=True) or {}
    try:
        cmd = monitor.send_command(d.get("action", ""), d.get("meta_cm"), d.get("speed_pct"))
        return jsonify({"ok": True, "command": cmd.to_payload()})
    except ValorInvalidoError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except DesconexionError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 503


@app.route("/api/mode", methods=["POST"])
def api_mode():
    mode = str((request.get_json(silent=True) or {}).get("mode", "")).lower()
    try:
        monitor.switch_source(build_source(mode))
        return jsonify({"ok": True, "mode": mode})
    except (ValorInvalidoError, ConfiguracionError, DesconexionError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.route("/api/sim/fault", methods=["POST"])
def api_sim_fault():
    if not isinstance(monitor.source, SimulatedRoverSource):
        return jsonify({"ok": False, "error": "Disponible solo en modo simulador"}), 400
    d = request.get_json(silent=True) or {}
    try:
        monitor.source.set_sensor_health(str(d.get("sensor", "")), bool(d.get("ok", True)))
        return jsonify({"ok": True})
    except ValorInvalidoError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


if __name__ == "__main__":
    try:
        app.run(host=cfg["web_host"], port=int(cfg["web_port"]), debug=False, use_reloader=False)
    except RoverScanError as exc:
        print("Error critico del servidor:", exc)