from alembic import context
from sqlalchemy import Connection, create_engine

from buddi.models import Base
from buddi.settings import Settings


def run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


shared = context.config.attributes.get("connection")
if shared is not None:
    run(shared)
else:
    with create_engine(Settings().database_url).connect() as own:  # type: ignore[call-arg]
        run(own)
