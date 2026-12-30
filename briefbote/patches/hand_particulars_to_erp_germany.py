"""Hand the particulars of the company that the Einstellungen Geschäftspost kept to ERP-Germany, once, after the files
of the apps are synced, the way ERP-Germany documents a sister app's move, stepping aside while Steuerbote has yet to
move its own (briefbote/briefbote/identity_handover.py)."""

from briefbote.briefbote import identity_handover


def execute():
	identity_handover.execute(step_aside=True)
