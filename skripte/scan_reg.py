"""Georeferenzierung der gekauften LAiV-Vollscans (1800 dpi, Ordner ../EBG oder $LAERZ_SCANS).

Kriegsbilder:    Homographie der Vorschau (LAiV_Homographien_Vorschau_px_auf_Karte_m.json, Blockausgleich)
                 mal per SIFT gemessene Abbildung Vollscan -> Vorschau (kein bloßes Umskalieren).
Bilder 1990/95:  Startlage aus SIFT (START, 3000 px breit -> DOP 1991 mit 1,5 m/px), dann Template-Korrelation auf
                 Gradientenbildern gegen DOP 1991 (Infrarot, deshalb versagt SIFT allein), 20 % der Punkte zur Kontrolle.
Ausgabe:         georeferenz_parameter/LAiV_Scans_px_auf_Karte_m.json (Vollscan-Pixel -> Karten-Meter)

Nutzung (aus dem Projektordner):  python3 skripte/scan_reg.py
"""
import glob, json, os
import cv2, numpy as np

SCANS = os.environ.get("LAERZ_SCANS", "../EBG")
PAR = "georeferenz_parameter/"
VOR = json.load(open(PAR + "LAiV_Homographien_Vorschau_px_auf_Karte_m.json"))
cl = cv2.createCLAHE(2.0, (16, 16))
sift = cv2.SIFT_create(20000)


def verknuepfen(a, b, ratio, schwelle):
    """Homographie a -> b aus 80 % der Punkte, Abstände der übrigen Inlier-Kandidaten in b-Pixeln."""
    (ka, da), (kb, db) = (sift.detectAndCompute(cl.apply(i), None) for i in (a, b))
    m = cv2.FlannBasedMatcher(dict(algorithm=1, trees=5), dict(checks=64)).knnMatch(da, db, k=2)
    g = [p for p, q in m if p.distance < ratio * q.distance]
    P = np.float32([ka[p.queryIdx].pt for p in g]); Q = np.float32([kb[p.trainIdx].pt for p in g])
    H, inl = cv2.findHomography(P, Q, cv2.USAC_MAGSAC, schwelle, maxIters=50000, confidence=.9999)
    ok = inl.ravel() > 0; P, Q = P[ok], Q[ok]
    halt = np.random.default_rng(0).random(len(P)) < .2
    Hk, _ = cv2.findHomography(P[~halt], Q[~halt], 0)
    e = np.linalg.norm(cv2.perspectiveTransform(P[halt][None], Hk)[0] - Q[halt], axis=1)
    return cv2.findHomography(P, Q, 0)[0], len(P), e, Q


# Ähnlichkeitstransformationen aus SIFT + RANSAC (35 bzw. 36 Inlier); 1995 über 90_235_11_0037 (84 Inlier) verkettet
_37 = np.array([[1.027, .044, -265.468], [-.044, 1.027, 736.593], [0, 0, 1]])
START = {"90_235_10_0012": np.array([[1.015, -.106, 207.659], [.106, 1.015, -1167.94], [0, 0, 1]]), "90_235_11_0037": _37,
         "95_04_18_0993_N_33_98_B": _37 @ np.array([[-.757, .046, 2727.217], [-.046, -.757, 1984.729], [0, 0, 1]])}


def grad(im):
    g = cv2.GaussianBlur(cl.apply(im), (0, 0), 1.2)
    return cv2.GaussianBlur(cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)), (0, 0), 1)


