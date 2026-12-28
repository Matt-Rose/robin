"""Signing in with Face ID or Touch ID. The checking is all py_webauthn's: this only
says what's asked, and what the answer has to be.

    asked = passkeys.ask()                  # for the browser, as JSON
    person = passkeys.answered(answer)      # or No

A passkey belongs to one name, such as robin.example.org. If the pages move to another
name, everybody has to add theirs again.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, cast

from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import (
    options_to_json_dict,
    parse_authentication_credential_json,
    parse_client_data_json,
    parse_registration_credential_json,
)
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from robin.interface.pages.accounts import (
    Accounts,
    Person,
    Purpose,
    Refused,
)

logging.getLogger("webauthn").disabled = True  # the pages' own log is enough
BAD = WebAuthnException, ValueError, TypeError, KeyError
LOOKED = UserVerificationRequirement.REQUIRED  # a face or a finger, and not only a tap


class No(Exception):
    """It isn't good, and it doesn't say why: that's of use only to somebody who's
    trying things."""


@dataclass(frozen=True)
class Site:
    origin: str  # "https://robin.example.org"

    @property
    def host(self) -> str:
        """With its port, if it has one: what a browser calls it."""
        return self.origin.split("://", 1)[1]

    @property
    def name(self) -> str:
        return self.host.split(":")[0]


class Passkeys:
    def __init__(self, accounts: Accounts, site: Site) -> None:
        self._accounts, self._site = accounts, site

    # ---- a new one ----

    def add(self, person: Person) -> dict[str, Any]:
        have = self._accounts.passkeys(person.id)
        options = generate_registration_options(
            rp_id=self._site.name,
            rp_name="Robin",
            user_name=person.name,
            user_id=person.handle,
            challenge=self._accounts.ask(Purpose.ADD, person.id),
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.REQUIRED,  # so nobody types a name
                user_verification=LOOKED,
            ),
            exclude_credentials=[
                PublicKeyCredentialDescriptor(id=p.credential) for p in have
            ],
        )
        return options_to_json_dict(options)

    def added(self, person: Person, answer: object, device: str) -> None:
        try:
            if not isinstance(answer, dict):
                raise No
            given = parse_registration_credential_json(cast(dict[str, Any], answer))
            challenge = self._challenge(
                given.response.client_data_json, Purpose.ADD, person.id
            )
            good = verify_registration_response(
                credential=given,
                expected_challenge=challenge,
                expected_rp_id=self._site.name,
                expected_origin=self._site.origin,
                require_user_verification=True,
            )
        except BAD:
            raise No from None
        try:
            self._accounts.add_passkey(
                person.id,
                good.credential_id,
                good.credential_public_key,
                good.sign_count,
                device,
            )
        except Refused:
            raise No from None

    def _challenge(self, data: bytes, purpose: Purpose, person: str | None) -> bytes:
        challenge = parse_client_data_json(data).challenge
        if not self._accounts.answered(challenge, purpose, person):
            raise No
        return challenge

    # ---- signing in, and proving that it's still them ----

    def ask(self, person: Person | None = None) -> dict[str, Any]:
        """Without a person it's a sign-in, and the phone knows who it is."""
        mine = self._accounts.passkeys(person.id) if person else []
        if person and not mine:
            raise No
        options = generate_authentication_options(
            rp_id=self._site.name,
            challenge=self._accounts.ask(
                Purpose.PROVE if person else Purpose.SIGN_IN, person and person.id
            ),
            allow_credentials=[
                PublicKeyCredentialDescriptor(id=p.credential) for p in mine
            ],
            user_verification=LOOKED,
        )
        return options_to_json_dict(options)

    def answered(
        self, answer: Mapping[str, Any], person: Person | None = None
    ) -> Person:
        try:
            given = parse_authentication_credential_json(dict(answer))
            purpose = Purpose.PROVE if person else Purpose.SIGN_IN
            challenge = self._challenge(
                given.response.client_data_json, purpose, person and person.id
            )
            passkey = self._accounts.passkey(given.raw_id)
            owner = self._accounts.person(passkey.person) if passkey else None
            if passkey is None or owner is None or (person and person.id != owner.id):
                raise No
            if given.response.user_handle not in (None, owner.handle):
                raise No
            good = verify_authentication_response(
                credential=given,
                expected_challenge=challenge,
                expected_rp_id=self._site.name,
                expected_origin=self._site.origin,
                credential_public_key=passkey.key,
                # A phone that shares its passkeys with others always says 0, so a
                # count that doesn't go up proves nothing.
                credential_current_sign_count=0,
                require_user_verification=True,
            )
        except BAD:
            raise No from None
        self._accounts.used_passkey(passkey.id, good.new_sign_count)
        return owner
