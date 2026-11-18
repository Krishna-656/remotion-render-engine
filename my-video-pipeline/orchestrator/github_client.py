import requests


class GitHubClient:
    def __init__(self, token: str, repository: str) -> None:
        self.repository = repository
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": "2022-11-28",
            }
        )

    def dispatch_workflow(self, workflow: str, ref: str, inputs: dict) -> None:
        url = f"https://api.github.com/repos/{self.repository}/actions/workflows/{workflow}/dispatches"
        response = self.session.post(url, json={"ref": ref, "inputs": inputs}, timeout=30)
        response.raise_for_status()
