# STABLE: Kein Chaos

`STABLE` ist eines der Szenarien, die der Chaos-Zyklus auswürfeln kann. Der Service läuft dann ohne injizierten Fehler. Vor dem Szenario räumt der Zyklus den Zustand des vorigen Szenarios auf, `STABLE` dient also als Ruhephase zwischen zwei Störungen.

Es gibt keinen Endpoint dafür. Den Ruhezustand erreicht man manuell mit `POST /chaos/reset` (Szenario danach `MANUAL_RESET`).

Einzige Ausnahme: Bei `CHAOS_ENABLED=true` antwortet `GET /` auch in dieser Phase bei jeder dritten Anfrage mit HTTP 500. Das hängt nicht am Szenario (siehe [Anwendungs-Endpunkte](api-endpunkte.md)).
