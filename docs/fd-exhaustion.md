# FD_EXHAUSTION: File-Descriptor-Erschöpfung

## Zweck

Der Service öffnet Datei-Handles, ohne sie zu schließen, bis das Limit erreicht ist. Das simuliert FD-Leaks wie nicht geschlossene Datenbankverbindungen oder Sockets.

## Umsetzung

- Ein Thread öffnet `/dev/null` in einer Schleife und legt die Handles in `fd_hoard` ab, bis `OSError` auftritt (`too many open files`).
- Vorher senkt der Service das Soft-Limit `RLIMIT_NOFILE` auf `FD_EXHAUSTION_LIMIT`. Containerd setzt `nofile` oft auf 1.048.576, das Szenario würde sonst sehr lange dauern. Das Hard-Limit bleibt unverändert, und das Soft-Limit wird nie angehoben (`min(FD_EXHAUSTION_LIMIT, soft)`).
- Beim Reset schließt der Service alle Handles und stellt das ursprüngliche Limit wieder her.

## Auslöser

| Weg | Verhalten |
|---|---|
| Automatisch | Der Chaos-Zyklus wählt `FD_EXHAUSTION`. |
| Manuell | `POST /chaos/fd` setzt `MANUAL_FD_EXHAUSTION` und startet den Thread. |

## Konfiguration

| Variable | Default | Wirkung |
|---|---|---|
| `FD_EXHAUSTION_LIMIT` | `1024` | Soft-Limit für offene FDs. `0` ändert das Limit nicht. |

## Reaktion in Kubernetes

- Neue Verbindungen und Dateioperationen schlagen mit `too many open files` fehl
- Der Pod antwortet nicht mehr zuverlässig, die Liveness-Probe schlägt fehl, der Container wird neu gestartet
- Sichtbar mit `kubectl exec` und `ls /proc/<pid>/fd | wc -l`, außerdem über `fd_hoard_count` in `GET /status`

## Zurücksetzen

`POST /chaos/reset` schließt die Handles und stellt `RLIMIT_NOFILE` wieder her.
