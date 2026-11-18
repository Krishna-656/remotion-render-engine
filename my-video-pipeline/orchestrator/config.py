import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    github_token: str
    repository: str
    workflow: str = "render-video.yml"
    ref: str = "main"

    @classmethod
    def from_env(cls) -> "Config":
        github_token = os.getenv("GITHUB_TOKEN")
        repository = os.getenv("GITHUB_REPOSITORY")
        if not github_token:
            raise ValueError("GITHUB_TOKEN is required")
        if not repository:
            raise ValueError("GITHUB_REPOSITORY is required")

        return cls(
            github_token=github_token,
            repository=repository,
            workflow=os.getenv("WORKFLOW_FILE", "render-video.yml"),
            ref=os.getenv("GITHUB_REF", "main"),
        )
