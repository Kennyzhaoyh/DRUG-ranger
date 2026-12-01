"""`drug_ranger run` keeps its output folder locked for as long as Snakemake runs."""

import fcntl
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from runs import write_inputs, write_run

#: Stands in for the Snakefile: Snakemake writes its process ID, then waits to be killed.
SNAKEFILE = """\
import os, pathlib, time
pathlib.Path("snakemake.pid").write_text(f"{os.getpid()}\\n")
time.sleep(60)
"""

#: Runs the command line with the Snakefile named first.
CLI = """\
import sys
from pathlib import Path
from drug_ranger import cli
cli.SNAKEFILE = Path(sys.argv[1])
cli.app(sys.argv[2:])
"""


def locked(path: Path) -> bool:
    with path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False


def wait_for(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.05)


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_the_lock_outlives_a_killed_command_while_snakemake_runs(tmp_path: Path) -> None:
    write_inputs(tmp_path)
    config = write_run(tmp_path)
    snakefile = tmp_path / "Snakefile"
    snakefile.write_text(SNAKEFILE)
    command = [sys.executable, "-c", CLI, str(snakefile), "run", str(config)]
    cli = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    written = tmp_path / "out" / "snakemake.pid"
    wait_for(lambda: written.is_file() and written.read_text().endswith("\n"))
    snakemake = int(written.read_text())
    try:
        cli.kill()
        cli.wait()

        assert locked(tmp_path / "out" / "work" / "run.lock")
    finally:
        os.kill(snakemake, signal.SIGKILL)
    wait_for(lambda: not alive(snakemake))
    assert not locked(tmp_path / "out" / "work" / "run.lock")
