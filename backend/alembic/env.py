from alembic import context

from app import models  # noqa: F401  (registers the tables)
from app.db import Base, get_engine


def run(connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


if context.config.attributes.get("connection") is not None:
    run(context.config.attributes["connection"])
else:
    with get_engine().begin() as conn:
        run(conn)
