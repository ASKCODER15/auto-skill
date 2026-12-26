"""Environment, CLI binary, MCP server, Taste memory, and Project DNA prober.

Implements Voyager-style (arXiv:2305.16291) environment affordance verification
with a 300-second binary cache so warm invocations run in < 1 ms on Windows/macOS/Linux.
"""

from __future__ import annotations

import json
import os
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config_loader import AppConfig, expand_path

PROBED_BINARIES: tuple[str, ...] = (
    "python",
    "node",
    "npm",
    "npx",
    "uv",
    "git",
    "rg",
    "ffmpeg",
    "ffprobe",
    "blender",
    "opencode",
    "codex",
    "claude",
    "flutter",
    "dart",
    "wrangler",
)

ENV_CACHE_TTL_SEC = 300.0


@dataclass
class ProjectDNA:
    cwd: Path
    project_root: Path
    detected_stacks: list[str] = field(default_factory=list)
    inferred_domains: list[str] = field(default_factory=list)
    has_existing_ui: bool = False
    media_files_present: bool = False
    brand_tokens: list[str] = field(default_factory=list)


@dataclass
class EnvSnapshot:
    binaries: dict[str, bool]
    mcp_servers: list[str]
    taste_files: list[str]
    project_dna: ProjectDNA


def _probe_binaries_cached(cache_path: Path, force_refresh: bool = False) -> dict[str, bool]:
    if not force_refresh and cache_path.is_file():
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            if (time.time() - float(data.get("ts", 0))) < ENV_CACHE_TTL_SEC:
                cached = data.get("binaries")
                if isinstance(cached, dict):
                    return {k: bool(v) for k, v in cached.items()}
        except Exception:
            pass

    found: dict[str, bool] = {}
    for b in PROBED_BINARIES:
        if b == "python" and os.name != "nt":
            found[b] = bool(shutil.which("python3") or shutil.which("python"))
        else:
            found[b] = bool(shutil.which(b))

    try:
        cache_path.write_text(
            json.dumps({"ts": time.time(), "binaries": found}),
            encoding="utf-8",
        )
    except Exception:
        pass
    return found


def _probe_mcp_servers(cfg: AppConfig) -> list[str]:
    servers: set[str] = set()
    for raw in cfg.roots_cfg.get("mcp_config_candidates", []):
        p = expand_path(raw)
        if not p.is_file():
            continue
        try:
            if p.suffix == ".json":
                obj = json.loads(p.read_text(encoding="utf-8"))
                for key in ("mcpServers", "servers"):
                    sub = obj.get(key)
                    if isinstance(sub, dict):
                        servers.update(str(k) for k in sub.keys())
        except Exception:
            continue
    return sorted(servers)


def _find_project_root(cwd: Path) -> Path:
    cur = cwd.resolve()
    for _ in range(5):
        if (cur / ".git").exists() or (cur / ".agents").is_dir():
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent
    return cwd.resolve()


