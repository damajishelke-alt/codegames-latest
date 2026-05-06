from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    github_token: str | None = Field(default=None, alias="GITHUB_TOKEN")
    azure_devops_pat: str | None = Field(default=None, alias="AZURE_DEVOPS_PAT")
    ado_org_url: str | None = Field(default=None, alias="ADO_ORG_URL")
    codegen_project_root: str = Field(default="../UIApp", alias="CODEGEN_PROJECT_ROOT")
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", alias="OPENAI_MODEL")

    @property
    def specagent_root_path(self) -> Path:
        return Path(__file__).resolve().parents[1]

    @property
    def project_root_path(self) -> Path:
        path = Path(self.codegen_project_root)
        if path.is_absolute():
            return path
        return (self.specagent_root_path / path).resolve()


settings = Settings()
