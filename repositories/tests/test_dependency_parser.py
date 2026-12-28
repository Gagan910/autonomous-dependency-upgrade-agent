
from django.test import SimpleTestCase
from packaging.markers import default_environment

from repositories.services.dependency_parser import DependencyParser


class DependencyParserTests(SimpleTestCase):

    def test_uv_lock_normalizes_package_names_canonically(self):

        content = """
        version = 1

        [[package]]
        name = "my-project"
        version = "0.1.0"
        source = { editable = "." }
        dependencies = [
            { name = "Scikit.Learn" }
        ]

        [[package]]
        name = "scikit_learn"
        version = "1.5.2"
        source = { registry = "https://pypi.org/simple" }
        """

        result = DependencyParser.parse_uv_lock(content)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["name"], "scikit_learn")
        self.assertEqual(result[0]["exact_version"], "1.5.2")

    def parse_uv_lock_with_environment(self, content, environment):
        original_environment = default_environment

        try:
            import repositories.services.dependency_parser as parser_module

            parser_module.default_environment = lambda: environment.copy()

            return DependencyParser.parse_uv_lock(content)

        finally:
            parser_module.default_environment = original_environment

    def test_uv_resolution_marker_applies_on_windows(self):

        content = """
        version = 1

        [[package]]
        name = "example-package"
        version = "1.0.0"
        source = { registry = "https://pypi.org/simple" }
        resolution-markers = ["sys_platform == 'win32'"]
        """

        environment = default_environment()
        environment["sys_platform"] = "win32"

        result = self.parse_uv_lock_with_environment(
            content,
            environment,
        )

        self.assertTrue(result[0]["is_applicable"])

    def test_uv_resolution_marker_does_not_apply_on_linux(self):

        content = """
        version = 1

        [[package]]
        name = "example-package"
        version = "1.0.0"
        source = { registry = "https://pypi.org/simple" }
        resolution-markers = ["sys_platform == 'win32'"]
        """

        environment = default_environment()
        environment["sys_platform"] = "linux"

        result = self.parse_uv_lock_with_environment(
            content,
            environment,
        )

        self.assertFalse(result[0]["is_applicable"])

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


    def test_parses_uv_lock_packages(self):

        content = """
        version = 1

        [[package]]
        name = "django"
        version = "5.2.8"
        source = { registry = "https://pypi.org/simple" }

        [[package]]
        name = "requests"
        version = "2.32.5"
        source = { registry = "https://pypi.org/simple" }
        """

        result = DependencyParser.parse_uv_lock(content)

        self.assertEqual(len(result), 2)

        self.assertEqual(result[0]["name"], "django")
        self.assertEqual(result[0]["exact_version"], "5.2.8")
        self.assertEqual(result[0]["version_specifier"], "==5.2.8")
        self.assertEqual(result[0]["source"], "uv.lock")
        self.assertEqual(result[0]["group"], "unknown")

        self.assertEqual(result[1]["name"], "requests")
        self.assertEqual(result[1]["exact_version"], "2.32.5")

    def test_empty_uv_lock(self):

        content = """
        version = 1
        revision = 3
        """

        result = DependencyParser.parse_uv_lock(content)

        self.assertEqual(result, [])
        
    
    def test_uv_lock_excludes_workspace_root_package(self):

        content = """
        version = 1

        [[package]]
        name = "my-project"
        version = "0.1.0"
        source = { editable = "." }
        dependencies = [
            { name = "requests" }
        ]

        [[package]]
        name = "requests"
        version = "2.32.5"
        source = { registry = "https://pypi.org/simple" }
        """

        result = DependencyParser.parse_uv_lock(content)

        package_names = [item["name"] for item in result]

        self.assertNotIn("my-project", package_names)
        self.assertIn("requests", package_names)


    def test_uv_lock_classifies_development_and_transitive_dependencies(self):

        content = """
        version = 1

        [[package]]
        name = "my-project"
        version = "0.1.0"
        source = { editable = "." }

        [package.dev-dependencies]
        dev = [
            { name = "pytest" }
        ]

        [[package]]
        name = "pytest"
        version = "8.3.4"
        source = { registry = "https://pypi.org/simple" }
        dependencies = [
            { name = "pluggy" }
        ]

        [[package]]
        name = "pluggy"
        version = "1.5.0"
        source = { registry = "https://pypi.org/simple" }
        """

        result = DependencyParser.parse_uv_lock(content)

        dependencies = {
            item["name"]: item["group"]
            for item in result
        }

        self.assertNotIn("my-project", dependencies)
        self.assertEqual(dependencies["pytest"], "development:dev")
        self.assertEqual(dependencies["pluggy"], "development:dev")


    def test_uv_lock_evaluates_windows_environment_marker(self):

        content = """
        version = 1

        [[package]]
        name = "my-project"
        version = "0.1.0"
        source = { editable = "." }
        dependencies = [
            { name = "colorama", marker = "sys_platform == 'win32'" }
        ]

        [[package]]
        name = "colorama"
        version = "0.4.6"
        source = { registry = "https://pypi.org/simple" }
        """

        result = DependencyParser.parse_uv_lock(content)

        colorama = next(
            item for item in result
            if item["name"] == "colorama"
        )

        self.assertEqual(
            colorama["marker"],
            "sys_platform == 'win32'",
        )
        self.assertEqual(
            colorama["is_applicable"],
            default_environment()["sys_platform"] == "win32",
        )


    def test_uv_lock_propagates_parent_markers_to_transitive_dependencies(self):

        content = """
        version = 1

        [[package]]
        name = "my-project"
        version = "0.1.0"
        source = { editable = "." }
        dependencies = [
            { name = "parent-package", marker = "sys_platform == 'win32'" }
        ]

        [[package]]
        name = "parent-package"
        version = "1.0.0"
        source = { registry = "https://pypi.org/simple" }
        dependencies = [
            { name = "child-package" }
        ]

        [[package]]
        name = "child-package"
        version = "2.0.0"
        source = { registry = "https://pypi.org/simple" }
        """

        result = DependencyParser.parse_uv_lock(content)

        child = next(
            item for item in result
            if item["name"] == "child-package"
        )

        self.assertEqual(
            child["marker"],
            "sys_platform == 'win32'",
        )
        self.assertEqual(
            child["is_applicable"],
            default_environment()["sys_platform"] == "win32",
        )


    def test_uv_lock_combines_parent_and_child_environment_markers(self):

        
        content = """
        version = 1

        [[package]]
        name = "my-project"
        version = "0.1.0"
        source = { editable = "." }
        dependencies = [
            { name = "parent-package", marker = "python_version >= '3.10'" }
        ]

        [[package]]
        name = "parent-package"
        version = "1.0.0"
        source = { registry = "https://pypi.org/simple" }
        dependencies = [
            { name = "child-package", marker = "sys_platform == 'win32'" }
        ]

        [[package]]
        name = "child-package"
        version = "2.0.0"
        source = { registry = "https://pypi.org/simple" }
        """

        result = DependencyParser.parse_uv_lock(content)

        child = next(
            item for item in result
            if item["name"] == "child-package"
        )

        self.assertEqual(
            child["marker"],
            "(python_version >= '3.10') and (sys_platform == 'win32')",
        )

        self.assertEqual(
            child["is_applicable"],
            default_environment()["sys_platform"] == "win32",
        )


    def test_uv_lock_preserves_same_package_from_different_marker_paths(self):
        content = """
        version = 1

        [[package]]
        name = "my-project"
        version = "0.1.0"
        source = { editable = "." }
        dependencies = [
            { name = "windows-parent", marker = "sys_platform == 'win32'" },
            { name = "linux-parent", marker = "sys_platform == 'linux'" }
        ]

        [[package]]
        name = "windows-parent"
        version = "1.0.0"
        source = { registry = "https://pypi.org/simple" }
        dependencies = [
            { name = "shared-package" }
        ]

        [[package]]
        name = "linux-parent"
        version = "1.0.0"
        source = { registry = "https://pypi.org/simple" }
        dependencies = [
            { name = "shared-package" }
        ]

        [[package]]
        name = "shared-package"
        version = "2.0.0"
        source = { registry = "https://pypi.org/simple" }
        """

        result = DependencyParser.parse_uv_lock(content)

        shared = [
            item for item in result
            if item["name"] == "shared-package"
        ]

        self.assertEqual(len(shared), 2)

        markers = {item["marker"] for item in shared}

        self.assertEqual(
            markers,
            {
                "sys_platform == 'win32'",
                "sys_platform == 'linux'",
            },
        )

    def test_uv_lock_combined_markers_reject_linux_environment(self):

        content = """
        version = 1

        [[package]]
        name = "my-project"
        version = "0.1.0"
        source = { editable = "." }
        dependencies = [
            { name = "parent-package", marker = "python_version >= '3.10'" }
        ]

        [[package]]
        name = "parent-package"
        version = "1.0.0"
        source = { registry = "https://pypi.org/simple" }
        dependencies = [
            { name = "child-package", marker = "sys_platform == 'win32'" }
        ]

        [[package]]
        name = "child-package"
        version = "2.0.0"
        source = { registry = "https://pypi.org/simple" }
        """

        environment = default_environment()
        environment["sys_platform"] = "linux"
        environment["os_name"] = "posix"
        environment["platform_system"] = "Linux"

        result = self.parse_uv_lock_with_environment(
            content,
            environment,
        )

        child = next(
            item for item in result
            if item["name"] == "child-package"
        )

        self.assertFalse(child["is_applicable"])

    def test_uv_lock_skips_packages_without_name_or_version(self):

        content = """
        [[package]]
        name = "django"

        [[package]]
        version = "5.2.8"

        [[package]]
        name = "requests"
        version = "2.32.5"
        """

        result = DependencyParser.parse_uv_lock(content)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["name"], "requests")
