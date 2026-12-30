# Database Migrations

This project uses [alembic](https://alembic.sqlalchemy.org/en/latest)
to run the database migrations.


## Fresh Start

On December 30, 2026, the `clean` schema was built again
    from the original data in the `public` schema.
The old schema was kept as `deprecated`
    to compare the results,
    and removed once all notebooks had been run again.

This was *not* done with a migration but ad hoc with:

```sql
ALTER SCHEMA clean RENAME TO deprecated;
```

followed by `alembic stamp base` and `alembic upgrade head`.
