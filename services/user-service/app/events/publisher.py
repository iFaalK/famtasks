from app.config import get_settings
from famtasks_common.messaging import EventPublisher

publisher = EventPublisher.from_settings(get_settings())
