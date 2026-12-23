"""DT Rally: dashboard semplificata per i rally (AC Rally, EA WRC, DiRT Rally, RBR).
Contagiri a barra in alto, marcia grande al centro, tempo prova e gomme a sinistra, motore e aiuti a destra,
avanzamento della prova in basso. Usa le proprieta' standard di SimHub; serve il DT Plugin sbloccato."""
import json, os, shutil, sys, zipfile
import gen_dash as G

NAME = "DT Rally"
W, H = 850, 480
GD = "DataCorePlugin.GameData."
WHITE, GREY, DIM = "#FFFFFFFF", "#FF9E9E9E", "#FF5A5A5A"
GREEN, YELLOW, ORANGE, RED, BLUE, TEAL = "#FF00E676", "#FFFFD600", "#FFFF9100", "#FFFF1744", "#FF2979FF", "#FF00FED1"
PANEL = "#FF0E0E0E"


def js(code):
    return {"Formula": {"JSExt": 0, "Interpreter": 1, "Expression": code}, "Mode": 2}


def p(name):
    return "$prop('%s%s')" % (GD, name)


def rect(name, x, y, w, h, bg=PANEL, radius=8, border=None, bw=2, bind=None):
    d = G.rect(name, x, y, w, h, bg=bg, border=border, bw=bw, radius=radius)
    if bind:
        d["Bindings"] = bind
    return d


def image(name, x, y, w, h, img):
    return G.image(name, x, y, w, h, img)


def text(name, x, y, w, h, sample, size, color=WHITE, weight="Bold", ha=1, bind=None):
    d = G.text(name, x, y, w, h, None, sample, size, color, weight=weight, ha=ha)
    if bind:
        d["Bindings"] = bind
    return d


# --- frammenti JS
RPM_PCT = "var pc = parseFloat($prop('DTPlugin.Rally_GiriPct'));\r\nif (isNaN(pc)) { pc = 0; }\r\n"
SHIFT = "var blink = (Math.floor(Date.now() / 90) % 2 == 0);\r\n"


def rv(key, empty="-"):
    """Valore gia' pronto dal DT Plugin (per AC Rally letto dalla memoria del gioco, per gli altri da SimHub)."""
    return js("var v = $prop('DTPlugin.Rally_%s');\r\nreturn (v == null || v === '') ? '%s' : v;" % (key, empty))


# ------------------------------------------------------------------ contagiri a barra
def rpm_bar():
    """Contagiri a barra che parte dai due lati e si chiude verso il centro."""
    it = []
    n, x0, y0, gap, hh = 15, 14, 10, 4, 46      # segmenti per lato
    half = (W - 2 * x0 - 12) / 2.0               # 12 px di spazio al centro
    seg = (half - (n - 1) * gap) / n
    off = "#FF1A1A1A"
    for i in range(n):
        thr = (i + 1) / n * 100.0
        frac = i / (n - 1)
        col = GREEN if frac < 0.55 else (YELLOW if frac < 0.75 else (ORANGE if frac < 0.88 else RED))
        code = (RPM_PCT + SHIFT +
                "if (pc >= 97) { return blink ? '%s' : '%s'; }\r\nreturn pc >= %.1f ? '%s' : '%s';" % (BLUE, off, thr - 100.0 / n * 0.5, col, off))
        h = hh * (0.62 + 0.38 * frac)            # piu' alti verso il centro
        xl = x0 + i * (seg + gap)                # da sinistra verso il centro
        xr = W - x0 - (i + 1) * seg - i * gap    # da destra verso il centro
        for side, x in (("S", xl), ("D", xr)):
            it.append(rect("Giri %s%d" % (side, i + 1), x, y0 + hh - h, seg, h, bg=col, radius=3, bind={"BackgroundColor": js(code)}))
    it.append(text("Giri valore", W / 2 - 100, 60, 200, 24, "7450 RPM", 16, GREY, "Medium",
                   bind={"Text": js("var r = %s;\r\nreturn (r == null) ? '' : Math.round(r) + ' RPM';" % p("Rpms"))}))
    return it


