# Health-Probes

Der Service stellt zwei Probe-Endpunkte bereit. Das Chart verdrahtet sie im [Deployment](../randomfail-chart/templates/deployment.yaml).

| Probe | Pfad | Chart-Default |
|---|---|---|
| Startup | `/healthz` | 5 s Verzögerung, alle 5 s, bis zu 12 Fehlversuche (60 s Fenster) |
| Liveness | `/healthz` | 10 s Verzögerung, alle 5 s, Timeout 2 s, 3 Fehlversuche |
| Readiness | `/readyz` | 5 s Verzögerung, alle 5 s, Timeout 2 s, 3 Fehlversuche |

Pfad und Port sind im Template fest, nur das Timing steht unter `probes.*` in [values.yaml](../randomfail-chart/values.yaml).

## Welches Szenario trifft welche Probe

| Szenario | `/healthz` | `/readyz` |
|---|---|---|
| [SLOW_DEATH](slow-death.md) | 500 | 503 |
| [SIGTERM_DELAY](sigterm-delay.md) | 500 | 503 |
| [READINESS_FLAP](readiness-flap.md) | 200 | wechselt zwischen 200 und 503 |
| [SLOW_RESPONSE](slow-response.md) mit `SLOW_AFFECTS_PROBES=true` | verzögert | verzögert |
| [FD_EXHAUSTION](fd-exhaustion.md) | kann fehlschlagen, weil keine Verbindungen mehr angenommen werden | dito |
| alle anderen | 200 | 200 |

## Hinweise

- Liveness-Fehler führen zum Container-Neustart, Readiness-Fehler nur zum Ausschluss aus den Service-Endpoints.
- Die Endpunkte sind synchron implementiert und laufen im Threadpool. [CPU_BURN](cpu-burn.md) nutzt deshalb Prozesse und lässt den Event-Loop frei.
- Die Antwort von `/healthz` enthält das aktuelle Szenario und hilft beim Debuggen mit `kubectl describe pod`.
