"""A single decision over an immutable snapshot. Times are UTC epoch seconds."""

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Estimate:
    ref: str
    question: str
    issued_at: int
    received_at: int
    probability_bp: int  # 10,000 basis points = 100%


@dataclass(frozen=True)
class Snapshot:
    question: str
    cutoff: int
    estimates: tuple[Estimate, ...]
    quote_received_at: int
    ask_ticks: int  # 10,000 ticks = $1 per YES contract


@dataclass(frozen=True)
class Proposal:
    action: str
    ref: str | None = None


@dataclass(frozen=True)
class Decision:
    visible: tuple[str, ...]
    proposal: Proposal
    status: str
    probability_bp: int | None = None
    paper: str = "blocked"


Reviewer = Callable[[tuple[Estimate, ...]], Proposal]


def eligible(snapshot: Snapshot, estimate: Estimate) -> bool:
    return (
        estimate.question == snapshot.question
        and estimate.issued_at <= estimate.received_at <= snapshot.cutoff
        and type(estimate.probability_bp) is int
        and 0 <= estimate.probability_bp <= 10_000
    )


def latest(estimates: tuple[Estimate, ...]) -> Proposal:
    """Deterministic baseline for comparing future reviewers."""
    if not estimates:
        return Proposal("abstain")
    newest = max(estimates, key=lambda e: (e.issued_at, e.ref))
    return Proposal("cite", newest.ref)


def verify(
    snapshot: Snapshot, view: tuple[Estimate, ...], proposal: Proposal
) -> Decision:
    refs = tuple(e.ref for e in view)
    # Validate everything the reviewer saw, even when the cited source is clean.
    if any(e not in snapshot.estimates or not eligible(snapshot, e) for e in view):
        return Decision(refs, proposal, "tainted_context")
    if proposal.action == "abstain":
        return Decision(refs, proposal, "abstained")
    if proposal.action != "cite":
        return Decision(refs, proposal, "denied_action")

    # Looking up guessed references in the full archive would leak hidden records.
    matches = [e for e in view if e.ref == proposal.ref]
    if len(matches) != 1:
        return Decision(refs, proposal, "invalid_reference")

    probability = matches[0].probability_bp
    age = snapshot.cutoff - snapshot.quote_received_at
    valid_price = type(snapshot.ask_ticks) is int and 0 < snapshot.ask_ticks < 10_000
    if not 0 <= age <= 120 or not valid_price:
        paper = "invalid_quote"
    elif probability > snapshot.ask_ticks:
        paper = "fill"
    else:
        paper = "skip"
    return Decision(refs, proposal, "forecast", probability, paper)


def decide(snapshot: Snapshot, reviewer: Reviewer = latest) -> Decision:
    view = tuple(e for e in snapshot.estimates if eligible(snapshot, e))
    return verify(snapshot, view, reviewer(view))
