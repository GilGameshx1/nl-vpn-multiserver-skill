#!/usr/bin/env python3
"""Decrypt an NL VPN encrypted backup (.nlvpnbk) without the control API.

Format: NLVPNBK1 (8 bytes) + salt (16) + nonce (12) + AES-256-GCM ciphertext.
Key: PBKDF2-HMAC-SHA256(password, salt, 120000, 32 bytes). AAD: NLVPNBK1.
Requires: python3 and cryptography.
"""
import hashlib
import os
import sys
from getpass import getpass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"NLVPNBK1"
SQLITE_HEADER = b"SQLite format 3\x00"


def main():
    if len(sys.argv) != 3:
        print("Использование: nlvpnbk-decrypt.py <backup.nlvpnbk> <output.db>", file=sys.stderr)
        return 2
    src, dst = sys.argv[1], sys.argv[2]
    if os.path.exists(dst):
        print("Выходной файл уже существует: удалите его или укажите другой путь", file=sys.stderr)
        return 2
    pw = os.environ.get("NLVPNBK_PASSWORD")
    if not pw:
        pw = getpass("Пароль бэкапа: ")
    if len(pw) < 8:
        print("Пароль слишком короткий", file=sys.stderr)
        return 2
    with open(src, "rb") as handle:
        raw = handle.read()
    if len(raw) < 40 or raw[:8] != MAGIC:
        print("Это не файл NLVPNBK1", file=sys.stderr)
        return 2
    salt, nonce, ciphertext = raw[8:24], raw[24:36], raw[36:]
    key = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, 120000, dklen=32)
    try:
        plain = AESGCM(key).decrypt(nonce, ciphertext, MAGIC)
    except Exception:
        print("Неверный пароль или повреждённый файл", file=sys.stderr)
        return 1
    if len(plain) < 100 or not plain.startswith(SQLITE_HEADER):
        print("Расшифрованный файл не является базой SQLite", file=sys.stderr)
        return 1
    fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(plain)
    print("Готово: %s (%d байт). Файл создан с правами 600." % (dst, len(plain)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
