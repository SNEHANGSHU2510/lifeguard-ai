"""Create a private local configuration without printing secrets or overwriting it."""
from pathlib import Path
from cryptography.fernet import Fernet

root = Path(__file__).resolve().parents[1]
target = root / ".env"
if target.exists():
    print("Existing .env preserved. Set DEMO_MODE=false and complete live credentials there.")
else:
    template = (root / ".env.example").read_text(encoding="utf-8")
    template = template.replace("TOKEN_ENCRYPTION_KEY=\n", "TOKEN_ENCRYPTION_KEY=" + Fernet.generate_key().decode() + "\n")
    target.write_text(template, encoding="utf-8")
    print("Created ignored .env in live mode. Encryption key generated locally; no credentials displayed.")
