
from collections import Counter

from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import (
    Candidate,
    Election,
    EncryptedVote,
    VoterParticipation,
)
from .services import decrypt_verified_ballot


def tally_election(election):
    """
    Verify every encrypted ballot before counting.
    Reject the entire tally if any ballot is invalid.
    """

    if (
        election.status != Election.Status.SCHEDULED
        or timezone.now() < election.ends_at
    ):
        raise ValidationError(
            "Results are unavailable until the election closes."
        )

    candidates = list(
        Candidate.objects.filter(
            election=election
        ).order_by("id")
    )

    candidate_ids = {c.pk for c in candidates}
    counts = Counter()

    ballots = EncryptedVote.objects.filter(
        election=election
    ).order_by("pk")

    ballot_count = 0

    for ballot in ballots:
        # AES-GCM verifies nonce, ciphertext,
        # authentication tag and election binding.
        candidate_id = decrypt_verified_ballot(ballot)

        if candidate_id not in candidate_ids:
            raise ValidationError(
                "Ballot references an invalid candidate."
            )

        counts[candidate_id] += 1
        ballot_count += 1

    participation_count = (
        VoterParticipation.objects.filter(
            election=election
        ).count()
    )

    if ballot_count != participation_count:
        raise ValidationError(
            "Ballot and participation counts do not match."
        )

    result_rows = [
        {
            "candidate_id": candidate.pk,
            "candidate_name": candidate.name,
            "votes": counts[candidate.pk],
        }
        for candidate in candidates
    ]

    return {
        "election_id": election.pk,
        "election_title": election.title,
        "total_votes": ballot_count,
        "results": result_rows,
    }
