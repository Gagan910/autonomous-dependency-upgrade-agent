
from typing import TypedDict, Optional, List, Dict, Any


class DependencyAgentState(TypedDict, total=False):
    repository_id: int
    repository_name: str

    dependencies: List[Dict[str, Any]]

    vulnerabilities: List[Dict[str, Any]]
    dependency_conflicts: List[Dict[str, Any]]

    upgrade_candidates: List[Dict[str, Any]]

    analysis_status: str
    requires_upgrade: bool

    errors: List[str]
