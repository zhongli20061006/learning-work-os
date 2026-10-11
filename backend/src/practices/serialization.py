from sqlalchemy import select

from src.models import Practice, PracticeCodingConfig
from src.serialization import serialize


async def serialize_public_practices(session, practices: list[Practice]) -> list[dict]:
    if not practices:
        return []
    configs = await session.scalars(
        select(PracticeCodingConfig).where(
            PracticeCodingConfig.practice_id.in_([practice.id for practice in practices])
        )
    )
    configs_by_practice = {config.practice_id: config for config in configs}
    result = []
    for practice in practices:
        item = serialize(practice)
        config = configs_by_practice.get(practice.id)
        item["coding_config"] = (
            {
                "language": config.language,
                "runner": config.runner,
                "starter_code": config.starter_code,
            }
            if config
            else None
        )
        result.append(item)
    return result


async def serialize_public_practice(session, practice: Practice) -> dict:
    return (await serialize_public_practices(session, [practice]))[0]
