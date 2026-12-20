# HTTP-Endpunkte

## Kubernetes-Probes

| Endpunkt | Probe | Antwort |
|---|---|---|
| `GET /healthz` | Startup und Liveness | 200 `{"status": "ok", "scenario": ...}`, bei `is_unhealthy` 500 |
| `GET /readyz` | Readiness | 200 `{"status": "ready"}`, bei `is_unhealthy` oder `is_not_ready` 503 |

Die Probes sind von [SLOW_RESPONSE](slow-response.md) ausgenommen, außer `SLOW_AFFECTS_PROBES=true`.

## Anwendung

| Endpunkt | Beschreibung |
|---|---|
| `GET /` | HTML-Seite mit Uhrzeit und aktivem Szenario. Bei `CHAOS_ENABLED=true` antwortet jede dritte Anfrage mit HTTP 500 (`Chaos Error`). Bei `false` zeigt die Seite nur den Crash-Button. |
| `GET /status` | JSON mit Szenario, Health-Flags, `request_count`, `memory_hoard_size_mb`, `fd_hoard_count` und der aktiven Konfiguration |

Der Zähler für jede dritte Anfrage ist unabhängig vom Szenario und zählt nur Aufrufe von `/`. `CHAOS_ENABLED` im Status zeigt dagegen den umschaltbaren Zustand des Loops (`chaos_enabled`), die 500er auf `/` hängen am Startwert der Variable.

## Chaos-Kontrolle

Alle Endpunkte sind `POST` und ohne Authentifizierung.

| Endpunkt | Szenario | Wirkung |
|---|---|---|
| `/chaos/reset` | keins | Zustand zurücksetzen |
| `/chaos/pause` | keins | Chaos-Loop pausieren |
| `/chaos/resume` | keins | Chaos-Loop fortsetzen |
| `/chaos/oom` | [OOM_KILL](oom-kill.md) | 100 MB Speicherdruck hinzufügen |
| `/chaos/cpu` | [CPU_BURN](cpu-burn.md) | Burn-Prozesse starten |
| `/chaos/crash` | [CRASH](crash.md) | Sofort beenden |
| `/chaos/unhealthy` | [SLOW_DEATH](slow-death.md) | Health-Status umschalten |
| `/chaos/disk` | [DISK_FILL](disk-fill.md) | Volume füllen |
| `/chaos/slow` | [SLOW_RESPONSE](slow-response.md) | Verzögerung aktivieren |
| `/chaos/fd` | [FD_EXHAUSTION](fd-exhaustion.md) | File-Descriptors erschöpfen |
| `/chaos/flap` | [READINESS_FLAP](readiness-flap.md) | Readiness-Flapping starten |

Beispiele:

```bash
curl -k https://randomfail.gmk.lan/status
curl -k -X POST https://randomfail.gmk.lan/chaos/pause
curl -k -X POST https://randomfail.gmk.lan/chaos/oom
curl -k -X POST https://randomfail.gmk.lan/chaos/reset
```

Der Dienst hat keine Zugriffskontrolle. Er gehört nur in Test- und Demo-Umgebungen, nicht an ein öffentliches Ingress.
