"""Zerlegt die gekauften Luftbild-Scans in Kacheln und verschlüsselt sie für den Atlas.

Eingabe:  ../EBG/*.tif (oder $LAERZ_SCANS) + georeferenz_parameter/LAiV_Scans_px_auf_Karte_m.json (scan_reg.py)
          rohdaten/ncap_hochaufloesend/*.jpg + georeferenz_parameter/Homographien_Frame_px_auf_Karte_m.json
Ausgabe:  app/luftbilder/index.json (verschlüsselte Ebenenliste) und *.bin (je Kachel 12 Byte IV + AES-256-GCM)
Schlüssel: vertraulich/luftbilder_schluessel.txt (256 Bit Zufall, bleibt lokal; wird beim ersten Lauf erzeugt).
          Der Atlas bekommt ihn über den Link  .../app/#k=<Schlüssel>. Der Teil hinter # geht nicht an den Server.
Schlüssel wechseln: Schlüsseldatei umbenennen und neu laufen lassen; alte Links zeigen die Bilder dann nicht mehr.

Nutzung (aus dem Projektordner):  python3 skripte/scans_verschluesseln.py
"""
import base64, hmac, json, os, secrets
from concurrent.futures import ThreadPoolExecutor
import cv2, numpy as np
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SCANS = os.environ.get("LAERZ_SCANS", "../EBG")
ZIEL, SCHL = "app/luftbilder", "vertraulich/luftbilder_schluessel.txt"
KACHEL, RAND, UEB, GUETE = 1024, 2, 1600, 72
QL = "Quelle: LAiV M-V, © GeoBasis-DE/M-V 2026."
HINWEIS = " <b>Nur für den Gebrauch im Airpark und für historische Zwecke, keine Weitergabe.</b>"

# Bildinhalt ohne Filmrand als Anteil der Bildbreite/-höhe: x0, y0, x1, y1; Verkleinerung gegenüber dem Vollscan
EBENEN = [
    dict(id="s950423", name="Luftbild 23.04.1995 (Scan)", sw="#5c9ead", sub="LAiV M-V, Vollscan", desc="Flugplatz nach Abzug der sowjetischen Truppen. " + QL,
         teile=[("95_04_18_0993_N_33_98_B", (.106, .025, .975, .982), 2)]),
    dict(id="s900826", name="Luftbild 26.08.1990 (Scan)", sw="#4f7cac", sub="LAiV M-V, Vollscan", desc="Flugplatz in sowjetischer Nutzung. " + QL,
         teile=[("90_235_10_0012", (.028, .030, .893, .965), 2), ("90_235_11_0037", (.115, .035, .978, .960), 2)]),
    dict(id="s440528", name="Luftbild 28.05.1944 (Scan)", sw="#8d6e63", sub="US 7GR 1619, Vollscan", desc="Vier Tage nach dem Angriff vom 24.05.1944. " + QL,
         teile=[("44_186_00_2009_L_2742", (.04, .04, .92, .95), 2), ("44_186_00_2008_L_2742", (.02, .02, .945, .975), 2)]),
    dict(id="s450408", name="Luftbild 08.04.1945 (Scan)", sw="#a1887f", sub="RAF 106G/5234, Vollscan", desc="Zwei Tage vor dem Angriff vom 10.04.1945. " + QL,
         teile=[("45_011_00_3098_L_2742", (.03, .075, .965, .965), 2), ("45_011_00_3079_L_2742", (.03, .075, .965, .965), 2), ("45_011_00_3094_L_2742", (.02, .075, .975, .965), 2)]),
    dict(id="s450411", name="Luftbild 11.04.1945 (Scan)", sw="#b39ddb", sub="US7/0094/C, NCAP + LAiV, Vollscans",
         desc="Ein Tag nach dem Angriff vom 10.04.1945. Sechs Vollscans desselben Flugs in einer Ebene: drei vom LAiV für den Norden (Bilder 3056, 4069, 4070) und drei von NCAP für Mitte und Süden (Bilder 3054, 4053, 4071; Restfehler 1,8-2,9 m). Helligkeit angeglichen, Rahmenmarken des Films ausgeblendet. Lücken und Ränder füllt die gröbere Vorschau (unschärfere Bereiche, ca. 0,8 m/px). Quelle: NCAP (ncap.org.uk), Sortie US7/0094/C; LAiV M-V, © GeoBasis-DE/M-V 2026.",
         teile=[("VORSCHAU_luftbild_1945-04-11", None, 1),
                ("45_149_00_3056_L_2742", (.02, .02, .98, .98), 2), ("45_150_00_4069_L_2742", (.02, .02, .98, .98), 2), ("45_150_00_4070_L_2742", (.02, .02, .98, .98), 2),
                ("NCAP_3054", None, 1), ("NCAP_4071", None, 1), ("NCAP_4053", None, 1)]),
]
# Wie bisher in der App, dort in halber Auflösung
CLIP_NCAP = {"3054": (260, 210, 3615, 3590), "4071": (320, 240, 3690, 3615), "4053": (235, 260, 3615, 3570)}
P = "georeferenz_parameter/"
SCHWARZ = 12   # Grauwert, bis zu dem Rahmenmarken am Bildrand als schwarz gelten
REG = json.load(open(P + "LAiV_Scans_px_auf_Karte_m.json"))
NCAP = json.load(open(P + "Homographien_Frame_px_auf_Karte_m.json"))


