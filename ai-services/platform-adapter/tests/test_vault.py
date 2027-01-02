"""The vault, asked by several threads at once, as those of the server are."""

from concurrent.futures import ThreadPoolExecutor

from vault import Vault


def test_several_threads_ask_at_once(tmp_path):
    vault = Vault(tmp_path, "a-secret-of-the-tests-of-the-vault")
    owners = [(f"000000000{n}", "ana") for n in range(4)]

    def ask(n: int) -> tuple:
        owner = owners[n % 4]
        key_id, key = vault.key_of(*owner)
        vault.saw("hello", owner[0])
        return owner, vault.owner_of(key_id), vault.has_seen("hello", owner[0]), key

    with ThreadPoolExecutor(16) as threads:
        found = list(threads.map(ask, range(4000)))
    assert all(owner == said and seen for owner, said, seen, _ in found) and len({key for *_, key in found}) == 4
    vault.close()
