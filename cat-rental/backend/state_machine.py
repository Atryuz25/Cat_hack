# state_machine.py -- TRANSITIONS, can_transition(). Owner: A.
# Six states only (Build Spec S0 model correction). FLAGGED is a derived attribute,
# never a state -- a flagged in-use machine is still IN_USE.

AVAILABLE = "AVAILABLE"
ALLOCATED = "ALLOCATED"
IN_TRANSIT = "IN_TRANSIT"
IN_USE = "IN_USE"
OVERDUE = "OVERDUE"
IN_SERVICE = "IN_SERVICE"

STATES = {AVAILABLE, ALLOCATED, IN_TRANSIT, IN_USE, OVERDUE, IN_SERVICE}

# Every guarded edge in the system. Nothing outside this table is a legal transition.
TRANSITIONS = {
    AVAILABLE:  {ALLOCATED, IN_SERVICE},
    ALLOCATED:  {IN_TRANSIT, AVAILABLE},          # dispatch, or request cancelled pre-dispatch
    IN_TRANSIT: {IN_USE, AVAILABLE},               # check-in, or recalled before arrival
    IN_USE:     {AVAILABLE, OVERDUE},              # on-time check-out, or return date passed
    OVERDUE:    {AVAILABLE},                       # late check-out
    IN_SERVICE: {AVAILABLE},                       # service complete
}


class InvalidTransition(Exception):
    pass


def can_transition(frm: str, to: str) -> bool:
    if frm not in STATES or to not in STATES:
        return False
    return to in TRANSITIONS.get(frm, set())


def transition(frm: str, to: str) -> str:
    """Returns the new state, or raises InvalidTransition. Callers apply the
    return value to Equipment.status -- this function never touches the DB."""
    if not can_transition(frm, to):
        raise InvalidTransition(f"{frm} -> {to} is not a legal transition")
    return to
