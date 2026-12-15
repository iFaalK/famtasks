from functools import lru_cache

from famtasks_common import BaseServiceSettings


class Settings(BaseServiceSettings):
    service_name: str = "task-service"
    db_schema: str = "tasks"
    rabbitmq_queue: str = "task-service.events"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from env
