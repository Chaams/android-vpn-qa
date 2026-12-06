"""Shared fixtures: a fake ``adb`` that answers from a table of canned output."""

from __future__ import annotations

import pytest

from vpnqa.adb import Adb, Result


class FakeAdb(Adb):
    """An :class:`Adb` whose output is decided by substring matching.

    ``responses`` maps a substring of the command to ``(exit_code, stdout)``.
    The first pattern found in the command wins, so put specific commands
    before generic ones.
    """

    def __init__(self, responses: dict[str, tuple[int, str]] | None = None) -> None:
        super().__init__(adb_path="adb-fake", serial=None)
        self.responses = responses or {}
        self.calls: list[str] = []

    def run(self, *args: str, timeout: float | None = None, check: bool = False) -> Result:
        command = " ".join(args)
        self.calls.append(command)
        for pattern, (code, stdout) in self.responses.items():
            if pattern in command:
                result = Result(tuple(args), stdout, "", code)
                break
        else:
            result = Result(tuple(args), "", f"fake adb: aucune reponse pour '{command}'", 1)

        if check and not result.ok:
            raise RuntimeError(result.stderr)
        return result


IP_LINK_TUN = """\
1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536
2: eth0: <BROADCAST,UP> mtu 1500
3: tun0: <POINTOPOINT,UP,LOWER_UP> mtu 1500
"""

IP_LINK_NO_TUN = """\
1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536
2: wlan0: <BROADCAST,UP> mtu 1500
"""


@pytest.fixture
def fake_adb() -> FakeAdb:
    return FakeAdb()
