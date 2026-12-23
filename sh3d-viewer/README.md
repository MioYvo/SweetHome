# 栖居 3D · SH3D 在线查看

一个零外部 Python 依赖的轻量服务：把 Sweet Home 3D 的 `.sh3d` 文件上传到自己的服务器，然后在浏览器中直接打开官方的 Sweet Home 3D JS Viewer 查看 3D 户型。

- 只负责**上传、存储和 3D 查看**，不包含 2D 户型编辑。
- 文件保存在服务端本地目录，不发送到任何第三方。
- 3D 渲染使用随项目分发的 Sweet Home 3D JS Viewer（GPL-2.0，见 `static/vendor/sweethome3djsviewer/`）。
- 前端为原生 JavaScript/CSS，无构建步骤。

## 快速开始

环境要求：Python 3.10+（仅使用标准库）。

```bash
cd sh3d-viewer
python3 server.py --host 127.0.0.1 --port 8080
```

打开 `http://127.0.0.1:8080/`，把 `.sh3d` 文件拖进页面即可查看。数据默认保存在 `sh3d-viewer/data/`。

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
| `--data-dir` / `SH3D_DATA_DIR` | `sh3d-viewer/data` | 上传文件与项目元数据目录 |
| `SH3D_MAX_UPLOAD_MB` | `200` | 单个 `.sh3d` 文件上限（MB） |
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
| `GET /api/config` | 返回 `{"maxUploadMb": 200}` |
| `GET /api/projects` | 空间列表，按上传时间倒序 |
| `POST /api/projects` | 上传 `.sh3d`；请求体为文件二进制，文件名放在 `X-File-Name`（URL 编码） |
| `GET /api/projects/<id>` | 单个空间元数据 |
| `DELETE /api/projects/<id>` | 删除空间及文件 |
| `GET /api/projects/<id>/file` | 给查看器内联读取 `.sh3d` |
| `GET /api/projects/<id>/download` | 以附件形式下载原始 `.sh3d` |

上传示例：

```bash
curl -u admin:change-me \
  -H "X-File-Name: $(python3 -c 'import urllib.parse; print(urllib.parse.quote("户型图.sh3d"))')" \
  --data-binary @户型图.sh3d \
  http://127.0.0.1:8080/api/projects
```

## 目录结构

```text
sh3d-viewer/
├── server.py                         # 标准库 HTTP 服务与上传/存储接口
├── data/                             # 运行时数据（已 gitignore）
└── static/
    ├── index.html
    ├── app.js                        # 路由、上传进度、列表、删除与查看器加载
    ├── styles.css
    ├── favicon.svg
    └── vendor/sweethome3djsviewer/   # 官方 JS Viewer 及其许可证
```

## 浏览器要求与已知限制

- 需要支持 WebGL 的现代浏览器；建议桌面版 Chrome、Edge、Firefox 或 Safari。
- 仅在线查看 3D 模型，不提供家具拖动、墙体编辑等 2D 编辑能力。
- 极老旧或损坏的 `.sh3d` 文件可能无法解析；服务端上传时会校验 ZIP 内是否存在 `Home.xml`。
- 查看器的移动端操作依赖其自带导航面板；触屏拖拽旋转在部分浏览器可能需要先点选画布。
- 页面默认无 CDN 依赖，字体使用系统中文字体。

## 许可

- 本项目前端与服务端代码可随仓库继续维护。
- `static/vendor/sweethome3djsviewer/` 来自 Sweet Home 3D JS Viewer，许可证为 **GPL-2.0**，请保留其 `LICENSE.TXT`、`COPYING.TXT` 与 `THIRDPARTY-*.TXT`，并遵守 GPL 对应的源码提供义务。
