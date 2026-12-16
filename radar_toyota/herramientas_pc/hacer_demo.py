"""Demo de las pruebas de campo: la pantalla del radar (pantalla.html) reproduciendo los momentos clave, con explicación.

  python -I herramientas_pc/hacer_demo.py      -> demo/demo_radar.html (página suelta, sin servidor ni Raspberry)

Toma pantalla.html tal cual (dibujo, colores, velocidad real, filtros) y le cambia la fuente de datos: en vez de
/datos (SSE del radar) reproduce tramos de las grabaciones de registros/, 10 fotos por segundo. Si cambia
pantalla.html, basta con volver a ejecutarlo.
"""
import gzip
import json
import os
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
REG = os.path.join(RAIZ, "registros")
SALIDA = os.path.join(RAIZ, "demo", "demo_radar.html")

# Velocidad emulada durante la prueba de velocidad (no queda en el candump): hora -> km/h
VELOCIDADES_1230 = [("12:30:28", 0), ("12:30:57", 5), ("12:31:18", 10), ("12:31:38", 30), ("12:31:59", 0)]

ESCENAS = [
    {"sesion": "Mañana · radar casi en el suelo", "corto": "Fantasmas del suelo", "fichero": "campo_20261106/campo_20261106_104152_pistas.sse.gz",
     "desde": "10:45:38", "hasta": "10:45:53", "cfg": {"alcance": 20, "apertura": 45, "minV": 0.8}, "x": 1,
     "titulo": "Radar casi en el suelo: fantasmas",
     "texto": "Primera prueba, sin nadie delante. Los puntos verdes entre 8 y 17 m son ecos quietos: el borde inferior "
              "del haz toca el suelo y devuelve el eco de piedras y rodadas. La verja del fondo (73 m) queda fuera del "
              "alcance dibujado."},
    {"sesion": "Trípode · de nivelado a inclinado", "corto": "Inclinarlo los quita", "fichero": "campo_20261106_tripode/campo_20261106_115427_pistas.sse.gz",
     "desde": "12:00:24", "hasta": "12:00:52", "cfg": {"alcance": 20, "apertura": 45, "minV": 0.8}, "x": 1,
     "titulo": "En el trípode, inclinado 3–5° hacia arriba",
     "texto": "Con el radar nivelado quedan tres ecos del suelo (7, 10 y 13 m). Hacia las 12:00:39 se inclina un poco "
              "hacia arriba y desaparecen todos: eran el suelo. La verja se sigue viendo."},
    {"sesion": "Trípode · inclinado 3–5° hacia arriba", "corto": "Alcance: 71 m", "fichero": "campo_20261106_tripode/campo_20261106_115427_pistas.sse.gz",
     "desde": "12:03:38", "hasta": "12:05:16", "cfg": {"alcance": 80, "apertura": 45, "minV": 0.8}, "x": 2,
     "titulo": "Persona alejándose por el eje hasta la verja",
     "texto": "Con el radar ya inclinado, sin fantasmas: una persona se aleja andando a unos 1,5 m/s (cian) hasta la "
              "verja del fondo y vuelve (ámbar). La sigue todo el camino hasta 71 m, con un corte breve hacia los 57 m; "
              "a la vuelta la recupera a 55 m."},
    {"sesion": "Trípode · inclinado 3–5° hacia arriba", "corto": "Cruzar de lado", "fichero": "campo_20261106_tripode/campo_20261106_120525_todas.sse.gz",
     "desde": "12:07:10", "hasta": "12:08:00", "cfg": {"alcance": 20, "apertura": 60, "minV": 0.3}, "x": 1,
     "titulo": "Moviéndose de lado a unos 13 m, parando cada 2 m",
     "texto": "Prueba de apertura: la persona va de punto en punto (de 10 m a la izquierda hacia el centro), parando en "
              "cada uno. Mientras se mueve de lado, la velocidad que mide el radar («v. rel.») es casi 0 y la pantalla "
              "calcula la real por cómo se desplaza: círculo hueco con la rayita hacia donde va. Parada fuera del centro "
              "desaparece (no válida y quieta); parada en el centro, punto verde relleno. El filtro está en 0,3 m/s "
              "porque iba despacio (0,7 m/s), así que se cuela algún matorral lejano."},
    {"sesion": "Trípode · inclinado 3–5° hacia arriba", "corto": "Por los lados", "fichero": "campo_20261106_tripode/campo_20261106_121530_todas.sse.gz",
     "desde": "12:18:24", "hasta": "12:19:06", "cfg": {"alcance": 40, "apertura": 60, "minV": 0.8}, "x": 2,
     "titulo": "Andando por una línea a 10 m del eje",
     "texto": "Ida y vuelta por una línea paralela al eje, 10 m a la derecha. El radar la sigue desde unos 40° hasta "
              "más de 40 m, siempre como no válida (fuera de su carril de ±1,5 m): antes la pantalla no la enseñaba."},
    {"sesion": "Trípode · inclinado 3–5° hacia arriba", "corto": "Un coche", "fichero": "campo_20261106_tripode/campo_20261106_121530_todas.sse.gz",
     "desde": "12:24:18", "hasta": "12:24:48", "cfg": {"alcance": 80, "apertura": 60, "minV": 0.8}, "x": 1,
     "titulo": "Un coche da la vuelta al recinto",
     "texto": "Un coche bordea la explanada a unos 18 km/h: se aleja por la derecha (cian), gira al fondo a unos "
              "60 m y vuelve por la izquierda (ámbar). Con la pantalla de antes solo se veía el trozo del centro."},
    {"sesion": "Trípode · inclinado 3–5° hacia arriba", "corto": "Quieto a un lado", "fichero": "campo_20261106_tripode/campo_20261106_123040_todas.sse.gz",
     "desde": "12:30:50", "hasta": "12:31:50", "cfg": {"alcance": 20, "apertura": 60, "minV": 0},
     "x": 2, "velocidades": VELOCIDADES_1230,
     "titulo": "Persona quieta 4,4 m a un lado",
     "texto": "Una persona parada a 12 m y 20° a la derecha. El radar la sigue, pero como no válida y quieta: solo "
              "sale con «Fuera de su carril: Todas», mezclada con matorrales y ecos del suelo de los lados. Mientras, "
              "la velocidad que se le dice al radar pasa de 0 a 5, 10 y 30 km/h, y no cambia nada."},
    {"sesion": "Trípode · inclinado 3–5° hacia arriba", "corto": "Tapado con la mano", "fichero": "campo_20261106_tripode/campo_20261106_121530_todas.sse.gz",
     "desde": "12:16:30", "hasta": "12:17:08", "cfg": {"alcance": 80, "apertura": 60, "minV": 0}, "x": 1,
     "titulo": "Radar tapado con la mano unos segundos",
     "texto": "De 12:16:39 a 12:17:01 la mano tapa el radar: desaparece todo, incluida la verja, y vuelve al "
              "destaparlo. El radar sigue diciendo que está «OK»: no avisa de que está tapado."},
]