def schluessel():
    if os.path.exists(SCHL):
        t = open(SCHL).read().strip()
    else:
        t = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")
        with os.fdopen(os.open(SCHL, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(t + "\n")
    k = base64.urlsafe_b64decode(t + "=")
    assert len(k) == 32, "Schlüsseldatei beschädigt"
    return k


def randmarken(im):
    """Alphamaske: nur die schwarzen Rahmenmarken in der Mitte der vier Bildkanten werden durchsichtig, dunkles Gelände bleibt."""
    kl = cv2.resize(im, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA); h, w = kl.shape
    n, lab, st, _ = cv2.connectedComponentsWithStats((cv2.GaussianBlur(kl, (0, 0), 1.5) <= SCHWARZ).astype(np.uint8))
    m = np.zeros((h, w), np.uint8)
    for i in range(1, n):
        x, y, b, hh, a = st[i]
        mx, my = (x + b / 2) / w, (y + hh / 2) / h
        kante = (x <= 2 or x + b >= w - 2) and .44 < my < .56 or (y <= 2 or y + hh >= h - 2) and .44 < mx < .56
        if a > 150 and kante and max(b, hh) < .08 * max(w, h): m[lab == i] = 255
    m = cv2.dilate(m, np.ones((9, 9), np.uint8))
    return 255 - cv2.resize(m, (im.shape[1], im.shape[0]), interpolation=cv2.INTER_LINEAR), (m > 0).mean()


def angleichen(im, H):
    """Helligkeit an die Vorschau vom 11.04.1945 angleichen (Tonwertkurve, für das ganze Bild gleich)."""
    v = cv2.imread("app/luftbild_1945-04-11.webp", cv2.IMREAD_UNCHANGED); f = np.array([[1, 0, 400], [0, 1, 1400], [0, 0, 1.]])
    s = 8; kl = cv2.resize(im, None, fx=1 / s, fy=1 / s, interpolation=cv2.INTER_AREA)
    k = cv2.warpPerspective(kl, f @ H @ np.diag([s, s, 1.]), (3800, 3800)); ok = (k > 8) & (v[..., 3] > 200)
    hell = np.percentile(k[ok], 99.7); g = np.log(np.median(v[..., 0][ok]) / 255) / np.log(np.median(k[ok]) / hell)
    return cv2.LUT(im, np.clip(255 * (np.arange(256) / hell) ** np.clip(g, .4, 1.6), 0, 255).astype(np.uint8))


def main():
    key = schluessel(); aes = AESGCM(key); summe = 0
    os.makedirs(ZIEL, exist_ok=True)
    neu = set()

    def schreiben(kennung, daten):
        name = hmac.new(key, kennung.encode(), "sha256").hexdigest()[:20] + ".bin"
        iv = secrets.token_bytes(12)
        open(f"{ZIEL}/{name}", "wb").write(iv + aes.encrypt(iv, daten, None)); neu.add(name)
        return name

    def webp(b):
        ok, d = cv2.imencode(".webp", b, [cv2.IMWRITE_WEBP_QUALITY, GUETE]); assert ok
        return d.tobytes()

    ebenen = []
    for e in EBENEN:
        teile = []
        for name, anteil, faktor in e["teile"]:
            if name.startswith("NCAP_"):
                n = name[5:]; pfad = f"rohdaten/ncap_hochaufloesend/NCAP_US7-0094-C_{n}.jpg"; H = np.array(NCAP[n])
                clip = [2 * c for c in CLIP_NCAP[n]]
            elif name.startswith("VORSCHAU_"):   # Kartenbild 3800 x 3800 m mit Transparenz, 1 px = 1 m
                pfad = f"app/{name[9:]}.webp"; H = np.array([[1, 0, -400], [0, 1, -1400], [0, 0, 1.]]); clip = [0, 0, 3800, 3800]
            else:
                pfad = f"{SCANS}/{name}.tif"; H = np.array(REG[name]["H"]); w, h = REG[name]["w"], REG[name]["h"]
                clip = [round(a * b) for a, b in zip(anteil, (w, h, w, h))]
            im = cv2.imread(pfad, cv2.IMREAD_UNCHANGED if name.startswith("VORSCHAU_") else 0); assert im is not None, pfad
            x0, y0, x1, y1 = clip; im = im[y0:y1, x0:x1].copy()
            H = H @ np.array([[1, 0, x0], [0, 1, y0], [0, 0, 1.]])
            h, w = im.shape[:2]
            if faktor != 1:
                w2, h2 = round(w / faktor), round(h / faktor)
                im = cv2.resize(im, (w2, h2), interpolation=cv2.INTER_AREA); H = H @ np.diag([w / w2, h / h2, 1]); h, w = h2, w2
            if name in REG:   # nur Tonwerte spreizen, nichts retuschieren
                lo, hi = np.percentile(im[::8, ::8], [.3, 99.7])
                im = cv2.LUT(im, np.clip((np.arange(256) - lo) * 255 / (hi - lo), 0, 255).astype(np.uint8))
            if e["id"] == "s450411" and not name.startswith("VORSCHAU_"):
                alpha, anteil_weg = randmarken(im); im = angleichen(im, H)
                im = cv2.merge([im, im, im, alpha]); print(f"   {name}: {anteil_weg:.2%} Rahmenmarken ausgeblendet")
            f = min(1, UEB / max(w, h)); ub = cv2.resize(im, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
            orte = [(x, y) for y in range(0, h, KACHEL) for x in range(0, w, KACHEL)]

            def eine(o):
                x, y = o; b = im[y:y + KACHEL + RAND, x:x + KACHEL + RAND]; d = webp(b)
                return [x, y, b.shape[1], b.shape[0], schreiben(f"{name}/{x}/{y}", d)], len(d)
            with ThreadPoolExecutor(4) as ex:
                k = list(ex.map(eine, orte))
            gr = sum(g for _, g in k); summe += gr
            teile.append(dict(w=w, h=h, H=(H / H[2, 2]).tolist(), ueb=[ub.shape[1], ub.shape[0], schreiben(name + "/ueb", webp(ub))], k=[a for a, _ in k]))
            print(f"{e['id']} {name}: {w} x {h} px, {len(k)} Kacheln, {gr / 1e6:.1f} MB", flush=True)
        ebenen.append({**{a: b for a, b in e.items() if a != "teile"}, "desc": e["desc"] + HINWEIS, "teile": teile})
    iv = secrets.token_bytes(12)
    man = iv + aes.encrypt(iv, json.dumps({"ebenen": ebenen}, ensure_ascii=False).encode(), None)
    json.dump({"version": 1, "manifest": base64.b64encode(man).decode()}, open(ZIEL + "/index.json", "w"))
    for alt in os.listdir(ZIEL):           # eigene Kacheln früherer Läufe
        if alt.endswith(".bin") and alt not in neu: os.remove(f"{ZIEL}/{alt}")
    print(f"{len(neu)} Dateien, {summe / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
