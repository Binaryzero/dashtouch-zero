"""Runs the real ./setup in a throwaway folder. `python3`, and the .venv it
makes, are small stand-ins that record what they were asked to do."""
import os
import pathlib
import shutil
import subprocess

import pytest

SETUP = pathlib.Path(__file__).parents[2] / "setup"

FAKE_PYTHON3 = """#!/bin/bash
# stands in for `python3 -m venv .venv`
mkdir -p .venv/bin
printf '#!/bin/bash\\necho "python $*" >> calls\\n' > .venv/bin/python
printf '#!/bin/bash\\nprintf "dashtouch"  >> calls; printf " [%%s]" "$@" >> calls; echo >> calls\\n' > .venv/bin/dashtouch
chmod +x .venv/bin/*
echo "made venv" >> calls
"""


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "my repo"
    root.mkdir()
    shutil.copy(SETUP, root / "setup")
    fakes = tmp_path / "fakes"
    fakes.mkdir()
    (fakes / "python3").write_text(FAKE_PYTHON3)
    (fakes / "arduino-cli").write_text("#!/bin/bash\necho esp32:esp32\n")
    for f in fakes.iterdir():
        f.chmod(0o755)
    env = dict(os.environ, PATH=f"{fakes}:/usr/bin:/bin")

    def run(*args):
        (root / "calls").write_text("")
        r = subprocess.run(["bash", str(root / "setup"), *args], env=env,
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        return (root / "calls").read_text().splitlines()

    return root, run


def break_venv(root):
    (root / ".venv" / "bin" / "python").unlink()
    (root / ".venv" / "bin" / "python").symlink_to("/gone/python3.14")


def test_a_working_venv_is_reused(repo):
    root, run = repo
    assert run()[0] == "made venv"
    assert "made venv" not in run()
    assert not (root / ".venv-old").exists()


def test_a_broken_venv_is_rebuilt_and_the_old_one_kept(repo):
    root, run = repo
    run()
    break_venv(root)
    calls = run("--repair")
    assert "made venv" in calls
    assert (root / ".venv-old" / "bin" / "python").is_symlink()
    break_venv(root)
    run("--repair")
    assert len(list(root.glob(".venv-old*"))) == 2


def test_repair_refreshes_autostart_and_never_runs_setup(repo):
    _, run = repo
    assert run("--repair")[-1] == "dashtouch [install-agent] [--refresh]"


def test_plain_setup_still_forwards_its_arguments(repo):
    _, run = repo
    assert run("--port", "/dev/a b")[-1] == "dashtouch [setup] [--port] [/dev/a b]"
