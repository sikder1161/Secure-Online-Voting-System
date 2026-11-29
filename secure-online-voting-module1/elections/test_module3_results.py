from django.test import RequestFactory
from django.contrib.messages.storage.fallback import FallbackStorage
from .views import publish_election_results
from django.test import RequestFactory
from .views import election_results
import base64
import os
from datetime import timedelta
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import SecurityEvent

from .models import (
    Candidate,
    Election,
    EncryptedVote,
    ElectionResultPublication,
    VoterParticipation,
)
from .results import tally_election


class Module3ResultTests(TestCase):

    def setUp(self):
        User = get_user_model()

        # Create election authority
        self.authority = User.objects.create_user(
            username="result_authority",
            email="authority@example.com",
            password="TestPassword12345!",
            role="AUTHORITY",
        )

        # Create voter
        self.voter = User.objects.create_user(
            username="result_voter",
            email="voter@example.com",
            password="TestPassword12345!",
            role="VOTER",
        )

        now = timezone.now()

        # Create a closed election
        self.election = Election.objects.create(
            title="Test Election",
            description="Result verification test",
            starts_at=now - timedelta(days=2),
            ends_at=now - timedelta(days=1),
            status=Election.Status.SCHEDULED,
            created_by=self.authority,
        )

        # Create candidate
        self.candidate = Candidate.objects.create(
            election=self.election,
            name="Test Candidate",
        )

        # Generate separate encryption key for testing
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

        # Encrypt candidate selection
        nonce = os.urandom(12)

        ciphertext = AESGCM(self.key).encrypt(
            nonce,
            str(self.candidate.pk).encode("ascii"),
            str(self.election.pk).encode("ascii"),
        )

        # Store encrypted ballot
        self.ballot = EncryptedVote.objects.create(
            election=self.election,
            nonce=nonce,
            ciphertext=ciphertext,
        )

        # Store voter participation separately
        VoterParticipation.objects.create(
            election=self.election,
            voter=self.voter,
        )

    # Test 1: Valid ballot counting
    def test_valid_ballot_is_counted(self):
        tally = tally_election(self.election)

        self.assertEqual(tally["total_votes"], 1)
        self.assertEqual(
            tally["results"][0]["votes"],
            1
        )

    # Test 2: Tampered ballot must fail
    def test_tampered_ballot_rejects_tally(self):
        changed = bytearray(self.ballot.ciphertext)
        changed[0] ^= 1

        self.ballot.ciphertext = bytes(changed)
        self.ballot.save(
            update_fields=["ciphertext"]
        )

        with self.assertRaises(ValidationError):
            tally_election(self.election)

    # Test 3: Participation count mismatch
    def test_participation_mismatch_rejected(self):
        VoterParticipation.objects.filter(
            election=self.election
        ).delete()

        with self.assertRaises(ValidationError):
            tally_election(self.election)

    # Test 4: Results blocked before closure
    def test_results_blocked_before_closure(self):
        self.election.ends_at = (
            timezone.now() + timedelta(days=1)
        )
        self.election.save(
            update_fields=["ends_at"]
        )

        with self.assertRaises(ValidationError):
            tally_election(self.election)

    # Test 5: Voter cannot see unpublished results
   
    def test_voter_cannot_view_unpublished_results(self):
        factory = RequestFactory()

        request = factory.get(
            f"/elections/{self.election.pk}/results/"
        )
        request.user = self.voter

        response = election_results(
            request,
            pk=self.election.pk
        )

        self.assertEqual(response.status_code, 403)

    # Test 6: Authority publishes results
    
    def test_authority_can_publish_results(self):
        factory = RequestFactory()

        request = factory.post(
            f"/elections/{self.election.pk}/results/publish/"
        )
        request.user = self.authority

        # Provide session and message storage for the view
        request.session = {}
        request._messages = FallbackStorage(request)

        response = publish_election_results(
            request,
            pk=self.election.pk
        )

        self.assertEqual(
            response.status_code,
            302
        )

        publication = ElectionResultPublication.objects.get(
            election=self.election
        )

        self.assertEqual(
            publication.total_votes,
            1
        )

        self.assertEqual(
            publication.results["total_votes"],
            1
        )

        self.assertTrue(
            SecurityEvent.objects.filter(
                event_type=SecurityEvent.Type.RESULT_PUBLISHED,
                actor=self.authority
            ).exists()
        )
