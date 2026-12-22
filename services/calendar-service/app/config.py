from functools import lru_cache

from famtasks_common import BaseServiceSettings


class Settings(BaseServiceSettings):
    service_name: str = "calendar-service"
    db_schema: str = "calendar"
    rabbitmq_queue: str = "calendar-service.events"
    # The iCal feed has no user time zone: all-day events become dates in this one.
    ical_timezone: str = "Europe/Kyiv"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from env
