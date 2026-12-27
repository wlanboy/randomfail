import asyncio
import errno
import os
import resource
import socket
import subprocess
import sys
import time

import pytest
from fastapi.testclient import TestClient

# Patch environment variables before importing main
os.environ["CHAOS_INTERVAL"] = "300"
os.environ["CHAOS_STARTUP_DELAY"] = "10"
os.environ["MEMORY_CHUNK_SIZE"] = "1000"  # Smaller for tests
os.environ["DISK_FILL_SIZE_MB"] = "1"  # Smaller for tests
os.environ["CPU_BURN_WORKERS"] = "1"
os.environ["CPU_BURN_DURATION"] = "1"

import main
from main import (
    DISK_JUNK_PATH,
    app,
    background_tasks,
    cleanup_disk,
    cleanup_fds,
    exhaust_fds,
    fill_disk,
    reset_state,
    state,
)


@pytest.fixture
def client():
    """Create a test client and reset state before each test."""
    reset_state()
    state["current_scenario"] = "TEST"
    state["request_count"] = 0
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def clean_disk():
    """Ensure disk junk file is cleaned up after tests."""
    yield
    if os.path.exists(DISK_JUNK_PATH):
        os.remove(DISK_JUNK_PATH)


class TestHealthEndpoints:
    """Tests for Kubernetes probe endpoints."""

    def test_healthz_healthy(self, client):
        """GET /healthz returns 200 when healthy."""
        state["is_unhealthy"] = False
        state["current_scenario"] = "STABLE"
        response = client.get("/healthz")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["scenario"] == "STABLE"

    def test_healthz_unhealthy(self, client):
        """GET /healthz returns 500 when unhealthy."""
        state["is_unhealthy"] = True
        response = client.get("/healthz")
        assert response.status_code == 500
        data = response.json()
        assert data["status"] == "unhealthy"

    def test_readyz_ready(self, client):
        """GET /readyz returns 200 when ready."""
        state["is_unhealthy"] = False
        response = client.get("/readyz")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ready"

    def test_readyz_not_ready(self, client):
        """GET /readyz returns 503 when unhealthy."""
        state["is_unhealthy"] = True
        response = client.get("/readyz")
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "not ready"


class TestIndexEndpoint:
    """Tests for the main index endpoint."""

    def test_index_returns_html(self, client):
        """GET / returns HTML template."""
        state["request_count"] = 0  # Next will be 1, not divisible by 3
        response = client.get("/")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert "FastAPI Fastfail" in response.text

    def test_index_chaos_error_every_third_request(self, client):
        """GET / returns 500 on every 3rd request."""
        state["request_count"] = 2  # Next will be 3, divisible by 3
        response = client.get("/")
        assert response.status_code == 500
        assert response.text == "Chaos Error"

    def test_index_chaos_error_repeats_pattern(self, client):
        """GET / returns 500 on every multiple of 3, not just the first."""
        for multiple in [6, 9, 12]:
            state["request_count"] = multiple - 1
            response = client.get("/")
            assert response.status_code == 500, f"Expected 500 at count={multiple}"

    def test_index_no_chaos_error_when_disabled(self, client, monkeypatch):
        """GET / never returns 500 when CHAOS_ENABLED=false."""
        monkeypatch.setattr(main, "CHAOS_ENABLED", False)
        for multiple in [3, 6, 9]:
            state["request_count"] = multiple - 1
            response = client.get("/")
            assert response.status_code == 200, f"Unexpected error at count={multiple}"

    def test_index_shows_all_chaos_buttons_when_enabled(self, client, monkeypatch):
        """All chaos buttons are rendered when CHAOS_ENABLED=true."""
        monkeypatch.setattr(main, "CHAOS_ENABLED", True)
        state["request_count"] = 0
        response = client.get("/")
        for action in ("/chaos/cpu", "/chaos/oom", "/chaos/disk", "/chaos/unhealthy", "/chaos/reset", "/chaos/crash"):
            assert f'action="{action}"' in response.text

    def test_index_shows_only_crash_button_when_disabled(self, client, monkeypatch):
        """Only the crash button is rendered when CHAOS_ENABLED=false."""
        monkeypatch.setattr(main, "CHAOS_ENABLED", False)
        state["request_count"] = 0
        response = client.get("/")
        for action in ("/chaos/cpu", "/chaos/oom", "/chaos/disk", "/chaos/unhealthy", "/chaos/reset"):
            assert f'action="{action}"' not in response.text
        assert 'action="/chaos/crash"' in response.text

    def test_index_links_stylesheet(self, client):
        """GET / references the stylesheet, which is served from /static."""
        state["request_count"] = 0
        response = client.get("/")
        assert "/static/style.css" in response.text
        css = client.get("/static/style.css")
        assert css.status_code == 200
        assert "text/css" in css.headers["content-type"]

    def test_static_files_are_revalidated_and_gzipped(self, client):
        """Static files and the page carry no-cache; large enough files are gzipped."""
        state["request_count"] = 0
        assert client.get("/").headers["cache-control"] == "no-cache"
        css = client.get("/static/style.css", headers={"Accept-Encoding": "gzip"})
        assert css.status_code == 200
        assert css.headers["cache-control"] == "no-cache"
        assert css.headers["content-encoding"] == "gzip"

    def test_favicon_redirects_to_svg(self, client):
        """GET /favicon.ico redirects to the SVG icon linked from the page."""
        state["request_count"] = 0
        assert "/static/favicon.svg" in client.get("/").text
        res = client.get("/favicon.ico", follow_redirects=False)
        assert res.status_code == 301
        assert res.headers["location"] == "/static/favicon.svg"
        icon = client.get("/favicon.ico")
        assert icon.status_code == 200
        assert icon.headers["content-type"] == "image/svg+xml"

    def test_llms_txt(self, client):
        """GET /llms.txt serves the service description as plain text."""
        response = client.get("/llms.txt")
        assert response.status_code == 200
        assert response.headers["content-type"] == "text/plain; charset=utf-8"
        assert response.text.startswith("# randomfail\n")
        assert "/chaos/reset" in response.text

    def test_index_increments_request_count(self, client):
        """GET / increments request counter."""
        state["request_count"] = 0
        client.get("/")
        assert state["request_count"] == 1
        client.get("/")
        assert state["request_count"] == 2


