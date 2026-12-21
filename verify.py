# verify_encryption.py — quick sanity check
import os, sqlite3
from pathlib import Path
from results_store import DB_PATH

print("DB size:", DB_PATH.stat().st_size, "bytes")
header = DB_PATH.read_bytes()[:16]
print("Header (hex):", header.hex())

# A plaintext SQLite file starts with "SQLite format 3\0".
# An encrypted file must NOT.
assert not header.startswith(b"SQLite format 3"), \
    "❌ DATABASE IS NOT ENCRYPTED — PRAGMA key did not take effect"
print("✅ Encrypted: header is ciphertext, not 'SQLite format 3'")