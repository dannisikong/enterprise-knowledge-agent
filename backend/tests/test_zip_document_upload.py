import asyncio
import io
import zipfile

import pytest
from fastapi import UploadFile

from app.services import document_service as service


def _upload(name, content):
    return UploadFile(filename=name, file=io.BytesIO(content))


def _configure_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(service, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(service, "DB_PATH", tmp_path / "knowledge.db")
    monkeypatch.setattr(service, "embeddings_configured", lambda: False)
    service.initialize_storage()


def _zip(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in files:
            archive.writestr(name, content)
    return buffer.getvalue()


def test_zip_upload_imports_multiple_documents_independently(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    payload = _zip([
        ("policies/access.txt", b"Access policy content"),
        ("handbook/employee.md", b"Employee handbook content"),
    ])
    result = asyncio.run(service.upload_zip_documents(_upload("policies.zip", payload), "session-a"))
    assert result["uploaded_count"] == 2
    assert result["failed_count"] == 0
    assert {item["filename"] for item in service.list_documents("session-a")} == {"access.txt", "employee.md"}
    assert len({item["id"] for item in result["documents"]}) == 2


def test_zip_upload_skips_unsupported_file_types(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    payload = _zip([
        ("guide.txt", b"Readable content"),
        ("image.png", b"not an image"),
    ])
    result = asyncio.run(service.upload_zip_documents(_upload("bundle.zip", payload), "session-a"))
    assert result["uploaded_count"] == 1
    assert result["skipped_count"] == 1
    assert len(service.list_documents("session-a")) == 1


def test_zip_upload_rejects_nested_archives(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    payload = _zip([("nested.zip", b"not extracted")])
    with pytest.raises(ValueError, match="Nested ZIP"):
        asyncio.run(service.upload_zip_documents(_upload("bundle.zip", payload), "session-a"))
    assert service.list_documents("session-a") == []


def test_zip_upload_rejects_path_traversal_before_import(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    payload = _zip([("../outside.txt", b"malicious"), ("safe.txt", b"safe content")])
    with pytest.raises(ValueError, match="unsafe file path"):
        asyncio.run(service.upload_zip_documents(_upload("unsafe.zip", payload), "session-a"))
    assert service.list_documents("session-a") == []


def test_zip_upload_rejects_corrupt_archive(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="Invalid ZIP"):
        asyncio.run(service.upload_zip_documents(_upload("broken.zip", b"not a zip"), "session-a"))


def test_zip_upload_rejects_archive_over_upload_limit(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    monkeypatch.setattr(service, "MAX_ZIP_FILE_SIZE", 4)
    with pytest.raises(ValueError, match="too large"):
        asyncio.run(service.upload_zip_documents(_upload("large.zip", b"12345"), "session-a"))


def test_zip_upload_rejects_too_many_entries(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    monkeypatch.setattr(service, "MAX_ZIP_ENTRIES", 1)
    payload = _zip([("a.txt", b"a"), ("b.txt", b"b")])
    with pytest.raises(ValueError, match="too many entries"):
        asyncio.run(service.upload_zip_documents(_upload("many.zip", payload), "session-a"))


def test_zip_upload_reports_partial_document_failures(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    payload = _zip([
        ("good.txt", b"valid readable text"),
        ("empty.txt", b""),
    ])
    result = asyncio.run(service.upload_zip_documents(_upload("partial.zip", payload), "session-a"))
    assert result["uploaded_count"] == 1
    assert result["failed_count"] == 1
    assert result["failed"][0]["filename"] == "empty.txt"


def test_zip_upload_continues_when_one_member_read_is_corrupt(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    payload = _zip([
        ("corrupt.txt", b"corrupt payload"),
        ("good.txt", b"valid readable text"),
    ])
    original_read = zipfile.ZipFile.read

    def read_with_corrupt_member(self, name, *args, **kwargs):
        member_name = name.filename if isinstance(name, zipfile.ZipInfo) else name
        if member_name == "corrupt.txt":
            raise zipfile.BadZipFile("CRC check failed")
        return original_read(self, name, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "read", read_with_corrupt_member)
    result = asyncio.run(service.upload_zip_documents(_upload("partial.zip", payload), "session-a"))

    assert result["status"] == "partial_success"
    assert result["uploaded_count"] == 1
    assert result["failed_count"] == 1
    assert result["failed"][0] == {
        "filename": "corrupt.txt",
        "error": "File data is corrupted or incomplete.",
    }
    assert [item["filename"] for item in service.list_documents("session-a")] == ["good.txt"]


def test_zip_upload_reports_all_supported_members_failed(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    payload = _zip([
        ("empty-a.txt", b""),
        ("empty-b.md", b""),
    ])
    result = asyncio.run(service.upload_zip_documents(_upload("all-failed.zip", payload), "session-a"))

    assert result["status"] == "failed"
    assert result["uploaded_count"] == 0
    assert result["failed_count"] == 2
    assert result["skipped_count"] == 0
    assert service.list_documents("session-a") == []


def test_zip_upload_sanitizes_unexpected_member_errors(tmp_path, monkeypatch):
    _configure_storage(tmp_path, monkeypatch)
    payload = _zip([("secret.txt", b"valid readable text")])

    async def fail_upload(*args, **kwargs):
        raise RuntimeError("provider failure at /private/server/path with secret=abc")

    monkeypatch.setattr(service, "upload_document", fail_upload)
    result = asyncio.run(service.upload_zip_documents(_upload("failure.zip", payload), "session-a"))

    assert result["failed_count"] == 1
    assert result["failed"][0]["error"] == "File could not be processed due to an unexpected error."
    assert "private" not in result["failed"][0]["error"]
    assert service.list_documents("session-a") == []
