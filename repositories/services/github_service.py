from urllib.parse import quote

import os
import requests


class GitHubService:

    BASE_URL = "https://api.github.com"

    HEADERS = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        **(
            {"Authorization": f"Bearer {os.getenv('GITHUB_TOKEN')}"}
            if os.getenv("GITHUB_TOKEN")
            else {}
        ),
    }

    @staticmethod
    def get_repository_tree(owner: str, repo: str, branch: str) -> dict:

        encoded_branch = quote(branch, safe="")

        url = (
            f"{GitHubService.BASE_URL}/repos/"
            f"{owner}/{repo}/git/trees/{encoded_branch}"
        )

        response = requests.get(
            url,
            headers=GitHubService.HEADERS,
            params={"recursive": "1"},
            timeout=30,
        )

        response.raise_for_status()

        return response.json()
    
    @staticmethod
    def get_repository(owner: str, repo: str) -> dict:

        url = f"{GitHubService.BASE_URL}/repos/{owner}/{repo}"

        response = requests.get(
            url,
            headers=GitHubService.HEADERS,
            timeout=15,
        )

        response.raise_for_status()

        return response.json()

    @staticmethod
    def get_repository_contents(
        owner: str,
        repo: str,
        path: str = "",
    ) -> list:

        url = (
            f"{GitHubService.BASE_URL}/repos/"
            f"{owner}/{repo}/contents/{path}"
        )

        response = requests.get(
            url,
            headers=GitHubService.HEADERS,
            timeout=15,
        )

        response.raise_for_status()

        return response.json()

    @staticmethod
    def find_dependency_files(owner: str, repo: str) -> list:

        # Get the repository's default branch
        repository = GitHubService.get_repository(owner, repo)
        branch = repository["default_branch"]

        # Fetch the complete repository tree
        tree_data = GitHubService.get_repository_tree(
            owner=owner,
            repo=repo,
            branch=branch,
        )

        # Do not silently return incomplete results
        if tree_data.get("truncated"):
            raise RuntimeError(
                "GitHub returned a truncated repository tree. "
                "A complete scan requires fetching the tree recursively "
                "by directory or subtree."
            )

        supported_files = {
            "requirements.txt",
            "pyproject.toml",
            "Pipfile",
            "poetry.lock",
            "uv.lock",
        }

        dependency_files = []

        for item in tree_data.get("tree", []):

            file_name = item["path"].rsplit("/", 1)[-1]

            if (
                item["type"] == "blob"
                and file_name in supported_files
            ):

                file_path = item["path"]

                encoded_path = quote(file_path, safe="/")

                encoded_branch = quote(branch, safe="")

                download_url = (
                    f"https://raw.githubusercontent.com/"
                    f"{owner}/{repo}/{encoded_branch}/{encoded_path}"
                )

                dependency_files.append({
                    "name": file_name,
                    "path": file_path,
                    "download_url": download_url,
                    "size": item.get("size", 0),
                })

        return dependency_files


    @staticmethod
    def get_python_version_files(owner: str, repo: str) -> dict:

        repository = GitHubService.get_repository(owner, repo)
        branch = repository["default_branch"]

        tree_data = GitHubService.get_repository_tree(
            owner=owner,
            repo=repo,
            branch=branch,
        )

        if tree_data.get("truncated"):
            raise RuntimeError(
                "GitHub returned a truncated repository tree. "
                "Cannot reliably detect the Python version."
            )

        supported_files = {
            ".python-version",
            "pyproject.toml",
            "Pipfile",
            "runtime.txt",
        }

        repository_files = {}

        for item in tree_data.get("tree", []):

            if item["type"] != "blob":
                continue

            file_name = item["path"].rsplit("/", 1)[-1]

            # Initially, inspect only root-level configuration files.
            if (
                item["path"] == file_name
                and file_name in supported_files
            ):
                encoded_branch = quote(branch, safe="")
                encoded_path = quote(item["path"], safe="/")

                download_url = (
                    f"https://raw.githubusercontent.com/"
                    f"{owner}/{repo}/{encoded_branch}/{encoded_path}"
                )

                response = requests.get(
                    download_url,
                    headers=GitHubService.HEADERS,
                    timeout=15,
                )

                response.raise_for_status()

                repository_files[file_name] = response.text

        return repository_files

    @staticmethod
    def download_dependency_file(download_url: str) -> str:

        response = requests.get(
            download_url,
            headers=GitHubService.HEADERS,
            timeout=15,
        )

        response.raise_for_status()

        return response.text
