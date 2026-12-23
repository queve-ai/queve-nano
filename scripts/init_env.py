#!/usr/bin/env python3
"""Generate the secrets of the platform in .env, keeping those that already exist."""

import secrets
import sys
from pathlib import Path

# Changing LITELLM_SALT_KEY makes the credentials stored by LiteLLM unreadable.
PREFIXES = {
    "DEV_USER_PASSWORD": "",
    "IDP_CLIENT_SECRET": "",
    "KEYCLOAK_ADMIN_PASSWORD": "",
    "KEYCLOAK_DB_PASSWORD": "",
    "LITELLM_MASTER_KEY": "sk-",
    "LITELLM_SALT_KEY": "sk-",
    "POSTGRES_PASSWORD": "",
}


def main() -> None:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else ".env")
    path.touch(mode=0o600)
    lines = path.read_text(encoding="utf-8").splitlines()
    existing = {line.split("=", 1)[0].strip() for line in lines}
    missing = [name for name in PREFIXES if name not in existing]
    lines += [f"{name}={PREFIXES[name]}{secrets.token_hex(32)}" for name in missing]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{path}: {len(missing)} secrets added, {len(PREFIXES) - len(missing)} kept.")


if __name__ == "__main__":
    main()
