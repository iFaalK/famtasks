from app.config import get_settings
from famtasks_common.messaging import EventPublisher

_settings = get_settings()

publisher = EventPublisher(
    _settings.rabbitmq_url.get_secret_value(),
    _settings.rabbitmq_exchange,
    producer=_settings.service_name,
)
