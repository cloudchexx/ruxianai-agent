import json
from autodl.client import AutoDLClient
from autodl import InstanceManager

TOKEN = "eyJhbGciOiJFUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1aWQiOjUyODg1OSwidXVpZCI6ImJlMmVjZTZiLTUwZDUtNDQ2Yy1hMWMzLWRkMjM1ZDNkMjIzZCIsImlzX2FkbWluIjpmYWxzZSwiYmFja3N0YWdlX3JvbGUiOiIiLCJpc19zdXBlcl9hZG1pbiI6ZmFsc2UsInN1Yl9uYW1lIjoiIiwidGVuYW50IjoiYXV0b2RsIiwidXBrIjoiIn0.4TJ1eI_JsdDZg2gnHE_vJZXa0setrscgrWCO6F9MUdYcXh9M0JNQPOGDW-PTt-QV8MWBgQ7PWrrwhTXDc5xVlw"

client = AutoDLClient(token=TOKEN)
mgr = InstanceManager(client=client)

print("=== BALANCE ===")
balance = mgr.get_balance()
print(json.dumps(balance, indent=2, ensure_ascii=False))

print("\n=== INSTANCES ===")
instances = mgr.list_instances()
print(f"Count: {len(instances)}")
for ins in instances:
    uuid = ins.get("uuid", ins.get("instance_uuid", "?"))
    status = ins.get("status", "?")
    gpu = ins.get("gpu_name", ins.get("gpu", "?"))
    region = ins.get("region_name", "?")
    print(f"  {uuid} | {status} | {gpu} | {region}")
