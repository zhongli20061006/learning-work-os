from datetime import datetime, timezone

import pytest

from src.config import Settings
from src.database import Database
from src.errors import AppError
from src.models import Approval, ExecutionRun, RuntimeState
from src.runtime.codex import permissions_profile, shell_environment
from src.runtime.queue import approval_within_boundary
from src.runtime.sandbox import PROBE_KEY, fingerprint, require_sandbox


def test_platform_directories_survive_filter_but_credentials_do_not():
    source = {
        "PATH": "tools",
        "LOCALAPPDATA": "C:/Users/example/AppData/Local",
        "USERPROFILE": "C:/Users/example",
        "ProgramFiles": "C:/Program Files",
        "TEMP": "C:/Temp",
        "SYSTEMROOT": "C:/Windows",
        "DEEPSEEK_API_KEY": "test-secret",
        "LEARNING_OS_GATEWAY_TOKEN": "test-token",
        "CODEX_HOME": "private-control",
    }
    filtered = shell_environment(source)
    assert filtered["LOCALAPPDATA"] == source["LOCALAPPDATA"]
    assert filtered["USERPROFILE"] == source["USERPROFILE"]
    assert filtered["ProgramFiles"] == source["ProgramFiles"]
    assert filtered["TEMP"] == source["TEMP"]
    assert not set(filtered) & {"DEEPSEEK_API_KEY", "LEARNING_OS_GATEWAY_TOKEN", "CODEX_HOME"}


def test_windows_sandbox_default_uses_mxc_without_unelevated_fallback(tmp_path):
    configuration = Settings(data_dir=tmp_path)
    assert configuration.windows_sandbox == "mxc"
    with pytest.raises(ValueError):
        Settings(windows_sandbox="unelevated")


@pytest.mark.parametrize("network_enabled", [False, True])
def test_network_grant_does_not_expand_filesystem(tmp_path, network_enabled):
    profile = permissions_profile(tmp_path, writable=False, network_enabled=network_enabled)
    assert profile["filesystem"][str(tmp_path.resolve())] == "read"
    assert ":root" not in profile["filesystem"]
    assert profile["network"]["enabled"] is network_enabled
    assert profile["network"]["allow_local_binding"] is network_enabled


def test_native_shell_runtime_is_readable_without_granting_user_directory(tmp_path, monkeypatch):
    from src.runtime import codex

    shell = tmp_path / "native-shell" / "pwsh.exe"
    shell.parent.mkdir()
    shell.write_text("test executable", encoding="utf-8")
    original = codex.shutil.which
    monkeypatch.setattr(codex.shutil, "which", lambda name: str(shell) if name == "pwsh" else original(name))
    profile = permissions_profile(tmp_path / "task")
    assert profile["filesystem"][str(shell.parent.resolve())] == "read"
    assert str(tmp_path.resolve()) not in profile["filesystem"]


def test_approved_network_can_be_used_without_external_file_grants(tmp_path):
    run = ExecutionRun(permission_level=1, workspace_path=str(tmp_path), input_data={"network_enabled": True})
    approval = Approval(kind="permissions", payload={"permissions": {"network": {"enabled": True}}})
    assert approval_within_boundary(run, approval)
    approval.payload = {
        "permissions": {
            "network": {"enabled": True},
            "fileSystem": {"read": [str(tmp_path.parent / "private")]},
        }
    }
    assert not approval_within_boundary(run, approval)


@pytest.mark.parametrize("saved_grant", [{}, {"network_enabled": False}, {"network_enabled": "true"}])
def test_network_approval_cannot_add_an_unsaved_grant(tmp_path, saved_grant):
    run = ExecutionRun(permission_level=1, workspace_path=str(tmp_path), input_data=saved_grant)
    approval = Approval(kind="permissions", payload={"permissions": {"network": {"enabled": True}}})
    assert not approval_within_boundary(run, approval)


async def test_offline_readiness_survives_online_probe_failure(tmp_path):
    configuration = Settings(data_dir=tmp_path)
    database = Database(configuration.database_url)
    await database.create_tables()
    try:
        async with database.session() as session:
            session.add(
                RuntimeState(
                    key=PROBE_KEY,
                    value={
                        "ready": True,
                        "network_ready": False,
                        "fingerprint": fingerprint(configuration),
                        "checked_at": datetime.now(timezone.utc).isoformat(),
                        "profiles": {"offline": {"ready": True}, "online": {"ready": False}},
                    },
                )
            )
            await session.commit()
        await require_sandbox(database, configuration=configuration)
        with pytest.raises(AppError, match="network|online"):
            await require_sandbox(database, configuration=configuration, network_enabled=True)
    finally:
        await database.close()


def test_readiness_fingerprint_changes_with_sandbox_implementation(tmp_path):
    configuration = Settings(data_dir=tmp_path, windows_sandbox="mxc")
    changed = Settings(data_dir=tmp_path, windows_sandbox="elevated")
    assert fingerprint(configuration) != fingerprint(changed)
