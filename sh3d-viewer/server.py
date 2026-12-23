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
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
}


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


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


class Store:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.projects_dir = data_dir / "projects"
        self.tmp_dir = data_dir / "tmp"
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


class ViewerServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, handler, store: Store, auth_user: str = "", auth_password: str = ""):
        self.store = store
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
        if download_name:
            quoted = urllib.parse.quote(download_name, safe="")
            self.send_header("Content-Disposition", f"attachment; filename=\"download.sh3d\"; filename*=UTF-8''{quoted}")
        elif inline_name:
            quoted = urllib.parse.quote(inline_name, safe="")
            self.send_header("Content-Disposition", f"inline; filename=\"home.sh3d\"; filename*=UTF-8''{quoted}")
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
                self._json(200, {"maxUploadMb": MAX_UPLOAD // (1024 * 1024)})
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
            meta = self.store.save_upload(tmp_path, name)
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
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    data_dir = Path(args.data_dir).expanduser().resolve()
    store = Store(data_dir)
    auth_user = os.environ.get("SH3D_AUTH_USER", "")
    auth_password = os.environ.get("SH3D_AUTH_PASSWORD", "")
    if bool(auth_user) != bool(auth_password):
        sys.stderr.write("警告：SH3D_AUTH_USER 与 SH3D_AUTH_PASSWORD 需要同时设置，当前未启用登录认证\n")
        auth_user = auth_password = ""
    httpd = ViewerServer((args.host, args.port), Handler, store, auth_user, auth_password)
    print(f"SH3D Viewer listening on http://{args.host}:{args.port}/", flush=True)
    print(f"Data directory: {data_dir}", flush=True)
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
