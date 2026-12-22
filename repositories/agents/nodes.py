
from repositories.agents.state import DependencyAgentState
from repositories.models import Repository
from django.core.exceptions import ObjectDoesNotExist

def validate_repository_input(
    state: DependencyAgentState,
) -> dict:
    """
    Validate the repository information before analysis begins.
    """

    repository_id = state.get("repository_id")
    errors = list(state.get("errors", []))

    if (
        not isinstance(repository_id, int)
        or isinstance(repository_id, bool)
        or repository_id <= 0
    ):
        errors.append(
            "A valid positive repository ID is required."
        )

        return {
            "analysis_status": "failed",
            "requires_upgrade": False,
            "errors": errors,
        }

    return {
        "analysis_status": "input_validated",
        "errors": errors,
    }


def route_after_validation(state: DependencyAgentState) -> str:
    """
    Decide the next graph node based on repository validation.
    """

    if state.get("analysis_status") == "input_validated":
        return "continue"

    return "error"


def load_repository(state: DependencyAgentState) -> dict:
    """
    Retrieve repository metadata from the Django database.
    """

    repository_id = state.get("repository_id")

    try:
        repository = Repository.objects.get(
            id=repository_id,
            is_active=True,
        )

    except Repository.DoesNotExist:
        return {
            "analysis_status": "failed",
            "errors": [
                *state.get("errors", []),
                f"Active repository with ID {repository_id} was not found.",
            ],
        }

    return {
        "repository_name": repository.full_name,
        "analysis_status": "repository_loaded",
        "errors": state.get("errors", []),
    }
