"""The credentials of the processes that run services (queve_common.internal)."""

import pytest

from queve_common import internal


def test_the_credential_is_never_accepted_without_one_configured():
    assert internal.authorised("secret", "secret")
    assert not internal.authorised("secret", "other") and not internal.authorised("secret", None)
    assert not internal.authorised("", "") and not internal.authorised("", None)


def test_the_credential_of_each_process_is_its_own():
    """Derived from the secret of the Governance and the name of the process (docs/design/software-architecture.md, 2.18):
    the same on both sides, another one for each process, never the secret itself, and the Governance tells which
    process carries it without trying them all."""
    host = internal.process_credential("secret", internal.HOST)
    portal = internal.process_credential("secret", internal.PORTAL)
    assert host != portal and "secret" not in host and host.startswith(internal.HOST + ".")
    assert host == internal.process_credential("secret", internal.HOST)
    assert host != internal.process_credential("another", internal.HOST)
    assert internal.process_of("secret", host) == internal.HOST
    assert internal.process_of("secret", portal) == internal.PORTAL
    assert internal.process_of("another", host) is None
    assert internal.process_of("secret", "secret") is None and internal.process_of("secret", "") is None
    assert internal.process_of("", host) is None and internal.process_credential("", internal.HOST) == ""
    with pytest.raises(ValueError):
        internal.process_credential("secret", "a.b")
