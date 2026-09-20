"""Encrypted local storage for the profile and tripwires.

The household profile is the most sensitive thing this tool touches: it records
who in a family is exposed and where they would go. It is encrypted at rest with
AES-256-GCM under a key derived from a passphrase via scrypt.

**What this protects against:** someone who obtains the file — a stolen laptop, a
synced backup, a shared machine, a cloud folder you forgot was syncing.

**What it does not protect against, and you should assume it never will:**

* Anyone who can compel or observe the passphrase. Encryption is not a defence
  against a person with authority over you standing in the room.
* Malware or another user with read access while the vault is unlocked.
* The fact that the file exists. Its presence is itself information.

If either of the last two matter in your situation, the honest answer is that a
file on a laptop is the wrong place for this, and you should keep the plan in
your head and the paperwork with a lawyer.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"THRSHv1\x00"
SALT_BYTES = 16
NONCE_BYTES = 12
KEY_BYTES = 32

# scrypt cost. n=2**15 keeps unlocking near-instant on a laptop while making
# offline guessing expensive. Raise `n` if you are worried about a targeted
# adversary with the file and time.
SCRYPT_N = 2 ** 15
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_MAXMEM = 128 * SCRYPT_R * SCRYPT_N * 2


class VaultError(RuntimeError):
    pass


class WrongPassphrase(VaultError):
    pass


def derive_key(passphrase: str, salt: bytes) -> bytes:
    if not passphrase:
        raise VaultError("Empty passphrase.")
    return hashlib.scrypt(
        passphrase.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R,
        p=SCRYPT_P, dklen=KEY_BYTES, maxmem=SCRYPT_MAXMEM,
    )


def seal(payload: dict[str, Any], passphrase: str) -> bytes:
    salt = os.urandom(SALT_BYTES)
    nonce = os.urandom(NONCE_BYTES)
    key = derive_key(passphrase, salt)
    plaintext = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    # The magic header is authenticated, so a truncated or retyped file fails
    # loudly rather than decrypting to nonsense.
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, MAGIC)
    return MAGIC + salt + nonce + ciphertext


def unseal(blob: bytes, passphrase: str) -> dict[str, Any]:
    header = len(MAGIC)
    if len(blob) < header + SALT_BYTES + NONCE_BYTES or not blob.startswith(MAGIC):
        raise VaultError("Not a Threshold vault file (or it is truncated).")
    salt = blob[header:header + SALT_BYTES]
    nonce = blob[header + SALT_BYTES:header + SALT_BYTES + NONCE_BYTES]
    ciphertext = blob[header + SALT_BYTES + NONCE_BYTES:]
    key = derive_key(passphrase, salt)
    try:
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, MAGIC)
    except InvalidTag as exc:
        raise WrongPassphrase(
            "Could not decrypt the vault: wrong passphrase, or the file has been "
            "modified. There is no recovery mechanism and that is deliberate."
        ) from exc
    return json.loads(plaintext.decode("utf-8"))


@dataclass
class Vault:
    """A passphrase-protected JSON document on disk."""

    path: Path

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def exists(self) -> bool:
        return self.path.exists()

    def save(self, payload: dict[str, Any], passphrase: str) -> Path:
        blob = seal(payload, passphrase)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Write via a temp file in the same directory so an interrupted save
        # cannot leave a half-written vault where the real one used to be.
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_bytes(blob)
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass  # Windows and some filesystems do not support this; not fatal.
        os.replace(tmp, self.path)
        return self.path

    def load(self, passphrase: str) -> dict[str, Any]:
        if not self.exists():
            raise VaultError(
                f"No vault at {self.path}. Run `threshold init` to create one.")
        return unseal(self.path.read_bytes(), passphrase)

    def change_passphrase(self, old: str, new: str) -> None:
        self.save(self.load(old), new)
