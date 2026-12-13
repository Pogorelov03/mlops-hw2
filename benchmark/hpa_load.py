import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

URL = "http://inference:8080/v2/models/mnist/infer"
WORKERS = 20
DURATION = 240

payload = json.dumps({
    "inputs": [{
        "name": "Input3",
        "datatype": "FP32",
        "shape": [1, 1, 28, 28],
        "data": [0.0] * 784
    }]
}).encode()

deadline = time.monotonic() + DURATION

def worker():
    success = 0
    errors = 0

    while time.monotonic() < deadline:
        try:
            request = urllib.request.Request(
                URL,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Connection": "close"
                }
            )

            with urllib.request.urlopen(
                request, timeout=10
            ) as response:
                response.read()

            success += 1

        except Exception:
            errors += 1

    return success, errors

print(f"Starting {WORKERS} concurrent clients", flush=True)

with ThreadPoolExecutor(max_workers=WORKERS) as pool:
    results = list(pool.map(
        lambda _: worker(), range(WORKERS)
    ))

print("Successful requests:", sum(x[0] for x in results))
print("Failed requests:", sum(x[1] for x in results))
