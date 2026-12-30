"""Whether Briefbote can read the legal and tax identity of a company from ERP-Germany, decided from what ERP-Germany
says of itself: erp_germany.identity.describe() names the interface it speaks, its functions and whether the fields of
the identity exist on the Company yet (docs/schnittstellen.md of ERP-Germany). Within one interface number functions
may be added, none removed or changed, so Briefbote checks the number and the functions it calls instead of probing
fields.
"""

APP = "erp_germany"
INTERFACE = 1
# The functions of erp_germany.identity the printouts call.
NEEDED = ("legal_block", "vat_id", "is_small_business")
ABSENT = "absent"
TOO_OLD = "too old"
NOT_SET_UP = "not set up"
READY = "ready"


def state(installed: bool, description: dict | None) -> str:
	"""absent: not installed; too old: installed but without describe(), with another interface or without a function
	Briefbote needs, as every release before the identity; not set up: the fields of the identity are not on the
	Company yet; ready otherwise."""
	if not installed:
		return ABSENT
	if not description or description.get("interface") != INTERFACE:
		return TOO_OLD
	if not set(NEEDED) <= set(description.get("functions") or ()):
		return TOO_OLD
	if not description.get("schema"):
		return NOT_SET_UP
	return READY
