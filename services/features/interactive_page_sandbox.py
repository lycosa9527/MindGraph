"""Per-session isolated sandbox for teaching-skill files, installs, and scripts.

Durable skill archives stay in private workspace storage. The server keeps only
temporary extract, install, and session directories, then deletes them. Commands
run in a container when Docker is available, otherwise in a user namespace with a
private root. Neither path can see the host home, project tree, another account,
or another session.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

from services.features.teaching_skill_package import (
    SkillPackageError,
    inspect_skill_package,
    package_manifests,
    package_scripts,
    package_skill_root,
)
from services.features.teaching_workspace import ITEM_PATTERN

SANDBOX_ROOT = Path.home() / ".mindgraph" / "teaching-sandbox"
_INSTALL_TIMEOUT = 90.0
_RUN_TIMEOUT = 30.0
_OUTPUT_LIMIT = 16_000
_READ_LIMIT = 256 * 1024
_TEMP_TTL = 24 * 60 * 60
_DOCKER_IMAGE = os.environ.get("TEACHING_SANDBOX_IMAGE", "").strip()
_UNSHARE_FLAGS = ("--user", "--map-root-user", "--mount", "--pid", "--fork", "--mount-proc")
_OFFLINE_FLAGS = (*_UNSHARE_FLAGS, "--net")
_UNSHARE_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"
_HTTPS_URL = re.compile(r"^https://[A-Za-z0-9][A-Za-z0-9.-]*(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~/-]*)?$")
_DEFAULT_NPM_REGISTRY = "https://registry.npmmirror.com"
_DEFAULT_NODE_DIST = "https://npmmirror.com/mirrors/node"
_DEFAULT_PYPI_INDEX = "https://pypi.tuna.tsinghua.edu.cn/simple"


class SandboxError(RuntimeError):
    """The isolated runtime could not complete the requested step."""


def sandbox_available() -> bool:
    """True when this host can start an isolated command."""
    return _docker_ready() or _unshare_ready()


def _https_url(raw: str, fallback: str) -> str:
    """Keep an HTTPS mirror URL, or fall back when the override is unusable."""
    value = raw.strip()
    if _HTTPS_URL.fullmatch(value):
        return value
    return fallback


def npm_registry() -> str:
    """China npm mirror used for skill package installs."""
    return _https_url(os.environ.get("TEACHING_SANDBOX_NPM_REGISTRY", ""), _DEFAULT_NPM_REGISTRY)


def node_dist_url() -> str:
    """China Node binary mirror used by native npm packages."""
    return _https_url(os.environ.get("TEACHING_SANDBOX_NODE_DIST", ""), _DEFAULT_NODE_DIST)


def pypi_index() -> str:
    """China PyPI mirror used for skill package installs."""
    return _https_url(os.environ.get("TEACHING_SANDBOX_PYPI_INDEX", ""), _DEFAULT_PYPI_INDEX)


def _docker_ready() -> bool:
    """Docker is used only when a local image is already present."""
    if not _DOCKER_IMAGE or shutil.which("docker") is None:
        return False
    try:
        probe = subprocess.run(
            ["docker", "image", "inspect", _DOCKER_IMAGE],
            capture_output=True,
            check=False,
            timeout=5,
            env={"PATH": "/usr/bin:/bin"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return probe.returncode == 0


def _unshare_ready() -> bool:
    """Some hosts ship unshare but deny UID mapping or network namespaces."""
    if os.name != "posix" or shutil.which("unshare", path=_UNSHARE_PATH) is None:
        return False
    try:
        probe = subprocess.run(
            ["unshare", *_OFFLINE_FLAGS, "true"],
            capture_output=True,
            check=False,
            timeout=5,
            env={"PATH": _UNSHARE_PATH},
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return probe.returncode == 0


def _node_prefix() -> Path | None:
    """Return the Node install directory that owns the current ``node`` binary."""
    node = shutil.which("node")
    if not node:
        return None
    return Path(node).resolve().parent.parent


def _python_prefix() -> Path | None:
    """Return the active interpreter prefix when it includes pip."""
    prefix = Path(sys.prefix)
    if (prefix / "bin" / "python").is_file() and (prefix / "bin" / "pip").is_file():
        return prefix
    return None


def user_root(owner_id: int) -> Path:
    """Private sandbox root for one account."""
    root = SANDBOX_ROOT / str(int(owner_id))
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    os.chmod(root, 0o700)
    return root


def skill_cache(owner_id: int, skill_id: str) -> Path:
    """Temporary extract and install directory for one account skill."""
    path = user_root(owner_id) / "skills" / skill_id
    path.mkdir(parents=True, mode=0o700, exist_ok=True)
    return path


def drop_skill_cache(owner_id: int, skill_id: str) -> None:
    """Remove one skill cache without touching other accounts."""
    shutil.rmtree(SANDBOX_ROOT / str(int(owner_id)) / "skills" / skill_id, ignore_errors=True)


def session_root(owner_id: int, session_id: str) -> Path:
    """Private workspace for one teaching session."""
    if not re.fullmatch(ITEM_PATTERN, session_id):
        raise SandboxError("Invalid session")
    parent = user_root(owner_id) / "sessions"
    parent.mkdir(mode=0o700, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f"{session_id}-", dir=parent))


def _purge_stale_dirs(folder: Path, keep: str | None = None) -> None:
    """Drop abandoned temporary directories for this account only."""
    if not folder.is_dir():
        return
    cutoff = time.time() - _TEMP_TTL
    for entry in folder.iterdir():
        if keep is not None and entry.name == keep:
            continue
        if not entry.is_dir():
            continue
        try:
            age = entry.stat().st_mtime
        except OSError:
            continue
        if age < cutoff:
            shutil.rmtree(entry, ignore_errors=True)


def purge_stale_temps(owner_id: int, keep_session: str) -> None:
    """Keep only recent session workspaces and skill caches on this host."""
    root = user_root(owner_id)
    _purge_stale_dirs(root / "sessions", keep_session)
    _purge_stale_dirs(root / "skills")


def _bind_mounts() -> list[tuple[str, str]]:
    """Host directories that the sandbox may see, mapped to private destinations."""
    mounts = [("/usr", "/usr"), ("/lib", "/lib"), ("/bin", "/bin"), ("/dev", "/dev")]
    if Path("/lib64").is_dir():
        mounts.append(("/lib64", "/lib64"))
    if Path("/sbin").is_dir():
        mounts.append(("/sbin", "/sbin"))
    if Path("/etc/ssl").is_dir():
        mounts.append(("/etc/ssl", "/etc/ssl"))
    node = _node_prefix()
    if node is not None:
        mounts.append((str(node), "/opt/node"))
    python = _python_prefix()
    if python is not None:
        mounts.append((str(python), "/opt/python"))
    return mounts


def _write_runner(
    workspace: Path,
    argv: list[str],
    cwd: str,
    timeout: float,
    extra_env: dict[str, str] | None = None,
) -> None:
    """Write the in-sandbox runner. Host environment variables stay out."""
    spec = {
        "argv": argv,
        "cwd": cwd,
        "timeout": timeout,
        "path": "/workspace/.venv/bin:/opt/python/bin:/opt/node/bin:/usr/bin:/bin",
        "env": extra_env or {},
    }
    spec_path = workspace / ".mg-run.json"
    runner_path = workspace / ".mg-run.py"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    runner_path.write_text(
        "import json, os, subprocess, sys\n"
        "spec = json.load(open('/workspace/.mg-run.json', encoding='utf-8'))\n"
        "os.chdir(spec['cwd'])\n"
        "env = {'PATH': spec['path'], 'HOME': '/tmp', 'LANG': 'C.UTF-8'}\n"
        "env.update(spec.get('env') or {})\n"
        "proc = subprocess.run(spec['argv'], cwd=spec['cwd'], env=env, "
        "capture_output=True, text=True, timeout=spec['timeout'])\n"
        "sys.stdout.write(proc.stdout)\n"
        "sys.stderr.write(proc.stderr)\n"
        "raise SystemExit(proc.returncode)\n",
        encoding="utf-8",
    )
    os.chmod(spec_path, 0o600)
    os.chmod(runner_path, 0o500)


def _unshare_script(workspace: Path) -> str:
    """Build the host-side namespace script that chroots into a private root."""
    root = workspace / ".root"
    mounts = "\n".join(
        f"mkdir -p {shlex.quote(str(root) + dest)} && mount --rbind {shlex.quote(src)} {shlex.quote(str(root) + dest)}"
        for src, dest in _bind_mounts()
    )
    python = "/opt/python/bin/python" if _python_prefix() is not None else "/usr/bin/python3"
    quoted_root = shlex.quote(str(root))
    quoted_workspace = shlex.quote(str(workspace))
    return f"""
