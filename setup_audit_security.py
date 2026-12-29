
import os
import secrets
from pathlib import Path

# Store security files outside the project directory.
if os.name == "nt":
    data_dir = Path(
        os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")
    )
else:
    data_dir = Path(
        os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")
    )

SECURITY_DIR = data_dir / "AuditPulse"
security_dir.mkdir(parents=True, exist_ok=True)

key_path = security_dir / "audit_hmac.key"
anchor_path = security_dir / "audit_anchor.json"

if key_path.exists():
    print("HMAC key already exists. Keeping the existing key.")
else:
    key_path.write_bytes(secrets.token_bytes(32))
    print("Created HMAC key outside the project.")

print(f"Security directory: {security_dir}")
print(f"Key exists: {key_path.exists()}")
print(f"Anchor exists: {anchor_path.exists()}")
