
from django.test import SimpleTestCase

from repositories.services.dependency_parser import DependencyParser


class DependencyParserTests(SimpleTestCase):


    def test_poetry_lock_preserves_runtime_and_development_groups(self):

        content = """
        [[package]]
        name = "django"
        version = "5.2.8"
        groups = ["main"]

        [[package]]
        name = "pytest"
        version = "8.3.4"
        groups = ["dev"]
        """

        result = DependencyParser.parse_poetry_lock(content)

        self.assertEqual(result[0]["group"], "runtime")
        self.assertEqual(result[1]["group"], "development")

    def test_poetry_lock_preserves_custom_groups(self):

        content = """
        [[package]]
        name = "sphinx"
        version = "8.1.3"
        groups = ["docs"]
        """

        result = DependencyParser.parse_poetry_lock(content)

        self.assertEqual(
            result[0]["group"],
            "optional:docs",
        )

    def test_poetry_lock_supports_legacy_category(self):

        content = """
        [[package]]
        name = "django"
        version = "5.2.8"
        category = "main"
        """

        result = DependencyParser.parse_poetry_lock(content)

        self.assertEqual(result[0]["group"], "runtime")

    def test_parse_runtime_requirements(self):

        content = """
        requests>=2.31.0
        django==5.2
        """

        result = DependencyParser.parse_requirements(content)

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["name"], "requests")
        self.assertEqual(result[0]["version_specifier"], ">=2.31.0")
        self.assertEqual(result[1]["name"], "django")

    def test_parse_pyproject_runtime_dependencies(self):

        content = """
        [project]
        dependencies = [
            "requests>=2.31.0",
            "django==5.2"
        ]
        """

        result = DependencyParser.parse_pyproject(content)

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["group"], "runtime")
        self.assertEqual(result[1]["name"], "django")

    def test_parse_optional_dependencies(self):

        content = """
        [project]
        dependencies = ["requests>=2.31.0"]

        [project.optional-dependencies]
        dev = ["pytest>=8.0"]
        """

        result = DependencyParser.parse_pyproject(content)

        optional = [
            item for item in result
            if item["group"] == "optional:dev"
        ]

        self.assertEqual(len(optional), 1)
        self.assertEqual(optional[0]["name"], "pytest")

    def test_parse_build_dependencies(self):

        content = """
        [build-system]
        requires = ["setuptools>=68", "wheel"]
        build-backend = "setuptools.build_meta"
        """

        result = DependencyParser.parse_pyproject(content)

        build_dependencies = [
            item for item in result
            if item["group"] == "build-system"
        ]

        self.assertEqual(len(build_dependencies), 2)
        self.assertEqual(build_dependencies[0]["name"], "setuptools")

    def test_parse_version_constraints(self):

        content = """
        [project]
        dependencies = ["httpx>=0.25,<1.0"]
        """

        result = DependencyParser.parse_pyproject(content)

        self.assertEqual(
            result[0]["version_specifier"],
            "<1.0,>=0.25",
        )

    def test_parse_environment_markers(self):

        content = """
        [project]
        dependencies = [
            "requests>=2.0; python_version >= '3.8'"
        ]
        """

        result = DependencyParser.parse_pyproject(content)

        self.assertIsNotNone(result[0]["marker"])
        self.assertTrue(result[0]["is_applicable"])


    def test_extracts_exact_pinned_version(self):

        result = DependencyParser.parse_requirements(
            "Django==4.2.10"
        )

        self.assertEqual(
            result[0]["exact_version"],
            "4.2.10",
        )

    def test_version_range_has_no_exact_version(self):

        result = DependencyParser.parse_requirements(
            "Django>=4.2,<5.0"
        )

        self.assertIsNone(
            result[0]["exact_version"]
        )

    def test_compatible_release_has_no_exact_version(self):

        result = DependencyParser.parse_requirements(
            "Django~=4.2.0"
        )

        self.assertIsNone(
            result[0]["exact_version"]
        )


    def test_parses_poetry_lock_packages(self):

        content = """
        [[package]]
        name = "django"
        version = "5.2.8"
        description = "A web framework"

        [[package]]
        name = "requests"
        version = "2.32.5"
        description = "HTTP library"
        """

        result = DependencyParser.parse_poetry_lock(content)

        self.assertEqual(len(result), 2)

        self.assertEqual(result[0]["name"], "django")
        self.assertEqual(result[0]["exact_version"], "5.2.8")

        self.assertEqual(result[1]["name"], "requests")
        self.assertEqual(result[1]["exact_version"], "2.32.5")

    def test_empty_poetry_lock(self):

        result = DependencyParser.parse_poetry_lock(
            'lock-version = "2.0"'
        )

        self.assertEqual(result, [])
