#!/usr/bin/env python3
"""Small self-hosted Sweet Home 3D (.sh3d) viewer service.

Only Python's standard library is required. Uploaded .sh3d files are stored
locally and rendered in the browser by the bundled Sweet Home 3D JS Viewer.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hmac
import json
import mimetypes
import os
import re
import secrets
import shutil
import sys
import tempfile
import threading
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
VENDOR_DIR = STATIC_DIR / "vendor" / "sweethome3djsviewer"
MAX_UPLOAD = int(os.environ.get("SH3D_MAX_UPLOAD_MB", "200")) * 1024 * 1024
MAX_XML = 32 * 1024 * 1024
PROJECT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,32}$")
ID_ALPHABET = "abcdefghijkmnpqrstuvwxyz23456789"

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
}

IMAGE_MIME_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}
IMAGE_EXTENSIONS = frozenset(IMAGE_MIME_TYPES)
MARKDOWN_EXTENSIONS = frozenset({".md", ".markdown"})
PDF_EXTENSIONS = frozenset({".pdf"})
SH3D_EXTENSIONS = frozenset({".sh3d"})
WORKSPACE_IGNORED_NAMES = frozenset({
    ".git", ".svn", ".hg", "__pycache__", "node_modules", ".pytest_cache",
    ".mypy_cache", ".venv", "venv",
})
# 给家人和设计师的只读预览只暴露交付物：3D 户型通过项目接口读取，
# 这里仅公开展示效果图、最终图片、可阅读文档与报价 PDF；源码/中间图不公开。
WORKSPACE_PUBLIC_ROOT_FILES = frozenset({
    "户型图预览.png",
    "家装设计需求.md",
})
WORKSPACE_PUBLIC_IMAGE_DIRS = frozenset({
    "效果图",
})
WORKSPACE_PUBLIC_DOC_DIRS = frozenset({
    "装修设计",
})
WORKSPACE_PUBLIC_QUOTE_FILES = frozenset({
    "入住总花费预估.md",
    "软装家具家电预算.md",
})
MAX_MARKDOWN_PREVIEW = 2 * 1024 * 1024


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def ascii_filename_fallback(filename: str, default: str = "download") -> str:
    """ASCII fallback for Content-Disposition; UTF-8 filename* carries the real name."""
    name = Path(filename or "").name
    suffix = Path(name).suffix
    if not suffix or not re.fullmatch(r"[A-Za-z0-9._-]+", suffix):
        suffix = ""
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).stem).strip("._-") or default
    return f"{stem}{suffix}"


def iso_from_timestamp(value: float) -> str:
    return dt.datetime.fromtimestamp(value, dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def clean_filename(raw: str | None) -> str:
    name = (raw or "").strip()
    try:
        name = urllib.parse.unquote(name)
    except Exception:
        pass
    name = name.replace("\\", "/").split("/")[-1]
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip().strip(".")
    if not name:
        name = "upload.sh3d"
    if len(name) > 140:
        suffix = Path(name).suffix[:12]
        name = name[: 140 - len(suffix)] + suffix
    return name


def inspect_sh3d(path: Path) -> dict:
    try:
        with zipfile.ZipFile(path) as zf:
            if "Home.xml" not in zf.namelist():
                raise ApiError(400, "不是有效的 .sh3d 文件：压缩包内缺少 Home.xml")
            info = zf.getinfo("Home.xml")
            if info.file_size > MAX_XML:
                raise ApiError(400, "Home.xml 过大，超出查看器限制")
            with zf.open(info) as fh:
                xml_bytes = fh.read(MAX_XML + 1)
            if len(xml_bytes) > MAX_XML:
                raise ApiError(400, "Home.xml 过大，超出查看器限制")
    except ApiError:
        raise
    except zipfile.BadZipFile:
        raise ApiError(400, "不是有效的 .sh3d 文件：文件不是 ZIP 格式")
    except OSError as exc:
        raise ApiError(400, f"读取文件失败：{exc}")

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        raise ApiError(400, "不是有效的 .sh3d 文件：Home.xml 解析失败")
    if root.tag != "home":
        raise ApiError(400, "不是有效的 .sh3d 文件：Home.xml 根节点不正确")

    def count(tag: str) -> int:
        return sum(1 for _ in root.iter(tag))

    furniture = sum(count(t) for t in ("pieceOfFurniture", "doorOrWindow", "light", "furnitureGroup"))
    return {
        "sh3dVersion": root.attrib.get("version", ""),
        "stats": {
            "rooms": count("room"),
            "walls": count("wall"),
            "furniture": furniture,
            "doorsWindows": count("doorOrWindow"),
            "levels": count("level"),
        },
    }


class Workspace:
    """Read-only access to the project directory tree.

    Paths are always relative to the configured workspace root and are checked
    again after resolving symlinks, so a file outside the project can never be
    listed or served.
    """

    def __init__(self, root: Path):
        self.root = root.expanduser().resolve()

    def _ignored(self, parts: tuple[str, ...]) -> bool:
        return any(part in WORKSPACE_IGNORED_NAMES for part in parts)

    @staticmethod
    def _is_public_file(parts: tuple[str, ...], path: Path) -> bool:
        if not parts or not path.is_file():
            return False
        suffix = path.suffix.lower()
        if len(parts) == 1:
            return parts[0] in WORKSPACE_PUBLIC_ROOT_FILES
        top = parts[0]
        if top in WORKSPACE_PUBLIC_IMAGE_DIRS:
            return suffix in IMAGE_EXTENSIONS
        if top in WORKSPACE_PUBLIC_DOC_DIRS:
            return suffix in MARKDOWN_EXTENSIONS
        if top == "装修报价":
            if len(parts) == 2:
                if parts[1] in WORKSPACE_PUBLIC_QUOTE_FILES:
                    return True
                return suffix in PDF_EXTENSIONS
            return suffix in PDF_EXTENSIONS
        return False

    def _dir_has_public_file(self, path: Path, parts: tuple[str, ...]) -> bool:
        try:
            children = list(path.iterdir())
        except OSError:
            return False
        for child in children:
            name = child.name
            if child.is_symlink() or name.startswith(".") or name in WORKSPACE_IGNORED_NAMES:
                continue
            rel = parts + (name,)
            if child.is_file() and self._is_public_file(rel, child):
                return True
            if child.is_dir() and self._is_public_directory(rel, child):
                return True
        return False

    def _is_public_directory(self, parts: tuple[str, ...], path: Path) -> bool:
        if not parts or not path.is_dir():
            return False
        if len(parts) == 1:
            if parts[0] in WORKSPACE_PUBLIC_IMAGE_DIRS:
                return self._dir_has_public_file(path, parts)
            if parts[0] in WORKSPACE_PUBLIC_DOC_DIRS or parts[0] == "装修报价":
                return self._dir_has_public_file(path, parts)
            return False
        top = parts[0]
        if top in WORKSPACE_PUBLIC_IMAGE_DIRS:
            return self._dir_has_public_file(path, parts)
        if top in WORKSPACE_PUBLIC_DOC_DIRS or top == "装修报价":
            return self._dir_has_public_file(path, parts)
        return False

    def _is_public(self, parts: tuple[str, ...], path: Path) -> bool:
        if not parts:
            return True
        if path.is_dir():
            return self._is_public_directory(parts, path)
        return self._is_public_file(parts, path)

    def _clean_parts(self, raw: str) -> tuple[str, ...]:
        value = (raw or "").strip().replace("\\", "/")
        if not value or value == ".":
            return ()
        if value.startswith("/") or "\x00" in value:
            raise ApiError(400, "文件路径无效")
        while value.startswith("./"):
            value = value[2:]
        parts = tuple(part for part in value.split("/") if part not in ("", "."))
        if not parts:
            return ()
        if any(part == ".." or part.startswith(".") or "\x00" in part for part in parts):
            raise ApiError(400, "文件路径无效")
        if self._ignored(parts):
            raise ApiError(404, "文件不存在")
        return parts

    def resolve(self, raw: str) -> tuple[tuple[str, ...], Path]:
        parts = self._clean_parts(raw)
        target = self.root.joinpath(*parts).resolve() if parts else self.root
        try:
            target.relative_to(self.root)
        except ValueError:
            raise ApiError(404, "文件不存在")
        if not target.exists() or not self._is_public(parts, target):
            raise ApiError(404, "文件不存在")
        return parts, target

    def kind(self, path: Path) -> str:
        if path.is_dir():
            return "directory"
        suffix = path.suffix.lower()
        if suffix in IMAGE_EXTENSIONS:
            return "image"
        if suffix in PDF_EXTENSIONS:
            return "pdf"
        if suffix in MARKDOWN_EXTENSIONS:
            return "markdown"
        if suffix in SH3D_EXTENSIONS:
            return "sh3d"
        return "other"

    def entry(self, parts: tuple[str, ...], path: Path) -> dict:
        rel = "/".join(parts)
        entry = {
            "name": parts[-1] if parts else self.root.name,
            "path": rel,
            "type": "directory" if path.is_dir() else "file",
            "kind": self.kind(path),
        }
        if entry["type"] == "file":
            try:
                info = path.stat()
            except OSError:
                raise ApiError(404, "文件不存在")
            entry["size"] = info.st_size
            entry["modifiedAt"] = iso_from_timestamp(info.st_mtime)
        return entry

    def _children(self, path: Path, parts: tuple[str, ...]) -> list[Path]:
        try:
            children = list(path.iterdir())
        except OSError:
            return []
        result = []
        for child in children:
            if child.is_symlink():
                continue
            name = child.name
            if name.startswith(".") or name in WORKSPACE_IGNORED_NAMES:
                continue
            rel = parts + (name,)
            if self._ignored(rel):
                continue
            if not self._is_public(rel, child):
                continue
            result.append(child)
        result.sort(key=lambda item: (not item.is_dir(), item.name.casefold(), item.name))
        return result

    def _tree_dir(self, path: Path, parts: tuple[str, ...]) -> dict:
        node = self.entry(parts, path)
        node["children"] = [
            self._tree_dir(child, parts + (child.name,)) if child.is_dir()
            else self.entry(parts + (child.name,), child)
            for child in self._children(path, parts)
        ]
        return node

    def tree(self) -> dict:
        return self._tree_dir(self.root, ())

    def read_preview(self, raw: str) -> dict:
        parts, path = self.resolve(raw)
        if path.is_dir():
            raise ApiError(400, "这是目录，不能作为文件读取")
        entry = self.entry(parts, path)
        if entry["kind"] == "markdown":
            try:
                with path.open("rb") as fh:
                    data = fh.read(MAX_MARKDOWN_PREVIEW + 1)
            except OSError:
                raise ApiError(404, "文件不存在")
            entry["truncated"] = len(data) > MAX_MARKDOWN_PREVIEW
            entry["content"] = data[:MAX_MARKDOWN_PREVIEW].decode("utf-8-sig", errors="replace")
        return entry

    def raw_file(self, raw: str) -> tuple[dict, Path]:
        parts, path = self.resolve(raw)
        if path.is_dir():
            raise ApiError(400, "这是目录，不能作为文件读取")
        return self.entry(parts, path), path


class Store:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.projects_dir = data_dir / "projects"
        self.tmp_dir = data_dir / "tmp"
        self.default_path = data_dir / "default.json"
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()

    def project_dir(self, project_id: str) -> Path:
        if not PROJECT_ID_RE.match(project_id):
            raise ApiError(400, "项目 ID 无效")
        return self.projects_dir / project_id

    def load_meta(self, project_id: str) -> dict:
        pdir = self.project_dir(project_id)
        meta_path = pdir / "project.json"
        if not meta_path.is_file():
            raise ApiError(404, "项目不存在")
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise ApiError(500, "项目信息损坏")
        if not isinstance(meta, dict):
            raise ApiError(500, "项目信息损坏")
        return meta

    def _read_default_id(self) -> str:
        try:
            data = json.loads(self.default_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        project_id = data.get("projectId") if isinstance(data, dict) else ""
        if isinstance(project_id, str) and PROJECT_ID_RE.match(project_id):
            return project_id
        return ""

    def default_project_id(self) -> str:
        """首页默认打开的项目：优先显式指定的 default.json，否则最新项目。"""
        project_id = self._read_default_id()
        if project_id:
            pdir = self.projects_dir / project_id
            if (pdir / "project.json").is_file() and (pdir / "home.sh3d").is_file():
                return project_id
        items = self.list_projects()
        return items[0]["id"] if items else ""

    def set_default_project(self, project_id: str) -> None:
        self.load_meta(project_id)
        with self.lock:
            tmp_path = self.default_path.with_suffix(".tmp")
            tmp_path.write_text(json.dumps({"projectId": project_id}, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp_path, self.default_path)

    def list_projects(self) -> list[dict]:
        items: list[dict] = []
        if not self.projects_dir.is_dir():
            return items
        for pdir in self.projects_dir.iterdir():
            if not pdir.is_dir() or not PROJECT_ID_RE.match(pdir.name):
                continue
            try:
                items.append(self.load_meta(pdir.name))
            except ApiError:
                continue
        items.sort(key=lambda x: x.get("uploadedAt", ""), reverse=True)
        return items

    def save_upload(self, tmp_path: Path, original_name: str) -> dict:
        info = inspect_sh3d(tmp_path)
        with self.lock:
            for _ in range(10):
                pid = "".join(secrets.choice(ID_ALPHABET) for _ in range(9))
                if not (self.projects_dir / pid).exists():
                    break
            else:
                raise ApiError(500, "无法生成项目 ID")
            pdir = self.projects_dir / pid
            pdir.mkdir(mode=0o755)
            try:
                target = pdir / "home.sh3d"
                os.replace(tmp_path, target)
                meta = {
                    "id": pid,
                    "name": original_name,
                    "size": target.stat().st_size,
                    "uploadedAt": utc_now(),
                    **info,
                }
                tmp_meta = pdir / "project.json.tmp"
                tmp_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
                os.replace(tmp_meta, pdir / "project.json")
                return meta
            except Exception:
                shutil.rmtree(pdir, ignore_errors=True)
                raise

    def delete_project(self, project_id: str) -> None:
        pdir = self.project_dir(project_id)
        if not pdir.is_dir():
            raise ApiError(404, "项目不存在")
        with self.lock:
            shutil.rmtree(pdir, ignore_errors=True)
            if self._read_default_id() == project_id:
                self.default_path.unlink(missing_ok=True)


class ViewerServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, handler, store: Store, workspace: Workspace, auth_user: str = "", auth_password: str = ""):
        self.store = store
        self.workspace = workspace
        self.auth_user = auth_user
        self.auth_password = auth_password
        super().__init__(addr, handler)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "SH3DViewer/1.0"
    sys_version = ""

    @property
    def store(self) -> Store:
        return self.server.store  # type: ignore[attr-defined]

    @property
    def workspace(self) -> Workspace:
        return self.server.workspace  # type: ignore[attr-defined]

    # ---------- low-level response helpers ----------
    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))

    def _common_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self._common_headers()
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD" and body:
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _json(self, status: int, payload, extra_headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Cache-Control": "no-store"}
        if extra_headers:
            headers.update(extra_headers)
        self._send_bytes(status, body, "application/json; charset=utf-8", headers)

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"error": message})

    def _send_file(
        self,
        path: Path,
        content_type: str,
        cache_control: str = "no-cache",
        download_name: str | None = None,
        inline_name: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        try:
            stat = path.stat()
        except FileNotFoundError:
            raise ApiError(404, "文件不存在")
        self.send_response(HTTPStatus.OK)
        self._common_headers()
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(stat.st_size))
        self.send_header("Cache-Control", cache_control)
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        if download_name:
            quoted = urllib.parse.quote(download_name, safe="")
            fallback = ascii_filename_fallback(download_name)
            self.send_header("Content-Disposition", f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quoted}")
        elif inline_name:
            quoted = urllib.parse.quote(inline_name, safe="")
            fallback = ascii_filename_fallback(inline_name, "view")
            self.send_header("Content-Disposition", f"inline; filename=\"{fallback}\"; filename*=UTF-8''{quoted}")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with path.open("rb") as fh:
                while True:
                    chunk = fh.read(1024 * 1024)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    # ---------- auth ----------
    def _authorized(self) -> bool:
        user = getattr(self.server, "auth_user", "")
        password = getattr(self.server, "auth_password", "")
        if not user and not password:
            return True
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            raw = base64.b64decode(header[6:].strip(), validate=True).decode("utf-8")
            supplied_user, supplied_password = raw.split(":", 1)
        except Exception:
            return False
        return hmac.compare_digest(supplied_user, user) and hmac.compare_digest(supplied_password, password)

    def _require_auth(self) -> None:
        if not self._authorized():
            raise ApiError(401, "需要登录")

    # ---------- dispatch ----------
    def do_GET(self) -> None:
        self._dispatch()

    def do_HEAD(self) -> None:
        self._dispatch()

    def do_POST(self) -> None:
        self._dispatch()

    def do_DELETE(self) -> None:
        self._dispatch()

    def _dispatch(self) -> None:
        try:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path == "/healthz":
                self._json(200, {"ok": True})
                return
            if not self._authorized():
                self._json(401, {"error": "需要登录"}, {"WWW-Authenticate": 'Basic realm="SH3D Viewer", charset="UTF-8"'})
                return

            if path.startswith("/api/"):
                self._handle_api(path, parsed.query)
                return
            if self.command not in ("GET", "HEAD"):
                raise ApiError(405, "不支持的请求方法")
            self._handle_static(path)
        except ApiError as exc:
            extra = {"WWW-Authenticate": 'Basic realm="SH3D Viewer", charset="UTF-8"'} if exc.status == 401 else None
            self._json(exc.status, {"error": exc.message}, extra)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # keep the server alive, never leak tracebacks to clients
            sys.stderr.write(f"Unhandled error: {exc!r}\n")
            try:
                self._json(500, {"error": "服务器内部错误"})
            except Exception:
                pass

    def _handle_api(self, path: str, query: str) -> None:
        if path == "/api/config":
            if self.command in ("GET", "HEAD"):
                default_id = self.store.default_project_id()
                default_name = ""
                if default_id:
                    try:
                        default_name = str(self.store.load_meta(default_id).get("name") or "")
                    except ApiError:
                        default_id = ""
                self._json(200, {
                    "maxUploadMb": MAX_UPLOAD // (1024 * 1024),
                    "defaultProjectId": default_id,
                    "defaultProjectName": default_name,
                    "workspaceName": self.workspace.root.name,
                })
                return
            raise ApiError(405, "不支持的请求方法")
        if path == "/api/workspace/tree":
            if self.command in ("GET", "HEAD"):
                self._json(200, {"workspace": self.workspace.tree()})
                return
            raise ApiError(405, "不支持的请求方法")
        if path == "/api/workspace/file":
            if self.command in ("GET", "HEAD"):
                params = urllib.parse.parse_qs(query, keep_blank_values=True)
                raw_path = params.get("path", [""])[0]
                self._json(200, {"file": self.workspace.read_preview(raw_path)})
                return
            raise ApiError(405, "不支持的请求方法")
        if path == "/api/workspace/raw":
            if self.command in ("GET", "HEAD"):
                params = urllib.parse.parse_qs(query, keep_blank_values=True)
                raw_path = params.get("path", [""])[0]
                entry, file_path = self.workspace.raw_file(raw_path)
                is_image = entry["kind"] == "image"
                is_pdf = entry["kind"] == "pdf"
                download = (params.get("download", ["0"])[0] or "0").lower() in ("1", "true", "yes", "on")
                if not is_image and not is_pdf and not download:
                    raise ApiError(415, "该文件类型暂不支持在线预览，请下载查看")
                if is_image:
                    content_type = IMAGE_MIME_TYPES.get(file_path.suffix.lower()) or "application/octet-stream"
                elif is_pdf:
                    content_type = "application/pdf"
                else:
                    content_type = mimetypes.guess_type(entry["name"])[0] or "application/octet-stream"
                extra_headers = {}
                if is_image:
                    extra_headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
                elif is_pdf:
                    extra_headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'self'"
                self._send_file(
                    file_path,
                    content_type,
                    cache_control="private, max-age=0, must-revalidate",
                    download_name=entry["name"] if download else None,
                    inline_name=None if download else entry["name"],
                    extra_headers=extra_headers,
                )
                return
            raise ApiError(405, "不支持的请求方法")
        if path == "/api/projects":
            if self.command == "GET":
                self._json(200, {"projects": self.store.list_projects()})
                return
            if self.command == "POST":
                self._handle_upload()
                return
            raise ApiError(405, "不支持的请求方法")

        parts = path.strip("/").split("/")
        # /api/projects/<id>[/file|/download]
        if len(parts) >= 3 and parts[0] == "api" and parts[1] == "projects":
            project_id = urllib.parse.unquote(parts[2])
            action = parts[3] if len(parts) > 3 else ""
            if len(parts) > 4:
                raise ApiError(404, "接口不存在")
            if not action and self.command == "GET":
                self._json(200, {"project": self.store.load_meta(project_id)})
                return
            if not action and self.command == "DELETE":
                self.store.delete_project(project_id)
                self._send_bytes(204, b"", "text/plain; charset=utf-8")
                return
            if action == "file" and self.command in ("GET", "HEAD"):
                meta = self.store.load_meta(project_id)
                self._send_file(self.store.project_dir(project_id) / "home.sh3d", "application/zip",
                                cache_control="private, max-age=0, must-revalidate", inline_name=meta.get("name", "home.sh3d"))
                return
            if action == "download" and self.command in ("GET", "HEAD"):
                meta = self.store.load_meta(project_id)
                self._send_file(self.store.project_dir(project_id) / "home.sh3d", "application/octet-stream",
                                cache_control="private, max-age=0, must-revalidate", download_name=meta.get("name", "home.sh3d"))
                return
            raise ApiError(405, "不支持的请求方法" if action in ("file", "download") else "接口不存在")

        raise ApiError(404, "接口不存在")

    def _handle_upload(self) -> None:
        length_header = self.headers.get("Content-Length")
        if not length_header:
            raise ApiError(411, "缺少 Content-Length")
        try:
            length = int(length_header)
        except ValueError:
            raise ApiError(400, "Content-Length 无效")
        if length <= 0:
            raise ApiError(400, "上传内容为空")
        if length > MAX_UPLOAD:
            # The request body is not consumed, so close this connection after replying.
            self.close_connection = True
            raise ApiError(413, f"文件过大，最大支持 {MAX_UPLOAD // (1024 * 1024)} MB")

        name = clean_filename(self.headers.get("X-File-Name"))
        tmp_dir = self.store.tmp_dir
        tmp_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix="upload-", suffix=".part", dir=tmp_dir)
        tmp_path = Path(tmp_name)
        try:
            remaining = length
            oversized = False
            with os.fdopen(fd, "wb") as out:
                while remaining > 0:
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ApiError(400, "上传中断")
                    if tmp_path.stat().st_size + len(chunk) > MAX_UPLOAD:
                        oversized = True
                        break
                    out.write(chunk)
                    remaining -= len(chunk)
            if oversized:
                self.close_connection = True
                raise ApiError(413, f"文件过大，最大支持 {MAX_UPLOAD // (1024 * 1024)} MB")
            if remaining != 0:
                raise ApiError(400, "上传不完整")
            make_default = (self.headers.get("X-Set-Default") or "").strip().lower() in ("1", "true", "yes", "on")
            meta = self.store.save_upload(tmp_path, name)
            if make_default:
                self.store.set_default_project(meta["id"])
            self._json(201, {"project": meta})
        finally:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass

    def _handle_static(self, path: str) -> None:
        rel = urllib.parse.unquote(path)
        if rel == "/":
            rel = "/index.html"
        elif rel == "/favicon.ico":
            rel = "/favicon.svg"
        candidate = (STATIC_DIR / rel.lstrip("/")).resolve()
        try:
            candidate.relative_to(STATIC_DIR.resolve())
        except ValueError:
            raise ApiError(404, "页面不存在")
        if not candidate.is_file():
            raise ApiError(404, "页面不存在")
        suffix = candidate.suffix.lower()
        ctype = MIME_TYPES.get(suffix) or mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
        if rel.startswith("/vendor/"):
            cache = "public, max-age=86400"
        else:
            cache = "no-cache"
        self._send_file(candidate, ctype, cache_control=cache)
        return


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sweet Home 3D (.sh3d) online viewer service")
    parser.add_argument("--host", default=os.environ.get("SH3D_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("SH3D_PORT", "8080")))
    parser.add_argument("--data-dir", default=os.environ.get("SH3D_DATA_DIR", str(APP_DIR / "data")))
    parser.add_argument(
        "--workspace-root",
        default=os.environ.get("SH3D_WORKSPACE_ROOT", str(APP_DIR.parent)),
        help="供项目文件浏览器只读访问的项目根目录（默认 sh3d-viewer 的上级目录）",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    data_dir = Path(args.data_dir).expanduser().resolve()
    store = Store(data_dir)
    workspace = Workspace(Path(args.workspace_root))
    auth_user = os.environ.get("SH3D_AUTH_USER", "")
    auth_password = os.environ.get("SH3D_AUTH_PASSWORD", "")
    if bool(auth_user) != bool(auth_password):
        sys.stderr.write("警告：SH3D_AUTH_USER 与 SH3D_AUTH_PASSWORD 需要同时设置，当前未启用登录认证\n")
        auth_user = auth_password = ""
    httpd = ViewerServer((args.host, args.port), Handler, store, workspace, auth_user, auth_password)
    print(f"SH3D Viewer listening on http://{args.host}:{args.port}/", flush=True)
    print(f"Data directory: {data_dir}", flush=True)
    print(f"Workspace root: {workspace.root}", flush=True)
    if auth_user:
        print("HTTP Basic Auth: enabled", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping...", flush=True)
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