# ------------------------------------------------------------------ centro: marcia, velocita', pedali
def center():
    cx, cw = 300, 250
    it = [rect("Marcia fondo", cx, 88, cw, 262, bg="#FF101010", radius=18, border="#FF2A2A2A", bw=2,
               bind={"BorderColor": js(RPM_PCT + SHIFT + "return (pc >= 97 && blink) ? '%s' : '#FF2A2A2A';" % BLUE)}),
          text("Marcia", cx, 92, cw, 250, "3", 230, WHITE, "Black",
               bind={"Text": js("var g = %s;\r\nif (g == null || g === '') { return '-'; }\r\nreturn ('' + g) == '0' ? 'N' : '' + g;" % p("Gear")),
                     "TextColor": js(RPM_PCT + SHIFT + "return (pc >= 97 && blink) ? '%s' : '%s';" % (BLUE, WHITE))}),
          text("Velocita", cx, 352, cw, 74, "142", 66, WHITE, "Black",
               bind={"Text": js("var v = %s;\r\nreturn (v == null) ? '0' : Math.round(v);" % p("SpeedLocal"))}),
          text("Velocita unita", cx, 418, cw, 18, "KM/H", 13, GREY, "Medium",
               bind={"Text": js("var u = %s;\r\nreturn u ? ('' + u).toUpperCase() : 'KM/H';" % p("SpeedLocalUnit"))})]
    # barre pedali ai lati della marcia: freno a sinistra, gas a destra
    for name, x, prop, col in (("Freno", cx - 22, "Brake", RED), ("Gas", cx + cw + 6, "Throttle", GREEN)):
        it.append(rect(name + " fondo", x, 88, 16, 262, bg="#FF1A1A1A", radius=6))
        it.append(rect(name, x, 88, 16, 262, bg=col, radius=6, bind={
            "Height": js("var v = %s;\r\nif (v == null) { v = 0; }\r\nreturn Math.max(0, Math.min(262, v * 2.62));" % p(prop)),
            "Top": js("var v = %s;\r\nif (v == null) { v = 0; }\r\nreturn 88 + 262 - Math.max(0, Math.min(262, v * 2.62));" % p(prop))}))
    # freno a mano
    hb = rect("Freno a mano", cx, 88, cw, 34, bg="#FFB71C1C", radius=10)
    hb["Bindings"] = {"Visible": js("var v = %s;\r\nreturn v != null && v > 5;" % p("Handbrake"))}
    hb["Visible"] = False
    it.append(hb)
    t = text("Freno a mano testo", cx, 88, cw, 34, "FRENO A MANO", 17, WHITE, "Black")
    t["Bindings"] = {"Visible": js("var v = %s;\r\nreturn v != null && v > 5;" % p("Handbrake"))}
    t["Visible"] = False
    it.append(t)
    return it


