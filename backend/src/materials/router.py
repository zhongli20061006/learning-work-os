from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import Field
from sqlalchemy import select

from src.agents.context import freeze_context
from src.agents.registry import resolve_agent
from src.config import ROOT, settings
from src.content_sharing import require_owned_project, require_owned_space, retain_content
from src.dependencies import SessionDep
from src.errors import AppError
from src.lifecycle.access import require_content_access
from src.materials import service
from src.models import (
    Annotation,
    Material,
    MaterialAssociation,
    Session,
    Space,
    SpaceMaterial,
    new_id,
)
from src.projects.service import InputModel, Text, remove_project_files, require_entity
from src.serialization import serialize

router = APIRouter(tags=["materials"])


async def _require_uploaded_reading(session, material, space_id: str | None = None):
    from src.materials.access import require_reading_space
    from src.materials.library import is_uploaded

    if is_uploaded(material):
        await require_reading_space(session, material, space_id=space_id)


class ImportInput(InputModel):
    path: str = Field(min_length=1, max_length=4_000)


class SelectionInput(InputModel):
    path: str = Field(min_length=1, max_length=1_000)
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)


class AnnotationInput(SelectionInput):
    note: Text


class ExplanationInput(SelectionInput):
    question: Text
    space_id: str | None = None
    session_id: str | None = None


class ExerciseGenerateInput(InputModel):
    path: str | None = Field(default=None, min_length=1, max_length=1_000)
    goal: Text | None = None
    space_id: str | None = None
    session_id: str | None = None


@router.post(
    "/projects/{project_id}/materials/import", status_code=201, summary="Import a safe local source snapshot"
)
async def import_material(
    project_id: str, payload: ImportInput, request: Request, session: SessionDep
) -> dict:
    await require_owned_project(session, project_id, active=True)
    source = await run_in_threadpool(service.safe_root, payload.path, require_absolute=True)
    material_id = new_id()
    configuration = getattr(request.app.state, "settings", settings)
    data_dir = Path(configuration.data_dir)
    destination = data_dir / "materials" / material_id
    manifest, analysis = await run_in_threadpool(
        service.snapshot, source, destination, excluded_roots=(data_dir, ROOT / "data")
    )
    material = Material(
        id=material_id,
        project_id=project_id,
        title=source.name,
        source_path=str(source),
        snapshot_path=str(destination),
        manifest=manifest,
        analysis=analysis,
    )
    session.add(material)
    await session.flush()
    spaces = await session.scalars(select(Space).where(Space.project_id == project_id))
    for space in spaces:
        if "reading" in space.capabilities:
            session.add(SpaceMaterial(space_id=space.id, material_id=material.id))
    await session.commit()
    return serialize(material)


@router.post("/spaces/{space_id}/materials/import", status_code=201,
             summary="Import a safe snapshot into only the selected Space")
async def import_space_material(
    space_id: str, payload: ImportInput, request: Request, session: SessionDep,
) -> dict:
    space = await require_owned_space(session, space_id, active=True)
    source = await run_in_threadpool(service.safe_root, payload.path, require_absolute=True)
    material_id = new_id()
    configuration = getattr(request.app.state, "settings", settings)
    data_dir = Path(configuration.data_dir)
    destination = data_dir / "materials" / material_id
    try:
        manifest, analysis = await run_in_threadpool(
            service.snapshot, source, destination, excluded_roots=(data_dir, ROOT / "data")
        )
        material = Material(id=material_id, project_id=space.project_id, title=source.name,
                            source_path=str(source), snapshot_path=str(destination),
                            manifest=manifest, analysis=analysis)
        session.add(material)
        await session.flush()
        session.add(SpaceMaterial(space_id=space.id, material_id=material.id))
        session.add(MaterialAssociation(space_id=space.id, material_id=material.id))
        await retain_content(session, "material", material)
        await session.commit()
    except Exception:
        await session.rollback()
        await run_in_threadpool(remove_project_files, data_dir, [material_id], [])
        raise
    return serialize(material)


@router.get("/materials/{material_id}/files", summary="List source snapshot files")
async def list_files(material_id: str, session: SessionDep) -> list[dict]:
    material = await require_entity(session, Material, material_id)
    await require_owned_project(session, material.project_id)
    await require_content_access(session, "material", material)
    await _require_uploaded_reading(session, material)
    return [
        {key: value for key, value in entry.items() if key != "analysis"}
        for entry in material.manifest.values()
    ]


@router.get("/materials/{material_id}/file", summary="Read a snapshot file with static analysis")
async def read_file(material_id: str, path: str, session: SessionDep) -> dict:
    material = await require_entity(session, Material, material_id)
    await require_owned_project(session, material.project_id)
    await require_content_access(session, "material", material)
    await _require_uploaded_reading(session, material)
    return await run_in_threadpool(service.read_snapshot_file, material, path)


