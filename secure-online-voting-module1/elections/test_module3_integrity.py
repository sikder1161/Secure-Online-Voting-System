
import base64
import os
from types import SimpleNamespace
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from .services import ballot_cipher, decrypt_verified_ballot


class VoteIntegrityTests(SimpleTestCase):

    def setUp(self):
        # Generate a separate 256-bit key for testing
        self.key = os.urandom(32)

        encoded_key = base64.urlsafe_b64encode(
            self.key
        ).decode("ascii")

        key_patch = patch.dict(
            os.environ,
            {"VOTE_ENCRYPTION_KEY": encoded_key}
        )
        key_patch.start()
        self.addCleanup(key_patch.stop)

        self.election_id = 10
        self.candidate_id = 5
        self.nonce = os.urandom(12)

        # Election ID is authenticated but not encrypted
        aad = str(self.election_id).encode("ascii")
        plaintext = str(self.candidate_id).encode("ascii")

        self.ciphertext = AESGCM(self.key).encrypt(
            self.nonce,
            plaintext,
            aad
        )

    def make_ballot(
        self,
        ciphertext=None,
        nonce=None,
        election_id=None
    ):
        return SimpleNamespace(
            nonce=self.nonce if nonce is None else nonce,
            ciphertext=(
                self.ciphertext
                if ciphertext is None
                else ciphertext
            ),
            election_id=(
                self.election_id
                if election_id is None
                else election_id
            )
        )

    # Test 1 — Correct encrypted ballot
    def test_valid_ballot(self):
        ballot = self.make_ballot()

        result = decrypt_verified_ballot(ballot)

        self.assertEqual(result, self.candidate_id)

    def test_incorrect_key_is_rejected(self):
        wrong_key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
        ballot = self.make_ballot()

        with patch.dict(os.environ, {"VOTE_ENCRYPTION_KEY": wrong_key}):
            with self.assertRaises(ValidationError):
                decrypt_verified_ballot(ballot)

    def test_malformed_key_encoding_is_rejected(self):
        encoded_key = base64.urlsafe_b64encode(self.key).decode("ascii")

        with patch.dict(
            os.environ,
            {"VOTE_ENCRYPTION_KEY": f"!{encoded_key}"},
        ):
            with self.assertRaises(RuntimeError):
                ballot_cipher()

    # Test 2 — Modified ciphertext must fail
    def test_modified_ciphertext(self):
        changed = bytearray(self.ciphertext)
        changed[0] ^= 1

        ballot = self.make_ballot(
            ciphertext=bytes(changed)
        )

        with self.assertRaises(ValidationError):
            decrypt_verified_ballot(ballot)

    # Test 3 — Modified authentication tag must fail
    def test_modified_tag(self):
        changed = bytearray(self.ciphertext)
        changed[-1] ^= 1

        ballot = self.make_ballot(
            ciphertext=bytes(changed)
        )

        with self.assertRaises(ValidationError):
            decrypt_verified_ballot(ballot)

    # Test 4 — Incorrect election ID must fail
    def test_wrong_election_id(self):
        ballot = self.make_ballot(
            election_id=99
        )

        with self.assertRaises(ValidationError):
            decrypt_verified_ballot(ballot)

    # Test 5 — Modified nonce must fail
    def test_modified_nonce(self):
        changed = bytearray(self.nonce)
        changed[0] ^= 1

        ballot = self.make_ballot(
            nonce=bytes(changed)
        )

        with self.assertRaises(ValidationError):
            decrypt_verified_ballot(ballot)
