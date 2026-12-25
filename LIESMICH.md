# Luftbildatlas Lärz

Ehemaliger Fliegerhorst Lärz (heute Müritz Airpark). Alliierte Aufklärungsfotos vom 11.04.1945 (NCAP, Sortie US7/0094/C, Frames 3054, 4053, 4071), einen Tag nach dem Angriff der 8th Air Force (Mission 938), dazu Luftbilder von fünf Flugtagen 1944 und vom 08.04.1945 (LAiV M-V, Vorschauauflösung), entzerrt und vergleichbar mit den amtlichen Luftbildern von 1953, 1991 und heute, mit historischen Karten und mit aktuellen Satellitenbildern.

- `app/index.html` im Browser öffnen. Die `index.html` im Wurzelverzeichnis leitet dorthin weiter (für GitHub Pages).
- Ebenen, Deckkraft, Reihenfolge, Feinjustierung, Messen, Markieren, Sitzung als JSON, Bild-Export. Die Ebenenliste steht in der README.
- `georeferenziert/`: die drei Frames in ETRS89/UTM 33N (EPSG:25833), 0,3 m/Pixel, mit World-File – direkt in QGIS ladbar (Bilder nur lokal, im Repo nur die World-Files).
- `rohdaten/`: Original-Scans (nur lokal), Vorschauen, Geobasisdaten M-V mit World-Files.
- `skripte/`: Pipeline. Kartenebenen neu laden, aus dem Projektordner: `python3 skripte/fetch_geobasis.py`.

Genauigkeit: Restfehler der Entzerrung 1,4–2,9 m gegenüber dem Luftbild 1953.

Offen zugänglich sind nur Vorschauen. Hochaufgelöst sind die drei NCAP-Frames vom 11.04.1945 (gekauft für 3 × 35 £ = 105 £) und 11 LAiV-Vollscans von 1944, 1945, 1990 und 1995 (gekauft im Dezember 2026 für 275 €). Beide liegen verschlüsselt in `app/luftbilder/` und erscheinen nur mit dem Airpark-Link.
Welche LAiV-Bilder gekauft wurden und welche noch in Frage kommen, steht in der README.

Die heutige Startbahn wurde nach 1945 umgebaut und deckt sich deshalb nicht mit der Kriegsanlage.

**Keine Kampfmittelauskunft.** Für Bauvorhaben gilt allein die Auskunft des Munitionsbergungsdienstes M-V (LPBK).

Quellen und Lizenzen: NCAP / Historic Environment Scotland (Nutzungsbedingungen der NCAP beachten) · Luftbilder 1944/45 (Vorschauen) © GeoBasis-DE/MV, CC BY 4.0 (Quelle verändert) · DOP, DOP 1953, DOP 1991, ALKIS, TK25, DTK25, DGM © GeoBasis-DE/M-V, CC BY 4.0 · TopPlusOpen, Sentinel-2, basemap.de © BKG bzw. BKG/OSM-Mitwirkende, dl-de/by-2-0 · Google Satellite © Google.

**Nutzung:** Nur für den Gebrauch im Airpark und für historische Zwecke. Airpark-Link, Bilder und Exporte nicht weitergeben.
