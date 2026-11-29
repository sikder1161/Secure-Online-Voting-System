from django.contrib.auth import get_user_model
from django.test import TestCase

from accounts.models import SecurityEvent
from accounts.signals import log_event


class Module3AuditTests(TestCase):

    def setUp(self):
        self.admin_user = get_user_model().objects.create_user(
            username="audit_admin",
            email="audit@example.com",
            password="SecureTestPassword123!",
            role="ELECTION_ADMIN"
        )

    def test_eligibility_change_is_logged(self):
        log_event(
            SecurityEvent.Type.ELIGIBILITY_CHANGED,
            actor=self.admin_user,
            election_id=10,
            outcome="SUCCESS",
            action="APPROVED"
        )

        event = SecurityEvent.objects.get(
            event_type=SecurityEvent.Type.ELIGIBILITY_CHANGED
        )

        self.assertEqual(event.actor, self.admin_user)
        self.assertEqual(event.details["outcome"], "SUCCESS")
        self.assertEqual(event.details["election_id"], "10")

    def test_candidate_edit_is_logged(self):
        log_event(
            SecurityEvent.Type.CANDIDATE_EDITED,
            actor=self.admin_user,
            election_id=10,
            outcome="SUCCESS",
            action="EDIT"
        )

        self.assertTrue(
            SecurityEvent.objects.filter(
                event_type=SecurityEvent.Type.CANDIDATE_EDITED,
                actor=self.admin_user
            ).exists()
        )

    def test_accepted_vote_has_no_voter_actor(self):
        log_event(
            SecurityEvent.Type.VOTE_ACCEPTED,
            actor=None,
            election_id=10,
            outcome="ACCEPTED"
        )

        event = SecurityEvent.objects.get(
            event_type=SecurityEvent.Type.VOTE_ACCEPTED
        )

        self.assertIsNone(event.actor_id)
        self.assertIsNone(event.target_user_id)
        self.assertEqual(event.details["outcome"], "ACCEPTED")

    def test_sensitive_fields_are_not_logged(self):
        log_event(
            SecurityEvent.Type.VOTE_REJECTED,
            actor=self.admin_user,
            election_id=10,
            outcome="REJECTED",
            candidate_id=999,
            encryption_key="TEST_SECRET",
            reason="vote_validation_failed"
        )

        event = SecurityEvent.objects.get(
            event_type=SecurityEvent.Type.VOTE_REJECTED
        )

        self.assertNotIn("candidate_id", event.details)
        self.assertNotIn("encryption_key", event.details)
        self.assertEqual(event.details["outcome"], "REJECTED")
