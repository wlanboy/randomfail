import asyncio
import datetime
import errno
import multiprocessing
import os
import random
import resource
import signal
import socket
import threading
import time
from contextlib import asynccontextmanager
from multiprocessing.process import BaseProcess
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

# Konfiguration via Environment-Variablen
CHAOS_ENABLED = os.getenv("CHAOS_ENABLED", "true").lower() == "true"  # false: kein automatischer Chaos-Loop
CHAOS_INTERVAL = int(os.getenv("CHAOS_INTERVAL", "300"))  # Sekunden zwischen Chaos-Zyklen
CHAOS_STARTUP_DELAY = int(os.getenv("CHAOS_STARTUP_DELAY", "10"))  # Initialer Puffer
MEMORY_CHUNK_SIZE = int(os.getenv("MEMORY_CHUNK_SIZE", str(10**6)))  # 1MB default
DISK_FILL_SIZE_MB = int(os.getenv("DISK_FILL_SIZE_MB", "110"))
CPU_BURN_WORKERS = int(os.getenv("CPU_BURN_WORKERS", "2"))  # Anzahl CPU-Burn Prozesse (je ein Kern)
CPU_BURN_DURATION = int(os.getenv("CPU_BURN_DURATION", "120"))  # Sekunden (max CHAOS_INTERVAL / 2)
SLOW_RESPONSE_DELAY = int(os.getenv("SLOW_RESPONSE_DELAY", "5"))  # Sekunden künstliche Verzögerung
SIGTERM_DELAY = int(os.getenv("SIGTERM_DELAY", "30"))  # Sekunden bis zum sauberen Shutdown
READINESS_FLAP_INTERVAL = int(os.getenv("READINESS_FLAP_INTERVAL", "5"))  # Sekunden zwischen Readiness-Toggles
SLOW_AFFECTS_PROBES = os.getenv("SLOW_AFFECTS_PROBES", "false").lower() == "true"  # Verzögerung auch für /healthz & /readyz
FD_EXHAUSTION_LIMIT = int(os.getenv("FD_EXHAUSTION_LIMIT", "1024"))  # Soft-Limit für FD_EXHAUSTION, 0 = Limit nicht ändern
DISK_FILL_PATH = os.getenv("DISK_FILL_PATH", "/tmp")  # Verzeichnis für DISK_FILL, im Chart = volume.mountPath

PROBE_PATHS = ("/healthz", "/readyz")
LLMS_TXT = Path(__file__).resolve().parent / "llms.txt"
DISK_WRITE_CHUNK = 1024 * 1024  # Disk-Fill in 1MB-Blöcken, um RAM-Spitzen zu vermeiden

# Hostname im Dateinamen: bei einem RWX-Volume schreibt jeder Pod in seine eigene Datei,
# und ein reset in einem Pod löscht nicht die Dateien der anderen.
DISK_JUNK_PATH = os.path.join(DISK_FILL_PATH, f"chaos_junk-{socket.gethostname()}.bin")

# Thread-safe Lock für gemeinsam genutzten State (request_count, fd_hoard, memory_hoard)
state_lock = threading.Lock()

state = {
    "request_count": 0,
    "is_unhealthy": False,
    "is_not_ready": False,
    "memory_hoard": [],
    "fd_hoard": [],
    "current_scenario": "NONE",
    "chaos_enabled": CHAOS_ENABLED,
}

# Laufende Hintergrund-Tasks je Szenario-Typ. Die Referenz verhindert, dass der GC laufende
# Tasks einsammelt; pro Name läuft höchstens ein Task (ein Neustart bricht den alten ab).
background_tasks: dict[str, asyncio.Task] = {}

# Laufende CPU-Burn-Prozesse. Prozesse statt Threads, weil der GIL Threads auf einen Kern
# beschränkt und dem Event-Loop Rechenzeit entzieht. forkserver statt fork, da der Prozess
# bereits Threads hat (uvicorn-Threadpool).
cpu_procs: list[BaseProcess] = []
mp_context = multiprocessing.get_context("forkserver")

