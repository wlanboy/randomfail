# SLOW_DEATH: Liveness-Probe-Fehler

## Zweck

Der Service meldet sich selbst als `unhealthy`. Damit lässt sich testen, wie Kubernetes auf eine fehlschlagende Liveness-Probe reagiert.

## Umsetzung

Das Flag `is_unhealthy` wird gesetzt.

- `GET /healthz` antwortet mit HTTP 500 und `{"status": "unhealthy", ...}`
- `GET /readyz` antwortet ebenfalls mit HTTP 503, weil `is_unhealthy` die Readiness mit einschließt

## Auslöser

| Weg | Verhalten |
|---|---|
| Automatisch | Der Chaos-Zyklus wählt `SLOW_DEATH`. |
| Manuell | `POST /chaos/unhealthy` schaltet das Flag um (Toggle). Der Aufruf ändert `current_scenario` nicht. Ein zweiter Aufruf macht den Service wieder gesund. |

## Reaktion in Kubernetes

- Die Liveness-Probe schlägt nach `failureThreshold` Versuchen fehl (Chart-Default: 3 × 5 s)
- Der Kubelet startet den Container neu, nicht den Pod
- Bis dahin bleibt der Pod `Running`, bekommt aber keinen Traffic mehr, weil die Readiness-Probe ebenfalls fehlschlägt
- Sichtbar in `kubectl describe pod` unter Events: `Liveness probe failed`

## Zurücksetzen

`POST /chaos/reset` setzt `is_unhealthy` zurück, sofern der Container noch nicht neu gestartet wurde.
