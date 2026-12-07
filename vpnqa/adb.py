"""A small, testable wrapper around the Android Debug Bridge.

Everything that talks to ``adb`` goes through :class:`Adb` so the checks in
``vpnqa.checks`` can be unit-tested against a fake executable instead of a
device.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

_ADB_NAMES = ("adb.exe", "adb")


class AdbNotFound(RuntimeError):
    """Raised when no ``adb`` binary can be located."""


class AdbError(RuntimeError):
    """Raised when a command fails and the caller asked for a hard failure."""


def find_adb() -> str:
    """Locate ``adb``.

    Search order: ``$ANDROID_SDK_ROOT``, ``$ANDROID_HOME``, then ``PATH``.
    """

    for env in ("ANDROID_SDK_ROOT", "ANDROID_HOME"):
        root = os.environ.get(env)
        if not root:
            continue
        for name in _ADB_NAMES:
            candidate = Path(root) / "platform-tools" / name
            if candidate.is_file():
                return str(candidate)

    found = shutil.which("adb")
    if found:
        return found

    raise AdbNotFound(
        "adb introuvable. Installe les platform-tools et definis "
        "ANDROID_SDK_ROOT, ou ajoute platform-tools au PATH."
    )


@dataclass(frozen=True)
class Result:
    """Outcome of a single ``adb`` invocation."""

    args: tuple[str, ...]
    stdout: str
    stderr: str
    code: int

    @property
    def ok(self) -> bool:
        return self.code == 0

    @property
    def text(self) -> str:
        return self.stdout.strip()


class Adb:
    """Run ``adb`` commands against one device."""

    def __init__(
        self,
        adb_path: str | None = None,
        serial: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.adb_path = adb_path or find_adb()
        self.serial = serial
        self.timeout = timeout

    def run(
        self,
        *args: str,
        timeout: float | None = None,
        check: bool = False,
    ) -> Result:
        cmd = [self.adb_path]
        if self.serial:
            cmd += ["-s", self.serial]
        cmd += list(args)

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout or self.timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise AdbError(
                f"timeout ({timeout or self.timeout}s) sur: {' '.join(args)}"
            ) from exc

        result = Result(tuple(args), proc.stdout, proc.stderr, proc.returncode)
        if check and not result.ok:
            raise AdbError(
                f"adb {' '.join(args)} a echoue (code {result.code}): "
                f"{result.stderr.strip() or result.stdout.strip()}"
            )
        return result

    # -- device discovery -------------------------------------------------

    def devices(self) -> list[tuple[str, str]]:
        """Return ``[(serial, state), ...]`` for every attached device."""

        out = self.run("devices").stdout.splitlines()
        found = []
        for line in out[1:]:
            line = line.strip()
            if not line or line.startswith("*"):
                continue
            parts = line.split()
            if len(parts) >= 2:
                found.append((parts[0], parts[1]))
        return found

    def wait_for_boot(self, timeout: float = 180.0) -> None:
        """Block until the device answers and has finished booting."""

        self.run("wait-for-device", timeout=timeout, check=True)
        self.shell("while [ \"$(getprop sys.boot_completed)\" != \"1\" ]; do sleep 1; done", timeout=timeout)

    # -- primitives -------------------------------------------------------

    def shell(self, command: str, timeout: float | None = None) -> Result:
        return self.run("shell", command, timeout=timeout)

    def getprop(self, name: str) -> str:
        return self.shell(f"getprop {name}").text

    def dumpsys(self, service: str) -> str:
        return self.shell(f"dumpsys {service}").stdout

    def installed(self, package: str) -> bool:
        out = self.shell(f"pm list packages {package}").stdout
        return package in out

    def install(self, apk: str, reinstall: bool = True) -> Result:
        args = ["install"]
        if reinstall:
            args.append("-r")
        return self.run(*args, str(apk), timeout=300, check=True)

    def force_stop(self, package: str) -> Result:
        return self.shell(f"am force-stop {package}")

    def launch(self, package: str, activity: str | None = None) -> Result:
        if activity:
            return self.shell(f"am start -n {package}/{activity}")
        return self.shell(f"monkey -p {package} -c android.intent.category.LAUNCHER 1")

    def focused_component(self) -> str:
        """Best-effort answer to 'which activity is in front?'."""

        for service, marker in (("activity", "mResumedActivity"), ("window", "mCurrentFocus")):
            for line in self.dumpsys(service).splitlines():
                if marker in line and "/" in line:
                    return line.strip()
        return ""

    # -- captures ---------------------------------------------------------

    def logcat_clear(self) -> Result:
        return self.run("logcat", "-c")

    def logcat_dump(self, filters: str | None = None, lines: int | None = None) -> str:
        args = ["logcat", "-d", "-v", "threadtime"]
        if lines:
            args += ["-t", str(lines)]
        if filters:
            args += filters.split()
        return self.run(*args, timeout=120).stdout

    def screenshot(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            [self.adb_path, *(["-s", self.serial] if self.serial else []), "exec-out", "screencap", "-p"],
            capture_output=True,
            timeout=self.timeout,
        )
        if proc.returncode != 0:
            raise AdbError(f"screencap a echoue: {proc.stderr.decode(errors='replace')}")
        target.write_bytes(proc.stdout)
        return target

    def ui_dump(self, local_path: str | Path) -> str:
        """Dump the current window hierarchy and return the XML text."""

        self.shell("uiautomator dump /sdcard/window.xml")
        target = Path(local_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.run("pull", "/sdcard/window.xml", str(target), check=True)
        return target.read_text(encoding="utf-8", errors="replace")

    def tap_bounds(self, bounds: str) -> Result:
        """Tap the centre of a ``[x1,y1][x2,y2]`` rectangle."""

        left, top = bounds.split("][")[0].strip("[").split(",")
        right, bottom = bounds.split("][")[1].strip("]").split(",")
        x = (int(left) + int(right)) // 2
        y = (int(top) + int(bottom)) // 2
        return self.shell(f"input tap {x} {y}")

    def svc(self, service: str, state: str) -> Result:
        return self.shell(f"svc {service} {state}")