# Ursprüngliches RLIMIT_NOFILE, solange FD_EXHAUSTION das Limit abgesenkt hat
_original_nofile: tuple[int, int] | None = None


def spawn(name: str, coro) -> None:
    """Startet einen Hintergrund-Task und bricht einen laufenden Task gleichen Namens ab."""
    task = asyncio.create_task(coro)
    with state_lock:
        old = background_tasks.get(name)
        background_tasks[name] = task
    if old is not None:
        old.cancel()
    task.add_done_callback(lambda t: _forget_task(name, t))


def _forget_task(name: str, task: asyncio.Task) -> None:
    with state_lock:
        if background_tasks.get(name) is task:
            del background_tasks[name]


def cancel_background_tasks() -> None:
    """Bricht alle Hintergrund-Tasks ab. Threadsafe, da sync-Endpoints im Threadpool laufen."""
    with state_lock:
        tasks = list(background_tasks.values())
        background_tasks.clear()
    for task in tasks:
        loop = task.get_loop()
        if not task.done() and not loop.is_closed():
            loop.call_soon_threadsafe(task.cancel)


def stop_cpu_burn() -> None:
    """Beendet alle laufenden Burn-Prozesse."""
    with state_lock:
        procs = list(cpu_procs)
        cpu_procs.clear()
    for p in procs:
        p.terminate()
    for p in procs:
        p.join(timeout=1)


_sigterm_task: asyncio.Task | None = None


def _on_sigterm() -> None:
    global _sigterm_task
    if _sigterm_task is None:
        _sigterm_task = asyncio.create_task(_sigterm_delay())


