"""A phone with passkeys, for the tests of the adults' pages: the browser and what's
behind Face ID. It makes real keys and real signatures, and the pages check them just as
they'd check a real one's.

    phone = Phone("https://robin.example.org")
    answer = phone.create(options)      # as navigator.credentials.create() would
    answer = phone.get(options)

What a hostile one could change is a keyword. Much of it follows another project of the
owner's.
"""

import hashlib
import json
import os
from base64 import urlsafe_b64decode, urlsafe_b64encode
from dataclasses import dataclass
from typing import Any

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

HERE, LOOKED, SHARED, NEW = 0x01, 0x04, 0x18, 0x40  # what it says of itself


def b64(data: bytes) -> str:
    return urlsafe_b64encode(data).rstrip(b"=").decode()


def un64(text: str) -> bytes:
    return urlsafe_b64decode(text + "===")


@dataclass
class _Key:
    id: bytes
    key: ec.EllipticCurvePrivateKey
    site: str
    handle: bytes


class Phone:
    def __init__(self, origin: str) -> None:
        self.origin = origin
        self.keys: list[_Key] = []

    def _data(self, kind: str, options: Any, origin: str | None) -> bytes:
        said = {
            "type": kind,
            "challenge": options["challenge"],
            "origin": origin or self.origin,
            "crossOrigin": False,
        }
        return json.dumps(said).encode()

    @staticmethod
    def _about(site: str, looked: bool, more: int = 0) -> bytes:
        says = HERE | SHARED | more | (LOOKED if looked else 0)
        return hashlib.sha256(site.encode()).digest() + bytes([says]) + bytes(4)

    @staticmethod
    def _sent(id: bytes, data: bytes, **more: bytes) -> dict[str, Any]:
        response = {"clientDataJSON": b64(data)} | {k: b64(v) for k, v in more.items()}
        return {
            "id": b64(id),
            "rawId": b64(id),
            "type": "public-key",
            "response": response,
            "clientExtensionResults": {},
        }

    def create(
        self,
        options: Any,
        origin: str | None = None,
        site: str | None = None,
        looked: bool = True,
    ) -> dict[str, Any]:
        name: str = site or options["rp"]["id"]
        key = ec.generate_private_key(ec.SECP256R1())
        at = key.public_key().public_numbers()
        x, y = (n.to_bytes(32, "big") for n in (at.x, at.y))
        public = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: x, -3: y})
        id = os.urandom(16)
        about = self._about(name, looked, NEW) + bytes(16)
        about += len(id).to_bytes(2, "big") + id + public
        self.keys.append(_Key(id, key, name, un64(options["user"]["id"])))
        made = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": about})
        data = self._data("webauthn.create", options, origin)
        return self._sent(id, data, attestationObject=made)

    def get(
        self,
        options: Any,
        origin: str | None = None,
        site: str | None = None,
        looked: bool = True,
        handle: bytes | None = None,
    ) -> dict[str, Any]:
        k = self.keys[-1]
        about = self._about(site or options["rpId"], looked)
        data = self._data("webauthn.get", options, origin)
        signed = k.key.sign(
            about + hashlib.sha256(data).digest(), ec.ECDSA(hashes.SHA256())
        )
        return self._sent(
            k.id,
            data,
            authenticatorData=about,
            signature=signed,
            userHandle=k.handle if handle is None else handle,
        )
