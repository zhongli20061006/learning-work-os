import asyncio

import pytest


def test_project_and_candidate_persist_across_engine_restart(tmp_path):
    try:
        from src.database import Database
        from src.models import MemoryCandidate, Project
    except ModuleNotFoundError:
        pytest.fail("Project persistence foundation is not implemented")

    async def scenario():
        path = tmp_path / "learning.db"
        db = Database(f"sqlite+aiosqlite:///{path.as_posix()}")
        await db.create_tables()
        from src.identity.service import ensure_identity

        async with db.session() as session:
            _user, workspace = await ensure_identity(session)
            project = Project(workspace_id=workspace.id, title="AI Agent", goal="学会使用工具")
            session.add(project)
            await session.flush()
            project_id = project.id
            session.add(MemoryCandidate(project_id=project_id, layer="project", content="学习目标", source="user"))
            await session.commit()
        await db.close()
        reopened = Database(f"sqlite+aiosqlite:///{path.as_posix()}")
        async with reopened.session() as session:
            project = await session.get(Project, project_id)
            assert project.goal == "学会使用工具"
            assert project.stage == "learning"
        await reopened.close()

    asyncio.run(scenario())


def test_database_prevents_overlapping_project_writers(tmp_path):
    from sqlalchemy.exc import IntegrityError

    from src.database import Database
    from src.models import ExecutionRun, Project

    async def scenario():
        db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'writers.db').as_posix()}")
        await db.create_tables()
        from src.identity.service import ensure_identity

        async with db.session() as session:
            _user, workspace = await ensure_identity(session)
            project = Project(workspace_id=workspace.id, title="Writer boundary", goal="")
            session.add(project)
            await session.flush()
            project_id = project.id
            session.add(ExecutionRun(project_id=project_id, kind="coding", permission_level=1))
            await session.commit()
        async with db.session() as session:
            session.add(ExecutionRun(project_id=project_id, kind="coding", permission_level=1))
            with pytest.raises(IntegrityError):
                await session.commit()
        await db.close()

    asyncio.run(scenario())