@router.post(
    "/materials/{material_id}/annotations", status_code=201, summary="Annotate snapshot source lines"
)
async def create_annotation(material_id: str, payload: AnnotationInput, session: SessionDep) -> dict:
    material = await require_entity(session, Material, material_id)
    await require_owned_project(session, material.project_id, active=True)
    await require_content_access(session, "material", material, action="write")
    await _require_uploaded_reading(session, material)
    path = service.validate_lines(material, payload.path, payload.start_line, payload.end_line)
    await run_in_threadpool(service.read_snapshot_file, material, path)
    annotation = Annotation(material_id=material_id, **payload.model_dump())
    session.add(annotation)
    await session.commit()
    return serialize(annotation)


@router.get("/materials/{material_id}/annotations", summary="List snapshot annotations")
async def list_annotations(material_id: str, session: SessionDep) -> list[dict]:
    material = await require_entity(session, Material, material_id)
    await require_owned_project(session, material.project_id)
    await require_content_access(session, "material", material)
    await _require_uploaded_reading(session, material)
    annotations = await session.scalars(
        select(Annotation).where(Annotation.material_id == material_id).order_by(Annotation.created_at)
    )
    return [serialize(item) for item in annotations]


@router.post(
    "/materials/{material_id}/explain",
    status_code=201,
    summary="Queue an explanation grounded in source lines",
)
async def explain(material_id: str, payload: ExplanationInput, session: SessionDep) -> dict:
    from src.runtime.queue import create_run

    material = await require_entity(session, Material, material_id)
    await require_owned_project(session, material.project_id, active=True)
    await require_content_access(session, "material", material, action="reference")
    await _require_uploaded_reading(session, material, payload.space_id)
    path = service.validate_lines(material, payload.path, payload.start_line, payload.end_line)
    await run_in_threadpool(service.read_snapshot_file, material, path)
    theme = await session.get(Session, payload.session_id) if payload.session_id else None
    space = await session.get(Space, payload.space_id) if payload.space_id else None
    if theme:
        if theme.project_id != material.project_id or (space and space.id != theme.space_id):
            raise AppError("CONTEXT_UNAVAILABLE", "Session and material must belong to the same Space.", 409)
        space = await require_entity(session, Space, theme.space_id)
    if space and (space.project_id != material.project_id or "reading" not in space.capabilities):
        raise AppError("CONTEXT_UNAVAILABLE", "Material is not available in this Space.", 409)
    if not space:
        candidates = await session.scalars(select(Space).join(SpaceMaterial).where(
            SpaceMaterial.material_id == material.id).order_by(Space.created_at))
        space = next((candidate for candidate in candidates if "reading" in candidate.capabilities), None)
    if not space:
        raise AppError("CONTEXT_UNAVAILABLE", "Choose a Space with reading enabled.", 409)
    snapshot = await freeze_context(session, material.project_id, space.id, theme.id if theme else None,
        {"kind": "material", "material_id": material.id, "path": path,
         "start_line": payload.start_line, "end_line": payload.end_line})
    agent = await resolve_agent(session, "tutor")
    run = await create_run(
        session, material.project_id, "explain", {"material_id": material_id, **payload.model_dump()},
        session_id=theme.id if theme else None, context_snapshot_id=snapshot.id, agent_definition_id=agent.id
    )
    await session.commit()
    return serialize(run)


@router.post(
    "/materials/{material_id}/exercises/generate",
    status_code=201,
    summary="Queue an exercise derived from the imported source snapshot",
)
async def generate_exercise(material_id: str, payload: ExerciseGenerateInput, session: SessionDep) -> dict:
    from src.runtime.queue import create_run

    material = await require_entity(session, Material, material_id)
    await require_owned_project(session, material.project_id, active=True)
    await require_content_access(session, "material", material, action="reference")
    await _require_uploaded_reading(session, material, payload.space_id)
    if payload.path is not None:
        await run_in_threadpool(service.read_snapshot_file, material, payload.path)
    candidates = await session.scalars(select(Space).join(SpaceMaterial).where(
        SpaceMaterial.material_id == material.id).order_by(Space.created_at))
    space = await session.get(Space, payload.space_id) if payload.space_id else next(
        (candidate for candidate in candidates if "learning" in candidate.capabilities), None)
    if not space or space.project_id != material.project_id:
        raise AppError("CONTEXT_UNAVAILABLE", "Choose a learning Space linked to this material.", 409)
    theme = await session.get(Session, payload.session_id) if payload.session_id else None
    if theme and (theme.project_id != material.project_id or theme.space_id != space.id):
        raise AppError("CONTEXT_UNAVAILABLE", "Session is not bound to this learning Space.", 409)
    selected_path = payload.path or next((name for name in material.manifest if Path(name).suffix == ".py"), None)
    if not selected_path:
        raise AppError("PRACTICE_SOURCE_MISSING", "Select a Python file to generate an executable Practice.", 409)
    snapshot = await freeze_context(session, material.project_id, space.id, theme.id if theme else None,
        {"kind": "material", "material_id": material.id, "path": selected_path})
    agent = await resolve_agent(session, "tutor")
    run = await create_run(
        session,
        material.project_id,
        "exercise_generate",
        {"material_id": material_id, "space_id": space.id, "path": selected_path,
         **payload.model_dump(exclude_none=True)},
        session_id=theme.id if theme else None, context_snapshot_id=snapshot.id,
        agent_definition_id=agent.id,
    )
    await session.commit()
    return serialize(run)
