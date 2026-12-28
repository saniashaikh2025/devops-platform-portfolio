"""Who may call the gateway, how much they may use, and which providers answer."""

import hashlib
import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Team(Strict):
    key_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    daily_tokens: int = Field(gt=0)


class Provider(Strict):
    name: str
    url: str
    model: str
    usd_per_million_input: float = Field(ge=0)
    usd_per_million_output: float = Field(ge=0)
    api_key_env: str | None = None

    def headers(self) -> dict[str, str]:
        if not self.api_key_env:
            return {}
        return {"Authorization": f"Bearer {os.environ[self.api_key_env]}"}


class Teams(Strict):
    teams: dict[str, Team] = Field(min_length=1)

    def find(self, key: str) -> str | None:
        """The team that owns this key. Only hashes are stored, so a leaked file holds no keys."""
        digest = hashlib.sha256(key.encode()).hexdigest()
        return next((name for name, team in self.teams.items() if team.key_sha256 == digest), None)


class Providers(Strict):
    timeout_seconds: float = Field(default=20, gt=0)
    cooldown_seconds: float = Field(default=15, ge=0)
    providers: list[Provider] = Field(min_length=1)


def load_teams(path: str) -> Teams:
    return Teams.model_validate_json(Path(path).read_text())


def load_providers(path: str) -> Providers:
    return Providers.model_validate_json(Path(path).read_text())
