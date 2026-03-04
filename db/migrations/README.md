# Migrations

Use Alembic for production migrations. For initial setup, `init_db()` in `db/database.py` creates tables.

```bash
# Optional: init Alembic
alembic init db/migrations
# Configure alembic.ini and env.py to use db.models.Base and DATABASE_URL
```
