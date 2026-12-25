from repositories.agents.nodes import (
    load_repository,
    load_repository_dependencies,
)


class RepositoryAgent:

    @staticmethod
    def load_repository_metadata(state: dict) -> dict:
        return load_repository(state)

    @staticmethod
    def discover_dependencies(state: dict) -> dict:
        return load_repository_dependencies(state)