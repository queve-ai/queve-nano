"""Encryption of the keys that wait in the database."""

import base64
import hashlib

from cryptography.fernet import Fernet


def cipher(secret: str) -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))


def encrypt(secret: str, text: str) -> bytes:
    return cipher(secret).encrypt(text.encode())


def decrypt(secret: str, content: bytes) -> str:
    return cipher(secret).decrypt(content).decode()
