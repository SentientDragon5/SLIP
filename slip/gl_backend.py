"""
SLIP GL backend: hardware OpenGL, or Mesa llvmpipe (software) where there is none.

Windows binds opengl32.dll once per process, so the choice is made at startup,
before anything loads OpenGL (`select()`, called first thing by slip.app). A
child process (slip.gl_probe) checks for hardware OpenGL 3.3; its answer is
remembered per display driver, so later launches skip the check. Without
hardware OpenGL, PySide6's own Mesa build (opengl32sw.dll) is copied once to
<local app data>/SLIP/mesa/opengl32.dll and loaded instead, and every GL context
SLIP creates (`create_context()`) runs on it.

Linux: Mesa is the system OpenGL, and forcing software only sets its
LIBGL_ALWAYS_SOFTWARE switch. macOS: Apple's OpenGL 4.1 is always there and
there is no software renderer to force.
"""

import ctypes
import os
import shutil
import subprocess
import sys
from pathlib import Path

FORCE_SOFTWARE_ENV = "SLIP_SOFTWARE_GL"  # "1": always Mesa (the software test run, broken drivers)
PROBE_DRIVERS_KEY = "renderer/probed_display_drivers"
PROBE_RESULT_KEY = "renderer/hardware_gl"
_DISPLAY_CLASS_KEY = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"

_mesa_library: str | None = None  # Windows: the loaded Mesa DLL
_software = False


def is_software() -> bool:
    """True once software rendering is selected: every GL context renders on the CPU."""
    return _software


def select(force_software: bool = False):
    """Render in software when forced (argument or SLIP_SOFTWARE_GL=1) or, on Windows, when
    this machine has no hardware OpenGL 3.3. Call before anything creates a GL context."""
    global _software
    forced = force_software or os.environ.get(FORCE_SOFTWARE_ENV) == "1"
    if sys.platform == "win32":
        if _mesa_library is None and (forced or not _has_hardware_gl()):
            _load_mesa()
    elif sys.platform.startswith("linux") and forced:
        os.environ["LIBGL_ALWAYS_SOFTWARE"] = "1"  # Mesa's own switch to llvmpipe
        _software = True
    elif forced:
        print("[SLIP] Software rendering is not available on macOS; using Apple's OpenGL.", file=sys.stderr)


def create_context():
    """A standalone OpenGL 3.3 context on the selected backend."""
    import moderngl

    if _mesa_library is not None:
        return moderngl.create_standalone_context(require=330, libgl=_mesa_library)
    return moderngl.create_context(standalone=True, require=330)


def _has_hardware_gl() -> bool:
    """The probe's answer, run again only when the display drivers changed."""
    from PySide6.QtCore import QSettings

    settings = QSettings()
    drivers = _display_drivers()
    if settings.value(PROBE_DRIVERS_KEY) == drivers:
        return settings.value(PROBE_RESULT_KEY, type=bool)
    has_hardware = _run_probe()
    settings.setValue(PROBE_DRIVERS_KEY, drivers)
    settings.setValue(PROBE_RESULT_KEY, has_hardware)
    settings.sync()
    return has_hardware


def _run_probe() -> bool:
    frozen = getattr(sys, "frozen", False)
    command = [sys.executable, "--probe-gl"] if frozen else [sys.executable, "-m", "slip.gl_probe"]
    try:
        result = subprocess.run(command, capture_output=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def _display_drivers() -> str:
    """Name and version of every display driver, from the registry (no GL loaded)."""
    import winreg

    drivers = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _DISPLAY_CLASS_KEY) as display_class:
            for index in range(winreg.QueryInfoKey(display_class)[0]):
                name = winreg.EnumKey(display_class, index)
                if not name.isdigit():
                    continue
                try:
                    with winreg.OpenKey(display_class, name) as adapter:
                        description = winreg.QueryValueEx(adapter, "DriverDesc")[0]
                        version = winreg.QueryValueEx(adapter, "DriverVersion")[0]
                except OSError:
                    continue  # an adapter key without a driver
                drivers.append(f"{description} {version}")
    except OSError:
        return ""
    return "; ".join(sorted(drivers))


def _load_mesa():
    """Copy PySide6's Mesa build to the user cache as opengl32.dll and load it."""
    global _mesa_library, _software
    import PySide6

    source = Path(PySide6.__file__).parent / "opengl32sw.dll"
    if not source.is_file():
        raise RuntimeError(f"Software OpenGL is missing: {source} not found")
    target = Path(os.environ["LOCALAPPDATA"]) / "SLIP" / "mesa" / "opengl32.dll"
    if not target.is_file() or target.stat().st_size != source.stat().st_size:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    ctypes.WinDLL(str(target))  # loaded before ModernGL asks for opengl32.dll by this path
    _mesa_library = str(target)
    _software = True
