"""Seals a copy of his record, so that whoever finds it can't read it without the key.

    kept = seal(data, key)
    data = unseal(kept, key)       # WrongKey, or NotWhole

The key is a password that an adult keeps. It's made slow to guess (scrypt), and then
the data is sealed with AES-256-GCM, which also notices if a single bit has changed. In
the file, in this order: MAGIC, how slow it was made (1 byte), the salt (16), the check
(16), the nonce (12), and what was sealed, with GCM's tag at its end. All that's before
that is signed along with it. The check tells a wrong key from a damaged file, and says
nothing of the key.

scrypt gives 48 bytes, with n = 2 to the power of that 1 byte, r = 8 and p = 1. The
first 32 are what it's sealed with, and the other 16 are the check.
"""

import hashlib
import secrets
from hmac import compare_digest

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from robin.shared.config import Key

MAGIC = b"robin sealed 1\n"
SLOW = 17  # as a power of 2: about a fifth of a second and 128 MB for each guess
_SLOWEST = 20  # that a file may ask for
_SALT, _CHECK, _NONCE = 16, 16, 12  # bytes
_HEAD = len(MAGIC) + 1 + _SALT + _CHECK + _NONCE


class WrongKey(Exception):
    """Or the first few bytes of the file are damaged."""


class NotWhole(Exception):
    """Something is missing, or has been changed."""


def seal(data: bytes, key: Key) -> bytes:
    salt, nonce = secrets.token_bytes(_SALT), secrets.token_bytes(_NONCE)
    inner, check = _made_from(key, salt, SLOW)
    head = MAGIC + bytes([SLOW]) + salt + check + nonce
    return head + AESGCM(inner).encrypt(nonce, data, head)


def unseal(kept: bytes, key: Key) -> bytes:
    head, rest = kept[:_HEAD], kept[_HEAD:]
    if len(head) < _HEAD or not head.startswith(MAGIC):
        raise NotWhole
    slow, body = head[len(MAGIC)], head[len(MAGIC) + 1 :]
    if not 1 <= slow <= _SLOWEST:
        raise NotWhole
    inner, check = _made_from(key, body[:_SALT], slow)
    if not compare_digest(check, body[_SALT : _SALT + _CHECK]):
        raise WrongKey
    try:
        return AESGCM(inner).decrypt(body[-_NONCE:], rest, head)
    except InvalidTag:
        raise NotWhole from None


def _made_from(key: Key, salt: bytes, slow: int) -> tuple[bytes, bytes]:
    """What it's sealed with, and CHECK."""
    made = hashlib.scrypt(
        key.reveal().encode(),
        salt=salt,
        n=1 << slow,
        r=8,
        p=1,
        maxmem=(1 << slow) * 8 * 128 + (1 << 20),
        dklen=32 + _CHECK,
    )
    return made[:32], made[32:]
