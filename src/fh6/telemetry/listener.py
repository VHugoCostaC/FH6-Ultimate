"""UDP listener on 127.0.0.1 feeding one capture session at a time (a background thread in the local server)."""

from __future__ import annotations

import socket
import threading
from collections.abc import Callable

DEFAULT_PORT = 5607  # the article says to avoid 5200-5300, which the game uses
FORBIDDEN_PORTS = range(5200, 5301)


class Listener:
    def __init__(self, port: int, on_packet: Callable[[bytes], None], host: str = "127.0.0.1") -> None:
        if port in FORBIDDEN_PORTS:
            raise ValueError("ports 5200-5300 are used by the game; choose another")
        if not 1024 <= port <= 65535:
            raise ValueError("port must be 1024-65535")
        self.port = port
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.bind((host, port))
        self._sock.settimeout(0.2)
        self._on_packet = on_packet
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name=f"fh6-telemetry-{port}", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                data, _ = self._sock.recvfrom(2048)
            except (TimeoutError, ConnectionResetError):
                # Windows reports ICMP "port unreachable" on UDP sockets as a reset; it is not fatal.
                continue
            except OSError:
                break
            self._on_packet(data)

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2)
        self._sock.close()