def hora(dia, h):
    return time.mktime(time.strptime(f"{dia} {h}", "%Y-%m-%d %H:%M:%S"))


def leer_escena(e):
    marcos, dia, ini, fin, t0, ultimo = [], None, None, None, None, None
    for linea in gzip.open(os.path.join(REG, e["fichero"]), "rt", encoding="utf-8"):
        if not linea.startswith("data:"):
            continue
        try:
            d = json.loads(linea[5:])
        except ValueError:
            continue
        if dia is None:
            dia = time.strftime("%Y-%m-%d", time.localtime(d["t"]))
            ini, fin = hora(dia, e["desde"]), hora(dia, e["hasta"])
            cambios = [(hora(dia, h), v) for h, v in e.get("velocidades", [])]
        if d["t"] < ini:
            continue
        if d["t"] > fin:
            break
        if ultimo is not None and d["t"] - ultimo < 0.09:      # 10 fotos por segundo
            continue
        ultimo = d["t"]
        t0 = t0 or d["t"]
        vel = d.get("velocidad", 0)
        for tc, v in cambios:
            if d["t"] >= tc:
                vel = v
        pistas = [[p["i"], round(p["x"], 2), round(p["y"], 2), round(p["v"], 2), p.get("p") or 0, p.get("n") or 0,
                   0 if p.get("ok") is False else 1] for p in d["pistas"]]
        marcos.append([round((d["t"] - t0) * 1000), vel, pistas])
    return {k: e[k] for k in ("sesion", "corto", "titulo", "texto", "cfg", "x")} | {
        "t0": t0, "hora0": e["desde"], "marcos": marcos}


