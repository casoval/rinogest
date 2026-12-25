from alembic import context
from app.db import Base, engine
import app.main  # noqa: registra todas las tablas

with engine.connect() as c:
    context.configure(connection=c, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
