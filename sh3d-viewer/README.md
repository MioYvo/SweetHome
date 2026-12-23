# 栖居 3D · SH3D 在线查看

一个零外部 Python 依赖的轻量服务：用脚本把 Sweet Home 3D 的 `.sh3d` 文件上传到自己的服务器，打开服务器地址即可直接进入官方 Sweet Home 3D JS Viewer 查看 3D 户型。网页端的上传入口已关闭。

- 负责**上传（脚本）、存储、3D 查看与项目文件只读预览**，不包含 2D 户型编辑。
- 网页端“项目文件”支持**目录树浏览**、按目录查看文件和**同目录上一个/下一个切换**（显示相邻文件名）；宽屏下目录树固定常驻左侧，窄屏自动堆叠到内容上方。可预览图片、Markdown 文档（含表格、代码块、任务列表）和 PDF 文件。
- 首页默认打开服务器指定的 `.sh3d` 文件（未指定时打开最新上传的项目）。
- 文件保存在服务端本地目录，不发送到任何第三方。
- 3D 渲染使用随项目分发的 Sweet Home 3D JS Viewer（GPL-2.0，见 `static/vendor/sweethome3djsviewer/`）。
- 前端为原生 JavaScript/CSS，无构建步骤。

## 快速开始

环境要求：Python 3.10+（仅使用标准库）。

```bash
cd sh3d-viewer
python3 server.py --host 127.0.0.1 --port 8080
```

另开一个终端，上传本项目的户型并设为首页默认文件：

```bash
cd sh3d-viewer
python3 upload.py --server http://127.0.0.1:8080
```

默认会上传 `../户型图.sh3d`，也可以传入其他路径：

```bash
python3 upload.py 另一个户型.sh3d --server http://127.0.0.1:8080
```

上传后打开 `http://127.0.0.1:8080/`，会直接进入该 `.sh3d` 的 3D 查看界面。网页上已关闭点击上传 / 拖拽上传入口；需要更新文件时重新运行上传脚本即可。数据默认保存在 `sh3d-viewer/data/`。

启用 Basic Auth 时，给上传脚本传入相同凭据（也支持环境变量 `SH3D_AUTH_USER`、`SH3D_AUTH_PASSWORD`）：

```bash
python3 upload.py --server http://127.0.0.1:8080 --user admin --password '换成强密码'
```

未指定 `--server` / `SH3D_SERVER` 时，脚本会自动探测本机 `http://127.0.0.1:8080` 和当前部署常用的 `http://127.0.0.1:8137`。也可以设置 `SH3D_SERVER` 作为默认服务器地址：

```bash
SH3D_SERVER=http://127.0.0.1:8080 python3 upload.py
```

### 启用登录保护

设置相同的用户名和密码后，页面、接口和下载链接都会要求 HTTP Basic Auth：

```bash
SH3D_AUTH_USER=admin SH3D_AUTH_PASSWORD='换成强密码' \
  python3 server.py --host 0.0.0.0 --port 8080
```

只设置其中一个变量不会启用认证，服务启动时会打印警告。生产部署建议放在 HTTPS 反向代理之后，因为 Basic Auth 本身不加密传输。

### 配置项

| 位置 | 默认值 | 说明 |
| --- | --- | --- |
| `--host` / `SH3D_HOST` | `127.0.0.1` | 监听地址 |
| `--port` / `SH3D_PORT` | `8080` | 监听端口 |
| `--data-dir` / `SH3D_DATA_DIR` | `sh3d-viewer/data` | 上传文件、首页默认项目指针（`default.json`）与项目元数据目录 |
| `SH3D_SERVER` | `http://127.0.0.1:8080` | `upload.py` 使用的默认服务器地址 |
| `SH3D_MAX_UPLOAD_MB` | `200` | 单个 `.sh3d` 文件上限（MB） |
| `--workspace-root` / `SH3D_WORKSPACE_ROOT` | `sh3d-viewer` 的上级项目目录 | “项目文件”只读浏览的根目录；隐藏目录、`.git`、`sh3d-viewer/data`、`sh3d-viewer/static/vendor` 不展示 |
| `SH3D_AUTH_USER` + `SH3D_AUTH_PASSWORD` | 未设置 | HTTP Basic Auth 账号密码 |

### systemd 示例

