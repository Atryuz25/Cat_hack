# The one module that is expensive to fix later (Build Spec S1). pytest -- state machine only.

import pytest
from state_machine import (
    AVAILABLE, ALLOCATED, IN_TRANSIT, IN_USE, OVERDUE, IN_SERVICE, STATES,
    can_transition, transition, InvalidTransition,
)


def test_exactly_six_states():
    assert STATES == {AVAILABLE, ALLOCATED, IN_TRANSIT, IN_USE, OVERDUE, IN_SERVICE}
    assert "FLAGGED" not in STATES   # Build Spec S0: FLAGGED is a derived attribute, not a state


@pytest.mark.parametrize("frm,to", [
    (AVAILABLE, ALLOCATED),
    (AVAILABLE, IN_SERVICE),
    (ALLOCATED, IN_TRANSIT),
    (ALLOCATED, AVAILABLE),
    (IN_TRANSIT, IN_USE),
    (IN_TRANSIT, AVAILABLE),
    (IN_USE, AVAILABLE),
    (IN_USE, OVERDUE),
    (OVERDUE, AVAILABLE),
    (IN_SERVICE, AVAILABLE),
])
def test_legal_transitions(frm, to):
    assert can_transition(frm, to)
    assert transition(frm, to) == to


@pytest.mark.parametrize("frm,to", [
    (AVAILABLE, IN_TRANSIT),
    (AVAILABLE, IN_USE),
    (AVAILABLE, OVERDUE),
    (ALLOCATED, IN_USE),
    (ALLOCATED, OVERDUE),
    (ALLOCATED, IN_SERVICE),
    (IN_TRANSIT, OVERDUE),
    (IN_TRANSIT, ALLOCATED),
    (IN_TRANSIT, IN_SERVICE),
    (IN_USE, IN_TRANSIT),
    (IN_USE, ALLOCATED),
    (IN_USE, IN_SERVICE),
    (OVERDUE, IN_USE),
    (OVERDUE, IN_TRANSIT),
    (OVERDUE, ALLOCATED),
    (IN_SERVICE, IN_USE),
    (IN_SERVICE, ALLOCATED),
    (IN_SERVICE, IN_TRANSIT),
    (IN_SERVICE, OVERDUE),
])
def test_illegal_transitions_rejected(frm, to):
    assert not can_transition(frm, to)
    with pytest.raises(InvalidTransition):
        transition(frm, to)


def test_unknown_state_rejected():
    assert not can_transition("FLAGGED", AVAILABLE)
    assert not can_transition(AVAILABLE, "FLAGGED")
    assert not can_transition("BOGUS", "ALSO_BOGUS")


def test_check_in_only_from_transit():
    # Check-In = rental START (Build Spec S11 gotcha 1). A machine can only be
    # checked in while it is IN_TRANSIT -- never straight from AVAILABLE or ALLOCATED.
    assert can_transition(IN_TRANSIT, IN_USE)
    assert not can_transition(AVAILABLE, IN_USE)
    assert not can_transition(ALLOCATED, IN_USE)


def test_check_out_only_from_in_use_or_overdue():
    # Check-Out = rental END. Reachable from IN_USE (on time) or OVERDUE (late).
    assert can_transition(IN_USE, AVAILABLE)
    assert can_transition(OVERDUE, AVAILABLE)


def test_in_transit_to_available_is_a_recall_not_a_checkout():
    # IN_TRANSIT -> AVAILABLE exists for a dispatch recalled before arrival, distinct
    # from a check-out. Routers must not call this path from the checkout endpoint.
    assert can_transition(IN_TRANSIT, AVAILABLE)
