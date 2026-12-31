"""Online migrations use the administrator only inside this dedicated cluster."""

from alembic import context

from storage.database import Database, Settings
from storage.models import Base

db = Database(Settings(), "admin")
try:
    with db.engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
finally:
    db.close()