def sustituir(texto, viejo, nuevo):
    assert texto.count(viejo) == 1, f"no encuentro (o no es único) en pantalla.html: {viejo!r}"
    return texto.replace(viejo, nuevo)


def main():
    escenas = [leer_escena(e) for e in ESCENAS]
    for e in escenas:
        print(f"{e['corto']:20s} {len(e['marcos']):4d} fotos")
    html = open(os.path.join(RAIZ, "pantalla.html"), encoding="utf-8").read()
    estilo = html[html.index("<style>") + 7:html.index("</style>")]
    cuerpo = html[html.index("<body>") + 6:html.index("</body>")]

    # fuente de datos: la demo en vez del radar; ganchos para reiniciar el historial y cambiar la configuración
    cuerpo = sustituir(cuerpo, 'const fuente = new EventSource("/datos");', "const fuente = window.demoFuente;")
    cuerpo = sustituir(cuerpo, "  // --- velocidad real por desplazamiento ---",
                       "  window.demoCfg = c => { Object.assign(cfg, c); guardar(); marcar(); };\n\n"
                       "  // --- velocidad real por desplazamiento ---")
    cuerpo = sustituir(cuerpo, "  const fuente = window.demoFuente;",
                       "  window.demoReiniciar = () => { historial.clear(); fantasmas.clear(); datos = null; };\n"
                       "  const fuente = window.demoFuente;")
    cuerpo = sustituir(cuerpo, "<h1>RADAR</h1>", "<h1>RADAR · DEMO</h1>")
    cuerpo = sustituir(cuerpo, "<main>", GUION_HTML + "\n<main>")
    cuerpo = sustituir(cuerpo, "<script>", "<script>\n" + REPRODUCTOR_JS.replace("__ESCENAS__", json.dumps(
        escenas, ensure_ascii=False, separators=(",", ":"))) + "\n</script>\n<script>")

    estilo = sustituir(estilo, "  :root {", "  :root {\n    color-scheme: dark;")
    pagina = (f"<title>Pruebas de campo del radar</title>\n<style>{estilo}{GUION_CSS}</style>\n{cuerpo}")
    os.makedirs(os.path.dirname(SALIDA), exist_ok=True)
    open(SALIDA, "w", encoding="utf-8").write(pagina)
    print(f"{SALIDA}: {len(pagina) / 1024:.0f} KB")


GUION_HTML = """<section id="guion" aria-live="polite">
  <div class="g-fila">
    <span class="g-num" id="g-num">1/8</span>
    <h2 id="g-titulo">…</h2>
    <span class="g-sesion" id="g-sesion"></span>
    <span class="g-hora">grabación <b id="g-hora">–</b></span>
  </div>
  <p id="g-texto"></p>
  <div class="g-barra"><div id="g-progreso"></div></div>
  <div class="g-fila g-controles">
    <button id="g-ant">◀ Anterior</button>
    <button id="g-rep">Repetir</button>
    <button id="g-sig">Siguiente ▶</button>
    <span class="g-ritmo" id="g-ritmo"><button data-x="1">×1</button><button data-x="2">×2</button><button data-x="4">×4</button></span>
  </div>
  <div class="g-lista" id="g-lista"></div>
</section>"""

GUION_CSS = """
  header, #guion { padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
  aside { padding-right: max(16px, env(safe-area-inset-right, 0px)); }
  .grupo:has(#b-velocidad) { display: none; }
  #guion { display: flex; flex-direction: column; gap: 7px; padding-block: 10px 9px; border-bottom: 1px solid var(--borde); }
  .g-fila { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
  .g-num { font-size: 12px; color: var(--fosforo); border: 1px solid var(--fosforo-tenue); border-radius: 3px; padding: 1px 7px; font-variant-numeric: tabular-nums; }
  #g-titulo { font-size: 14px; margin: 0; color: var(--texto); font-weight: 600; letter-spacing: .02em; text-wrap: balance; }
  .g-sesion { font-size: 11px; color: var(--ambar); border: 1px solid var(--borde); border-radius: 3px; padding: 1px 7px; }
  .g-hora { font-size: 11px; color: var(--texto-tenue); margin-left: auto; font-variant-numeric: tabular-nums; }
  .g-hora b { color: var(--texto); font-weight: 500; }
  #g-texto { margin: 0; font-size: 12.5px; line-height: 1.55; color: var(--texto); max-width: 95ch; }
  .g-barra { height: 3px; background: var(--rejilla-tenue); border-radius: 2px; overflow: hidden; }
  #g-progreso { height: 100%; width: 0; background: var(--fosforo); }
  .g-controles { align-items: center; gap: 6px; }
  .g-ritmo { display: flex; gap: 4px; margin-left: auto; }
  .g-lista { display: flex; gap: 5px; flex-wrap: wrap; }
  .g-lista button { font-size: 11px; padding: 3px 8px; color: var(--texto-tenue); }
  .g-lista button.activo { color: var(--fosforo); }
  button:focus-visible { outline: 2px solid var(--fosforo); outline-offset: 1px; }
  @media (max-width: 760px) {
    .g-hora { margin-left: 0; width: 100%; }
    aside { padding-left: max(16px, env(safe-area-inset-left, 0px)); }
  }
"""

