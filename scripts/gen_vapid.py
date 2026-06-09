#!/usr/bin/env python
"""Генерация VAPID-ключей для Web Push.

Печатает строки для .env (обе — base64url в одну строку):
  FAMILY_CELL_VAPID_PUBLIC_KEY=...   applicationServerKey (X9.62 uncompressed)
  FAMILY_CELL_VAPID_PRIVATE_KEY=...  приватный ключ в DER (PKCS8), как ждёт pywebpush
"""
from __future__ import annotations

import base64

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid01


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def main() -> None:
    vapid = Vapid01()
    vapid.generate_keys()

    public_key = _b64url(
        vapid.public_key.public_bytes(
            serialization.Encoding.X962,
            serialization.PublicFormat.UncompressedPoint,
        )
    )
    # pywebpush.Vapid.from_string ждёт base64url DER (PKCS8), а не PEM.
    private_key = _b64url(
        vapid.private_key.private_bytes(
            serialization.Encoding.DER,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )

    print(f"FAMILY_CELL_VAPID_PUBLIC_KEY={public_key}")
    print(f"FAMILY_CELL_VAPID_PRIVATE_KEY={private_key}")


if __name__ == "__main__":
    main()
