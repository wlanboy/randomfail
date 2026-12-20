# OOM_KILL: Speichererschöpfung

## Zweck

Der Service belegt immer mehr Arbeitsspeicher, bis das Memory-Limit des Containers erreicht ist und der Kernel den Prozess beendet.

## Auslöser

| Weg | Verhalten |
|---|---|
| Automatisch | Der Chaos-Zyklus wählt `OOM_KILL`. Ein Hintergrund-Task hängt jede Sekunde einen Chunk (`MEMORY_CHUNK_SIZE`, Default 1 MB) an `memory_hoard` an. Es gibt keine Obergrenze. |
| Manuell | `POST /chaos/oom` hängt sofort 100 Chunks (100 MB bei Default) an und setzt das Szenario `MANUAL_OOM`. Mehrfaches Aufrufen addiert den Druck. |

## Konfiguration

| Variable | Default | Wirkung |
|---|---|---|
| `MEMORY_CHUNK_SIZE` | `1000000` | Bytes pro Chunk |

Im Chart steht das Limit in `resources.limits.memory` (Default `256Mi`). Dort greift der OOM-Killer.

## Reaktion in Kubernetes

- Pod-Status `OOMKilled`, Exit Code 137
- Kubelet startet den Container neu
- Bei wiederholten Kills folgt `CrashLoopBackOff`
- Sichtbar in `kubectl describe pod` und in der Metrik `container_oom_events_total`

## Beobachten

```bash
curl -k https://randomfail.gmk.lan/status   # memory_hoard_size_mb wächst
kubectl describe pod <pod> -n randomfail    # Last State: OOMKilled
```

## Zurücksetzen

`POST /chaos/reset` leert `memory_hoard`, bricht den Füll-Task ab und gibt den Speicher frei. Der nächste Chaos-Zyklus macht das ebenfalls.
