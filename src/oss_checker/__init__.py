"""oss-eligibility-checker.

A dependency-light CLI that compares public GitHub signals against the
published criteria of the Claude for Open Source and Codex for Open Source
programs. It never claims that approval is guaranteed.
"""

__version__ = "0.1.1"

from .api import check_eligibility
from .criteria import Criterion, ManualInputs, ProgramReport
from .github_api import GitHubAPIError
from .report import CheckResult

__all__ = [
    "__version__",
    "check_eligibility",
    "Criterion",
    "ManualInputs",
    "ProgramReport",
    "CheckResult",
    "GitHubAPIError",
]
