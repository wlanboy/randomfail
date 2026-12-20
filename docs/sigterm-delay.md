# SIGTERM_DELAY: Verzögerter Graceful Shutdown

## Zweck

Der Service beendet sich nach SIGTERM erst nach einer Wartezeit. Damit lässt sich prüfen, ob `terminationGracePeriodSeconds` ausreicht. Das Szenario hat keinen Endpoint und läuft nicht im Chaos-Zyklus. Es greift bei jedem SIGTERM, also bei `kubectl delete pod`, Rolling Update und Scale-Down.

## Umsetzung

- Der Handler wird in der Lifespan-Funktion über den Event-Loop registriert (`loop.add_signal_handler`). Ein `signal.signal` auf Modulebene würde uvicorn beim Start überschreiben. Zudem bleibt der Event-Loop während der Wartezeit ansprechbar.
- Beim ersten SIGTERM setzt der Service das Szenario `SIGTERM_DELAY` und `is_unhealthy`. Die Probes melden dadurch sofort `unhealthy` bzw. `not ready`, der Pod bekommt keinen neuen Traffic.
- Nach `SIGTERM_DELAY` Sekunden endet der Prozess mit `os._exit(0)`. Weitere SIGTERM-Signale werden ignoriert.

## Konfiguration

| Variable | Default | Wirkung |
|---|---|---|
| `SIGTERM_DELAY` | `30` | Wartezeit in Sekunden |

Im Chart gilt `terminationGracePeriodSeconds = chaos.sigtermDelay + terminationGraceBuffer` (Default 30 + 10 = 40 s). Ein expliziter Wert kleiner als `sigtermDelay` erzwingt den SIGKILL-Pfad.

## Reaktion in Kubernetes

- Der Pod steht bis zum Exit im Status `Terminating`
- Läuft die Grace Period vorher ab, folgt SIGKILL mit Exit Code 137
- Sichtbar in `kubectl describe pod` und `kubectl get pods -w`
