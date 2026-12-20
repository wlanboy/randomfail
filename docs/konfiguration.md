# Konfiguration

Alle Parameter kommen aus Umgebungsvariablen. Lokal und in Docker liefert die Datei [.env](../.env) die Defaults. Im Cluster setzt das Chart die Werte aus `chaos.*` in [values.yaml](../randomfail-chart/values.yaml).

| Variable | Default | Chart-Key | Szenario / Bereich |
|---|---|---|---|
| `CHAOS_ENABLED` | `true` | `chaos.enabled` | [Chaos-Zyklus](chaos-zyklus.md): `false` startet den Loop pausiert, `GET /` liefert keine 500er |
| `CHAOS_INTERVAL` | `300` | `chaos.interval` | Sekunden zwischen den Zyklen |
| `CHAOS_STARTUP_DELAY` | `10` | `chaos.startupDelay` | Wartezeit vor dem ersten Zyklus |
| `MEMORY_CHUNK_SIZE` | `1000000` | `chaos.memoryChunkSize` | [OOM_KILL](oom-kill.md) |
| `DISK_FILL_SIZE_MB` | `110` | `chaos.diskFillSizeMB` | [DISK_FILL](disk-fill.md) |
| `DISK_FILL_PATH` | `/tmp` | `volume.mountPath` | [DISK_FILL](disk-fill.md) |
| `CPU_BURN_WORKERS` | `2` | `chaos.cpuBurnWorkers` | [CPU_BURN](cpu-burn.md) |
| `CPU_BURN_DURATION` | `120` | `chaos.cpuBurnDuration` | [CPU_BURN](cpu-burn.md) |
| `SLOW_RESPONSE_DELAY` | `5` | `chaos.slowResponseDelay` | [SLOW_RESPONSE](slow-response.md) |
| `SLOW_AFFECTS_PROBES` | `false` | `chaos.slowAffectsProbes` | [SLOW_RESPONSE](slow-response.md) |
| `SIGTERM_DELAY` | `30` | `chaos.sigtermDelay` | [SIGTERM_DELAY](sigterm-delay.md) |
| `READINESS_FLAP_INTERVAL` | `5` | `chaos.readinessFlapInterval` | [READINESS_FLAP](readiness-flap.md) |
| `FD_EXHAUSTION_LIMIT` | `1024` | `chaos.fdExhaustionLimit` | [FD_EXHAUSTION](fd-exhaustion.md) |

Boolesche Variablen gelten nur bei dem Wert `true` (ohne Beachtung der Groß-/Kleinschreibung) als eingeschaltet. Zahlen werden beim Start als `int` gelesen, ein ungültiger Wert verhindert den Start.

Mit `GET /status` lässt sich die aktive Konfiguration eines laufenden Pods abfragen (Auszug im Block `config`).

Docker: `-e` hat Vorrang vor `--env-file`.

```bash
docker run -p 8080:8080 --env-file .env -e CHAOS_INTERVAL=60 randomfail
```
