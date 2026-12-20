# SLOW_RESPONSE: Antwort-Verzögerung

## Zweck

Jeder HTTP-Request wird künstlich verzögert. Der Pod bleibt am Leben, liefert aber langsame Antworten. So testet man Client-Timeouts, Ingress- und Mesh-Timeouts sowie Probe-Timeouts.

## Umsetzung

Eine HTTP-Middleware prüft bei jedem Request das aktuelle Szenario. Ist es `SLOW_RESPONSE` oder `MANUAL_SLOW`, wartet sie `SLOW_RESPONSE_DELAY` Sekunden, bevor sie den Request weitergibt.

Die Pfade `/healthz` und `/readyz` sind ausgenommen, solange `SLOW_AFFECTS_PROBES` nicht `true` ist.

## Auslöser

| Weg | Verhalten |
|---|---|
| Automatisch | Der Chaos-Zyklus wählt `SLOW_RESPONSE`. |
| Manuell | `POST /chaos/slow` setzt `MANUAL_SLOW`. Der Aufruf selbst wird bereits verzögert. |

## Konfiguration

| Variable | Default | Wirkung |
|---|---|---|
| `SLOW_RESPONSE_DELAY` | `5` | Verzögerung pro Request in Sekunden |
| `SLOW_AFFECTS_PROBES` | `false` | `true`: auch `/healthz` und `/readyz` werden verzögert |

## Reaktion in Kubernetes

- Standard: Probes bleiben grün, Clients sehen hohe Latenz oder eigene Timeouts
- Mit `SLOW_AFFECTS_PROBES=true` und einer Verzögerung über `timeoutSeconds` (Chart-Default 2 s) schlagen die Probes fehl. Die Liveness-Probe führt dann nach `failureThreshold` zum Neustart, die Readiness-Probe zum Ausschluss aus den Endpoints.
- Sichtbar in `kubectl describe pod`: `Liveness probe failed: context deadline exceeded`

## Zurücksetzen

`POST /chaos/reset` setzt das Szenario auf `MANUAL_RESET`, die Middleware verzögert dann nicht mehr.
