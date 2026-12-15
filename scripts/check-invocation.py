"""Invoke one generated image through its loopback-only test port."""
import http.client
import json
from pathlib import Path
import sys
import time
from uuid import uuid4

case = json.loads(Path(sys.argv[2]).read_text())
deadline = time.monotonic() + 60
while True:
    client = http.client.HTTPConnection("127.0.0.1", int(sys.argv[1]), timeout=8)
    try:
        client.request("POST", "/invoke", json.dumps({"input": case["input"]}),
                       {"Content-Type": "application/json", "X-Execution-Id": str(uuid4())})
        response = client.getresponse()
        body = json.loads(response.read())
    except (OSError, http.client.RemoteDisconnected):
        if time.monotonic() >= deadline:
            raise
        time.sleep(0.5)
    else:
        if "expectedStatusCode" in case and response.getheader("X-NanoFaaS-Function-Status") != "true":
            raise SystemExit(f"Missing explicit status marker: HTTP {response.status}, {body!r}")
        if response.status != case.get("expectedStatusCode", 200) or body != case["expected"]:
            raise SystemExit(f"Unexpected result: HTTP {response.status}, {body!r}")
        print(f"HTTP {response.status} {body}")
        break
    finally:
        client.close()
