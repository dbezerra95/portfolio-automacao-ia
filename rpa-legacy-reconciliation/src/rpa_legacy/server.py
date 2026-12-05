import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

import uvicorn


@contextmanager
def local_legacy_server() -> Iterator[str]:
    """Serve the fictitious legacy system on 127.0.0.1 and an ephemeral port; yield its URL."""
    from rpa_legacy.app import app
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            if not thread.is_alive():
                raise RuntimeError("Local system failed to start")
            time.sleep(0.05)
        else:
            raise RuntimeError("Local system startup timed out")
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        sock.close()
