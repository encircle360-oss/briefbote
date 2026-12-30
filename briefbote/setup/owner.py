"""Whether Briefbote can read from Forderungsbote, decided from what Forderungsbote says of itself: its function
forderungsbote.api.describe() names the interface it speaks and its functions (docs/en/interfaces.md of
Forderungsbote). Within one interface number functions may be added, none removed or changed, so Briefbote checks
the number and the functions it calls instead of probing fields or signatures.
"""

APP = "forderungsbote"
INTERFACE = 1
# The functions of forderungsbote.api the printouts call.
NEEDED = ("describe", "is_sepa_direct_debit", "reference_rate_title")
ABSENT = "absent"
TOO_OLD = "too old"
READY = "ready"


def state(installed: bool, description: dict | None) -> str:
	"""absent: not installed; too old: installed but without describe(), with another interface or without a function
	Briefbote needs; ready otherwise."""
	if not installed:
		return ABSENT
	if not description or description.get("interface") != INTERFACE:
		return TOO_OLD
	if not set(NEEDED) <= set(description.get("functions") or ()):
		return TOO_OLD
	return READY
