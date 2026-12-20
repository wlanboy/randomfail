# CRASH: Harter Prozessabsturz

## Zweck

Der Prozess endet sofort mit `os._exit(1)`, ohne Cleanup, ohne Shutdown-Hooks und ohne SIGTERM-Verzögerung. Das simuliert einen Segfault oder eine unbehandelte Ausnahme.

## Auslöser

| Weg | Verhalten |
|---|---|
| Automatisch | Der Chaos-Zyklus wählt `CRASH`, wartet 30 Sekunden Vorwarnzeit und beendet dann den Prozess. Wird der Chaos-Loop in dieser Zeit per `POST /chaos/pause` pausiert, entfällt der Crash. |
| Manuell | `POST /chaos/crash` beendet den Prozess sofort. Der Aufrufer bekommt keine Antwort. |

Die Startseite hat einen Crash-Button, der auch bei `CHAOS_ENABLED=false` sichtbar bleibt.

## Reaktion in Kubernetes

- Exit Code 1, Status `Error`
- Der Kubelet startet den Container sofort neu
- Bei wiederholten Abstürzen steigt das Backoff, der Pod geht in `CrashLoopBackOff`
- Sichtbar in `kubectl get pods` und `kubectl logs --previous`

## Zurücksetzen

Nicht nötig. Der Neustart setzt den kompletten Zustand zurück. Ein befülltes PVC bleibt allerdings bestehen (siehe [DISK_FILL](disk-fill.md)).