REPRODUCTOR_JS = """// --- reproductor de la demo: hace de /datos con tramos de las grabaciones ---
window.demoFuente = { onmessage: null };
(() => {
  const ESCENAS = __ESCENAS__;
  let n = 0, k = 0, inicio = 0, ritmo = 1, ciclo = 0;
  const $ = id => document.getElementById(id);
  function hhmmss(t) { const d = new Date(t * 1000); return d.toTimeString().slice(0, 8); }
  function marcarBotones() {
    document.querySelectorAll("#g-lista button").forEach((b, i) => b.classList.toggle("activo", i === n));
    document.querySelectorAll("#g-ritmo button").forEach(b => b.classList.toggle("activo", +b.dataset.x === ritmo));
  }
  function empezar(i) {
    n = (i + ESCENAS.length) % ESCENAS.length; k = 0;
    const e = ESCENAS[n];
    ritmo = e.x;
    if (window.demoReiniciar) window.demoReiniciar();
    if (window.demoCfg) window.demoCfg(e.cfg);
    $("g-num").textContent = (n + 1) + "/" + ESCENAS.length;
    $("g-titulo").textContent = e.titulo;
    $("g-sesion").textContent = e.sesion;
    $("g-texto").textContent = e.texto;
    inicio = performance.now();
    marcarBotones();
  }
  function emitir(e, m) {
    ciclo++;
    const pistas = m[2].map(([i, x, y, v, p, nueva, ok]) => ({
      i, x, y, v, a: null, p, n: nueva, ok: ok === 1,
      r: Math.hypot(x, y), ang: Math.atan2(y, x) * 180 / Math.PI }));
    const d = { t: e.t0 + m[0] / 1000, ciclo, vivo: true, velocidad: m[1], estado: "OK", prefallo: "ok", invalidez: 0, pistas };
    if (window.demoFuente.onmessage) window.demoFuente.onmessage({ data: JSON.stringify(d) });
    $("g-hora").textContent = hhmmss(d.t);
  }
  function paso() {
    const e = ESCENAS[n], marcos = e.marcos;
    const pasado = (performance.now() - inicio) * ritmo;
    while (k < marcos.length && marcos[k][0] <= pasado) emitir(e, marcos[k++]);
    const total = marcos.length ? marcos[marcos.length - 1][0] : 1;
    $("g-progreso").style.width = Math.min(100, 100 * pasado / total) + "%";
    if (k >= marcos.length && pasado > total + 600) empezar(n + 1);   // siguiente escena (y vuelta a empezar al final)
  }
  ESCENAS.forEach((e, i) => {
    const b = document.createElement("button");
    b.textContent = (i + 1) + ". " + e.corto;
    b.onclick = () => empezar(i);
    $("g-lista").appendChild(b);
  });
  $("g-ant").onclick = () => empezar(n - 1);
  $("g-sig").onclick = () => empezar(n + 1);
  $("g-rep").onclick = () => empezar(n);
  document.querySelectorAll("#g-ritmo button").forEach(b => b.onclick = () => {
    const pasado = (performance.now() - inicio) * ritmo;
    ritmo = +b.dataset.x; inicio = performance.now() - pasado / ritmo; marcarBotones();
  });
  window.addEventListener("load", () => { empezar(0); setInterval(paso, 25); });
})();"""

if __name__ == "__main__":
    main()