def inspect_project_dna(cwd: Path) -> ProjectDNA:
    resolved_cwd = cwd.resolve() if cwd.exists() else Path.cwd().resolve()
    proj_root = _find_project_root(resolved_cwd)
    stacks: list[str] = []
    domains: set[str] = set()
    has_existing_ui = False
    media_present = False

    # Dynamically derive workspace brand tokens from project folder name (100% generic)
    slug_folder = "".join(ch if ch.isalnum() else "-" for ch in proj_root.name.lower()).strip("-")
    slug_folder = "-".join(part for part in slug_folder.split("-") if part)
    brand_tokens: list[str] = [slug_folder] if len(slug_folder) >= 3 else []

    pkg_json = resolved_cwd / "package.json"
    if not pkg_json.is_file() and (proj_root / "package.json").is_file():
        pkg_json = proj_root / "package.json"

    if pkg_json.is_file():
        stacks.append("node")
        try:
            pkg: dict[str, Any] = json.loads(pkg_json.read_text(encoding="utf-8"))
            deps: dict[str, Any] = {}
            for k in ("dependencies", "devDependencies", "peerDependencies"):
                if isinstance(pkg.get(k), dict):
                    deps.update(pkg[k])
            dep_names = {d.lower() for d in deps}
            if any("remotion" in d for d in dep_names):
                stacks.append("remotion")
                domains.update(("video-motion", "typography"))
            if any("hyperframes" in d for d in dep_names):
                stacks.append("hyperframes")
                domains.update(("video-motion", "typography"))
            if "three" in dep_names or "@react-three/fiber" in dep_names:
                stacks.append("threejs")
                domains.add("3d-game")
            if "gsap" in dep_names:
                stacks.append("gsap")
                domains.add("design-ui")
            if any(x in dep_names for x in ("next", "react", "vue", "svelte", "astro")):
                stacks.append("web-frontend")
                domains.update(("engineering", "design-ui"))
                has_existing_ui = True
            if "firebase" in dep_names or "firebase-admin" in dep_names:
                stacks.append("firebase")
                domains.update(("engineering", "security"))
            if "@supabase/supabase-js" in dep_names:
                stacks.append("supabase")
                domains.update(("engineering", "security"))
            if "p5" in dep_names:
                stacks.append("p5js")
                domains.add("3d-game")
        except Exception:
            pass

    for check_dir in {resolved_cwd, proj_root}:
        if (check_dir / "pubspec.yaml").is_file():
            stacks.append("flutter")
            domains.update(("engineering", "design-ui"))
            has_existing_ui = True
        if any((check_dir / w).is_file() for w in ("wrangler.jsonc", "wrangler.json", "wrangler.toml")):
            stacks.append("cloudflare-workers")
            domains.add("engineering")
        if (check_dir / "firebase.json").is_file() or (check_dir / "firestore.rules").is_file():
            if "firebase" not in stacks:
                stacks.append("firebase")
            domains.update(("engineering", "security"))
        if (check_dir / "pyproject.toml").is_file() or (check_dir / "requirements.txt").is_file():
            stacks.append("python")
            domains.add("engineering")
        if (check_dir / "index.html").is_file() or (check_dir / "src").is_dir() or (check_dir / "ui").is_dir():
            has_existing_ui = True
            if "web-frontend" not in stacks:
                stacks.append("web-frontend")
            domains.update(("engineering", "design-ui"))

        # Fast shallow scan (max 60 entries) for web / media / 3D / robotics artifacts
        try:
            for idx, entry in enumerate(os.scandir(check_dir)):
                if idx >= 60:
                    break
                if not entry.is_file():
                    continue
                ext = os.path.splitext(entry.name)[1].lower()
                if ext in {".html", ".css", ".tsx", ".jsx"}:
                    has_existing_ui = True
                    if "web-frontend" not in stacks:
                        stacks.append("web-frontend")
                    domains.update(("engineering", "design-ui"))
                elif ext in {".mp4", ".mov", ".mkv", ".webm", ".srt", ".ass", ".vtt"}:
                    media_present = True
                    domains.add("video-motion")
                elif ext in {".wav", ".mp3", ".flac", ".m4a"}:
                    media_present = True
                    domains.add("sound-audio")
                elif ext in {".blend", ".glb", ".gltf", ".obj"}:
                    domains.add("3d-game")
                elif ext in {".mjcf", ".urdf"}:
                    domains.add("robotics")
        except Exception:
            pass

    return ProjectDNA(
        cwd=resolved_cwd,
        project_root=proj_root,
        detected_stacks=sorted(set(stacks)),
        inferred_domains=sorted(domains),
        has_existing_ui=has_existing_ui,
        media_files_present=media_present,
        brand_tokens=brand_tokens,
    )


def discover_taste_files(cfg: AppConfig, cwd: Path) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()

    for raw in cfg.user_cfg.get("taste_files", []):
        p = expand_path(raw, cwd)
        if p.is_file():
            rp = str(p.resolve())
            if rp not in seen:
                seen.add(rp)
                found.append(rp)

    for raw in cfg.roots_cfg.get("taste_candidates", []):
        p = expand_path(raw, cwd)
        if p.is_file():
            rp = str(p.resolve())
            if rp not in seen:
                seen.add(rp)
                found.append(rp)

    return found


def probe_environment(
    cfg: AppConfig,
    cwd: Path | None = None,
    force_refresh: bool = False,
) -> EnvSnapshot:
    target_cwd = (cwd or Path.cwd()).resolve()
    return EnvSnapshot(
        binaries=_probe_binaries_cached(cfg.env_cache_path, force_refresh=force_refresh),
        mcp_servers=_probe_mcp_servers(cfg),
        taste_files=discover_taste_files(cfg, target_cwd),
        project_dna=inspect_project_dna(target_cwd),
    )
