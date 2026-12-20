"""Install a Rafiq skill from this checkout into an AI coding agent, after showing exactly what will be written.

    python scripts/rafiq_install.py list
    python scripts/rafiq_install.py doctor
    python scripts/rafiq_install.py install rafiq-business-xray --target claude-code
    python scripts/rafiq_install.py uninstall rafiq-business-xray --target claude-code

Standard library only. It downloads nothing, runs nothing it installs and never asks for administrator rights.
The version is pinned by the commit you checked out. Each skill must match the digest in
docs/product/RAFIQ_SKILLS.json, so a changed or damaged file stops the install.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "docs" / "product" / "RAFIQ_SKILLS.json"
MARKER = ".rafiq-install.json"
LEGAL = ("LICENSE", "NOTICE", "docs/CREATOR.md")  # the license requires these to travel with every copy
# target: (user folder, project folder, command whose presence suggests the agent is installed)
TARGETS = {
    "claude-code": (".claude/skills", ".claude/skills", "claude"),
    "codex": (".agents/skills", ".agents/skills", "codex"),
    "antigravity": (".agents/skills", ".agents/skills", "agy"),
}


class InstallError(Exception):
    """A problem the person can act on. Nothing was changed unless the message says so."""


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_normalized(path: Path) -> bytes:
    """File bytes with LF line endings for text, so a Windows checkout has the same digest as any other."""
    data = path.read_bytes()
    return data if b"\0" in data else data.replace(b"\r\n", b"\n")


def skill_files(folder: Path) -> dict[str, bytes]:
    if not (folder / "SKILL.md").is_file():
        raise InstallError(f"{folder} has no SKILL.md")
    files = {}
    for path in sorted(folder.rglob("*")):
        if path.is_symlink():
            raise InstallError(f"{path} is a link. Skills may only contain regular files.")
        if path.is_file() and "__pycache__" not in path.parts:
            files[path.relative_to(folder).as_posix()] = read_normalized(path)
    return files


def digest(files: dict[str, bytes]) -> str:
    return sha("".join(f"{name}\0{sha(data)}\n" for name, data in sorted(files.items())).encode())


def load_registry(root: Path = ROOT) -> dict[str, dict]:
    data = json.loads((root / "docs" / "product" / "RAFIQ_SKILLS.json").read_text(encoding="utf-8"))
    return {s["id"]: s for s in data["skills"]}


def payload(skill: dict, root: Path = ROOT) -> dict[str, bytes]:
    """The files to install, checked against the registry, plus the license files."""
    files = skill_files(root / skill["path"])
    if digest(files) != skill["sha256"]:
        raise InstallError(f"{skill['id']}: the files do not match the registry digest. Check out a clean release commit.")
    for name in LEGAL:
        files.setdefault(name, read_normalized(root / name))
    return files


def destination(skill_id: str, target: str, scope: str, project: Path | None, home: Path | None = None) -> Path:
    user, local, _ = TARGETS[target]
    if scope == "project":
        base = Path(project or Path.cwd()).resolve()
        if not base.is_dir():
            raise InstallError(f"The project folder does not exist: {base}")
        return base / local / skill_id
    return (home or Path.home()) / user / skill_id


def read_marker(dest: Path) -> dict | None:
    """The record of an earlier install. Raises when the folder is not ours to change."""
    if dest.is_symlink() or (hasattr(dest, "is_junction") and dest.is_junction()):
        raise InstallError(f"{dest} is a link. Remove it yourself if you want Rafiq to use this place.")
    if not dest.exists():
        return None
    try:
        marker = json.loads((dest / MARKER).read_text(encoding="utf-8"))
        files = marker["files"]
        safe = marker["installer"] == "rafiq" and all(
            isinstance(v, str) and not PurePosixPath(k).is_absolute() and ".." not in PurePosixPath(k).parts
            and "\\" not in k and ":" not in k for k, v in files.items())
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        safe = False
    if not safe:
        raise InstallError(f"{dest} already exists and was not installed by Rafiq. Nothing was changed.")
    return marker


def changed_files(dest: Path, marker: dict) -> list[str]:
    """Files that were edited, removed or added since the install."""
    now = {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    edited = [n for n, h in marker["files"].items() if n not in now or sha((dest / n).read_bytes()) != h]
    return sorted(edited + list(now - set(marker["files"]) - {MARKER}))


def check_skill(skill: dict, target: str) -> None:
    if not skill["standalone"]:
        raise InstallError(f"{skill['id']} uses files from the whole repository. Clone the repository and open it instead.")
    if target not in skill["platforms"]:
        raise InstallError(f"{skill['id']} does not list {target} as a supported target.")


def install(skill: dict, dest: Path, root: Path = ROOT) -> str:
    """Write the skill. Returns installed, updated or unchanged. A failed update restores the earlier copy."""
    files = payload(skill, root)
    marker = read_marker(dest)
    wanted = {n: sha(d) for n, d in files.items()}
    if marker:
        edited = changed_files(dest, marker)
        if edited:
            raise InstallError(f"These files changed since the install: {', '.join(edited)}. Copy them somewhere safe, "
                               f"delete {dest}, then install again. Nothing was changed.")
        if marker["files"] == wanted:
            return "unchanged"
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Staged outside the skills folder, so an agent never loads a half-written copy. Same drive, so the move is a rename.
    work = Path(tempfile.mkdtemp(prefix=".rafiq-staging-", dir=dest.parent.parent))
    try:
        stage, old = work / "new", work / "old"
        for name, data in files.items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        record = {"installer": "rafiq", "id": skill["id"], "version": skill["version"], "files": wanted}
        (stage / MARKER).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        if marker:
            os.replace(dest, old)
        try:
            os.replace(stage, dest)
        except OSError:
            if marker:
                os.replace(old, dest)
            raise
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return "updated" if marker else "installed"


def uninstall(dest: Path) -> list[str]:
    """Remove only what the installer wrote and nobody edited. Returns the files that were kept."""
    marker = read_marker(dest)
    if marker is None:
        raise InstallError(f"Not installed: {dest}")
    kept = changed_files(dest, marker)
    for name in marker["files"]:
        if name not in kept:
            (dest / name).unlink(missing_ok=True)
    (dest / MARKER).unlink(missing_ok=True)
    for cache in [p for p in dest.rglob("__pycache__") if p.is_dir()]:
        shutil.rmtree(cache, ignore_errors=True)
    for folder in sorted((p for p in dest.rglob("*") if p.is_dir()), reverse=True):
        if not any(folder.iterdir()):
            folder.rmdir()
    if not any(dest.iterdir()):
        dest.rmdir()
    return [n for n in kept if (dest / n).exists()]


def confirm(question: str, yes: bool) -> None:
    if yes:
        return
    try:
        answer = input(f"{question} Type yes to continue: ") if sys.stdin.isatty() else None
    except EOFError:  # Windows reports its null device as a terminal
        answer = None
    if answer is None:
        raise InstallError("This needs your approval. Run it in a terminal, or add --yes after reading the plan above.")
    if answer.strip().lower() != "yes":
        raise InstallError("Cancelled. Nothing was changed.")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Install a Rafiq skill from this checkout.")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="show the skills and where they can be installed")
    sub.add_parser("doctor", help="check this computer and this checkout")
    sub.add_parser("refresh-registry", help="maintainers: record the current digest of every skill")
    for name in ("install", "uninstall"):
        cmd = sub.add_parser(name)
        cmd.add_argument("skill")
        cmd.add_argument("--target", required=True, choices=sorted(TARGETS))
        cmd.add_argument("--scope", choices=("user", "project"), default="user")
        cmd.add_argument("--project", type=Path, help="project folder, with --scope project")
        cmd.add_argument("--yes", action="store_true", help="you have read the plan and approve it")
        cmd.add_argument("--dry-run", action="store_true", help="show the plan and stop")
    args = ap.parse_args(argv)
    try:
        registry = load_registry()
        if args.command == "list":
            for s in registry.values():
                where = ", ".join(f"{k} ({v['status']})" for k, v in s["platforms"].items()) if s["standalone"] else "clone the repository"
                print(f"{s['id']} {s['version']}\n  {s['outcome']['en']}\n  Install: {where}")
            return 0
        if args.command == "doctor":
            ok = sys.version_info >= (3, 12)
            print(f"Python {sys.version.split()[0]}: {'ok' if ok else 'needs 3.12 or later'}")
            for target, (_, _, command) in TARGETS.items():
                print(f"{target}: {'found' if shutil.which(command) else 'command not found (it may still be installed as an app)'}")
            for s in registry.values():
                good = digest(skill_files(ROOT / s["path"])) == s["sha256"]
                ok = ok and good
                print(f"{s['id']}: {'files match the registry' if good else 'FILES DO NOT MATCH THE REGISTRY'}")
            return 0 if ok else 1
        if args.command == "refresh-registry":
            data = json.loads(REGISTRY.read_text(encoding="utf-8"))
            for s in data["skills"]:
                s["sha256"] = digest(skill_files(ROOT / s["path"]))
            REGISTRY.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
            print("Registry digests updated. Raise the version of every skill that changed.")
            return 0
        if args.skill not in registry:
            raise InstallError(f"Unknown skill '{args.skill}'. Run: python scripts/rafiq_install.py list")
        skill = registry[args.skill]
        dest = destination(args.skill, args.target, args.scope, args.project)
        if args.command == "uninstall":
            if read_marker(dest) is None:
                raise InstallError(f"Not installed: {dest}")
            print(f"Remove {args.skill} from {dest}\nFiles you edited or added are kept.")
            if args.dry_run:
                return 0
            confirm("Remove it?", args.yes)
            kept = uninstall(dest)
            print("Removed." if not kept else f"Removed. Kept your files: {', '.join(kept)}")
            return 0
        check_skill(skill, args.target)
        files = payload(skill)
        read_marker(dest)
        print(f"{skill['id']} {skill['version']} for {args.target} ({skill['platforms'][args.target]['status']})")
        print(f"Writes {len(files)} files to: {dest}")
        print(f"Needs: {', '.join(skill['dependencies']) or 'nothing else'}")
        print(f"The skill may use: {'; '.join(skill['permissions'])}")
        print(f"Your data: {skill['data_handling']}")
        if args.dry_run:
            return 0
        confirm("Install it?", args.yes)
        print(f"{install(skill, dest).capitalize()}: {dest}")
        print("Start a new session in your agent, then ask for the skill by name.")
        print(f"To remove it: python scripts/rafiq_install.py uninstall {skill['id']} --target {args.target}"
              + (f' --scope project --project "{args.project or Path.cwd()}"' if args.scope == "project" else ""))
        return 0
    except (InstallError, OSError) as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
