# DISK_FILL: Volume-Erschöpfung

## Zweck

Der Service schreibt eine große Datei auf das eingebundene Volume. Damit lassen sich Storage-Limits, `No space left on device` und Eviction testen.

## Umsetzung

- Die Datei heißt `chaos_junk-<hostname>.bin` und liegt in `DISK_FILL_PATH` (Default `/tmp`). Der Hostname im Namen sorgt dafür, dass bei einem ReadWriteMany-Volume jeder Pod seine eigene Datei schreibt und ein Reset die Dateien der anderen Pods nicht löscht.
- Die Daten sind Zufallsbytes, geschrieben in 1-MB-Blöcken. Nie liegt mehr als ein Block im RAM.
- `ENOSPC` wird als erwartetes Ergebnis geloggt. Andere Fehler (zum Beispiel `EROFS` oder `EACCES`, wenn der Pfad nicht auf dem beschreibbaren Volume liegt) werden als `ERROR` geloggt, dann wurde nichts gefüllt.
- Der Schreibvorgang läuft in einem Thread und blockiert den Event-Loop nicht.

## Auslöser

| Weg | Verhalten |
|---|---|
| Automatisch | Der Chaos-Zyklus wählt `DISK_FILL`. |
| Manuell | `POST /chaos/disk` setzt `MANUAL_DISK_FILL` und startet den Schreib-Thread. |

## Konfiguration

| Variable | Default | Wirkung |
|---|---|---|
| `DISK_FILL_SIZE_MB` | `110` | Größe der Datei in MB |
| `DISK_FILL_PATH` | `/tmp` | Zielverzeichnis. Das Chart setzt den Wert aus `volume.mountPath`. |

Im Chart bestimmt `volume.type`, was darunter liegt:

| `volume.type` | Verhalten bei vollem Volume |
|---|---|
| `pvc` | Schreibfehler `ENOSPC`. Die Daten überleben Pod-Neustarts. Default-Größe `100Mi`, also kleiner als die 110 MB der Datei. |
| `emptyDir` | Überschreitet die Datei das `sizeLimit`, evakuiert der Kubelet den Pod (`Evicted`). |

## Reaktion in Kubernetes

- Schreiboperationen schlagen fehl
- Je nach Volume-Typ folgt eine Eviction
- Ein PVC bleibt nach dem Neustart gefüllt, bis jemand aufräumt
- Sichtbar in `kubectl describe pod` (Events) und mit `df -h` im Container

## Zurücksetzen

`POST /chaos/reset` löscht die Datei dieses Pods. Der nächste Chaos-Zyklus räumt ebenfalls auf. Weil der Dateiname den Hostname enthält, findet ein neuer Pod mit anderem Namen die Datei seines Vorgängers nicht. Auf einem PVC bleibt sie dann liegen und muss von Hand gelöscht werden (zum Beispiel per `kubectl exec`).
