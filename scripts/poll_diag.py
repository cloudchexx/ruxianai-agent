#!/usr/bin/env python3
"""Poll diagnosis status and print results."""
import urllib.request, json, time, sys

DIAG_ID = sys.argv[1] if len(sys.argv) > 1 else "8fe5e663-61c3-40e4-95d5-a50396dd7e9a"
BASE = "http://127.0.0.1:6006/api/v1"

for i in range(20):
    try:
        resp = urllib.request.urlopen(f"{BASE}/diagnoses/{DIAG_ID}")
        d = json.loads(resp.read())
        status = d["status"]
        print(f"[{i}] status={status}", flush=True)
        if status == "completed":
            print(json.dumps(d, indent=2, default=str)[:1000])
            break
        elif status == "failed":
            print(f"Failed: {d.get('error_message', 'unknown')}")
            break
    except Exception as e:
        print(f"Error: {e}")
    time.sleep(10)
else:
    print("Timed out waiting for diagnosis")
