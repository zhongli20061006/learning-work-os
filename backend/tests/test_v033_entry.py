"""Versioned entry points must not silently connect to another worktree."""

import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess

import pytest

from src.config import ROOT
from src.database import migrate_database

ACCEPTANCE_REVISION = "20261128_0026_page_images"


def vite_config(api_origin=None, command="serve"):
    environment = dict(os.environ)
    environment.pop("LEARNING_OS_API_ORIGIN", None)
    if api_origin:
        environment["LEARNING_OS_API_ORIGIN"] = api_origin
    source = (
        'import {resolveConfig} from "vite";'
        f'const c=await resolveConfig({{}}, {json.dumps(command)});'
        'process.stdout.write(JSON.stringify({proxy:c.server.proxy,port:c.server.port}));'
    )
    return subprocess.run(
        ["node", "--input-type=module", "-e", source], cwd=ROOT / "web",
        env=environment, capture_output=True, text=True, encoding="utf-8", timeout=30,
    )


def test_frontend_requires_an_explicit_backend_instead_of_using_old_8000():
    result = vite_config()
    assert result.returncode != 0, "Unbound frontend silently selected the old API"
    assert "LEARNING_OS_API_ORIGIN" in result.stderr


def test_frontend_preserves_explicit_isolated_backend_and_build_needs_no_server():
    result = vite_config("http://127.0.0.1:18770")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["proxy"]["/api"] == "http://127.0.0.1:18770"
    result = vite_config(command="build")
    assert result.returncode == 0, result.stderr


def entry_owner():
    spec = importlib.util.spec_from_file_location("v033_environment", ROOT / "scripts/v033_environment.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def binding(tmp_path):
    root = tmp_path / "worktree"
    data = root / "data/control/acceptance"
    data.mkdir(parents=True)
    migrate_database(f"sqlite+aiosqlite:///{(data / 'learning.db').as_posix()}")
    control = data / "control"
    control.mkdir()
    record = {"data_dir": str(data), "url": "http://127.0.0.1:18770/"}
    manifest = control / "acceptance-runtime.json"
    manifest.write_text(json.dumps(record), encoding="utf-8")
    return root, data, manifest, record


def test_binding_uses_existing_acceptance_and_never_copies_old_environment(binding):
    root, data, manifest, _record = binding
    before = (data / "learning.db").read_bytes()
    result = entry_owner().validate_binding(root, manifest, ACCEPTANCE_REVISION)
    assert result["data_dir"] == str(data.resolve())
    assert result["port"] == 18770
    assert result["gateway_url"] == "http://127.0.0.1:18770/api/v1/gateway"
    assert result["api_origin"] == "http://127.0.0.1:18770"
    assert result["frontend_port"] == 5183
    assert (data / "learning.db").read_bytes() == before


@pytest.mark.parametrize("case", [
    "external_data", "external_manifest", "missing_database", "old_schema", "wrong_port",
    "pending_queued", "pending_running", "pending_awaiting_approval",
])
def test_binding_rejects_wrong_worktree_database_and_port_without_migrating(binding, case):
    root, data, manifest, record = binding
    if case == "external_data":
        record["data_dir"] = str(root.parent / "old-worktree/data")
    elif case == "external_manifest":
        other = root.parent / "old-worktree/control"
        other.mkdir(parents=True)
        manifest = other / "acceptance-runtime.json"
    elif case == "missing_database":
        (data / "learning.db").rename(data / "retained-before.db")
    elif case == "old_schema":
        with sqlite3.connect(data / "learning.db") as connection:
            connection.execute("UPDATE alembic_version SET version_num='20261023_0017_practice_workspace'")
    elif case.startswith("pending_"):
        from sqlalchemy import create_engine, select
        from sqlalchemy.orm import Session

        from src.models import ExecutionRun, Project, Workspace

        engine = create_engine(f"sqlite:///{(data / 'learning.db').as_posix()}")
        with Session(engine) as session:
            workspace_id = session.scalar(select(Workspace.id))
            project = Project(workspace_id=workspace_id, title="Pending task isolation")
            session.add(project)
            session.flush()
            session.add(ExecutionRun(project_id=project.id, kind="chat", status=case.removeprefix("pending_")))
            session.commit()
        engine.dispose()
    else:
        record["url"] = "http://127.0.0.1:8000/"
    manifest.write_text(json.dumps(record), encoding="utf-8")
    before = (data / "learning.db").read_bytes() if (data / "learning.db").exists() else None
    with pytest.raises(ValueError):
        entry_owner().validate_binding(root, manifest, ACCEPTANCE_REVISION)
    after = (data / "learning.db").read_bytes() if (data / "learning.db").exists() else None
    assert after == before


@pytest.mark.skipif(os.name != "nt", reason="Windows desktop script")
def test_versioned_desktop_installer_preserves_old_entry_and_rejects_collision(tmp_path):
    old = tmp_path / "Learning OS 启动.cmd"
    old.write_bytes(b"old-entry-retained\r\n")
    script = ROOT / "scripts/install-v033-desktop.ps1"
    command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
               "-DestinationDirectory", str(tmp_path)]
    first = subprocess.run(command, capture_output=True, timeout=15)
    assert first.returncode == 0, first.stderr.decode(errors="replace")
    new = tmp_path / "Learning OS v0.3.3 启动.cmd"
    body = new.read_text(encoding="utf-8-sig")
    assert str(ROOT / "scripts/start-desktop.ps1") in body
    assert "-EntryScript start-v033.ps1" in body
    assert old.read_bytes() == b"old-entry-retained\r\n"
    new.write_bytes(b"another-entry-must-survive\r\n")
    collision = subprocess.run(command, capture_output=True, timeout=15)
    assert collision.returncode != 0
    assert new.read_bytes() == b"another-entry-must-survive\r\n"
    assert old.read_bytes() == b"old-entry-retained\r\n"


def test_shell_check_reports_binding_and_restores_inherited_environment():
    if os.name != "nt" or not shutil.which("powershell.exe"):
        pytest.skip("Windows PowerShell")
    script = ROOT / "scripts/start-v033.ps1"
    source = (
        "$env:LEARNING_OS_DATA_DIR='old-binding';"
        "$env:LEARNING_OS_PORT='8000';"
        "$env:DEEPSEEK_API_KEY='synthetic-value';"
        f"& '{script}' -Check;"
        "if($env:LEARNING_OS_DATA_DIR -ne 'old-binding' -or "
        "$env:LEARNING_OS_PORT -ne '8000' -or "
        "$env:DEEPSEEK_API_KEY -ne 'synthetic-value'){exit 9}"
    )
    result = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", source],
                            capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout)
    assert plan["port"] == 18770
    assert plan["data_dir"] != "old-binding"
    assert "synthetic-value" not in result.stdout + result.stderr
