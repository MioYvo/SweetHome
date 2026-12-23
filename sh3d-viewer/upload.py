#!/usr/bin/env python3
"""把本项目的 .sh3d 上传到 SH3D Viewer，并设为服务器首页默认打开的项目。"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
DEFAULT_SH3D = APP_DIR.parent / "户型图.sh3d"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="上传项目 .sh3d 文件到 SH3D Viewer，并设为首页默认打开的项目",
    )
    parser.add_argument(
        "file",
        nargs="?",
        default=str(DEFAULT_SH3D),
        help=f"要上传的 .sh3d 文件（默认：{DEFAULT_SH3D}）",
    )
    parser.add_argument(
        "--server",
        default=os.environ.get("SH3D_SERVER", ""),
        help="查看器服务地址（默认取 SH3D_SERVER；未设置时自动探测本机 8080 / 8137）",
    )
    parser.add_argument("--user", default=os.environ.get("SH3D_AUTH_USER", ""), help="Basic Auth 用户名")
    parser.add_argument("--password", default=os.environ.get("SH3D_AUTH_PASSWORD", ""), help="Basic Auth 密码")
    parser.add_argument("--timeout", type=float, default=180, help="请求超时秒数（默认 180）")
    return parser.parse_args()


def normalize_server(raw: str) -> str:
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("--server 需要形如 http://127.0.0.1:8080 的地址")
    return raw.rstrip("/")


def server_reachable(server: str) -> bool:
    try:
        with urllib.request.urlopen(f"{server}/healthz", timeout=2) as response:
            data = json.loads(response.read().decode("utf-8"))
            return response.status == 200 and data.get("ok") is True
    except Exception:
        return False


def pick_server(raw: str) -> str | None:
    if raw:
        server = normalize_server(raw)
        if server_reachable(server):
            return server
        print(f"无法连接查看器服务：{server}（请确认 server.py 已启动并用 --server 指定地址）", file=sys.stderr)
        return None
    tried = []
    for server in ("http://127.0.0.1:8080", "http://127.0.0.1:8137"):
        tried.append(server)
        if server_reachable(server):
            return server
    print("无法连接查看器服务，已尝试：" + "、".join(tried) + "；请用 --server 或 SH3D_SERVER 指定地址", file=sys.stderr)
    return None


def main() -> int:
    args = parse_args()
    file_path = Path(args.file).expanduser().resolve()
    if not file_path.is_file():
        print(f"找不到要上传的文件：{file_path}", file=sys.stderr)
        return 2
    if file_path.suffix.lower() != ".sh3d":
        print(f"只能上传 .sh3d 文件：{file_path}", file=sys.stderr)
        return 2
    if bool(args.user) != bool(args.password):
        print("--user 和 --password 需要同时提供", file=sys.stderr)
        return 2

    try:
        server = pick_server(args.server)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if not server:
        return 1

    try:
        body = file_path.read_bytes()
    except OSError as exc:
        print(f"读取文件失败：{exc}", file=sys.stderr)
        return 2

    headers = {
        "Content-Type": "application/octet-stream",
        "Content-Length": str(len(body)),
        "X-File-Name": urllib.parse.quote(file_path.name),
        "X-Set-Default": "1",
    }
    if args.user:
        token = base64.b64encode(f"{args.user}:{args.password}".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {token}"

    request = urllib.request.Request(f"{server}/api/projects", data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=args.timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            message = json.loads(raw).get("error") or raw
        except Exception:
            message = raw
        hint = "（请检查 Basic Auth 凭据）" if exc.code == 401 else ""
        print(f"上传失败：HTTP {exc.code} {message}{hint}", file=sys.stderr)
        return 1
    except urllib.error.URLError as exc:
        print(f"无法连接服务器 {server}：{exc.reason}", file=sys.stderr)
        return 1
    except (ValueError, TimeoutError) as exc:
        print(f"上传请求失败：{exc}", file=sys.stderr)
        return 1

    project = payload.get("project") or {}
    project_id = project.get("id")
    if not project_id:
        print(f"服务器返回异常：{payload}", file=sys.stderr)
        return 1

    print(f"已上传：{project.get('name', file_path.name)}（ID：{project_id}）")
    print(f"默认首页：{server}/#view/{urllib.parse.quote(project_id)}")
    print(f"打开服务器地址：{server}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
