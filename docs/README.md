# Dokumentation

Eine Seite pro Aspekt. Der Überblick steht in der [README](../README.md).

## Fehlerszenarien

| Seite | Was getestet wird |
|---|---|
| [OOM_KILL](oom-kill.md) | Memory-Limit, OOMKilled |
| [CPU_BURN](cpu-burn.md) | CPU-Throttling, HPA |
| [SLOW_DEATH](slow-death.md) | Liveness-Probe schlägt fehl |
| [CRASH](crash.md) | Harter Prozessabsturz, CrashLoopBackOff |
| [DISK_FILL](disk-fill.md) | Volume voll, Eviction |
| [SLOW_RESPONSE](slow-response.md) | Latenz, Timeouts |
| [FD_EXHAUSTION](fd-exhaustion.md) | File-Descriptor-Limit |
| [SIGTERM_DELAY](sigterm-delay.md) | Graceful Shutdown, Grace Period |
| [READINESS_FLAP](readiness-flap.md) | Wechselnde Readiness |
| [STABLE](stable.md) | Ruhephase |

## Steuerung und Betrieb

| Seite | Inhalt |
|---|---|
| [Chaos-Zyklus](chaos-zyklus.md) | Automatische Auswahl, Pause, Reset |
| [HTTP-Endpunkte](api-endpunkte.md) | Probes, Anwendung, Chaos-Kontrolle |
| [Konfiguration](konfiguration.md) | Umgebungsvariablen und Chart-Keys |
| [Health-Probes](probes.md) | Probe-Timing und Betroffenheit je Szenario |
| [Lokaler Betrieb](lokaler-betrieb.md) | uv, Tests, Docker, CI |
| [Kubernetes und Helm](kubernetes-helm.md) | Installation und relevante Values |