class TestStatusEndpoint:
    """Tests for the status endpoint."""

    def test_status_returns_full_state(self, client):
        """GET /status returns complete state and config."""
        state["current_scenario"] = "TEST_SCENARIO"
        state["is_unhealthy"] = True
        state["request_count"] = 42

        response = client.get("/status")
        assert response.status_code == 200
        data = response.json()

        assert data["current_scenario"] == "TEST_SCENARIO"
        assert data["is_unhealthy"] is True
        assert data["request_count"] == 42
        assert "memory_hoard_size_mb" in data
        assert "config" in data
        config = data["config"]
        assert "chaos_interval" in config
        assert "cpu_burn_workers" in config
        assert "fd_exhaustion_limit" in config
        assert "cpu_burn_duration" in config
        assert "memory_chunk_size" in config
        assert "disk_fill_size_mb" in config


class TestChaosEndpoints:
    """Tests for chaos trigger endpoints."""

    def test_chaos_reset(self, client, clean_disk):
        """POST /chaos/reset resets the chaos state."""
        state["is_unhealthy"] = True
        state["memory_hoard"] = ["chunk1", "chunk2"]
        state["current_scenario"] = "OOM_KILL"

        response = client.post("/chaos/reset")
        assert response.status_code == 200
        data = response.json()

        assert data["message"] == "Chaos state reset"
        assert state["is_unhealthy"] is False
        assert state["memory_hoard"] == []
        assert state["current_scenario"] == "MANUAL_RESET"

    def test_chaos_cpu(self, client):
        """POST /chaos/cpu starts CPU burn threads."""
        response = client.post("/chaos/cpu")
        assert response.status_code == 200
        data = response.json()

        assert "Manual CPU spike started" in data["message"]
        assert state["current_scenario"] == "MANUAL_CPU"

    def test_chaos_cpu_uses_processes(self, client):
        """POST /chaos/cpu starts CPU_BURN_WORKERS separate processes."""
        client.post("/chaos/cpu")
        assert len(main.cpu_procs) == main.CPU_BURN_WORKERS
        assert all(p.is_alive() and p.pid != os.getpid() for p in main.cpu_procs)

    def test_chaos_cpu_repeated_stops_previous_burn(self, client):
        """Repeated POST /chaos/cpu terminates the previous burn processes."""
        client.post("/chaos/cpu")
        first = list(main.cpu_procs)
        client.post("/chaos/cpu")
        assert not any(p.is_alive() for p in first)
        assert len(main.cpu_procs) == main.CPU_BURN_WORKERS

    def test_chaos_reset_stops_cpu_burn(self, client):
        """POST /chaos/reset terminates running burn processes."""
        client.post("/chaos/cpu")
        procs = list(main.cpu_procs)
        client.post("/chaos/reset")
        assert not any(p.is_alive() for p in procs)
        assert main.cpu_procs == []

    def test_chaos_pause_and_resume(self, client):
        """POST /chaos/pause and /chaos/resume toggle the chaos loop."""
        assert client.post("/chaos/pause").json() == {"chaos_enabled": False}
        assert client.get("/status").json()["chaos_enabled"] is False
        assert client.post("/chaos/resume").json() == {"chaos_enabled": True}
        assert state["chaos_enabled"] is True

    def test_chaos_flap_runs_single_task(self, client):
        """Repeated POST /chaos/flap keeps exactly one flap task."""
        client.post("/chaos/flap")
        first = background_tasks["flap"]
        client.post("/chaos/flap")
        second = background_tasks["flap"]
        assert first is not second
        assert first.cancelled() or first.cancelling()

    def test_chaos_reset_cancels_background_tasks(self, client):
        """POST /chaos/reset cancels flap task and restores readiness."""
        client.post("/chaos/flap")
        assert "flap" in background_tasks
        client.post("/chaos/reset")
        assert background_tasks == {}
        assert client.get("/readyz").status_code == 200

    def test_chaos_oom(self, client):
        """POST /chaos/oom adds memory pressure."""
        initial_len = len(state["memory_hoard"])
        response = client.post("/chaos/oom")
        assert response.status_code == 200
        data = response.json()

        assert "Manual OOM pressure added" in data["message"]
        assert state["current_scenario"] == "MANUAL_OOM"
        assert len(state["memory_hoard"]) == initial_len + 100

    def test_chaos_disk(self, client, clean_disk):
        """POST /chaos/disk starts disk fill."""
        response = client.post("/chaos/disk")
        assert response.status_code == 200
        data = response.json()

        assert data["message"] == "Disk fill started"
        assert state["current_scenario"] == "MANUAL_DISK_FILL"
        time.sleep(0.1)
        assert os.path.exists(DISK_JUNK_PATH)

    def test_chaos_unhealthy_toggle(self, client):
        """POST /chaos/unhealthy toggles health state."""
        state["is_unhealthy"] = False

        response = client.post("/chaos/unhealthy")
        assert response.status_code == 200
        assert response.json()["is_unhealthy"] is True
        assert state["is_unhealthy"] is True

        response = client.post("/chaos/unhealthy")
        assert response.status_code == 200
        assert response.json()["is_unhealthy"] is False
        assert state["is_unhealthy"] is False


