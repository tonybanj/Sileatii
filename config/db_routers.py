from apps.core.context import current_db_alias


class RoleRouter:
    """ORM queries run on the connection that holds the signed context (web: edu_app,
    jobs: edu_worker). Outside any context they go to `default`, where every tenant
    table fails closed. Migrations run ONLY on `migrator`."""

    def db_for_read(self, model, **hints):
        return current_db_alias()

    def db_for_write(self, model, **hints):
        return current_db_alias()

    def allow_relation(self, obj1, obj2, **hints):
        return True

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        return db == "migrator"
