"""Disposable SQLite FTS5 index. Only the Store can authorize memory consumption."""

import asyncio
import hashlib
import logging
import os
import re
import sqlite3
import unicodedata
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select, text, update
from sqlalchemy.exc import SQLAlchemyError

from src.errors import AppError
from src.identity.service import get_default_workspace
from src.memory.service import memory_ref
from src.memory.sources import validate_memory_sources
from src.models import MemoryEntry, Project, Space

logger = logging.getLogger(__name__)
CANDIDATE_LIMIT = 20
TOP_K = 5
CONTEXT_BYTES = 4096
MAX_ENTRIES = 2000
MAX_ENTRY_CHARS = 4000
INDEX_FORMAT = 1
SCOPE_FIELDS = ("workspace_id", "user_id", "project_id", "context_space_id", "layer", "session_id", "node_id")
WORD = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+|[A-Za-z0-9_]+")
QUESTION_PREFIX = re.compile(r"^(?:请(?:帮我)?(?:解释|说明|介绍|查找)|什么是)")
QUESTION_SUFFIX = re.compile(r"(?:是什么意思|是什么|怎么理解)[？?。！!]*$")


def lexical_runs(value):
    for word in WORD.findall(unicodedata.normalize("NFKC", value)):
        if word.isascii():
            yield [re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", word).lower()]
        else:
            yield [word[i:i + 2] for i in range(len(word) - 1)]


def index_text(value):
    # A sentinel keeps phrases from bridging punctuation or separate words.
    return " zzftsboundaryzz ".join(" ".join(run) for run in lexical_runs(value) if run)


def match_expression(question):
    literal = QUESTION_SUFFIX.sub("", QUESTION_PREFIX.sub("", question[:512].strip()))
    phrases = dict.fromkeys(tuple(run) for run in lexical_runs(literal) if run)
    return " OR ".join(f'"{" ".join(phrase)}"' for phrase in list(phrases)[:64])


def index_path(data_dir):
    root = Path(data_dir).resolve()
    path = root / "indexes" / "memory" / "lexical.sqlite3"
    if path.resolve() != path:
        raise OSError("redirected memory index path")
    return path


def _write_index(path, rows, generation):
    with closing(sqlite3.connect(path, timeout=1)) as db, db:
        db.execute(f"PRAGMA user_version={INDEX_FORMAT}")
        db.execute("CREATE TABLE generation (value TEXT NOT NULL)")
        db.execute("INSERT INTO generation VALUES (?)", (generation,))
        db.execute("""
            CREATE VIRTUAL TABLE memory USING fts5(
                tokens, memory_id UNINDEXED, revision UNINDEXED, store_generation UNINDEXED,
                content_hash UNINDEXED, workspace_id UNINDEXED, user_id UNINDEXED,
                project_id UNINDEXED, context_space_id UNINDEXED, layer UNINDEXED,
                session_id UNINDEXED, node_id UNINDEXED, tokenize="unicode61 tokenchars '_'")
        """)
        db.executemany("INSERT INTO memory VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)


def _candidates(path, query, scope):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.25)) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] != INDEX_FORMAT:
            raise sqlite3.DatabaseError("unsupported index version")
        generation, = db.execute("SELECT value FROM generation").fetchone() or (None,)
        if not isinstance(generation, str) or len(generation) != 32:
            raise sqlite3.DatabaseError("missing index generation")
        rows = db.execute("""
            SELECT memory_id, revision, store_generation, content_hash, rank
            FROM memory
            WHERE memory MATCH ? AND workspace_id = ?
              AND ((layer = 'personal' AND ? AND user_id = ? AND context_space_id IS NULL)
                  OR (layer != 'personal' AND project_id = ?
                      AND (context_space_id IS NULL OR context_space_id = ?)
                      AND (layer != 'session' OR session_id = ?)
                      AND (layer != 'learning' OR node_id = ?)))
            ORDER BY rank, memory_id LIMIT ?
        """, (query, *scope, CANDIDATE_LIMIT)).fetchall()
    return generation, rows


