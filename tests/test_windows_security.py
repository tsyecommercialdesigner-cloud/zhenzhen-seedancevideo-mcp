import os
from unittest.mock import call, patch

import pytest
import win32security

from zhenzhen_seedance_video.windows_security import (
    CredentialBindings,
    SecurityError,
    current_user_sid,
)

pytestmark = pytest.mark.component


def test_bindings_survive_restart_without_plaintext(tmp_path):
    key = "synthetic-secret-do-not-log"
    store = CredentialBindings(tmp_path / "private")
    identity = store.bind(api_key=key, endpoint="https://api.seedance.nz")
    assert key.encode() not in store.path.read_bytes()
    assert key not in repr(store)
    restarted = CredentialBindings(tmp_path / "private")
    assert restarted.bind(api_key=key, endpoint="https://api.seedance.nz") == identity
    assert restarted.bind(api_key="new-key", endpoint="https://api.seedance.nz") != identity
    assert restarted.bind(api_key=key, endpoint="https://other.example") != identity
    assert restarted.bind(api_key=key, endpoint="https://api.seedance.nz") == identity
    restarted.require_continuity(identity, identity)
    with pytest.raises(SecurityError, match="IDENTITY_UNVERIFIED"):
        restarted.require_continuity(identity, "new-binding")


def test_private_directory_dacl(tmp_path):
    directory = tmp_path / "private"
    CredentialBindings(directory)
    info = win32security.GetNamedSecurityInfo(
        str(directory), win32security.SE_FILE_OBJECT, win32security.DACL_SECURITY_INFORMATION
    )
    acl = info.GetSecurityDescriptorDacl()
    sids = {win32security.ConvertSidToStringSid(acl.GetAce(i)[2]) for i in range(acl.GetAceCount())}
    assert sids == {win32security.ConvertSidToStringSid(current_user_sid()), "S-1-5-18"}
    assert info.GetSecurityDescriptorControl()[0] & win32security.SE_DACL_PROTECTED


def test_corrupt_binding_store_never_regenerates(tmp_path):
    store = CredentialBindings(tmp_path / "private")
    store.path.write_bytes(b"broken-dpapi")
    with pytest.raises(SecurityError, match="UNREADABLE"):
        CredentialBindings(tmp_path / "private")
    assert store.path.read_bytes() == b"broken-dpapi"


def test_failed_write_does_not_publish_binding(tmp_path, monkeypatch):
    store = CredentialBindings(tmp_path / "private")
    before = store.path.read_bytes()

    def fail():
        raise OSError("sensitive detail")

    monkeypatch.setattr(store, "_save", fail)
    with pytest.raises(SecurityError, match="WRITE_FAILED") as error:
        store.bind(api_key="new-key", endpoint="https://example.com")
    assert "sensitive" not in str(error.value)
    assert store._records == []
    assert store.path.read_bytes() == before


@pytest.mark.parametrize("code", [5, 32, 33])
def test_binding_replace_recovers_after_short_denial(tmp_path, code):
    store = CredentialBindings(tmp_path / "private")
    replace = os.replace
    attempts = []

    def busy_once(source, target):
        attempts.append(source)
        if len(attempts) == 1:
            raise OSError(0, "busy", None, code)
        replace(source, target)

    with patch("os.replace", busy_once), patch("time.sleep") as pause:
        identity = store.bind(api_key="fixture-key", endpoint="https://example.invalid")
    pause.assert_called_once_with(0.05)
    assert attempts == [attempts[0]] * 2
    assert not attempts[0].exists()
    assert b"fixture-key" not in store.path.read_bytes()
    reopened = CredentialBindings(store.path.parent)
    assert reopened.bind(api_key="fixture-key", endpoint="https://example.invalid") == identity


@pytest.mark.parametrize(("code", "delays"), [(5, [0.05, 0.1, 0.2]), (112, [])])
def test_binding_replace_failure_preserves_previous_binding(tmp_path, code, delays):
    store = CredentialBindings(tmp_path / "private")
    old = store.bind(api_key="old", endpoint="https://example.invalid")
    before = store.path.read_bytes()
    failure = OSError(0, "sensitive detail", None, code)
    with patch("os.replace", side_effect=failure) as replace, patch("time.sleep") as pause:
        with pytest.raises(SecurityError, match="^CREDENTIAL_BINDINGS_WRITE_FAILED$"):
            store.bind(api_key="new", endpoint="https://example.invalid")
    assert replace.call_count == len(delays) + 1
    assert pause.call_args_list == [call(delay) for delay in delays]
    assert [record["binding_id"] for record in store._records] == [old]
    assert store.path.read_bytes() == before
    assert list(store.path.parent.iterdir()) == [store.path]
    reopened = CredentialBindings(store.path.parent)
    assert reopened.bind(api_key="old", endpoint="https://example.invalid") == old
