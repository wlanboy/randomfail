# READINESS_FLAP: Intermittierende Readiness

## Zweck

Der Pod wechselt im festen Takt zwischen `Ready` und `NotReady`. Das simuliert instabile Datenbankverbindungen, Startup-Races oder kurze Überlast. Die Liveness-Probe bleibt unberührt, der Pod wird nicht neu gestartet.

## Umsetzung

Ein Hintergrund-Task kippt alle `READINESS_FLAP_INTERVAL` Sekunden das Flag `is_not_ready`. `GET /readyz` antwortet im NotReady-Zustand mit HTTP 503, `GET /healthz` bleibt bei 200. Wird der Task abgebrochen, setzt er das Flag zurück auf `false`.

## Auslöser

| Weg | Verhalten |
|---|---|
| Automatisch | Der Chaos-Zyklus wählt `READINESS_FLAP`. |
| Manuell | `POST /chaos/flap` setzt das Szenario `READINESS_FLAP` und startet den Task. Ein laufender Flap-Task wird ersetzt. |

## Konfiguration

| Variable | Default | Wirkung |
|---|---|---|
| `READINESS_FLAP_INTERVAL` | `5` | Sekunden zwischen den Wechseln |

## Reaktion in Kubernetes

- Der Pod verschwindet wiederholt aus den Service-Endpoints und kommt zurück
- Clients erhalten zeitweise HTTP 503
- Alerts wie `KubePodNotReady` und `KubeDeploymentReplicasMismatch` können auslösen
- Ein HPA skaliert instabil
- Sichtbar mit `kubectl get endpoints -w` und in den Events `Readiness probe failed`

Die Readiness-Probe prüft im Chart alle 5 s mit `failureThreshold: 3`. Ein Takt von 5 s kann daher zwischen den Prüfungen untergehen. Für sichtbares Flapping ein Intervall über 15 s wählen oder die Probe schneller takten.

## Zurücksetzen

`POST /chaos/reset` bricht den Task ab und setzt `is_not_ready` zurück.
