import base64
import httpx
from app.config import settings


class ADOService:
    api_version = "7.1"

    def _auth_header(self) -> dict:
        if not settings.azure_devops_pat:
            raise ValueError("AZURE_DEVOPS_PAT is missing.")
        token = base64.b64encode(f":{settings.azure_devops_pat}".encode("utf-8")).decode("utf-8")
        return {"Authorization": f"Basic {token}"}

    async def fetch_user_story(self, project_name: str, us_id: str) -> dict:
        if not settings.ado_org_url:
            raise ValueError("ADO_ORG_URL is missing.")
        base = settings.ado_org_url.rstrip("/")
        url = f"{base}/{project_name}/_apis/wit/workitems/{us_id}?$expand=all&api-version={self.api_version}"
        headers = self._auth_header()

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            return response.json()
