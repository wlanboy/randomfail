# CPU_BURN: CPU-Erschöpfung

## Zweck

Mehrere Prozesse laufen in einer Endlosschleife und sättigen die zugewiesenen CPU-Kerne. So lassen sich CPU-Throttling und HPA-Reaktionen beobachten.

## Umsetzung

- Die Last läuft in `CPU_BURN_WORKERS` Kindprozessen, nicht in Threads. Der GIL würde Threads auf einen Kern beschränken und dem Event-Loop Rechenzeit nehmen. Mit Prozessen bleiben die Probes erreichbar.
- Die Prozesse starten über den Kontext `forkserver`, weil der Hauptprozess bereits Threads hat (uvicorn-Threadpool). Die Funktion `_burn_cpu` liegt deshalb auf Modulebene.
- Jeder Prozess endet nach `CPU_BURN_DURATION` Sekunden von selbst. Er ist als Daemon gestartet.
- Ein neuer Start stoppt zuerst laufende Burn-Prozesse (`stop_cpu_burn`).

## Auslöser

| Weg | Verhalten |
|---|---|
| Automatisch | Der Chaos-Zyklus wählt `CPU_BURN`. |
| Manuell | `POST /chaos/cpu` setzt `MANUAL_CPU` und startet die Prozesse. |

## Konfiguration

| Variable | Default | Wirkung |
|---|---|---|
| `CPU_BURN_WORKERS` | `2` | Anzahl Prozesse, je ein Kern |
| `CPU_BURN_DURATION` | `120` | Dauer in Sekunden, empfohlen höchstens `CHAOS_INTERVAL / 2` |

## Reaktion in Kubernetes

- Der Container wird auf das CPU-Limit gedrosselt (Chart-Default `200m`)
- Sichtbar in `container_cpu_cfs_throttled_seconds_total`
- Ein HPA kann weitere Replikas starten
- Probes bleiben erreichbar. Probe-Timeouts testet man mit [SLOW_RESPONSE](slow-response.md) und `SLOW_AFFECTS_PROBES=true`.

## Zurücksetzen

`POST /chaos/reset` beendet alle Burn-Prozesse (`terminate`, danach `join` mit 1 s Timeout).
