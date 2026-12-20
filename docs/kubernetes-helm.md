# Deployment in Kubernetes (Helm)

Die ausführliche Chart-Dokumentation mit allen Values steht in [randomfail-chart.md](../randomfail-chart/randomfail-chart.md). Diese Seite fasst zusammen, was für die Szenarien wichtig ist.

## Installation

```bash
helm upgrade --install randomfail ./randomfail-chart -n randomfail --create-namespace
```

Ingress-Varianten über Override-Dateien:

```bash
helm upgrade --install randomfail ./randomfail-chart -n randomfail --create-namespace -f randomfail-chart/values-istio.yaml
helm upgrade --install randomfail ./randomfail-chart -n randomfail --create-namespace -f randomfail-chart/values-traefik.yaml
```

Bei Istio muss der Namespace das Label `istio-injection=enabled` tragen.

## Ressourcen

- `Deployment` mit Startup-, Liveness- und Readiness-Probe ([Probes](probes.md))
- `PersistentVolumeClaim` oder `emptyDir` für [DISK_FILL](disk-fill.md)
- `Service` (ClusterIP)
- Je nach `ingress.controller`: Istio `Gateway` und `VirtualService` oder Traefik `IngressRoute`
- Optional cert-manager `Certificate`
- Optional `PodDisruptionBudget` (nur bei mehr als einem Replica)

## Werte, die Szenarien beeinflussen

| Value | Default | Szenario |
|---|---|---|
| `resources.limits.memory` | `256Mi` | [OOM_KILL](oom-kill.md): hier greift der OOM-Killer |
| `resources.limits.cpu` | `200m` | [CPU_BURN](cpu-burn.md): hier entsteht Throttling |
| `volume.type`, `pvc.size`, `volume.emptyDir.sizeLimit` | `pvc`, `100Mi`, `100Mi` | [DISK_FILL](disk-fill.md) |
| `terminationGracePeriodSeconds`, `terminationGraceBuffer` | leer, `10` | [SIGTERM_DELAY](sigterm-delay.md): abgeleitet aus `sigtermDelay` plus Puffer |
| `probes.*` | siehe [Probes](probes.md) | [SLOW_RESPONSE](slow-response.md), [READINESS_FLAP](readiness-flap.md), [SLOW_DEATH](slow-death.md) |
| `chaos.*` | siehe [Konfiguration](konfiguration.md) | alle |

## Replicas und Volume

- `ReadWriteOnce`-PVC: nur `replicaCount: 1`, das Deployment nutzt `strategy: Recreate`. Das Rendering bricht bei mehreren Replicas mit einer Fehlermeldung ab.
- `ReadWriteMany`-PVC oder `emptyDir`: mehrere Replicas sind möglich. Jeder Pod schreibt eine eigene Junk-Datei.

## Sicherheitskontext

Der Container läuft als Nutzer 1000 ohne Root, mit read-only Root-Dateisystem und ohne Capabilities. Beschreibbar ist nur `volume.mountPath`. Deshalb muss `DISK_FILL_PATH` auf dem Volume liegen, das Chart setzt es automatisch.

## Szenarien auslösen

Siehe [HTTP-Endpunkte](api-endpunkte.md). Für manuelle Tests zuerst `POST /chaos/pause` aufrufen, damit der [Chaos-Zyklus](chaos-zyklus.md) das Szenario nicht überschreibt.
