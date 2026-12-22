import hashlib
import os
import re
import uuid

from pathlib import Path
from urllib.parse import urlparse

import requests


class ArtifactDownloadService:
    ALLOWED_HOST = "files.pythonhosted.org"
    MAX_FILE_SIZE = 100 * 1024 * 1024
    CHUNK_SIZE = 1024 * 1024

    def __init__(self, timeout=30):
        self.timeout = timeout

    def _validate_artifact_metadata(self, artifact):
        if not isinstance(artifact, dict):
            raise ValueError("Artifact metadata must be a dictionary.")

        filename = artifact.get("filename")
        url = artifact.get("url")
        expected_hash = artifact.get("sha256")
        expected_size = artifact.get("size")

        if (
            not isinstance(filename, str)
            or not filename
            or filename in {".", ".."}
            or Path(filename).name != filename
            or "/" in filename
            or "\\" in filename
        ):
            raise ValueError("Invalid artifact filename.")

        if not filename.lower().endswith(".whl"):
            raise ValueError("Only wheel artifacts are supported.")

        if not url:
            raise ValueError("Artifact download URL is missing.")

        parsed_url = urlparse(url)

        if (
            parsed_url.scheme != "https"
            or parsed_url.hostname != self.ALLOWED_HOST
            or parsed_url.port not in (None, 443)
            or parsed_url.username is not None
            or parsed_url.password is not None
        ):
            raise ValueError("Untrusted artifact download URL.")

        if not expected_hash or not re.fullmatch(
            r"[a-fA-F0-9]{64}",
            expected_hash,
        ):
            raise ValueError("Invalid SHA-256 checksum metadata.")

        if (
            not isinstance(expected_size, int)
            or isinstance(expected_size, bool)
            or expected_size <= 0
            or expected_size > self.MAX_FILE_SIZE
        ):
            raise ValueError("Invalid artifact file size.")

        return filename, url, expected_hash.lower(), expected_size

    def download_wheel(self, artifact, wheelhouse_path):
        filename, url, expected_hash, expected_size = (
            self._validate_artifact_metadata(artifact)
        )

        wheelhouse_path = Path(wheelhouse_path).resolve()

        if not wheelhouse_path.is_dir():
            raise ValueError("Wheelhouse directory does not exist.")

        destination = wheelhouse_path / filename

        if destination.exists():
            raise ValueError("Artifact already exists in wheelhouse.")

        temporary_path = (
            wheelhouse_path / f".{uuid.uuid4().hex}.part"
        )

        response = None

        try:
            response = requests.get(
                url,
                stream=True,
                timeout=self.timeout,
                allow_redirects=False,
            )

            if response.status_code != 200:
                raise ValueError(
                    f"Artifact download failed with HTTP "
                    f"status {response.status_code}."
                )

            content_length = response.headers.get("Content-Length")

            if content_length is not None:
                try:
                    actual_content_length = int(content_length)
                except (TypeError, ValueError) as exc:
                    raise ValueError(
                        "Invalid Content-Length header."
                    ) from exc

                if actual_content_length != expected_size:
                    raise ValueError(
                        "Downloaded artifact size does not match metadata."
                    )

            digest = hashlib.sha256()
            downloaded_size = 0

            with temporary_path.open("xb") as output_file:
                for chunk in response.iter_content(
                    chunk_size=self.CHUNK_SIZE
                ):
                    if not chunk:
                        continue

                    downloaded_size += len(chunk)

                    if downloaded_size > self.MAX_FILE_SIZE:
                        raise ValueError(
                            "Artifact exceeds maximum allowed file size."
                        )

                    if downloaded_size > expected_size:
                        raise ValueError(
                            "Downloaded artifact exceeds expected size."
                        )

                    digest.update(chunk)
                    output_file.write(chunk)

            if downloaded_size != expected_size:
                raise ValueError(
                    "Downloaded artifact size does not match metadata."
                )

            if digest.hexdigest() != expected_hash:
                raise ValueError(
                    "Artifact SHA-256 checksum verification failed."
                )

            try:
                os.link(temporary_path, destination)
            except FileExistsError as exc:
                raise ValueError(
                    "Artifact already exists in wheelhouse."
                ) from exc

            temporary_path.unlink()

            return {
                "success": True,
                "filename": filename,
                "path": destination,
                "size": downloaded_size,
                "sha256": digest.hexdigest(),
            }

        finally:
            if response is not None:
                response.close()

            if temporary_path.exists():
                temporary_path.unlink()