from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from pydantic import SecretStr

from famtasks_common import BaseServiceSettings


class Settings(BaseServiceSettings):
    service_name: str = "user-service"
    db_schema: str = "users"

    jwt_refresh_ttl_seconds: int = 2_592_000

    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")
    google_redirect_uri: str = "http://localhost/api/users/auth/google/callback"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from env


SettingsDep = Annotated[Settings, Depends(get_settings)]
