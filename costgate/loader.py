"""Load a project through any reader: local files, a git commit or the browser."""

import posixpath
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .config import Config, parse_config
from .errors import CostGateError

Reader = Callable[[str], str | None]


@dataclass
class Project:
    config: Config
    terraform: str | None
    compose: str | None

    def inputs(self) -> dict:
        """The project as plain data, holding only the settings its author wrote."""
        config = self.config.model_dump(mode="json", exclude_unset=True)
        return {"config": config, "terraform": self.terraform, "compose": self.compose}


def load_project(read: Reader, config_path: str) -> Project:
    text = read(config_path)
    if text is None:
        raise CostGateError(f"{config_path} was not found.")
    config = parse_config(text, config_path)
    folder = posixpath.dirname(config_path)
    return Project(config, _source(read, folder, config.sources.terraform), _source(read, folder, config.sources.compose))


def _source(read: Reader, folder: str, name: str | None) -> str | None:
    if name is None:
        return None
    clean = posixpath.normpath(name.replace("\\", "/"))
    if clean.startswith(("/", "../")) or clean == ".." or ":" in clean:
        raise CostGateError(f"sources: '{name}' must be inside the folder that holds costgate.yaml.")
    text = read(posixpath.join(folder, clean))
    if text is None:
        raise CostGateError(f"sources: '{name}' was not found.")
    return text


def disk_reader(root: Path) -> Reader:
    base = root.resolve()

    def read(name: str) -> str | None:
        path = (base / name).resolve()
        if not path.is_relative_to(base):
            raise CostGateError(f"{name} points outside {root}.")
        try:
            return path.read_text("utf-8-sig") if path.is_file() else None
        except UnicodeDecodeError as e:
            raise CostGateError(f"{name} is not UTF-8 text. In PowerShell, save it with: Out-File -Encoding utf8") from e

    return read


def git(*args: str) -> str:
    run = subprocess.run(["git", *args], capture_output=True, check=False)
    if run.returncode:
        raise CostGateError(f"git {args[0]} failed: {run.stderr.decode('utf-8', 'replace').strip()}")
    return run.stdout.decode("utf-8", "replace")


def git_reader(commit: str) -> Reader:
    """Read files out of a commit as data. Nothing is checked out or run."""
    files = set(git("ls-tree", "-r", "-z", "--name-only", "--full-tree", commit).split("\0"))
    return lambda name: git("show", f"{commit}:{name}") if name in files else None
