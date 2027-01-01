"""Environment, CLI binary, MCP server, Taste memory, and Project DNA prober.

Implements Voyager-style (arXiv:2305.16291) environment affordance verification
with a 300-second binary cache so warm invocations run in < 1 ms on Windows/macOS/Linux.
"""

from __future__ import annotations

import json
import math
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

    def to_cache_dict(self) -> dict[str, Any]:
        return {
            "cwd": str(self.cwd),
            "project_root": str(self.project_root),
            "detected_stacks": self.detected_stacks,
            "inferred_domains": self.inferred_domains,
            "has_existing_ui": self.has_existing_ui,
            "media_files_present": self.media_files_present,
            "brand_tokens": self.brand_tokens,
        }

    @classmethod
    def from_cache_dict(cls, d: dict[str, Any]) -> ProjectDNA:
        return cls(
            cwd=Path(str(d["cwd"])),
            project_root=Path(str(d["project_root"])),
            detected_stacks=list(d.get("detected_stacks", [])),
            inferred_domains=list(d.get("inferred_domains", [])),
            has_existing_ui=bool(d.get("has_existing_ui", False)),
            media_files_present=bool(d.get("media_files_present", False)),
            brand_tokens=list(d.get("brand_tokens", [])),
        )


@dataclass
class EnvSnapshot:
    binaries: dict[str, bool]
    mcp_servers: list[str]
    taste_files: list[str]
    project_dna: ProjectDNA


_ENV_MEM_CACHE: dict[str, tuple[float, dict[str, bool], list[str]]] = {}


def _probe_env_cached(cfg: AppConfig, force_refresh: bool = False) -> tuple[dict[str, bool], list[str]]:
    cache_path = cfg.env_cache_path
    cache_key = str(cache_path)
    now = time.time()

    if not force_refresh:
        mem_hit = _ENV_MEM_CACHE.get(cache_key)
        if mem_hit and (now - mem_hit[0]) < ENV_CACHE_TTL_SEC:
            return mem_hit[1], mem_hit[2]

        if cache_path.is_file():
            try:
                data = json.loads(cache_path.read_text(encoding="utf-8"))
                ts = float(data.get("ts", 0))
                if math.isfinite(ts) and ts <= now + 60.0 and (now - ts) < ENV_CACHE_TTL_SEC:
                    cached_bins = data.get("binaries")
                    cached_mcps = data.get("mcp_servers")
                    if isinstance(cached_bins, dict) and cached_bins and isinstance(cached_mcps, list):
                        bins_out = {k: bool(v) for k, v in cached_bins.items()}
                        mcps_out = [str(x) for x in cached_mcps]
                        _ENV_MEM_CACHE[cache_key] = (ts, bins_out, mcps_out)
                        return bins_out, mcps_out
            except Exception:
                pass

    found: dict[str, bool] = {}
    for b in PROBED_BINARIES:
        if b == "python" and os.name != "nt":
            found[b] = bool(shutil.which("python3") or shutil.which("python"))
        else:
            found[b] = bool(shutil.which(b))

    mcps = _probe_mcp_servers(cfg)
    _ENV_MEM_CACHE[cache_key] = (now, found, mcps)
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        existing_ws: dict[str, Any] = {}
        if cache_path.is_file():
            try:
                old = json.loads(cache_path.read_text(encoding="utf-8"))
                if isinstance(old, dict) and isinstance(old.get("workspaces"), dict):
                    existing_ws = old["workspaces"]
            except Exception:
                pass
        payload_out: dict[str, Any] = {"ts": now, "binaries": found, "mcp_servers": mcps}
        if existing_ws:
            payload_out["workspaces"] = existing_ws
        tmp_path = cache_path.with_suffix(f".json.{os.getpid()}.tmp")
        tmp_path.write_text(json.dumps(payload_out), encoding="utf-8")
        os.replace(tmp_path, cache_path)
    except Exception:
        pass
    return found, mcps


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


_DNA_MEM_CACHE: dict[str, tuple[float, ProjectDNA]] = {}
_TASTE_MEM_CACHE: dict[str, tuple[float, list[str]]] = {}


def probe_environment(
    cfg: AppConfig,
    cwd: Path | None = None,
    force_refresh: bool = False,
) -> EnvSnapshot:
    target_cwd = (cwd or Path.cwd()).resolve()
    cwd_str = str(target_cwd)
    now = time.time()

    binaries, mcps = _probe_env_cached(cfg, force_refresh=force_refresh)

    taste_key = f"{cwd_str}|{len(cfg.user_cfg.get('taste_files', []))}"
    dna_hit = _DNA_MEM_CACHE.get(cwd_str)
    taste_hit = _TASTE_MEM_CACHE.get(taste_key)

    if not force_refresh and dna_hit and (now - dna_hit[0]) < 60.0 and taste_hit and (now - taste_hit[0]) < 60.0:
        return EnvSnapshot(
            binaries=binaries,
            mcp_servers=mcps,
            taste_files=taste_hit[1],
            project_dna=dna_hit[1],
        )

    # Check disk workspace_cache inside env_cache.json for cross-process CLI speed (<0.5 ms)
    disk_obj: dict[str, Any] = {}
    if not force_refresh and cfg.env_cache_path.is_file():
        try:
            disk_obj = json.loads(cfg.env_cache_path.read_text(encoding="utf-8"))
            ws_map = disk_obj.get("workspaces", {})
            ws_entry = ws_map.get(taste_key) if isinstance(ws_map, dict) else None
            if isinstance(ws_entry, dict) and (now - float(ws_entry.get("ts", 0))) < 60.0:
                dna = ProjectDNA.from_cache_dict(ws_entry["dna"])
                tastes = [str(x) for x in ws_entry.get("tastes", [])]
                _DNA_MEM_CACHE[cwd_str] = (now, dna)
                _TASTE_MEM_CACHE[taste_key] = (now, tastes)
                return EnvSnapshot(
                    binaries=binaries,
                    mcp_servers=mcps,
                    taste_files=tastes,
                    project_dna=dna,
                )
        except Exception:
            disk_obj = {}

    dna = inspect_project_dna(target_cwd)
    tastes = discover_taste_files(cfg, target_cwd)
    _DNA_MEM_CACHE[cwd_str] = (now, dna)
    _TASTE_MEM_CACHE[taste_key] = (now, tastes)

    try:
        if not disk_obj and cfg.env_cache_path.is_file():
            disk_obj = json.loads(cfg.env_cache_path.read_text(encoding="utf-8"))
        ws_map = disk_obj.setdefault("workspaces", {})
        if isinstance(ws_map, dict):
            if len(ws_map) > 16:
                ws_map.clear()
            ws_map[taste_key] = {"ts": now, "dna": dna.to_cache_dict(), "tastes": tastes}
            cfg.env_cache_path.write_text(json.dumps(disk_obj), encoding="utf-8")
    except Exception:
        pass

    return EnvSnapshot(
        binaries=binaries,
        mcp_servers=mcps,
        taste_files=tastes,
        project_dna=dna,
    )
