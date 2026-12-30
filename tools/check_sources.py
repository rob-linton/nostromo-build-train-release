"""Parse Python and shell sources without installing or starting any service."""

import ast
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    if sys.version_info < (3, 12):
        raise SystemExit("Use Python 3.12 or later for the application sources.")
    bash = shutil.which("bash")
    if not bash or subprocess.run(
        [bash, "--noprofile", "--norc", "-c",
         "(( BASH_VERSINFO[0] > 5 || (BASH_VERSINFO[0] == 5 && BASH_VERSINFO[1] >= 2) ))"],
        env={"HOME": "/nonexistent", "PATH": "/usr/bin:/bin"},
    ).returncode:
        raise SystemExit("Bash 5.2 or later is required for the shell checks.")
    root = Path(__file__).resolve().parents[1]
    files = sorted(path for directory in ("train", "lanes", "docs", "live", "sandbox", "tools")
                   for path in (root / directory).rglob("*") if path.is_file())
    python_count = shell_count = 0
    for path in files:
        if path.suffix == ".py":
            ast.parse(path.read_bytes(), filename=str(path.relative_to(root)))
            python_count += 1
        elif path.suffix == ".sh":
            subprocess.run(
                [bash, "--noprofile", "--norc", "-n"],
                input=path.read_bytes(), check=True,
                env={"HOME": "/nonexistent", "PATH": "/usr/bin:/bin"},
            )
            shell_count += 1
    print(f"Parsed {python_count} Python files and {shell_count} shell files.")


if __name__ == "__main__":
    main()
