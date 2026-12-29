"""Give each table of base rates the shipped rates it lacks, among them the rate from 1 January 2027; migrate does the
same each time after this patch."""

from briefbote.briefbote.base_rates import add_published


def execute():
	add_published()