set -e
mount --make-rprivate /
mkdir -p {quoted_root}
mount -t tmpfs tmpfs {quoted_root}
mkdir -p {quoted_root}/workspace {quoted_root}/proc {quoted_root}/tmp {quoted_root}/etc {quoted_root}/opt
{mounts}
mount --bind {quoted_workspace} {quoted_root}/workspace
mount -t proc proc {quoted_root}/proc
if [ -f /etc/resolv.conf ]; then cp /etc/resolv.conf {quoted_root}/etc/resolv.conf; fi
chroot {quoted_root} {python} /workspace/.mg-run.py
"""


def _run_docker(workspace: Path, network: bool, timeout: float) -> subprocess.CompletedProcess[str]:
    """Run the prepared command in a container that only sees this workspace."""
    net = "bridge" if network else "none"
    return subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            net,
            "--read-only",
            "--tmpfs",
            "/tmp",
            "-v",
            f"{workspace}:/workspace:rw",
            "-w",
            "/workspace",
            _DOCKER_IMAGE,
            "python3",
            "/workspace/.mg-run.py",
        ],
        capture_output=True,
        text=True,
        timeout=timeout + 5,
        check=False,
        env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
    )


def _run_unshare(workspace: Path, network: bool, timeout: float) -> subprocess.CompletedProcess[str]:
    """Run the prepared command in a private-root user namespace."""
    flags = _UNSHARE_FLAGS if network else _OFFLINE_FLAGS
    return subprocess.run(
        ["unshare", *flags, "bash", "--noprofile", "--norc", "-c", _unshare_script(workspace)],
        capture_output=True,
        text=True,
        timeout=timeout + 5,
        check=False,
        env={"PATH": _UNSHARE_PATH, "HOME": "/tmp", "LANG": "C.UTF-8"},
    )


def run_isolated(
    workspace: Path,
    argv: list[str],
    *,
    cwd: str = "/workspace",
    network: bool,
    timeout: float,
    extra_env: dict[str, str] | None = None,
) -> str:
    """Run one argv list inside the private root. Host files stay hidden."""
    docker = _docker_ready()
    if not docker and not _unshare_ready():
        raise SandboxError("Sandbox unavailable")
    if not argv or any(not isinstance(part, str) or not part or "\0" in part for part in argv):
        raise SandboxError("Invalid sandbox command")
    workspace.mkdir(parents=True, mode=0o700, exist_ok=True)
    _write_runner(workspace, argv, cwd, timeout, extra_env)
    try:
        if docker:
            completed = _run_docker(workspace, network, timeout)
        else:
            completed = _run_unshare(workspace, network, timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SandboxError("Sandbox command failed") from exc
    output = (completed.stdout + completed.stderr).strip()
    if completed.returncode != 0:
        raise SandboxError(output[:_OUTPUT_LIMIT] or "Sandbox command failed")
    return output[:_OUTPUT_LIMIT]


def _extract(cache: Path, files: dict[str, bytes]) -> None:
    """Write inspected files into the skill cache."""
    for relative, data in files.items():
        target = cache / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def _install_manifests(cache: Path, files: dict[str, bytes]) -> None:
    """Install only the manifests that belong to this skill directory."""
    for manifest in package_manifests(files):
        name = Path(manifest).name.lower()
        parent = str(Path(manifest).parent)
        cwd = "/workspace" if parent == "." else f"/workspace/{parent}"
        if name == "package.json" and _node_prefix() is not None:
            registry = npm_registry()
            run_isolated(
                cache,
                [
                    "/opt/node/bin/npm",
                    "install",
                    "--omit=dev",
                    "--cache",
                    "/tmp/npm",
                    "--registry",
                    registry,
                ],
                cwd=cwd,
                network=True,
                timeout=_INSTALL_TIMEOUT,
                extra_env={
                    "NPM_CONFIG_REGISTRY": registry,
                    "NPM_CONFIG_DISTURL": node_dist_url(),
                },
            )
        elif name in {"requirements.txt", "pyproject.toml"} and _python_prefix() is not None:
            venv = cache / ".venv"
            if not venv.exists():
                run_isolated(
                    cache,
                    ["/opt/python/bin/python", "-m", "venv", "/workspace/.venv"],
                    network=False,
                    timeout=_INSTALL_TIMEOUT,
                )
            requirement = Path(manifest).name if name == "requirements.txt" else "."
            flag = "-r" if name == "requirements.txt" else ""
            index = pypi_index()
            argv = ["/workspace/.venv/bin/pip", "install", "-i", index]
            if flag:
                argv.extend([flag, requirement])
            else:
                argv.append(requirement)
            run_isolated(
                cache,
                argv,
                cwd=cwd,
                network=True,
                timeout=_INSTALL_TIMEOUT,
                extra_env={"PIP_INDEX_URL": index},
            )


def warm_skill_cache(owner_id: int, skill_id: str, payload: bytes) -> bool:
    """Extract and install one stored package into this account's cache."""
    files = inspect_skill_package(payload)
    if not sandbox_available():
        raise SandboxError("Sandbox unavailable")
    _populate_cache(skill_cache(owner_id, skill_id), files, payload)
    return True


