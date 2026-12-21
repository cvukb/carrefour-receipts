"""The dbt profile must open the same database as the rest of the project."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PROFILES = Path(__file__).parents[2] / "transform" / "profiles.yml"


@pytest.mark.parametrize("env_file", ["DUCKDB_PATH=carrefour.duckdb\n", ""])
def test_relative_database_path_is_taken_from_the_repository_root(
    tmp_path: Path, env_file: str
) -> None:
    project = tmp_path / "transform"
    project.mkdir()
    shutil.copy(PROFILES, project)
    (project / "dbt_project.yml").write_text("name: carrefour\nprofile: carrefour\n")
    (tmp_path / ".env").write_text(env_file)
    env = {key: value for key, value in os.environ.items() if key != "DUCKDB_PATH"}

    # Same launch as `make dbt`: from transform/, the variable only in .env.
    subprocess.run(
        [sys.executable, "-m", "dbt.cli.main", "debug", "--profiles-dir", "."],
        cwd=project,
        env=env,
        check=True,
        capture_output=True,
    )

    assert (tmp_path / "carrefour.duckdb").exists()
    assert not (project / "carrefour.duckdb").exists()
