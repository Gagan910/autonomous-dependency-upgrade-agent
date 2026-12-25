from django.test import SimpleTestCase

from repositories.services.constraint_change_service import (
    ConstraintChangeService,
)


class ConstraintChangeServiceTests(SimpleTestCase):

    def setUp(self):
        self.service = ConstraintChangeService()

    def test_proposes_exact_version_constraint(self):
        result = self.service.propose_constraint_change(
            package_name="Sphinx",
            current_constraint="==7.2.6",
            proposed_version="9.2.0",
        )

        self.assertEqual(result["package"], "Sphinx")
        self.assertEqual(result["current_constraint"], "==7.2.6")
        self.assertEqual(result["proposed_constraint"], "==9.2.0")
        self.assertTrue(result["requires_approval"])
        self.assertFalse(result["approved"])
        self.assertFalse(result["repository_modified"])

    def test_rejects_missing_package_name(self):
        with self.assertRaises(ValueError):
            self.service.propose_constraint_change(
                package_name="",
                current_constraint="==7.2.6",
                proposed_version="9.2.0",
            )

    def test_rejects_invalid_proposed_version(self):
        with self.assertRaises(ValueError):
            self.service.propose_constraint_change(
                package_name="Sphinx",
                current_constraint="==7.2.6",
                proposed_version="invalid-version",
            )

    def test_rejects_invalid_current_constraint(self):
        with self.assertRaises(ValueError):
            self.service.propose_constraint_change(
                package_name="Sphinx",
                current_constraint="=>7.2.6",
                proposed_version="9.2.0",
            )
            
    def test_rejects_whitespace_only_package_name(self):
        with self.assertRaises(ValueError):
            self.service.propose_constraint_change(
                package_name="   ",
                current_constraint="==7.2.6",
                proposed_version="9.2.0",
            )

    def test_rejects_missing_proposed_version(self):
        with self.assertRaises(ValueError):
            self.service.propose_constraint_change(
                package_name="Sphinx",
                current_constraint="==7.2.6",
                proposed_version="",
            )