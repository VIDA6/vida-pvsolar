from __future__ import annotations

import os
from dataclasses import asdict, dataclass


def _env_first(*names: str) -> tuple[str, str]:
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value, name
    return "UNVERIFIED", "none"


@dataclass(frozen=True)
class BuildInfo:
    source_commit: str
    source_branch: str
    build_id: str
    build_timestamp: str
    commit_source: str
    branch_source: str
    build_id_source: str
    timestamp_source: str

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


def current_build_info() -> BuildInfo:
    """Return non-secret source/build provenance without invoking Git at runtime."""
    source_commit, commit_source = _env_first(
        "VIDA_GIT_SHA",
        "RENDER_GIT_COMMIT",
        "GITHUB_SHA",
    )
    source_branch, branch_source = _env_first(
        "VIDA_GIT_BRANCH",
        "RENDER_GIT_BRANCH",
        "GITHUB_REF_NAME",
    )
    build_id, build_id_source = _env_first(
        "VIDA_BUILD_ID",
        "RENDER_DEPLOY_ID",
        "GITHUB_RUN_ID",
    )
    build_timestamp, timestamp_source = _env_first(
        "VIDA_BUILD_TIMESTAMP",
        "RENDER_BUILD_TIMESTAMP",
    )
    return BuildInfo(
        source_commit=source_commit,
        source_branch=source_branch,
        build_id=build_id,
        build_timestamp=build_timestamp,
        commit_source=commit_source,
        branch_source=branch_source,
        build_id_source=build_id_source,
        timestamp_source=timestamp_source,
    )