# ------------------------------------------------------------------ sinistra: tempi, delta e gomme
def left():
    x, w = 14, 258
    sg = "var s = $prop('DTPlugin.Rally_DeltaSegno');\r\n"
    hw = (w - 6) / 2.0
    it = [rect("Tempo fondo", x, 88, w, 72),
          text("Tempo etichetta", x + 12, 92, w - 24, 17, "TEMPO PROVA", 13, GREY, "Medium", ha=0, bind={"Text": rv("TempoTitolo", "TEMPO PROVA")}),
          text("Tempo", x + 4, 107, w - 8, 52, "2:14.873", 46, WHITE, "Black", bind={"Text": rv("Tempo", "-:--.---")}),
          # delta sul tuo miglior tempo: tutto verde se sei sotto, tutto rosso se sei sopra
          rect("Delta fondo", x, 166, w, 46, bg=GREEN, bind={"BackgroundColor": js(sg + "return s == '-1' ? '%s' : (s == '1' ? '%s' : '%s');" % (GREEN, RED, PANEL))}),
          text("Delta", x, 166, w, 46, "-0.85", 36, "#FF000000", "Black", bind={"Text": rv("Delta", "DELTA -"), "TextColor": js(sg + "return s == '-1' ? '#FF000000' : (s == '1' ? '#FFFFFFFF' : '%s');" % DIM)})]
    for i, (nm, key, sample, col) in enumerate((("ULTIMO", "Ultimo", "4:02.115", WHITE), ("MIGLIORE", "Migliore", "3:58.402", "#FFD500F9"))):
        bx = x + i * (hw + 6)
        it += [rect(nm + " fondo", bx, 218, hw, 46),
               text(nm + " etichetta", bx, 220, hw, 15, nm, 11, GREY, "Medium"),
               text(nm, bx, 233, hw, 30, sample, 22, col, "Bold", bind={"Text": rv(key, "-:--.---")})]
    # gomme: temperatura grande, a destra pressione e temperatura del freno
    th = 75
    smp = {"FL": ("78°", "27.8 psi", "412°"), "FR": ("81°", "28.1 psi", "420°"), "RL": ("74°", "27.2 psi", "265°"), "RR": ("76°", "27.5 psi", "270°")}
    for i, (k, lab) in enumerate((("FL", "AS"), ("FR", "AD"), ("RL", "PS"), ("RR", "PD"))):
        cx_ = x + (i % 2) * (hw + 6)
        cy_ = 270 + (i // 2) * (th + 6)
        t, pr, fr = smp[k]
        it.append(rect("Gomma " + lab, cx_, cy_, hw, th, bg="#FF1B5E20", bind={"BackgroundColor": js("var c = $prop('DTPlugin.Rally_%s_Colore');\r\nreturn c ? c : '#FF242424';" % k)}))
        it.append(text("Gomma %s nome" % lab, cx_ + 7, cy_ + 4, 30, 14, lab, 11, "#CCFFFFFF", "Medium", ha=0))
        it.append(text("Gomma %s temperatura" % lab, cx_, cy_ + 6, hw, 38, t, 32, WHITE, "Black", bind={"Text": rv(k + "_T")}))
        it.append(text("Gomma %s pressione" % lab, cx_ + 7, cy_ + 48, hw * 0.55, 20, pr, 14, WHITE, "Bold", ha=0, bind={"Text": rv(k + "_P")}))
        it.append(image("Gomma %s freno icona" % lab, cx_ + hw - 58, cy_ + 50, 16, 16, "dt-ico-freno"))
        it.append(text("Gomma %s freno" % lab, cx_ + hw - 44, cy_ + 48, 38, 20, fr, 14, WHITE, "Bold", ha=2, bind={"Text": rv(k + "_F")}))
    return it


# ------------------------------------------------------------------ destra: motore, aiuti e prova
def right():
    x, w = 578, 258
    it = [rect("Motore fondo", x, 88, w, 124)]
    for i, (lab, sample) in enumerate((("ACQUA", "88°"), ("ARIA", "17°"), ("FONDO", "24°"))):
        y = 91 + i * 39
        k = "M%d" % (i + 1)
        it.append(text("Riga %d etichetta" % (i + 1), x + 12, y, 140, 39, lab, 13, GREY, "Medium", ha=0, bind={"Text": rv(k + "_Nome", "")}))
        it.append(text("Riga %d valore" % (i + 1), x + 136, y, w - 148, 39, sample, 28, WHITE, "Black", ha=2, bind={
            "Text": rv(k), "TextColor": js("var c = $prop('DTPlugin.Rally_%s_Colore');\r\nreturn c ? c : '#FFFFFFFF';" % k)}))
        if i:
            it.append(rect("Riga %d linea" % (i + 1), x + 12, y, w - 24, 1, bg="#FF2A2A2A", radius=0))
    # aiuti: TC, ABS, ripartitore
    gap = 6
    bw_ = (w - 2 * gap) / 3.0
    for i, (lab, sample) in enumerate((("TC", "OFF"), ("ABS", "OFF"), ("BB", "56.0"))):
        cx_ = x + i * (bw_ + gap)
        it.append(rect("%s fondo" % lab, cx_, 218, bw_, 66))
        it.append(text("%s etichetta" % lab, cx_, 221, bw_, 16, lab, 12, GREY, "Medium"))
        it.append(text("%s valore" % lab, cx_, 236, bw_, 44, sample, 28, YELLOW if lab != "BB" else WHITE, "Black", bind={"Text": rv(lab)}))
    # prova: chilometri fatti, totali e che mancano; media e velocita' massima
    it.append(rect("Prova fondo", x, 290, w, 136))
    it.append(text("Prova etichetta", x + 12, 294, 100, 17, "PROVA", 13, GREY, "Medium", ha=0))
    it.append(text("Prova totale", x + 112, 294, w - 124, 17, "di 5.53 km", 13, GREY, "Medium", ha=2, bind={"Text": rv("Totale", "")}))
    it.append(text("Prova fatti", x + 8, 311, w - 16, 54, "3.42 km", 44, TEAL, "Black", bind={"Text": rv("Fatti")}))
    it.append(rect("Prova linea", x + 12, 369, w - 24, 1, bg="#FF2A2A2A", radius=0))
    cw_ = w / 3.0
    for i, (lab, key, sample) in enumerate((("MANCANO", "Mancano", "2.11 km"), ("MEDIA KM/H", "Media", "96"), ("MAX KM/H", "Max", "171"))):
        it.append(text("%s etichetta" % lab, x + i * cw_, 374, cw_, 15, lab, 10, GREY, "Medium"))
        it.append(text("%s valore" % lab, x + i * cw_, 389, cw_, 32, sample, 19, WHITE, "Bold", bind={"Text": rv(key)}))
    return it


# ------------------------------------------------------------------ barra di avanzamento della prova
def progress():
    x, y, w, h = 14, 440, W - 28, 26
    pos = "var v = parseFloat($prop('DTPlugin.Rally_Avanzamento'));\r\nif (isNaN(v)) { v = 0; }\r\nv = Math.max(0, Math.min(1, v));\r\n"
    it = [rect("Avanzamento fondo", x, y, w, h, bg="#FF161616", radius=13),
          rect("Avanzamento", x, y, w, h, bg="#FF00897B", radius=13, bind={"Width": js(pos + "return Math.max(%d, %d * v);" % (h, w))})]
    it[-1]["_pv"]["hfrac"] = 0.62
    for i in range(1, 4):  # tacche a 25/50/75%
        it.append(rect("Tacca %d" % i, x + w * i / 4 - 1, y + 4, 2, h - 8, bg="#55FFFFFF", radius=1))
    it.append(text("Avanzamento percentuale", x + 12, y, 80, h, "62%", 13, WHITE, "Bold", ha=0, bind={
        "Text": js("var v = parseFloat($prop('DTPlugin.Rally_Avanzamento'));\r\nreturn isNaN(v) ? 'La lunghezza si vede dopo il primo arrivo' : Math.round(v * 100) + '%';")}))
    it[-1]["Width"] = 320.0
    it.append(text("Arrivo", x + w - 70, y, 62, h, "ARRIVO", 11, "#AAFFFFFF", "Bold", ha=2))
    return it


def lock_layer():
    lay = G.lock_layer()
    lay["Bindings"] = {"Visible": js("return $prop('DTPlugin.Sbloccato') !== true;")}
    return lay


def idle():
    return [rect("Attesa fondo", 0, 0, W, H, bg="#FF000000", radius=0),
            text("Attesa titolo", 0, 170, W, 90, "DT RALLY", 80, WHITE, "Black"),
            text("Attesa sotto", 0, 262, W, 30, "In attesa della prova…", 20, GREY, "Medium"),
            rect("Attesa linea", W / 2 - 60, 160, 120, 5, bg=TEAL, radius=2)]


def build():
    race = [rect("Sfondo", 0, 0, W, H, bg="#FF000000", radius=0)] + rpm_bar() + center() + left() + right() + progress()
    race.append(lock_layer())
    idl = idle() + [lock_layer()]
    scr = [G.screen("Attesa", idl, ingame=False, idle=True, bg="#FF000000"), G.screen("Prova", race, ingame=True, bg="#FF000000")]
    meta = G.metadata(W, H, scr, title=NAME, ingame=[1], idle=[0], preview=1)
    meta["Description"] = "Dashboard semplificata per i rally (DT Racing Team)"
    return G.dash_doc(W, H, scr, meta, controls=True), meta


def write(out_dir):
    folder = os.path.join(out_dir, NAME)
    if os.path.exists(folder):
        shutil.rmtree(folder)
    os.makedirs(os.path.join(folder, "_SHFonts"))
    doc, meta = build()
    import icons
    G.write_docs(folder, {NAME + ".djson": doc}, icons.all_icons())
    with open(os.path.join(folder, NAME + ".djson.metadata"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    G.write_thumbs(folder, NAME, doc, {})
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
    for ttf in ("Roboto-Regular.ttf", "Roboto-Medium.ttf", "Roboto-Bold.ttf", "Roboto-Black.ttf"):
        shutil.copy(os.path.join(src, ttf), os.path.join(folder, "_SHFonts", ttf))
    zpath = os.path.join(out_dir, NAME + ".simhubdash")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for dd, _, fs in os.walk(folder):
            for fn in fs:
                full = os.path.join(dd, fn)
                z.write(full, os.path.relpath(full, out_dir).replace("/", "\\"))
    return doc, zpath


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "out_rally")
    os.makedirs(out, exist_ok=True)
    doc, z = write(out)
    print(z)
