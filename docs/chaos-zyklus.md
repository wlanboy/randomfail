# Chaos-Zyklus

Der Chaos-Zyklus ist die Endlosschleife `chaos_loop` in [main.py](../main.py). Sie startet mit der Anwendung.

## Ablauf

1. Warten `CHAOS_STARTUP_DELAY` Sekunden (Default 10)
2. Ist der Loop pausiert, eine Sekunde warten und erneut prüfen
3. Hintergrund-Tasks abbrechen und den Zustand zurücksetzen (`reset_state`, läuft in einem Thread, damit Probes nicht blockieren)
4. Zufällig ein Szenario wählen, gleichverteilt aus:
   [OOM_KILL](oom-kill.md), [CPU_BURN](cpu-burn.md), [SLOW_DEATH](slow-death.md), [STABLE](stable.md), [CRASH](crash.md), [DISK_FILL](disk-fill.md), [SLOW_RESPONSE](slow-response.md), [FD_EXHAUSTION](fd-exhaustion.md), [READINESS_FLAP](readiness-flap.md)
5. Szenario starten
6. `CHAOS_INTERVAL` Sekunden warten (Default 300), dann zurück zu Schritt 2

Dasselbe Szenario kann mehrfach hintereinander kommen. [SIGTERM_DELAY](sigterm-delay.md) gehört nicht zum Zyklus, es greift bei jedem SIGTERM.

## Zustand und Reset

`reset_state` macht rückgängig:

- laufende Hintergrund-Tasks (OOM-Füller, Readiness-Flap) abbrechen
- CPU-Burn-Prozesse beenden
- `is_unhealthy` und `is_not_ready` auf `false`
- Speicher-Hoard leeren
- Junk-Datei löschen
- offene File-Descriptors schließen und `RLIMIT_NOFILE` wiederherstellen

Zugriffe auf gemeinsamen Zustand (`request_count`, `memory_hoard`, `fd_hoard`, Task- und Prozesslisten) laufen über `state_lock`, weil synchrone Endpoints im Threadpool laufen.

## Pausieren und Fortsetzen

| Aufruf | Wirkung |
|---|---|
| `POST /chaos/pause` | Keine neuen Zyklen. Das aktive Szenario läuft weiter bis `/chaos/reset`. |
| `POST /chaos/resume` | Zyklen laufen wieder |
| `POST /chaos/reset` | Zustand aufräumen, Szenario wird `MANUAL_RESET` |

`CHAOS_ENABLED=false` startet den Loop pausiert. Er lässt sich dann per `/chaos/resume` einschalten. Pausieren ist sinnvoll, bevor man Szenarien manuell auslöst, sonst überschreibt der nächste Zyklus sie.

## Szenario-Namen in `/status`

Automatisch gewählte Szenarien heißen wie oben. Manuell ausgelöste tragen Präfix `MANUAL_` (`MANUAL_OOM`, `MANUAL_CPU`, `MANUAL_DISK_FILL`, `MANUAL_SLOW`, `MANUAL_FD_EXHAUSTION`). `READINESS_FLAP` behält seinen Namen, nach einem Reset steht `MANUAL_RESET` im Status.
