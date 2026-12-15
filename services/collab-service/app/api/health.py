from app.db import engine
from app.events.consumer import consumer
from app.events.publisher import publisher
from famtasks_common.health import connection_check, database_check

readiness_checks = {
    "database": database_check(engine),
    "rabbitmq": connection_check(publisher),
    "consumer": connection_check(consumer),
}