class TestHelperFunctions:
    """Tests for helper functions."""

    def test_reset_state_clears_all(self, clean_disk):
        """reset_state() clears unhealthy flag and memory."""
        state["is_unhealthy"] = True
        state["memory_hoard"] = ["chunk1", "chunk2", "chunk3"]

        reset_state()

        assert state["is_unhealthy"] is False
        assert state["memory_hoard"] == []

    def test_fill_disk_creates_file(self, clean_disk):
        """fill_disk() creates junk file."""
        fill_disk()
        assert os.path.exists(DISK_JUNK_PATH)
        # Check size (should be ~1MB based on test env var)
        size = os.path.getsize(DISK_JUNK_PATH)
        assert size > 0

    def test_disk_junk_path_contains_hostname(self):
        """Jeder Pod schreibt in eine eigene Datei unter DISK_FILL_PATH."""
        assert DISK_JUNK_PATH == os.path.join(main.DISK_FILL_PATH, f"chaos_junk-{socket.gethostname()}.bin")

    def test_fill_disk_logs_enospc_as_expected(self, monkeypatch, capsys):
        """ENOSPC ist das erwartete Ende des Szenarios."""
        def full_disk(*args, **kwargs):
            raise OSError(errno.ENOSPC, "No space left on device")
        monkeypatch.setattr(main, "open", full_disk, raising=False)
        fill_disk()
        out = capsys.readouterr().out
        assert "Disk full error as expected" in out
        assert "ERROR" not in out

    def test_fill_disk_logs_other_errors_as_error(self, tmp_path, monkeypatch, capsys):
        """Andere Fehler (z.B. read-only Root-FS) dürfen nicht als Erfolg geloggt werden."""
        monkeypatch.setattr(main, "DISK_JUNK_PATH", str(tmp_path / "missing" / "junk.bin"))
        fill_disk()
        out = capsys.readouterr().out
        assert "ERROR: Disk fill failed" in out
        assert "as expected" not in out

    def test_cleanup_disk_removes_file(self, clean_disk):
        """cleanup_disk() removes junk file if exists."""
        # Create the file first
        fill_disk()
        assert os.path.exists(DISK_JUNK_PATH)

        # Clean it up
        cleanup_disk()
        assert not os.path.exists(DISK_JUNK_PATH)

    def test_exhaust_fds_lowers_and_restores_limit(self, monkeypatch):
        """exhaust_fds() hits the lowered soft limit quickly; cleanup_fds() restores it."""
        original = resource.getrlimit(resource.RLIMIT_NOFILE)
        limit = len(os.listdir("/proc/self/fd")) + 20
        monkeypatch.setattr(main, "FD_EXHAUSTION_LIMIT", limit)

        try:
            exhaust_fds()
            assert resource.getrlimit(resource.RLIMIT_NOFILE)[0] == limit
            # Anzahl hängt davon ab, wie viele FDs zwischendurch frei wurden (GC, vorige Tests),
            # daher nur gegen das Limit prüfen: jede FD-Nummer liegt unter dem Soft-Limit.
            assert 0 < len(state["fd_hoard"]) <= limit
            assert max(f.fileno() for f in state["fd_hoard"]) < limit
        finally:
            cleanup_fds()
        assert resource.getrlimit(resource.RLIMIT_NOFILE) == original
        assert state["fd_hoard"] == []

    def test_cleanup_disk_handles_missing_file(self):
        """cleanup_disk() handles non-existent file gracefully."""
        if os.path.exists(DISK_JUNK_PATH):
            os.remove(DISK_JUNK_PATH)

        # Should not raise
        cleanup_disk()


