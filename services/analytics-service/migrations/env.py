from app.config import get_settings
from app.models import Base
from famtasks_common.migrations import run_migrations

run_migrations(Base.metadata, get_settings())