async def _sigterm_delay():
    """Verzögerter SIGTERM-Handler – testet terminationGracePeriodSeconds."""
    print(f"[{time.ctime()}] SIGTERM received, waiting {SIGTERM_DELAY}s before exit...")
    state["current_scenario"] = "SIGTERM_DELAY"
    state["is_unhealthy"] = True
    await asyncio.sleep(SIGTERM_DELAY)
    os._exit(0)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan Context Manager für Startup/Shutdown."""
    # Startup
    # Muss über die Event-Loop registriert werden (nicht signal.signal auf Modulebene):
    # uvicorn installiert seinen eigenen SIGTERM-Handler erst beim Server-Start und
    # würde einen zuvor über signal.signal() gesetzten Handler sonst überschreiben.
    # Zudem bleibt der Event-Loop so während der Wartezeit responsive für /healthz & /readyz.
    loop = asyncio.get_running_loop()
    try:
        loop.add_signal_handler(signal.SIGTERM, _on_sigterm)
    except (RuntimeError, NotImplementedError) as e:
        # z.B. in Tests, wo die Event-Loop nicht im Hauptthread läuft
        print(f"Could not register SIGTERM handler: {e}")
    chaos_task = asyncio.create_task(chaos_loop())
    yield
    chaos_task.cancel()
    cancel_background_tasks()
    stop_cpu_burn()

class RevalidatingStaticFiles(StaticFiles):
    """StaticFiles mit Cache-Control: no-cache: der Browser fragt per ETag nach, 304 wenn unverändert."""

    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response

app = FastAPI(lifespan=lifespan)

app.mount("/static", RevalidatingStaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")

@app.middleware("http")
async def slow_response_middleware(request: Request, call_next):
    if state["current_scenario"] in ("SLOW_RESPONSE", "MANUAL_SLOW") and (
        SLOW_AFFECTS_PROBES or request.url.path not in PROBE_PATHS
    ):
        await asyncio.sleep(SLOW_RESPONSE_DELAY)
    return await call_next(request)

# Zuletzt hinzugefügt und damit ganz außen: komprimiert auch die Antworten der Middleware davor.
app.add_middleware(GZipMiddleware, minimum_size=1000)

# --- KUBERNETES PROBES ---

@app.get("/healthz")
def healthz(response: Response):
    if state["is_unhealthy"]:
        response.status_code = 500
        return {"status": "unhealthy", "scenario": state["current_scenario"]}
    return {"status": "ok", "scenario": state["current_scenario"]}

@app.get("/readyz")
def readyz(response: Response):
    if state["is_unhealthy"] or state["is_not_ready"]:
        response.status_code = 503
        return {"status": "not ready"}
    return {"status": "ready"}

# Browser fragen /favicon.ico auch ohne <link rel="icon"> ab, etwa bei direkt geöffneten API-URLs
@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> RedirectResponse:
    return RedirectResponse("/static/favicon.svg", status_code=301)

@app.get("/llms.txt", include_in_schema=False)
def llms_txt() -> PlainTextResponse:
    return PlainTextResponse(LLMS_TXT.read_text(encoding="utf-8"), media_type="text/plain; charset=utf-8")

@app.get("/")
async def index(request: Request):
    with state_lock:
        state["request_count"] += 1
        count = state["request_count"]

    if CHAOS_ENABLED and count % 3 == 0:
        return Response("Chaos Error", status_code=500)

    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "TIME": datetime.datetime.now(tz=datetime.UTC).astimezone().strftime("%H:%M:%S"),
            "SCENARIO": state["current_scenario"],
            "CHAOS_ENABLED": CHAOS_ENABLED,
        },
        headers={"Cache-Control": "no-cache"},
    )

# --- CHAOS LOGIK ---

def fill_disk():
    """Schreibt DISK_FILL_SIZE_MB blockweise, damit nie mehr als ein Block im RAM liegt."""
    try:
        with open(DISK_JUNK_PATH, "wb") as f:
            f.writelines(os.urandom(DISK_WRITE_CHUNK) for _ in range(DISK_FILL_SIZE_MB * 1024 * 1024 // DISK_WRITE_CHUNK))
    except OSError as e:
        if e.errno == errno.ENOSPC:
            print(f"Disk full error as expected: {e}")
        else:
            # z.B. EROFS oder EACCES: DISK_FILL_PATH liegt nicht auf dem beschreibbaren Volume
            print(f"ERROR: Disk fill failed, nothing was filled: {e}")


def cleanup_disk():
    """Entfernt die Chaos-Disk-Datei falls vorhanden."""
    try:
        if os.path.exists(DISK_JUNK_PATH):
            os.remove(DISK_JUNK_PATH)
    except OSError as e:
        print(f"Could not cleanup disk junk: {e}")

def lower_fd_limit():
    """Senkt das Soft-Limit auf FD_EXHAUSTION_LIMIT, damit das Szenario sofort greift.

    containerd setzt nofile oft auf 1.048.576, das Erschöpfen würde sonst sehr lange dauern.
    """
    global _original_nofile
    if FD_EXHAUSTION_LIMIT <= 0:
        return
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    if _original_nofile is None:
        _original_nofile = (soft, hard)
    resource.setrlimit(resource.RLIMIT_NOFILE, (min(FD_EXHAUSTION_LIMIT, soft), hard))


def restore_fd_limit():
    global _original_nofile
    if _original_nofile is None:
        return
    resource.setrlimit(resource.RLIMIT_NOFILE, _original_nofile)
    _original_nofile = None


def exhaust_fds():
    """Öffnet /dev/null so lange, bis das FD-Limit erreicht ist."""
    lower_fd_limit()
    try:
        while True:
            fd = open("/dev/null", "r")  # noqa: SIM115
            with state_lock:
                state["fd_hoard"].append(fd)
    except OSError as e:
        print(f"FD exhaustion reached as expected: {e}")

def cleanup_fds():
    with state_lock:
        fds = state["fd_hoard"]
        state["fd_hoard"] = []
    for f in fds:
        try:
            f.close()
        except OSError:
            pass
    restore_fd_limit()

def reset_state():
    """Bereinigt den Status für das nächste Intervall."""
    cancel_background_tasks()
    stop_cpu_burn()
    state["is_unhealthy"] = False
    state["is_not_ready"] = False
    with state_lock:
        state["memory_hoard"] = []
    cleanup_disk()
    cleanup_fds()

# --- SZENARIEN (genutzt von chaos_loop und den manuellen Endpoints) ---

def start_oom() -> None:
    """Allokiert ohne Obergrenze 1 Chunk/s, bis der OOM-Killer eingreift oder reset erfolgt."""
    async def fill_memory():
        while True:
            with state_lock:
                state["memory_hoard"].append(" " * MEMORY_CHUNK_SIZE)
            await asyncio.sleep(1)
    spawn("oom", fill_memory())


def _burn_cpu(duration: int) -> None:
    """Läuft im Kindprozess; muss auf Modulebene liegen, damit forkserver es importieren kann."""
    end = time.monotonic() + duration
    while time.monotonic() < end:
        pass


def start_cpu_burn() -> None:
    """Startet CPU_BURN_WORKERS Burn-Prozesse; bereits laufende werden vorher gestoppt."""
    stop_cpu_burn()
    procs = [mp_context.Process(target=_burn_cpu, args=(CPU_BURN_DURATION,), daemon=True) for _ in range(CPU_BURN_WORKERS)]
    for p in procs:
        p.start()
    with state_lock:
        cpu_procs.extend(procs)


def start_readiness_flap() -> None:
    async def flap_readiness():
        try:
            while True:
                state["is_not_ready"] = not state["is_not_ready"]
                await asyncio.sleep(READINESS_FLAP_INTERVAL)
        finally:
            state["is_not_ready"] = False
    spawn("flap", flap_readiness())

async def chaos_loop():
    """Die Endlosschleife, die periodisch Chaos verursacht."""
    await asyncio.sleep(CHAOS_STARTUP_DELAY)

    while True:
        if not state["chaos_enabled"]:
            await asyncio.sleep(1)
            continue

        # Tasks zuerst im Loop abbrechen, damit kein OOM-Task mehr nachschiebt, während der
        # Thread aufräumt. Der Rest (join() der Burn-Prozesse, Disk, FDs) blockiert und läuft
        # im Thread, sonst hängen währenddessen alle Requests inklusive Probes.
        cancel_background_tasks()
        await asyncio.to_thread(reset_state)
        scenarios = ["OOM_KILL", "CPU_BURN", "SLOW_DEATH", "STABLE", "CRASH", "DISK_FILL", "SLOW_RESPONSE", "FD_EXHAUSTION", "READINESS_FLAP"]
        state["current_scenario"] = random.choice(scenarios)

        print(f"[{time.ctime()}] --- NEW CHAOS CYCLE: {state['current_scenario']} ---")

        if state["current_scenario"] == "OOM_KILL":
            start_oom()

        elif state["current_scenario"] == "CPU_BURN":
            await asyncio.to_thread(start_cpu_burn)

        elif state["current_scenario"] == "SLOW_DEATH":
            state["is_unhealthy"] = True

        elif state["current_scenario"] == "CRASH":
            await asyncio.sleep(30)
            if state["chaos_enabled"]:  # Pause während der Vorwarnzeit verhindert den Crash
                os._exit(1)

        elif state["current_scenario"] == "DISK_FILL":
            await asyncio.to_thread(fill_disk)

        elif state["current_scenario"] == "SLOW_RESPONSE":
            pass  # Middleware wertet current_scenario aus

        elif state["current_scenario"] == "FD_EXHAUSTION":
            threading.Thread(target=exhaust_fds, daemon=True).start()

        elif state["current_scenario"] == "READINESS_FLAP":
            start_readiness_flap()

        await asyncio.sleep(CHAOS_INTERVAL)

@app.get("/status")
def get_status():
    """Gibt den kompletten aktuellen Status zurück."""
    with state_lock:
        request_count = state["request_count"]
        memory_hoard_len = len(state["memory_hoard"])
        fd_hoard_count = len(state["fd_hoard"])
    return {
        "current_scenario": state["current_scenario"],
        "chaos_enabled": state["chaos_enabled"],
        "is_unhealthy": state["is_unhealthy"],
        "is_not_ready": state["is_not_ready"],
        "request_count": request_count,
        "memory_hoard_size_mb": memory_hoard_len * MEMORY_CHUNK_SIZE / (1024 * 1024),
        "fd_hoard_count": fd_hoard_count,
        "config": {
            "chaos_interval": CHAOS_INTERVAL,
            "cpu_burn_workers": CPU_BURN_WORKERS,
            "cpu_burn_duration": CPU_BURN_DURATION,
            "memory_chunk_size": MEMORY_CHUNK_SIZE,
            "disk_fill_size_mb": DISK_FILL_SIZE_MB,
            "disk_fill_path": DISK_JUNK_PATH,
            "fd_exhaustion_limit": FD_EXHAUSTION_LIMIT,
        }
    }


@app.post("/chaos/reset")
def manual_reset():
    """Setzt den Chaos-Status manuell zurück."""
    reset_state()
    state["current_scenario"] = "MANUAL_RESET"
    return {"message": "Chaos state reset", "state": state["current_scenario"]}


@app.post("/chaos/pause")
def chaos_pause():
    """Stoppt neue automatische Zyklen; das aktive Szenario läuft weiter bis /chaos/reset."""
    state["chaos_enabled"] = False
    return {"chaos_enabled": False}


@app.post("/chaos/resume")
def chaos_resume():
    state["chaos_enabled"] = True
    return {"chaos_enabled": True}


@app.post("/chaos/cpu")
def manual_cpu():
    state["current_scenario"] = "MANUAL_CPU"
    start_cpu_burn()
    return {"message": f"Manual CPU spike started ({CPU_BURN_WORKERS} processes)"}

@app.post("/chaos/oom")
async def manual_oom():
    state["current_scenario"] = "MANUAL_OOM"
    # Fügt 100 Chunks (100MB) auf einmal hinzu für schnelleren OOM-Effekt
    with state_lock:
        state["memory_hoard"].extend(" " * MEMORY_CHUNK_SIZE for _ in range(100))
    return {"message": "Manual OOM pressure added (100MB)"}

@app.post("/chaos/crash")
def crash():
    """Harter Crash ohne Cleanup (Simuliert Segfault)."""
    os._exit(1)

@app.post("/chaos/unhealthy")
def toggle_health():
    state["is_unhealthy"] = not state["is_unhealthy"]
    return {"is_unhealthy": state["is_unhealthy"]}

@app.post("/chaos/disk")
async def manual_disk():
    state["current_scenario"] = "MANUAL_DISK_FILL"
    threading.Thread(target=fill_disk, daemon=True).start()
    return {"message": "Disk fill started"}

@app.post("/chaos/slow")
async def manual_slow():
    state["current_scenario"] = "MANUAL_SLOW"
    return {"message": f"Slow response mode active ({SLOW_RESPONSE_DELAY}s delay per request)"}

@app.post("/chaos/fd")
async def manual_fd():
    state["current_scenario"] = "MANUAL_FD_EXHAUSTION"
    threading.Thread(target=exhaust_fds, daemon=True).start()
    return {"message": "FD exhaustion started"}

@app.post("/chaos/flap")
async def manual_flap():
    state["current_scenario"] = "READINESS_FLAP"
    start_readiness_flap()
    return {"message": f"Readiness flapping started (interval: {READINESS_FLAP_INTERVAL}s)"}
