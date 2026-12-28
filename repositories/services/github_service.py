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
    @staticmethod
    def get_file_metadata(
        owner: str,
        repo: str,
        path: str,
        branch: str,
    ) -> dict:

        encoded_path = quote(path, safe="/")

        url = (
            f"{GitHubService.BASE_URL}/repos/"
            f"{owner}/{repo}/contents/{encoded_path}"
        )

        response = requests.get(
            url,
            headers=GitHubService.HEADERS,
            params={"ref": branch},
            timeout=15,
        )

        if response.status_code == 409:
            raise ValueError(
                "GitHub rejected the update because the file changed concurrently."
            )

        if response.status_code == 422:
            raise ValueError(
                "GitHub rejected the update. The file SHA may be outdated or the request may be invalid."
            )

        response.raise_for_status()

        data = response.json()

        if data.get("type") != "file":
            raise ValueError(
                "The requested GitHub path is not a file."
            )

        if not data.get("sha"):
            raise ValueError(
                "GitHub did not return the file SHA."
            )

        return {
            "name": data["name"],
            "path": data["path"],
            "sha": data["sha"],
            "size": data.get("size", 0),
            "html_url": data.get("html_url"),
        }

    @staticmethod
    def get_file_content(owner, repo, path, branch):
        encoded_path = quote(path, safe="/")

        url = (
            f"https://api.github.com/repos/{owner}/{repo}"
            f"/contents/{encoded_path}"
        )

        response = requests.get(
            url,
            headers=GitHubService.HEADERS,
            params={"ref": branch},
            timeout=15,
        )

        response.raise_for_status()

        file_data = response.json()

        if file_data.get("encoding") != "base64":
            raise ValueError("GitHub did not return base64 file content.")

        import base64

        return base64.b64decode(file_data["content"]).decode("utf-8")

    @staticmethod
    def get_latest_file_commit(
        owner: str,
        repo: str,
        path: str,
        branch: str,
        expected_file_sha: str,
    ) -> dict:

        url = (
            f"{GitHubService.BASE_URL}/repos/"
            f"{owner}/{repo}/commits"
        )

        response = requests.get(
            url,
            headers=GitHubService.HEADERS,
            params={
                "path": path,
                "sha": branch,
                "per_page": 1,
            },
            timeout=15,
        )

        response.raise_for_status()

        commits = response.json()

        if not commits:
            raise ValueError(
                "No GitHub commit was found for the dependency file."
            )

        commit_sha = commits[0]["sha"]

        commit_url = (
            f"{GitHubService.BASE_URL}/repos/"
            f"{owner}/{repo}/commits/{commit_sha}"
        )

        commit_response = requests.get(
            commit_url,
            headers=GitHubService.HEADERS,
            timeout=15,
        )

        commit_response.raise_for_status()

        commit_data = commit_response.json()

        for changed_file in commit_data.get("files", []):
            if (
                changed_file.get("filename") == path
                and changed_file.get("sha") == expected_file_sha
            ):
                return {
                    "commit_sha": commit_data["sha"],
                    "commit_url": commit_data["html_url"],
                }

        raise ValueError(
            "Could not verify the commit associated with the current file content."
        )

    @staticmethod
    def update_file(
        owner: str,
        repo: str,
        path: str,
        branch: str,
        content: str,
        sha: str,
        commit_message: str,
    ) -> dict:

        import base64

        if not all([
            owner,
            repo,
            path,
            branch,
            sha,
            commit_message,
        ]):
            raise ValueError(
                "Repository, path, branch, SHA, and commit message are required."
            )

        if not isinstance(content, str):
            raise ValueError("File content must be a string.")

        if not os.getenv("GITHUB_TOKEN"):
            raise ValueError(
                "GITHUB_TOKEN is required to update GitHub files."
            )

        encoded_path = quote(path, safe="/")

        url = (
            f"{GitHubService.BASE_URL}/repos/"
            f"{owner}/{repo}/contents/{encoded_path}"
        )

        encoded_content = base64.b64encode(
            content.encode("utf-8")
        ).decode("utf-8")

        payload = {
            "message": commit_message,
            "content": encoded_content,
            "sha": sha,
            "branch": branch,
        }

        response = requests.put(
            url,
            headers=GitHubService.HEADERS,
            json=payload,
            timeout=30,
        )

        if response.status_code == 409:
            raise ValueError(
                "GitHub rejected the update because the file changed concurrently."
            )

        if response.status_code == 422:
            raise ValueError(
                "GitHub rejected the update. The file SHA may be outdated or the request may be invalid."
            )

        response.raise_for_status()

        data = response.json()

        return {
            "path": data["content"]["path"],
            "file_sha": data["content"]["sha"],
            "commit_sha": data["commit"]["sha"],
            "commit_url": data["commit"]["html_url"],
        }
