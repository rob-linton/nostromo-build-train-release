"""Run the in-memory scheduler tests, without the host I/O or replay suites."""

import os
from pathlib import Path
import sys
import unittest

SCHEDULER = Path(__file__).resolve().parents[1] / "train" / "sched"
STDLIB = Path(os.__file__).resolve().parent
SUITES = (
    "test_decide", "test_caphead", "test_floor", "test_head",
    "test_load1", "test_next", "test_place", "test_tlname",
)


def check_access(event, args):
    """Catch accidental service access in this test selection. This is not an OS sandbox."""
    if event == "open":
        name, _, flags = args
        if isinstance(name, int):
            return
        path = os.path.abspath(os.fsdecode(name))
        read_roots = (str(STDLIB) + os.sep, str(SCHEDULER) + os.sep)
        if path.startswith(read_roots) and not flags & (
            os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC
        ):
            return
        raise RuntimeError("The decision tests only read their source and the standard library")
    if event.startswith((
        "socket.", "subprocess.", "os.system", "os.exec", "os.posix_spawn",
        "os.fork", "os.kill", "os.unlink", "os.remove", "os.mkdir", "os.rename",
        "os.rmdir", "os.chmod", "os.putenv", "shutil.", "webbrowser.",
    )):
        raise RuntimeError("Unexpected external operation during the decision tests")
    if event == "ctypes.dlopen" and args[0] is not None:
        raise RuntimeError("The scheduler needs only the process C library")


def main():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(SCHEDULER / "tests"))
    sys.addaudithook(check_access)
    suite = unittest.TestLoader().loadTestsFromNames(SUITES)
    result = unittest.TextTestRunner().run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
