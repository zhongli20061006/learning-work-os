from sqlalchemy import inspect


def serialize(entity, *, exclude=()):
    return {column.key: getattr(entity, column.key) for column in inspect(entity).mapper.column_attrs if column.key not in exclude}
