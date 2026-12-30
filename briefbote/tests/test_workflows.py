"""The workflows install every tool in one exact version and fetch other code at one commit, read without a bench."""

import re
from pathlib import Path
from unittest import TestCase

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
PIP_INSTALL = re.compile(r"pip install (?P<arguments>[^\n]+)")
PINNED_PACKAGE = re.compile(r"[A-Za-z0-9_.-]+==\d[\w.]*")
USES = re.compile(r"uses: [\w./-]+@(?P<ref>\S+)")
REF = re.compile(r"^\s+ref: (?P<ref>\S+)", re.MULTILINE)
COMMIT = re.compile(r"[0-9a-f]{40}")


class WorkflowPinsTest(TestCase):
	def workflows(self) -> list[tuple[str, str]]:
		found = [(path.name, path.read_text(encoding="utf-8")) for path in sorted(WORKFLOWS.glob("*.yml"))]
		self.assertEqual([name for name, _ in found], ["linters.yml", "security.yml", "tests.yml"])
		return found

	def test_every_tool_is_installed_in_an_exact_version(self):
		for name, workflow in self.workflows():
			for match in PIP_INSTALL.finditer(workflow):
				arguments = match["arguments"].split()
				packages = [
					argument
					for index, argument in enumerate(arguments)
					if not argument.startswith("-") and (index == 0 or arguments[index - 1] != "-r")
				]
				with self.subTest(workflow=name, install=match[0]):
					self.assertTrue(packages or "-r" in arguments)
					for package in packages:
						self.assertRegex(package, PINNED_PACKAGE)

	def test_actions_and_other_repositories_come_at_one_commit(self):
		"""Rules a scan applies, such as the semgrep rules of Frappe, are code that decides whether the scan passes."""
		for name, workflow in self.workflows():
			with self.subTest(workflow=name):
				self.assertNotIn("git clone", workflow)
				for match in (*USES.finditer(workflow), *REF.finditer(workflow)):
					self.assertRegex(match["ref"], COMMIT)

	def test_the_semgrep_rules_come_from_their_repositories(self):
		linters = dict(self.workflows())["linters.yml"]
		self.assertIn("repository: frappe/semgrep-rules", linters)
		self.assertIn("repository: semgrep/semgrep-rules", linters)
		self.assertNotIn("--config r/", linters)

	def test_erpnext_germany_comes_at_its_release_tag_checked_against_its_commit(self):
		"""The site job proves the Geschäftsbrief with the Business Letter of erpnext_germany at one release."""
		tests = dict(self.workflows())["tests.yml"]
		self.assertRegex(tests, r"ERPNEXT_GERMANY_TAG: v16\.\d+\.\d+\n")
		self.assertRegex(tests, r"ERPNEXT_GERMANY_COMMIT: [0-9a-f]{40}\n")
		self.assertIn('--branch "$ERPNEXT_GERMANY_TAG"', tests)
		self.assertIn(
			'test "$(git -C apps/erpnext_germany rev-parse HEAD)" = "$ERPNEXT_GERMANY_COMMIT"', tests
		)

	def test_erpnext_germany_is_the_release_of_the_image(self):
		"""The Geschäftsbrief is proven against the Business Letter that sites run, so the pin follows the release
		of erpnext_germany in the image of a site; the commit is the one the tag points to."""
		tests = dict(self.workflows())["tests.yml"]
		self.assertIn("ERPNEXT_GERMANY_TAG: v16.7.0\n", tests)
		self.assertIn("ERPNEXT_GERMANY_COMMIT: cab04effdba0b766638956a6c2d938bbee8d11b4\n", tests)

	def test_the_site_job_checks_the_site_without_and_with_erpnext_germany(self):
		tests = dict(self.workflows())["tests.yml"]
		without = tests.index("optional_parts.check --kwargs \"{'expected': False}\"")
		installed = tests.index("install-app erpnext_germany")
		self.assertLess(without, installed)
		self.assertLess(tests.index("run-tests --app briefbote"), installed)
		self.assertLess(
			installed, tests.index("run-tests --module briefbote.tests.test_business_letter_printing")
		)
		self.assertLess(installed, tests.index("uninstall-app erpnext_germany"))

	def test_eu_einvoice_is_the_release_of_the_image_checked_against_its_commit(self):
		"""The e-invoice of a debited invoice is compared against the eu_einvoice that sites run."""
		tests = dict(self.workflows())["tests.yml"]
		self.assertIn("EU_EINVOICE_TAG: v16.5.0\n", tests)
		self.assertIn("EU_EINVOICE_COMMIT: aca0087695ba06f8a5f4dc3318e6fd161149bded\n", tests)
		self.assertIn('--branch "$EU_EINVOICE_TAG"', tests)
		self.assertIn('test "$(git -C apps/eu_einvoice rev-parse HEAD)" = "$EU_EINVOICE_COMMIT"', tests)

	def test_forderungsbote_comes_at_a_commit_of_its_main_branch(self):
		tests = dict(self.workflows())["tests.yml"]
		self.assertEqual(tests.count("FORDERUNGSBOTE_COMMIT: efe986445818f04007b85354fc36e432a18781fc\n"), 2)
		self.assertEqual(tests.count("FORDERUNGSBOTE_BRANCH: main\n"), 2)
		self.assertEqual(tests.count('checkout --quiet "$FORDERUNGSBOTE_COMMIT"'), 2)

	def test_the_site_job_checks_the_site_without_forderungsbote_before_it_installs_it(self):
		tests = dict(self.workflows())["tests.yml"]
		site = tests[: tests.index("\n  upgrade:")]
		without = site.index("execute briefbote.tests.without_forderungsbote.check")
		installed = site.index("install-app forderungsbote")
		self.assertLess(without, installed)
		self.assertLess(installed, site.index("run-tests --app briefbote"))

	def test_the_upgrade_job_starts_from_the_last_briefbote_that_kept_sepa_direct_debit(self):
		tests = dict(self.workflows())["tests.yml"]
		upgrade = tests[tests.index("\n  upgrade:") :]
		self.assertIn("BRIEFBOTE_BEFORE_COMMIT: 8038c10ee1ca68f852ea9a7350dd40c87ca34308\n", upgrade)
		self.assertIn("order: [briefbote-first, forderungsbote-first, briefbote-alone]", upgrade)
		steps = [
			"install-app eu_einvoice",
			"upgrade_receivables.before",
			'checkout --quiet "$BRIEFBOTE_NEW_COMMIT"',
			"bench --site test_site migrate",
			"upgrade_receivables.after",
			"uninstall-app briefbote",
			"from briefbote.tests.upgrade_receivables import kept",
		]
		positions = [upgrade.index(step) for step in steps]
		self.assertEqual(positions, sorted(positions))
