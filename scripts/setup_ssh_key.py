"""Deploy SSH public key to AutoDL instance and configure ssh-skill."""
import os
import paramiko

HOST = "connect.westd.seetacloud.com"
PORT = 44376
USER = "root"
PASSWORD = "wvZkoGcJ/LLP"

PUBKEY_PATH = os.path.expanduser(r"~\.ssh\id_rsa_mammo.pub")

# Read public key
with open(PUBKEY_PATH) as f:
    pubkey = f.read().strip()

print(f"Connecting to {HOST}:{PORT} as {USER}...")
client = paramiko.SSHClient()
client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

try:
    client.connect(HOST, port=PORT, username=USER, password=PASSWORD, timeout=30)
    print("Connected!")

    # Deploy public key
    cmd = f'mkdir -p ~/.ssh && echo "{pubkey}" >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys && chmod 700 ~/.ssh'
    stdin, stdout, stderr = client.exec_command(cmd)
    exit_code = stdout.channel.recv_exit_status()
    err = stderr.read().decode()
    
    if exit_code == 0:
        print("Public key deployed successfully!")
    else:
        print(f"Key deploy warning (exit {exit_code}): {err}")

    # Test connection info
    stdin, stdout, stderr = client.exec_command("hostname && nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null || echo 'no nvidia-smi'")
    out = stdout.read().decode()
    print(f"\nHost info:\n{out}")

    # Check CUDA and Python
    stdin, stdout, stderr = client.exec_command("python3 --version 2>/dev/null; pip list 2>/dev/null | grep -i torch | head -3; ls /root/autodl-tmp/ 2>/dev/null || echo 'autodl-tmp empty'")
    out = stdout.read().decode()
    print(f"Environment:\n{out}")

finally:
    client.close()

print("\nDone! Now configuring ssh-skill...")
