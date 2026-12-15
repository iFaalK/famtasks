from functools import lru_cache

from famtasks_common import BaseServiceSettings


class Settings(BaseServiceSettings):
    service_name: str = "analytics-service"
    db_schema: str = "analytics"
    rabbitmq_queue: str = "analytics-service.events"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from env