def verfeinern(im, ref, H):
    """Template-Korrelation im Kartenraster; liefert H, Zahl der Punkte, Abstände zurückgehaltener Punkte, Punkte."""
    R = grad(ref); hh, ww = ref.shape; rand = np.zeros_like(im); a, b = im.shape
    rand[int(a * .05):int(a * .95), int(b * .12):int(b * .88)] = 255
    for halb, such, schw in ((56, 36, 6), (44, 16, 3), (40, 9, 2), (40, 7, 1.7)):
        W = grad(cv2.warpPerspective(im, H, (ww, hh), flags=cv2.INTER_AREA)); M = cv2.warpPerspective(rand, H, (ww, hh), flags=cv2.INTER_NEAREST)
        P, Q = [], []; g = halb + such
        for y in range(g, hh - g, 32):
            for x in range(g, ww - g, 32):
                if M[y - halb:y + halb, x - halb:x + halb].min() == 0: continue
                c = cv2.matchTemplate(R[y - g:y + g, x - g:x + g], W[y - halb:y + halb, x - halb:x + halb], cv2.TM_CCOEFF_NORMED)
                _, mx, _, (u, v) = cv2.minMaxLoc(c)
                if mx < .35 or not (0 < u < 2 * such and 0 < v < 2 * such): continue
                c2 = c.copy(); cv2.circle(c2, (u, v), 6, -1, -1)
                if mx - c2.max() < .06: continue
                du = (c[v, u - 1] - c[v, u + 1]) / (2 * (c[v, u - 1] - 2 * c[v, u] + c[v, u + 1]) + 1e-9)
                dv = (c[v - 1, u] - c[v + 1, u]) / (2 * (c[v - 1, u] - 2 * c[v, u] + c[v + 1, u]) + 1e-9)
                P.append((x, y)); Q.append((x + u - such + du, y + v - such + dv))
        P = cv2.perspectiveTransform(np.float32(P)[None], np.linalg.inv(H))[0]; Q = np.float32(Q)
        alle = len(P); H, inl = cv2.findHomography(P, Q, cv2.RANSAC, schw, maxIters=20000); ok = inl.ravel() > 0
        # Kontrolle: Anpassung nur an 80 %, Abstand der übrigen (auch Ausreißer bis 10 px zählen mit)
        halt = np.random.default_rng(0).random(alle) < .2
        Hk, _ = cv2.findHomography(P[~halt], Q[~halt], cv2.RANSAC, schw, maxIters=20000)
        e = np.linalg.norm(cv2.perspectiveTransform(P[halt][None], Hk)[0] - Q[halt], axis=1); e = e[e < 10]
        print(f"   {alle} Ausschnitte, {ok.sum()} passen")
    return H, int(ok.sum()), e, Q[ok]


def dop1991():
    z = [np.hstack([cv2.imread(f"app/kacheln/dop_1991/{s}_{r}.jpg", 0) for s in range(4)]) for r in range(4)]
    d = cv2.resize(np.vstack(z), (2534, 2534), interpolation=cv2.INTER_AREA)  # 1,5 m/px: SIFT braucht sonst > 4 GB RAM
    return d, 3800 / d.shape[1]


res = {}
cv2.setNumThreads(4)
for pfad in sorted(glob.glob(SCANS + "/*.tif")):
    name = os.path.basename(pfad)[:-4]
    voll = cv2.imread(pfad, 0); h, w = voll.shape
    treffer = [k for k in VOR if k.endswith(name)]
    if treffer:
        k = treffer[0]; vb = cv2.imread(f"rohdaten/laiv_vorschau/{k}.jpg", 0)
        f = vb.shape[1] / w
        kl = cv2.resize(voll, (vb.shape[1], round(h * f)), interpolation=cv2.INTER_AREA)
        S = np.diag([kl.shape[1] / w, kl.shape[0] / h, 1])
        A, n, e, _ = verknuepfen(kl, vb, .7, 1.5)
        H = np.array(VOR[k]["H"]) @ A @ S; einheit = VOR[k]["mpx"]; datum, quelle = k[:10], "Vorschau"
    else:
        ref, m = dop1991(); f = 3000 / w
        kl = cv2.resize(voll, (3000, round(h * f)), interpolation=cv2.INTER_AREA)
        S = np.diag([kl.shape[1] / w, kl.shape[0] / h, 1])
        A, n, e, Q = verfeinern(kl, ref, START[name])
        H = np.array([[m, 0, -400], [0, m, -1400], [0, 0, 1]]) @ A @ S; einheit = m
        datum, quelle = ("1990-08-26" if name.startswith("90") else "1995-04-23"), "DOP 1991"
        print("   Passpunkte x %.0f-%.0f, y %.0f-%.0f m" % (*(np.percentile(Q[:, 0], [2, 98]) * m - 400), *(np.percentile(Q[:, 1], [2, 98]) * m - 1400)))
    H /= H[2, 2]
    q = cv2.perspectiveTransform(np.float32([[[w/2, h/2], [w/2+100, h/2]]]), H)[0]
    del voll
    mpx = float(np.linalg.norm(q[1] - q[0]) / 100)
    med, p90 = np.percentile(e, [50, 90]) * einheit
    res[name] = dict(datum=datum, w=w, h=h, H=H.tolist(), mpx=round(mpx, 4), gegen=quelle, n=n,
                     kontrolle_median_m=round(float(med), 2), kontrolle_p90_m=round(float(p90), 2))
    print(f"{name}: {quelle}, {n} Punkte, Kontrolle Median {med:.2f} m, p90 {p90:.2f} m, {mpx:.3f} m/px", flush=True)
json.dump(res, open(PAR + "LAiV_Scans_px_auf_Karte_m.json", "w"), indent=1)
