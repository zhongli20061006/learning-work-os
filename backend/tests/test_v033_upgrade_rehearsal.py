"""B9 current-head rehearsal for both supported synthetic source revisions."""

import hashlib
from contextlib import closing

import pytest
from alembic import command
from test_domain_migrations import connect, insert, legacy_fixture, migration_config

from src.config import ROOT


@pytest.mark.parametrize("revision", ["20261016_0015_node_resources", "20261127_0025_learning_handoff"])
def test_v033_rehearsal_preserves_source_facts_and_restores_upgraded_copy(tmp_path, monkeypatch, revision):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import verify_v033_upgrade as verifier

    monkeypatch.setattr(verifier, "EVIDENCE_ROOT", tmp_path)
    source = tmp_path / "source"
    store = source / "learning.db"
    original = source / "materials" / "mat1" / "original" / "fixture.txt"
    original.parent.mkdir(parents=True)
    original.write_bytes(b"synthetic original\n")
    legacy_fixture(store)
    command.upgrade(migration_config(store), revision)
    with closing(connect(store)) as db, db:
        insert(db, "provider_config", id="provider", provider="deepseek", model="fixture")
        if revision == verifier.FORMAL_SCHEMA:
            db.execute("UPDATE memory_entry SET deleted=1 WHERE id='mem1'")
        else:
            result = source / "materials" / "mat1" / "results" / "result.json"
            result.parent.mkdir()
            result.write_bytes(b"{}")
            source_digest = hashlib.sha256(original.read_bytes()).hexdigest()
            insert(db, "material_parse_result", id="result", material_id="mat1", source_sha256=source_digest,
                   parser_name="synthetic", parser_version="1", status="ready", result_relpath="results/result.json",
                   result_sha256=hashlib.sha256(result.read_bytes()).hexdigest())
            insert(db, "material_document", material_id="mat1", source_kind="uploaded_file", media_kind="text",
                   original_relpath="original/fixture.txt", source_sha256=source_digest,
                   size_bytes=original.stat().st_size, mime_type="text/plain", current_parse_result_id="result")
        fingerprint = list(db.iterdump())

    target = tmp_path / "evidence"
    report = verifier.verify_rehearsal(source, target, revision, verifier.TARGET_SCHEMA)
    assert report["status"] == "verified"
    assert report["restored_copy_verified"] is True
    assert report["protected_usage_rows"] == 1
    assert report["associated_file_count"] == (1 if revision == verifier.FORMAL_SCHEMA else 2)
    assert (target / "restored" / original.relative_to(source)).read_bytes() == original.read_bytes()
    with closing(connect(target / "restored" / "learning.db")) as restored:
        assert restored.execute("SELECT version_num FROM alembic_version").fetchone()[0] == verifier.TARGET_SCHEMA
        assert restored.execute("SELECT status, cost FROM usage_record WHERE id='u1'").fetchone()[:] == ("unknown", None)
    with closing(connect(store)) as before:
        assert list(before.iterdump()) == fingerprint
    if revision == verifier.PREVIOUS_SCHEMA:
        original.write_bytes(b"changed synthetic original\n")
        with pytest.raises(verifier.MaintenanceError, match="MATERIAL_ORIGINAL_MISMATCH"):
            verifier.verify_rehearsal(source, tmp_path / "corrupt", revision, verifier.TARGET_SCHEMA)
        assert not (tmp_path / "corrupt").exists()
