"""Each person has one approved folder. Tools can only touch files inside it."""
import re
from pathlib import Path

from .config import get_settings

ALLOWED = {".txt", ".md", ".csv", ".json", ".log"}
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,119}$")


def root(user_id: int) -> Path:
    path = get_settings().data_dir / "files" / str(int(user_id))
    path.mkdir(parents=True, exist_ok=True)
    return path


def resolve(user_id: int, name: str) -> Path:
    """Only a plain file name is accepted: no folders, no '..', no hidden files, no symlinks."""
    if not isinstance(name, str) or not NAME.match(name) or ".." in name:
        raise ValueError("Use a plain file name such as notes.txt")
    if Path(name).suffix.lower() not in ALLOWED:
        raise ValueError("Allowed file types: " + ", ".join(sorted(ALLOWED)))
    base = root(user_id)
    path = base / name
    if path.is_symlink() or path.resolve().parent != base.resolve():
        raise ValueError("That file is outside the approved folder")
    return path


def listing(user_id: int) -> list[dict]:
    return [{"name": p.name, "size": p.stat().st_size}
            for p in sorted(root(user_id).iterdir()) if p.is_file() and not p.is_symlink()]