_ignore_copy = shutil.ignore_patterns(".lock", ".ready", ".root", ".mg-run.json", ".mg-run.py")


def _populate_cache(cache: Path, files: dict[str, bytes], payload: bytes, destination: Path | None = None) -> None:
    """Copy only a complete install of this exact archive, even after reinstall on another worker."""
    digest = hashlib.sha256(payload).hexdigest()
    lock_path = cache / ".lock"
    descriptor = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        marker = cache / ".ready"
        if not marker.is_file() or marker.read_text(encoding="utf-8") != digest:
            for item in cache.iterdir():
                if item != lock_path:
                    if item.is_symlink() or not item.is_dir():
                        item.unlink()
                    else:
                        shutil.rmtree(item)
            _extract(cache, files)
            _install_manifests(cache, files)
            marker.write_text(digest, encoding="utf-8")
        os.utime(cache, None)
        if destination is not None:
            shutil.copytree(cache, destination, symlinks=True, ignore=_ignore_copy)
    finally:
        os.close(descriptor)


class UserSandbox:
    """One teaching-session workspace owned by a single account."""

    def __init__(
        self,
        owner_id: int,
        session_id: str | None = None,
        env: dict[str, str] | None = None,
    ) -> None:
        self.owner_id = int(owner_id)
        self.session_id = session_id or str(uuid.uuid4())
        self.root = session_root(self.owner_id, self.session_id)
        self.prepared = False
        self.scripts: dict[str, list[str]] = {}
        self.files: dict[str, list[str]] = {}
        self.roots: dict[str, str] = {}
        self.env = dict(env or {})
        self._workspace_lock = threading.Lock()

    def prepare(self, packages: list[tuple[str, bytes]]) -> None:
        """Warm skill caches and copy the skill tree into this session workspace."""
        if not sandbox_available():
            raise SandboxError("Sandbox unavailable")
        with self._workspace_lock:
            if not self.root.is_dir():
                raise SandboxError("Session closed")
            purge_stale_temps(self.owner_id, self.root.name)
            for skill_id, payload in packages:
                try:
                    files = inspect_skill_package(payload)
                except SkillPackageError as exc:
                    raise SandboxError("Skill package is invalid") from exc
                skill_dir = self.root / "skills" / skill_id
                _populate_cache(skill_cache(self.owner_id, skill_id), files, payload, skill_dir)
                self.scripts[skill_id] = package_scripts(files)
                self.files[skill_id] = sorted(files)
                self.roots[skill_id] = package_skill_root(files)
            self.prepared = bool(self.files)

    def inventory(self) -> str:
        """Return skill IDs and companion paths so the page agent can open sandbox files."""
        blocks: list[str] = []
        for skill_id, names in self.files.items():
            lines = [f"skill_id: {skill_id}", "files:", *names]
            scripts = self.scripts.get(skill_id) or []
            if scripts:
                lines.extend(["scripts:", *scripts])
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks)

    def list_files(self, skill_id: str) -> str:
        """List companion files for one skill in this session."""
        names = self.files.get(skill_id)
        if names is None:
            raise SandboxError("Unknown skill")
        return "\n".join(names) if names else "No skill files."

    def run_script(self, skill_id: str, relative: str, args: list[str]) -> str:
        """Run a stored script with its installed dependencies and required environment."""
        allowed = self.scripts.get(skill_id) or []
        if relative not in allowed:
            raise SandboxError("Unknown skill script")
        if any(not isinstance(arg, str) or len(arg) > 200 or "\0" in arg for arg in args):
            raise SandboxError("Invalid script arguments")
        suffix = Path(relative).suffix.lower()
        if suffix == ".py":
            binary = (
                f"/workspace/skills/{skill_id}/.venv/bin/python"
                if (self.root / "skills" / skill_id / ".venv" / "pyvenv.cfg").is_file()
                else "/opt/python/bin/python"
            )
        elif suffix == ".sh":
            binary = "/bin/bash"
        else:
            binary = "/opt/node/bin/node"
            if _node_prefix() is None:
                raise SandboxError("Node is unavailable")
        root = self.roots.get(skill_id, ".")
        cwd = f"/workspace/skills/{skill_id}" if root == "." else f"/workspace/skills/{skill_id}/{root}"
        with self._workspace_lock:
            if not self.prepared:
                raise SandboxError("Session closed")
            return run_isolated(
                self.root,
                [binary, f"/workspace/skills/{skill_id}/{relative}", *args],
                cwd=cwd,
                network=bool(self.env),
                timeout=_RUN_TIMEOUT,
                extra_env=self.env or None,
            )

    def read_file(self, relative: str, skill_id: str | None = None) -> str:
        """Read one text file from this session sandbox."""
        path_text = relative.replace("\\", "/").strip()
        if path_text.startswith("{baseDir}/") or path_text == "{baseDir}":
            owner = skill_id if skill_id in self.files else None
            if owner is None and len(self.files) == 1:
                owner = next(iter(self.files))
            if owner is None:
                raise SandboxError("Unknown sandbox file")
            suffix = path_text.removeprefix("{baseDir}").lstrip("/")
            path_text = f"skills/{owner}/{self.roots[owner]}/{suffix}"
        elif skill_id and skill_id in self.files and not path_text.startswith("skills/"):
            path_text = f"skills/{skill_id}/{path_text}"
        path = (self.root / path_text).resolve()
        if not path.is_relative_to(self.root.resolve()) or not path.is_file():
            raise SandboxError("Unknown sandbox file")
        with path.open(encoding="utf-8", errors="replace") as source:
            return source.read(_READ_LIMIT)

    def close(self) -> None:
        """Delete this request's session workspace. Durable archives stay in storage."""
        with self._workspace_lock:
            self.prepared = False
            shutil.rmtree(self.root, ignore_errors=True)