async def retrieve(session, data_dir, question, *, project_id, space_id, session_id, node_id, allow_personal=True):
    workspace = await get_default_workspace(session)
    project = await session.get(Project, project_id)
    space = await session.get(Space, space_id)
    if (not workspace or not project or project.workspace_id != workspace.id
            or project.status != "active" or project.lifecycle_state != "active"
            or not space or space.project_id != project.id or space.status != "active"
            or space.lifecycle_state != "active"):
        raise AppError("MEMORY_CONTEXT_CHANGED", "记忆请求作用域已失效。", 409)
    query = match_expression(question)
    coverage = {"status": "no_match", "candidate_count": 0, "included_count": 0,
                "excluded": {"store": 0, "budget": 0, "top_k": 0}}
    if not query:
        return [], coverage
    try:
        generation, candidates = await asyncio.to_thread(
            _candidates, index_path(data_dir), query,
            (workspace.id, allow_personal, workspace.owner_user_id, project_id, space_id, session_id, node_id),
        )
    except (OSError, sqlite3.Error):
        return [], {**coverage, "status": "unavailable"}

    coverage.update(index_generation=generation, candidate_count=len(candidates))
    if not candidates:
        return [], coverage
    rows = {row.id: row for row in await session.scalars(select(MemoryEntry).where(
        MemoryEntry.id.in_([candidate[0] for candidate in candidates]),
    ).execution_options(populate_existing=True))}
    accepted = []
    used_bytes = 0
    seen = set()
    for identifier, revision, store_generation, digest, _score in candidates:
        row = rows.get(identifier)
        if identifier in seen:
            continue
        seen.add(identifier)
        if (not row or row.deleted or row.status != "confirmed"
                or row.revision != revision or row.index_generation != store_generation
                or row.workspace_id != workspace.id
                or (row.layer == "personal" and (not allow_personal or row.user_id != workspace.owner_user_id
                                                or row.context_space_id is not None))
                or (row.layer != "personal" and row.project_id != project_id)
                or row.context_space_id not in (None, space_id)
                or (row.layer == "session" and (session_id is None or row.session_id != session_id))
                or (row.layer == "learning" and (node_id is None or row.node_id != node_id))
                or memory_ref(row)["content_sha256"] != digest):
            coverage["excluded"]["store"] += 1
            continue
        try:
            await validate_memory_sources(session, row, data_dir=data_dir)
        except AppError:
            coverage["excluded"]["store"] += 1
            continue
        size = len(row.content.encode("utf-8"))
        if len(accepted) >= TOP_K:
            coverage["excluded"]["top_k"] += 1
        elif used_bytes + size > CONTEXT_BYTES:
            coverage["excluded"]["budget"] += 1
        else:
            accepted.append(row)
            used_bytes += size
    coverage.update(status="matched" if accepted else "no_valid_match", included_count=len(accepted))
    return accepted, coverage


def memory_fields(rows):
    return {
        "memory_refs": [memory_ref(row) for row in rows],
        "confirmed_memory": [{"memory_id": row.id, "revision": row.revision, "layer": row.layer,
                              "content": row.content, "origin": row.origin} for row in rows],
    }


def _confirmed():
    return (MemoryEntry.deleted.is_(False), MemoryEntry.status == "confirmed")


async def rebuild_index(db, data_dir, *, stop=None):
    """Build off to the side, then compare Store versions before publishing."""
    generation = uuid4().hex
    staging = None
    try:
        path = index_path(data_dir)
        staging = path.with_name(f"build-{generation}.sqlite3")
        async with db.session() as session:
            rows = list(await session.scalars(select(MemoryEntry).where(*_confirmed())
                        .order_by(MemoryEntry.id).limit(MAX_ENTRIES + 1)))
            if len(rows) > MAX_ENTRIES:
                logger.warning("Memory index rebuild exceeded its entry limit")
                return False
            versions = [(row.id, row.revision, row.index_generation) for row in rows]
            indexed = []
            workspace = await get_default_workspace(session)
            for row in rows:
                if stop is not None and stop.is_set():
                    return False
                if (not workspace or row.workspace_id != workspace.id
                        or row.layer == "personal" and row.user_id != workspace.owner_user_id):
                    continue
                if row.layer != "personal":
                    project = await session.get(Project, row.project_id) if row.project_id else None
                    if (not project or project.workspace_id != workspace.id
                            or project.status != "active" or project.lifecycle_state != "active"):
                        continue
                if row.context_space_id:
                    space = await session.get(Space, row.context_space_id)
                    if (not space or space.project_id != row.project_id or space.status != "active"
                            or space.lifecycle_state != "active"):
                        continue
                try:
                    await validate_memory_sources(session, row, data_dir=data_dir)
                except AppError:
                    continue
                tokens = index_text(row.content[:MAX_ENTRY_CHARS])
                if tokens:
                    indexed.append((tokens, row.id, row.revision, row.index_generation,
                                    hashlib.sha256(row.content.encode()).hexdigest(),
                                    *(getattr(row, field) for field in SCOPE_FIELDS)))
        await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(_write_index, staging, indexed, generation)
        async with db.session() as session:
            await session.execute(text("BEGIN IMMEDIATE"))
            actual = (await session.execute(select(MemoryEntry.id, MemoryEntry.revision,
                MemoryEntry.index_generation).where(*_confirmed()).order_by(MemoryEntry.id).limit(MAX_ENTRIES + 1))).all()
            if actual != versions or stop is not None and stop.is_set():
                return False
            await asyncio.to_thread(os.replace, staging, path)
            await session.execute(update(MemoryEntry).where(MemoryEntry.index_dirty.is_(True))
                                  .values(index_dirty=False))
            await session.commit()
        return True
    except (OSError, sqlite3.Error, SQLAlchemyError) as exc:
        logger.warning("Memory index rebuild failed: %s", type(exc).__name__)
        return False
    finally:
        if staging is not None:
            try:
                await asyncio.to_thread(staging.unlink, missing_ok=True)
            except OSError as exc:
                logger.warning("Memory staging file could not be removed: %s", type(exc).__name__)
