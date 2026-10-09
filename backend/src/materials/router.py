from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import Field
from sqlalchemy import select

from src.config import settings
from src.dependencies import SessionDep
from src.materials import service
from src.models import Annotation, Material, Project, new_id
from src.projects.service import InputModel, Text, require_entity
from src.serialization import serialize

router = APIRouter(tags=["materials"])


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


class ExerciseGenerateInput(InputModel):
    path: str | None = Field(default=None, min_length=1, max_length=1_000)
    goal: Text | None = None


@router.post(
    "/projects/{project_id}/materials/import", status_code=201, summary="Import a safe local source snapshot"
)
async def import_material(
    project_id: str, payload: ImportInput, request: Request, session: SessionDep
) -> dict:
    await require_entity(session, Project, project_id)
    source = await run_in_threadpool(service.safe_root, payload.path)
    material_id = new_id()
    configuration = getattr(request.app.state, "settings", settings)
    data_dir = Path(configuration.data_dir)
    destination = data_dir / "materials" / material_id
    manifest, analysis = await run_in_threadpool(
        service.snapshot, source, destination, excluded_roots=(data_dir,)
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
    await session.commit()
    return serialize(material)


@router.get("/materials/{material_id}/files", summary="List source snapshot files")
async def list_files(material_id: str, session: SessionDep) -> list[dict]:
    material = await require_entity(session, Material, material_id)
    return [
        {key: value for key, value in entry.items() if key != "analysis"}
        for entry in material.manifest.values()
    ]


@router.get("/materials/{material_id}/file", summary="Read a snapshot file with static analysis")
async def read_file(material_id: str, path: str, session: SessionDep) -> dict:
    material = await require_entity(session, Material, material_id)
    return await run_in_threadpool(service.read_snapshot_file, material, path)


@router.post(
    "/materials/{material_id}/annotations", status_code=201, summary="Annotate snapshot source lines"
)
async def create_annotation(material_id: str, payload: AnnotationInput, session: SessionDep) -> dict:
    material = await require_entity(session, Material, material_id)
    path = service.validate_lines(material, payload.path, payload.start_line, payload.end_line)
    await run_in_threadpool(service.read_snapshot_file, material, path)
    annotation = Annotation(material_id=material_id, **payload.model_dump())
    session.add(annotation)
    await session.commit()
    return serialize(annotation)


@router.get("/materials/{material_id}/annotations", summary="List snapshot annotations")
async def list_annotations(material_id: str, session: SessionDep) -> list[dict]:
    await require_entity(session, Material, material_id)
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
    path = service.validate_lines(material, payload.path, payload.start_line, payload.end_line)
    await run_in_threadpool(service.read_snapshot_file, material, path)
    run = await create_run(
        session, material.project_id, "explain", {"material_id": material_id, **payload.model_dump()}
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
    if payload.path is not None:
        await run_in_threadpool(service.read_snapshot_file, material, payload.path)
    run = await create_run(
        session,
        material.project_id,
        "exercise_generate",
        {"material_id": material_id, **payload.model_dump(exclude_none=True)},
    )
    await session.commit()
    return serialize(run)