class TestCrashEndpoint:
    """Tests for the crash endpoint (requires subprocess to avoid killing test runner)."""

    def test_chaos_crash_exits_process(self):
        """POST /chaos/crash causes the process to exit with code 1."""
        script = (
            "import os; "
            "os.environ['CHAOS_INTERVAL']='300'; "
            "os.environ['CHAOS_STARTUP_DELAY']='10'; "
            "os.environ['MEMORY_CHUNK_SIZE']='1000'; "
            "os.environ['DISK_FILL_SIZE_MB']='1'; "
            "os.environ['CPU_BURN_WORKERS']='1'; "
            "os.environ['CPU_BURN_DURATION']='1'; "
            "from fastapi.testclient import TestClient; "
            "from main import app; "
            "client = TestClient(app, raise_server_exceptions=False); "
            "client.post('/chaos/crash')"
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert result.returncode != 0


class TestChaosScenarios:
    """Integration tests for chaos scenarios."""

    def test_slow_death_affects_both_probes(self, client):
        """SLOW_DEATH scenario makes both probes fail."""
        state["is_unhealthy"] = True
        state["current_scenario"] = "SLOW_DEATH"

        health_response = client.get("/healthz")
        ready_response = client.get("/readyz")

        assert health_response.status_code == 500
        assert ready_response.status_code == 503

    def test_stable_scenario_keeps_healthy(self, client):
        """STABLE scenario keeps probes healthy."""
        state["is_unhealthy"] = False
        state["current_scenario"] = "STABLE"

        health_response = client.get("/healthz")
        ready_response = client.get("/readyz")

        assert health_response.status_code == 200
        assert ready_response.status_code == 200

    def test_slow_response_skips_probes(self, client, monkeypatch):
        """SLOW_RESPONSE does not delay probe endpoints by default."""
        monkeypatch.setattr(main, "SLOW_RESPONSE_DELAY", 1)
        state["current_scenario"] = "SLOW_RESPONSE"

        start = time.monotonic()
        client.get("/healthz")
        client.get("/readyz")
        assert time.monotonic() - start < 0.5

        start = time.monotonic()
        client.get("/status")
        assert time.monotonic() - start >= 1

    def test_slow_response_affects_probes_when_enabled(self, client, monkeypatch):
        """SLOW_AFFECTS_PROBES=true delays probe endpoints too."""
        monkeypatch.setattr(main, "SLOW_RESPONSE_DELAY", 1)
        monkeypatch.setattr(main, "SLOW_AFFECTS_PROBES", True)
        state["current_scenario"] = "SLOW_RESPONSE"

        start = time.monotonic()
        client.get("/healthz")
        assert time.monotonic() - start >= 1


class TestChaosLoop:
    """Tests for the automatic chaos loop."""

    @staticmethod
    def _run_loop_briefly():
        async def run():
            task = asyncio.create_task(main.chaos_loop())
            await asyncio.sleep(0.2)
            task.cancel()
        asyncio.run(run())

    def test_paused_loop_keeps_manual_scenario(self, monkeypatch):
        """A paused chaos loop does not override a manual scenario."""
        monkeypatch.setattr(main, "CHAOS_STARTUP_DELAY", 0)
        monkeypatch.setitem(state, "chaos_enabled", False)
        state["current_scenario"] = "MANUAL_SLOW"
        self._run_loop_briefly()
        assert state["current_scenario"] == "MANUAL_SLOW"

    def test_enabled_loop_starts_cycle(self, monkeypatch):
        """An enabled chaos loop picks a new scenario."""
        monkeypatch.setattr(main, "CHAOS_STARTUP_DELAY", 0)
        monkeypatch.setitem(state, "chaos_enabled", True)
        monkeypatch.setattr(main.random, "choice", lambda _: "STABLE")
        state["current_scenario"] = "MANUAL_SLOW"
        self._run_loop_briefly()
        assert state["current_scenario"] == "STABLE"