```ini
[Unit]
Description=SH3D Viewer
After=network.target

[Service]
WorkingDirectory=/home/mio/Projects/SweetHome/sh3d-viewer
Environment=SH3D_AUTH_USER=admin
Environment=SH3D_AUTH_PASSWORD=change-me
ExecStart=/usr/bin/python3 /home/mio/Projects/SweetHome/sh3d-viewer/server.py --host 127.0.0.1 --port 8080
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

## 接口

除 `/healthz` 外均受 Basic Auth 保护（启用时）。

| 方法与路径 | 说明 |
| --- | --- |
| `GET /healthz` | 健康检查，返回 `{"ok": true}` |
| `GET /api/config` | 返回 `{"maxUploadMb": 200, "defaultProjectId": "...", "workspaceName": "..."}`，用于首页默认打开项目 |
| `GET /api/projects` | 空间列表，按上传时间倒序 |
| `POST /api/projects` | 上传 `.sh3d`；请求体为文件二进制，文件名放在 `X-File-Name`（URL 编码）；带 `X-Set-Default: 1` 时同时设为首页默认项目 |
| `GET /api/projects/<id>` | 单个空间元数据 |
| `DELETE /api/projects/<id>` | 删除空间及文件 |
| `GET /api/projects/<id>/file` | 给查看器内联读取 `.sh3d` |
| `GET /api/projects/<id>/download` | 以附件形式下载原始 `.sh3d` |
| `GET /api/workspace/tree` | 返回公开白名单内的项目目录与文件树（隐藏/忽略项已过滤），供目录浏览使用 |
| `GET /api/workspace/file?path=...` | 读取 Markdown 源文本（最大 2 MB），供前端渲染 |
| `GET /api/workspace/raw?path=...` | 内联读取图片（`image/*`）与 PDF（`application/pdf`）；加 `download=1` 可下载任意支持的文件 |

推荐直接使用 `upload.py`；手工调用接口示例：

```bash
curl -u admin:change-me \
  -H "X-File-Name: $(python3 -c 'import urllib.parse; print(urllib.parse.quote("户型图.sh3d"))')" \
  -H "X-Set-Default: 1" \
  --data-binary @户型图.sh3d \
  http://127.0.0.1:8080/api/projects
```

## 目录结构

```text
sh3d-viewer/
├── server.py                         # 标准库 HTTP 服务、上传/存储与项目文件接口
├── upload.py                         # 上传本项目 .sh3d 并设为首页默认项目的脚本
├── data/                             # 运行时数据（已 gitignore）
└── static/
    ├── index.html
    ├── app.js                        # 路由、默认项目、目录树、图片/Markdown/PDF 预览与查看器加载
    ├── styles.css
    ├── favicon.svg
    └── vendor/
        ├── sweethome3djsviewer/      # 官方 JS Viewer 及其许可证
        └── marked/                   # Markdown 解析器（MIT）
```

## 浏览器要求与已知限制

- 需要支持 WebGL 的现代浏览器；建议桌面版 Chrome、Edge、Firefox 或 Safari。
- 仅在线查看 3D 模型，不提供家具拖动、墙体编辑等 2D 编辑能力。
- 项目文件预览为只读；图片与 Markdown 按目录树和同目录相邻文件切换，PDF 使用浏览器内置 PDF 查看器内嵌预览（不支持内嵌 PDF 的浏览器会显示新窗口打开入口）。Markdown 渲染禁用原始 HTML，仅图片读取相对项目路径，外部链接会在新窗口打开。
- 单次 Markdown 预览最多读取 2 MB；超大文件请下载查看。
- 极老旧或损坏的 `.sh3d` 文件可能无法解析；服务端上传时会校验 ZIP 内是否存在 `Home.xml`。
- 查看器的移动端操作依赖其自带导航面板；触屏拖拽旋转在部分浏览器可能需要先点选画布。
- 页面默认无 CDN 依赖，字体使用系统中文字体。

## 许可

- 本项目前端与服务端代码可随仓库继续维护。
- Markdown 渲染使用随项目分发的 marked（MIT，见 `static/vendor/marked/LICENSE`）。
- `static/vendor/sweethome3djsviewer/` 来自 Sweet Home 3D JS Viewer，许可证为 **GPL-2.0**，请保留其 `LICENSE.TXT`、`COPYING.TXT` 与 `THIRDPARTY-*.TXT`，并遵守 GPL 对应的源码提供义务。
