#!/usr/bin/env python3
"""List all registered API endpoints."""
import urllib.request
import json

# Health check
resp = urllib.request.urlopen("http://127.0.0.1:6006/api/v1/health")
print("Health:", resp.read().decode())

# OpenAPI paths
resp = urllib.request.urlopen("http://127.0.0.1:6006/openapi.json")
data = json.loads(resp.read())

print("\nRegistered endpoints:")
for path in sorted(data["paths"].keys()):
    methods = list(data["paths"][path].keys())
    print(f"  {methods[0]:>6} {path}")
