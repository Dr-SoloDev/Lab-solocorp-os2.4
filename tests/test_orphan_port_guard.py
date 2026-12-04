"""F04 — orphan-process guard when the app port is already held.

``pipx uninstall`` while the app is running removes the venv but leaves the
process holding 8766, so a reinstall cannot bind. The app now names the PID
holding the port instead of a generic "address in use".
"""

from __future__ import annotations

import shutil
import socket
import subprocess
import sys

import pytest

from solocorp_app import __main__ as app_main


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _hold_port_in_child(port: int) -> subprocess.Popen[str]:
    code = (
        "import socket, sys, time\n"
        "s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n"
        "s.bind(('127.0.0.1', int(sys.argv[1])))\n"
        "s.listen(1)\n"
        "print('ready', flush=True)\n"
        "time.sleep(60)\n"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", code, str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert process.stdout is not None
    line = process.stdout.readline().strip()
    if line != "ready":
        process.terminate()
        pytest.skip(f"child could not bind port {port}: {line!r}")
    return process


def _stop(process: subprocess.Popen[str]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:  # pragma: no cover - stubborn child
            process.kill()
            process.wait(timeout=5)


@pytest.fixture
def held_port():
    if not (shutil.which("lsof") or shutil.which("ss")):
        pytest.skip("neither lsof nor ss is available on this host")
    port = _free_port()
    process = _hold_port_in_child(port)
    try:
        yield port, process
    finally:
        _stop(process)


def test_find_pid_holding_port_returns_the_child(held_port) -> None:
    port, process = held_port

    assert app_main._find_pid_holding_port(port) == str(process.pid)


def test_bind_socket_names_the_holding_pid(held_port) -> None:
    port, process = held_port

    with pytest.raises(app_main.PortUnavailableError) as excinfo:
        app_main.bind_socket("127.0.0.1", port)

    message = str(excinfo.value)
    assert str(process.pid) in message
    assert str(port) in message
    assert "orphan" in message.lower() or "kill" in message.lower()


def test_main_exits_2_and_explains_on_busy_port(held_port, capsys) -> None:
    port, process = held_port

    exit_code = app_main.main(["--port", str(port)])

    captured = capsys.readouterr()
    assert exit_code == app_main.EXIT_PORT_UNAVAILABLE == 2
    assert "cannot bind" in captured.err
    assert str(process.pid) in captured.err
