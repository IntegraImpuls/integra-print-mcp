"""Start the studio on loopback and require a file-transport health response."""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.request

os.environ.setdefault("STUDIO_TRANSPORT", "file")
os.environ.setdefault("STUDIO_HOST", "127.0.0.1")
os.environ.setdefault("STUDIO_PORT", "8088")
os.environ.setdefault("STUDIO_DATA", "/tmp/integra-print")

from studio.web import main

threading.Thread(target=main, daemon=True).start()
time.sleep(1.5)
raw = urllib.request.urlopen("http://127.0.0.1:8088/health", timeout=5).read()
body = json.loads(raw.decode())
assert body["ok"] is True
assert body["physical_print"] is False
assert body["service"] == "integra-print-studio"
print("docker health ok")
