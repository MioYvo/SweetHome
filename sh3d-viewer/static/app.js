/* 栖居 3D — 新家方案预览与 Sweet Home 3D Web 查看器前端 */
(() => {
  'use strict';

  const VIEWER_BASE = '/vendor/sweethome3djsviewer/lib/';
  const VIEWER_SCRIPTS = [
    'big.min.js',
    'gl-matrix-min.js',
    'jszip.min.js',
    'core.min.js',
    'geom.min.js',
    'stroke.min.js',
    'batik-svgpathparser.min.js',
    'jsXmlSaxParser.min.js',
    'triangulator.min.js',
    'viewmodel.min.js',
    'viewhome.min.js',
  ];
  const BASE_TITLE = '栖居 3D · 新家方案预览';
  const MINIMAP_WIDTH = 176;
  const MINIMAP_HEIGHT = 142;
  const MINIMAP_SCALE = 2;
  const VIEW_IDS = ['home-view', 'images-view', 'docs-view', 'files-view', 'detail-view', 'viewer-view'];
  const DOC_ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M6 3.5h8l4 4v13H6v-17Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M14 3.8v4h4M9 11.5h6M9 14.5h6M9 17.5h4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>';
  const FOLDER_ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M3.5 7.5a2 2 0 0 1 2-2h4l2 2.2h7a2 2 0 0 1 2 2v7.8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2V7.5Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M3.8 9.8h16.4" stroke="currentColor" stroke-width="1.5"/></svg>';
  const PREVIEW_KINDS = new Set(['image', 'markdown', 'pdf']);

  const state = {
    defaultProjectId: '',
    defaultProjectName: '',
    currentViewId: null,
    routeToken: 0,
    viewerToken: 0,
    viewer: { id: null, component: null, finishTimer: null, minimap: null },
    workspace: { tree: null, treePromise: null, baseDir: '', expandedDirs: null },
    scriptsPromise: null,
  };

  const els = {};

  function $(id) {
    return document.getElementById(id);
  }

  function init() {
    [
      'home-view', 'images-view', 'docs-view', 'files-view', 'detail-view', 'viewer-view',
      'home-viewer', 'home-project-label', 'home-images-label', 'home-docs-label', 'home-files-label',
      'images-grid', 'images-summary', 'docs-list', 'docs-summary',
      'files-summary', 'file-tree', 'file-dir-path', 'file-dir-title', 'file-dir-count', 'file-dir-list',
      'detail-back', 'detail-pager', 'detail-content',
      'viewer-back', 'viewer-project-name', 'viewer-project-meta', 'viewer-download',
      'viewer-fullscreen', 'viewer-stage', 'viewer-canvas', 'viewer-loading',
      'viewer-loading-text', 'viewer-loading-bar', 'viewer-error', 'viewer-error-text',
      'viewer-retry', 'viewer-error-back', 'toast-region',
      'viewer-minimap', 'minimap-canvas', 'minimap-bearing',
    ].forEach((id) => { els[id] = $(id); });

    bindEvents();
    window.addEventListener('hashchange', handleRoute);
    Promise.allSettled([loadConfig(), loadWorkspaceTree()]).then(() => handleRoute());
  }

  /* ---------- Small helpers ---------- */

  function formatBytes(bytes) {
    const n = Number(bytes);
    if (!Number.isFinite(n) || n < 0) return '—';
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${Math.max(1, Math.round(n / 1024))} KB`;
    const mb = n / (1024 * 1024);
    return `${mb >= 100 ? mb.toFixed(0) : mb.toFixed(1)} MB`;
  }

  function formatDate(iso) {
    if (!iso) return '';
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return '';
    try {
      return new Intl.DateTimeFormat('zh-CN', {
        year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', minute: '2-digit', hour12: false,
      }).format(date).replace(/\//g, '.');
    } catch (_) {
      return date.toLocaleString();
    }
  }

  function escapeHtml(value) {
    const entities = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
    return String(value ?? '').replace(/[&<>"']/g, (ch) => entities[ch]);
  }

  function errorMessage(error, fallback = '操作没有成功，请稍后重试') {
    if (!error) return fallback;
    if (typeof error === 'string') return error;
    if (typeof error === 'object') {
      if (typeof error.message === 'string' && error.message.trim()) return error.message;
      if (typeof error.error === 'string' && error.error.trim()) return error.error;
      if (typeof error.name === 'string' && error.name !== 'Error') return `${error.name}：${fallback}`;
    }
    return fallback;
  }

  function cleanPath(path) {
    return String(path || '').replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
  }

  function fileName(path) {
    const clean = cleanPath(path);
    return clean ? clean.split('/').pop() : '';
  }

  function dirOf(path) {
    const clean = cleanPath(path);
    const index = clean.lastIndexOf('/');
    return index >= 0 ? clean.slice(0, index) : '';
  }

  function titleOf(entry) {
    const name = fileName(entry && entry.path ? entry.path : entry);
    return name.replace(/\.[^.]+$/, '') || '未命名';
  }

  function showToast(message, tone = 'info') {
    if (!els['toast-region']) return;
    const toast = document.createElement('div');
    toast.className = `toast${tone === 'error' ? ' error' : ''}`;
    toast.textContent = message;
    els['toast-region'].appendChild(toast);
    while (els['toast-region'].children.length > 3) {
      els['toast-region'].firstElementChild.remove();
    }
    window.setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transform = 'translateY(6px)';
      toast.style.transition = 'opacity .25s ease, transform .25s ease';
      window.setTimeout(() => toast.remove(), 280);
    }, 4400);
  }

  async function apiFetch(url, options = {}) {
    let response;
    try {
      response = await fetch(url, { credentials: 'same-origin', ...options });
    } catch (_) {
      throw new Error('网络连接失败，请确认服务仍在运行');
    }
    if (response.status === 204) return null;
    let payload = null;
    const contentType = response.headers.get('content-type') || '';
    if (contentType.includes('application/json')) {
      try { payload = await response.json(); } catch (_) { payload = null; }
    } else {
      try { payload = await response.text(); } catch (_) { payload = null; }
    }
    if (!response.ok) {
      let message = '';
      if (payload && typeof payload === 'object' && payload.error) message = payload.error;
      if (response.status === 401) message = '需要登录后才能继续，请刷新页面并重新认证';
      if (!message) message = `请求失败（HTTP ${response.status}）`;
      const err = new Error(message);
      err.status = response.status;
      throw err;
    }
    return payload;
  }

  /* ---------- Config & home ---------- */

  async function loadConfig() {
    try {
      const data = await apiFetch('/api/config');
      if (data && typeof data.defaultProjectId === 'string') {
        state.defaultProjectId = data.defaultProjectId;
      }
      if (data && typeof data.defaultProjectName === 'string') {
        state.defaultProjectName = data.defaultProjectName;
      }
    } catch (_) {
      /* 配置读取失败时首页仍可展示图片与文档入口 */
    }
  }

  async function resolveProject(id) {
    const data = await apiFetch(`/api/projects/${encodeURIComponent(id)}`);
    if (!data || !data.project) throw new Error('户型不存在或已被删除');
    return data.project;
  }

  function renderHome() {
    if (!els['home-project-label']) return;
    if (state.defaultProjectId) {
      if (els['home-viewer']) els['home-viewer'].removeAttribute('aria-disabled');
      const name = state.defaultProjectName || '当前方案';
      els['home-project-label'].textContent = `${name} · 可旋转缩放`;
    } else {
      if (els['home-viewer']) els['home-viewer'].setAttribute('aria-disabled', 'true');
      els['home-project-label'].textContent = '暂未上传 3D 户型';
    }
    if (state.workspace.tree) {
      const images = workspaceImages();
      const docs = workspaceDocs();
      const counts = workspaceCounts();
      if (els['home-images-label']) els['home-images-label'].textContent = images.length ? `共 ${images.length} 张图片` : '还没有图片';
      if (els['home-docs-label']) els['home-docs-label'].textContent = docs.length ? `共 ${docs.length} 份文档` : '还没有文档';
      if (els['home-files-label']) els['home-files-label'].textContent = counts.files ? `共 ${counts.dirs} 个目录 · ${counts.files} 个文件` : '还没有文件';
    } else {
      if (els['home-images-label']) els['home-images-label'].textContent = '暂时无法读取';
      if (els['home-docs-label']) els['home-docs-label'].textContent = '暂时无法读取';
      if (els['home-files-label']) els['home-files-label'].textContent = '暂时无法读取';
    }
  }

  function showHomeView() {
    showView('home-view');
    renderHome();
    document.title = BASE_TITLE;
  }

  /* ---------- Workspace content ---------- */

  let markedPromise = null;
  let markedConfigured = false;

  function workspaceRawUrl(path, download = false) {
    const query = `path=${encodeURIComponent(cleanPath(path))}`;
    return `/api/workspace/raw?${query}${download ? '&download=1' : ''}`;
  }

  function isMarkdownPath(path) {
    return /\.(?:md|markdown)$/i.test(String(path || ''));
  }

  function isImagePath(path) {
    return /\.(?:png|jpe?g|webp|gif|bmp)$/i.test(String(path || ''));
  }

  function isPdfPath(path) {
    return /\.pdf$/i.test(String(path || ''));
  }

  function docsHash(path, from = '') {
    const clean = cleanPath(path);
    if (!clean) return '#/docs';
    return `#/docs?path=${encodeURIComponent(clean)}${from === 'files' ? '&from=files' : ''}`;
  }

  function imagesHash(path, from = '') {
    const clean = cleanPath(path);
    if (!clean) return '#/images';
    return `#/images?path=${encodeURIComponent(clean)}${from === 'files' ? '&from=files' : ''}`;
  }

  function filesHash(dir = '') {
    const clean = cleanPath(dir);
    return clean ? `#/files?dir=${encodeURIComponent(clean)}` : '#/files';
  }

  function detailHashForEntry(entry, from = '') {
    return entry.kind === 'image'
      ? imagesHash(entry.path, from)
      : docsHash(entry.path, from);
  }

  function resolveWorkspaceHref(rawHref, baseDir = '') {
    let value = String(rawHref || '').trim();
    if (!value) return '';
    if (/^[a-z][a-z0-9+.-]*:/i.test(value) || value.startsWith('//') || value.startsWith('/')) return '';
    value = value.split('#')[0].split('?')[0];
    if (!value) return '';
    try { value = decodeURIComponent(value); } catch (_) { /* keep literal path */ }
    const stack = baseDir ? baseDir.split('/').filter(Boolean) : [];
    for (const part of value.replace(/\\/g, '/').split('/')) {
      if (!part || part === '.') continue;
      if (part === '..') {
        if (!stack.length) return '';
        stack.pop();
      } else {
        if (part.startsWith('.') || part.includes('\0')) return '';
        stack.push(part);
      }
    }
    return stack.join('/');
  }

  function configureMarked(marked) {
    if (markedConfigured || !marked || typeof marked.use !== 'function') return;
    marked.use({
      gfm: true,
      breaks: false,
      renderer: {
        html(token) {
          const raw = typeof token === 'string' ? token : (token && token.text) || '';
          return escapeHtml(raw);
        },
        image(token) {
          const alt = escapeHtml(token.text || '');
          const rawHref = String(token.href || '');
          if (/^[a-z][a-z0-9+.-]*:/i.test(rawHref) || rawHref.startsWith('//')) return `<span>${alt}</span>`;
          const path = resolveWorkspaceHref(rawHref, state.workspace.baseDir);
          if (!path) return `<span>${alt}</span>`;
          const title = token.title ? ` title="${escapeHtml(token.title)}"` : '';
          return `<img src="${escapeHtml(workspaceRawUrl(path))}" alt="${alt}" loading="lazy"${title}>`;
        },
        link(token) {
          const label = this.parser.parseInline(token.tokens || []);
          const rawHref = String(token.href || '').trim();
          if (/^https?:\/\//i.test(rawHref) || rawHref.startsWith('//')) {
            const external = rawHref.startsWith('//') ? `https:${rawHref}` : rawHref;
            return `<a href="${escapeHtml(external)}" target="_blank" rel="noopener noreferrer">${label}</a>`;
          }
          if (!rawHref || rawHref.startsWith('#') || /^[a-z][a-z0-9+.-]*:/i.test(rawHref)) return `<span>${label}</span>`;
          const path = resolveWorkspaceHref(rawHref, state.workspace.baseDir);
          if (!path) return `<span>${label}</span>`;
          if (isMarkdownPath(path) || isPdfPath(path)) return `<a href="${escapeHtml(docsHash(path))}">${label}</a>`;
          if (isImagePath(path)) return `<a href="${escapeHtml(imagesHash(path))}">${label}</a>`;
          return `<a href="${escapeHtml(workspaceRawUrl(path, true))}" target="_blank" rel="noopener">${label}</a>`;
        },
      },
    });
    markedConfigured = true;
  }

  function loadMarked() {
    if (window.marked && typeof window.marked.parse === 'function') {
      configureMarked(window.marked);
      return Promise.resolve(window.marked);
    }
    if (!markedPromise) {
      markedPromise = loadScript('/vendor/marked/marked.umd.js')
        .then(() => {
          const marked = window.marked;
          if (!marked || typeof marked.parse !== 'function') throw new Error('Markdown 渲染器未正确加载');
          configureMarked(marked);
          return marked;
        })
        .catch(() => { markedPromise = null; throw new Error('Markdown 渲染器加载失败'); });
    }
    return markedPromise;
  }

  function loadWorkspaceTree(force = false) {
    if (!force && state.workspace.tree) return Promise.resolve(state.workspace.tree);
    if (!force && state.workspace.treePromise) return state.workspace.treePromise;
    const promise = apiFetch('/api/workspace/tree').then((data) => {
      if (!data || !data.workspace || typeof data.workspace !== 'object') throw new Error('内容目录数据格式异常');
      state.workspace.tree = data.workspace;
      return data.workspace;
    });
    state.workspace.treePromise = promise;
    return promise.finally(() => {
      if (state.workspace.treePromise === promise) state.workspace.treePromise = null;
    });
  }

  function flattenWorkspace(node, result = []) {
    if (!node) return result;
    if (node.type === 'file' && node.path) result.push(node);
    for (const child of node.children || []) flattenWorkspace(child, result);
    return result;
  }

  function allWorkspaceFiles() {
    return flattenWorkspace(state.workspace.tree);
  }

  function workspaceImages() {
    return allWorkspaceFiles()
      .filter((entry) => entry.kind === 'image')
      .sort((a, b) => {
        const rank = (entry) => (entry.path.startsWith('效果图/') ? 0 : 1);
        return rank(a) - rank(b) || a.path.localeCompare(b.path, 'zh-CN', { numeric: true });
      });
  }

  function workspaceDocs() {
    const priority = (path) => {
      if (path === '家装设计需求.md') return 0;
      if (path === '装修报价/入住总花费预估.md') return 1;
      if (path === '装修报价/软装家具家电预算.md') return 2;
      return 10;
    };
    return allWorkspaceFiles()
      .filter((entry) => entry.kind === 'markdown')
      .sort((a, b) => priority(a.path) - priority(b.path) || a.path.localeCompare(b.path, 'zh-CN', { numeric: true }));
  }

  function findWorkspaceNode(node, path) {
    if (!node || !path) return node || null;
    if (node.path === path) return node;
    for (const child of node.children || []) {
      const found = findWorkspaceNode(child, path);
      if (found) return found;
    }
    return null;
  }

  function compareNames(a, b) {
    return String(a.name || '').localeCompare(String(b.name || ''), 'zh-CN', { numeric: true });
  }

  function childDirectories(node) {
    return ((node && node.children) || []).filter((child) => child.type === 'directory').sort(compareNames);
  }

  function childPreviewFiles(node) {
    return ((node && node.children) || [])
      .filter((child) => child.type === 'file' && PREVIEW_KINDS.has(child.kind))
      .sort(compareNames);
  }

  function workspaceSiblings(path) {
    const clean = cleanPath(path);
    if (!state.workspace.tree || !clean) return [];
    const parent = dirOf(clean);
    const container = parent ? findWorkspaceNode(state.workspace.tree, parent) : state.workspace.tree;
    if (!container) return [];
    return childPreviewFiles(container);
  }

  function workspaceCounts() {
    let files = 0;
    let dirs = 0;
    const walk = (node) => {
      for (const child of node.children || []) {
        if (child.type === 'directory') {
          dirs += 1;
          walk(child);
        } else if (child.type === 'file') {
          files += 1;
        }
      }
    };
    if (state.workspace.tree) walk(state.workspace.tree);
    return { files, dirs };
  }

  function collectDirPaths(node, result = new Set()) {
    for (const dir of childDirectories(node)) {
      result.add(dir.path);
      collectDirPaths(dir, result);
    }
    return result;
  }

  function ensureExpandedPath(dir) {
    if (!state.workspace.expandedDirs) state.workspace.expandedDirs = collectDirPaths(state.workspace.tree);
    const parts = cleanPath(dir).split('/').filter(Boolean);
    let current = '';
    state.workspace.expandedDirs.add('');
    for (const part of parts) {
      current = current ? `${current}/${part}` : part;
      state.workspace.expandedDirs.add(current);
    }
  }

  function fileKindLabel(entry) {
    if (entry.kind === 'pdf') return 'PDF 文档';
    if (entry.kind === 'markdown') return 'Markdown 文档';
    if (entry.kind === 'image') return '图片';
    return '文件';
  }

  function fileTreeIcon(entry) {
    if (entry.kind === 'pdf') return '<span class="file-tree-pdf-badge">PDF</span>';
    if (entry.kind === 'image') return `<span class="file-tree-icon"><svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="3" y="4.5" width="18" height="15" rx="2.5" stroke="currentColor" stroke-width="1.5"/><circle cx="8.3" cy="9.5" r="1.5" fill="currentColor"/><path d="m4.5 17 4.8-4.6 3.5 3.4 2.7-2.5 4 3.7" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg></span>`;
    return `<span class="file-tree-icon">${DOC_ICON_SVG}</span>`;
  }

  function recursiveFileCount(node) {
    let count = 0;
    for (const child of node.children || []) {
      if (child.type === 'directory') count += recursiveFileCount(child);
      else if (PREVIEW_KINDS.has(child.kind)) count += 1;
    }
    return count;
  }

  /* ---------- Collection pages ---------- */

  function showImagesView() {
    showView('images-view');
    document.title = `效果图 · 栖居 3D`;
    if (!state.workspace.tree) {
      if (els['images-summary']) els['images-summary'].textContent = '暂时无法读取图片';
      if (els['images-grid']) els['images-grid'].innerHTML = '<div class="collection-empty">内容暂时无法读取，请稍后刷新页面重试。</div>';
      return;
    }
    const images = workspaceImages();
    if (els['images-summary']) {
      els['images-summary'].textContent = images.length ? `共 ${images.length} 张图片 · 点击查看大图` : '还没有效果图';
    }
    if (!els['images-grid']) return;
    if (!images.length) {
      els['images-grid'].innerHTML = '<div class="collection-empty">还没有上传效果图。</div>';
      return;
    }
    els['images-grid'].innerHTML = images.map((entry, index) => {
      const title = titleOf(entry);
      const parent = dirOf(entry.path);
      const meta = [parent, formatBytes(entry.size)].filter(Boolean).join(' · ');
      return `<a class="gallery-card" href="${escapeHtml(imagesHash(entry.path))}">
        <span class="gallery-media">
          <img src="${escapeHtml(workspaceRawUrl(entry.path))}" alt="${escapeHtml(title)}" loading="lazy">
          <span class="gallery-index">${String(index + 1).padStart(2, '0')}</span>
        </span>
        <span class="gallery-meta">
          <strong>${escapeHtml(title)}</strong>
          <span>${escapeHtml(meta)}</span>
        </span>
      </a>`;
    }).join('');
  }

  function showDocsView() {
    showView('docs-view');
    document.title = `设计文档 · 栖居 3D`;
    if (!state.workspace.tree) {
      if (els['docs-summary']) els['docs-summary'].textContent = '暂时无法读取文档';
      if (els['docs-list']) els['docs-list'].innerHTML = '<div class="collection-empty">内容暂时无法读取，请稍后刷新页面重试。</div>';
      return;
    }
    const docs = workspaceDocs();
    if (els['docs-summary']) {
      els['docs-summary'].textContent = docs.length ? `共 ${docs.length} 份文档 · 点击阅读` : '还没有设计文档';
    }
    if (!els['docs-list']) return;
    if (!docs.length) {
      els['docs-list'].innerHTML = '<div class="collection-empty">还没有上传设计文档。</div>';
      return;
    }
    els['docs-list'].innerHTML = docs.map((entry) => {
      const title = titleOf(entry);
      const parent = dirOf(entry.path);
      const meta = [parent || '方案文档', entry.modifiedAt ? `更新于 ${formatDate(entry.modifiedAt)}` : ''].filter(Boolean).join(' · ');
      return `<a class="doc-card" href="${escapeHtml(docsHash(entry.path))}">
        <span class="doc-card-icon">${DOC_ICON_SVG}</span>
        <span class="doc-card-main">
          <strong>${escapeHtml(title)}</strong>
          <span>${escapeHtml(meta)}</span>
        </span>
        <span class="doc-card-arrow" aria-hidden="true">→</span>
      </a>`;
    }).join('');
  }

  function renderDetailLoading(text) {
    if (!els['detail-content']) return;
    els['detail-content'].innerHTML = `<div class="detail-loading"><span class="loading-spinner" aria-hidden="true"></span><span>${escapeHtml(text)}</span></div>`;
  }

  async function handleDetail(kind, path, from = '') {
    showView('detail-view');
    const token = state.routeToken;
    const clean = cleanPath(path);
    const fromFiles = from === 'files';
    const listHash = kind === 'image' ? '#/images' : '#/docs';
    if (els['detail-pager']) {
      els['detail-pager'].hidden = true;
      els['detail-pager'].innerHTML = '';
    }
    if (els['detail-back']) {
      els['detail-back'].href = fromFiles ? filesHash(dirOf(clean)) : listHash;
      els['detail-back'].textContent = fromFiles ? '← 返回文件目录' : (kind === 'image' ? '← 返回效果图' : '← 返回设计文档');
    }
    if (!clean) {
      location.hash = fromFiles ? '#/files' : listHash;
      return;
    }
    renderDetailLoading(kind === 'image' ? '正在打开图片…' : '正在读取文档…');
    try {
      const tree = await loadWorkspaceTree();
      if (token !== state.routeToken) return;
      const node = findWorkspaceNode(tree, clean);
      if (!node || node.type !== 'file') throw new Error('内容不存在或已移除');
      if (kind === 'image' && node.kind !== 'image') throw new Error('这不是图片文件');
      if (kind === 'doc' && !['markdown', 'pdf'].includes(node.kind)) throw new Error('这不是可预览的文档');
      renderDetailPager(node, from);
      if (kind === 'image') {
        renderImageDetail(node);
        return;
      }
      if (node.kind === 'pdf') {
        renderPdfDetail(node);
        return;
      }
      const data = await apiFetch(`/api/workspace/file?path=${encodeURIComponent(clean)}`);
      if (token !== state.routeToken) return;
      if (!data || !data.file) throw new Error('文档内容为空或读取失败');
      const marked = await loadMarked();
      if (token !== state.routeToken) return;
      renderDocDetail(data.file, marked, clean);
    } catch (error) {
      if (token !== state.routeToken) return;
      if (els['detail-pager']) {
        els['detail-pager'].hidden = true;
        els['detail-pager'].innerHTML = '';
      }
      document.title = `预览 · 栖居 3D`;
      if (els['detail-content']) {
        els['detail-content'].innerHTML = `<div class="collection-error">
          <p>${escapeHtml(errorMessage(error, '内容读取失败'))}</p>
          <a class="button ghost" href="${fromFiles ? filesHash(dirOf(clean)) : listHash}">返回列表</a>
        </div>`;
      }
    }
  }

  function renderDetailPager(entry, from = '') {
    const pager = els['detail-pager'];
    if (!pager) return;
    const siblings = workspaceSiblings(entry.path);
    if (siblings.length <= 1) {
      pager.hidden = true;
      pager.innerHTML = '';
      return;
    }
    const index = siblings.findIndex((item) => item.path === entry.path);
    const prev = index > 0 ? siblings[index - 1] : null;
    const next = index >= 0 && index < siblings.length - 1 ? siblings[index + 1] : null;
    const fromFiles = from === 'files';
    const link = (target, direction) => {
      const isPrev = direction === 'prev';
      if (!target) {
        return `<span class="pager-link pager-disabled ${isPrev ? 'pager-prev' : 'pager-next'}"><span>${isPrev ? '← 上一个' : '下一个 →'}</span><strong>已经${isPrev ? '是第一个' : '是最后一个'}</strong></span>`;
      }
      return `<a class="pager-link ${isPrev ? 'pager-prev' : 'pager-next'}" href="${escapeHtml(detailHashForEntry(target, fromFiles ? 'files' : ''))}">
        <span>${isPrev ? '← 上一个' : '下一个 →'}</span>
        <strong>${escapeHtml(fileName(target.path))}</strong>
      </a>`;
    };
    pager.innerHTML = `${link(prev, 'prev')}${link(next, 'next')}`;
    pager.hidden = false;
  }

  function renderPdfDetail(entry) {
    state.workspace.baseDir = dirOf(entry.path);
    const title = titleOf(entry);
    const meta = [dirOf(entry.path) || '报价材料', formatBytes(entry.size), entry.modifiedAt ? `更新于 ${formatDate(entry.modifiedAt)}` : ''].filter(Boolean).join(' · ');
    const raw = workspaceRawUrl(entry.path);
    const download = workspaceRawUrl(entry.path, true);
    if (els['detail-content']) {
      els['detail-content'].innerHTML = `<article class="detail-card doc-detail pdf-detail">
        <header class="detail-heading">
          <div>
            <p class="section-kicker">PDF DOCUMENT</p>
            <h1>${escapeHtml(title)}</h1>
            <p class="detail-meta">${escapeHtml(meta)}</p>
          </div>
          <div class="detail-actions">
            <a class="button ghost" href="${escapeHtml(raw)}" target="_blank" rel="noopener">新窗口打开</a>
            <a class="button primary" href="${escapeHtml(download)}">下载 PDF</a>
          </div>
        </header>
        <div class="pdf-preview-frame">
          <iframe src="${escapeHtml(raw)}#view=FitH" title="${escapeHtml(title)}" loading="lazy"></iframe>
        </div>
        <p class="pdf-fallback">如果浏览器没有显示 PDF，可以点击「新窗口打开」或「下载 PDF」。</p>
      </article>`;
    }
    document.title = `${title} · 栖居 3D`;
  }

  function renderImageDetail(entry) {
    state.workspace.baseDir = dirOf(entry.path);
    const title = titleOf(entry);
    const meta = [dirOf(entry.path), formatBytes(entry.size), entry.modifiedAt ? `更新于 ${formatDate(entry.modifiedAt)}` : ''].filter(Boolean).join(' · ');
    const raw = workspaceRawUrl(entry.path);
    const download = workspaceRawUrl(entry.path, true);
    if (els['detail-content']) {
      els['detail-content'].innerHTML = `<article class="detail-card">
        <header class="detail-heading">
          <div>
            <p class="section-kicker">RENDERING</p>
            <h1>${escapeHtml(title)}</h1>
            <p class="detail-meta">${escapeHtml(meta)}</p>
          </div>
          <div class="detail-actions">
            <a class="button ghost" href="${escapeHtml(raw)}" target="_blank" rel="noopener">新窗口查看</a>
            <a class="button primary" href="${escapeHtml(download)}">下载原图</a>
          </div>
        </header>
        <div class="file-image-stage"><img src="${escapeHtml(raw)}" alt="${escapeHtml(title)}"></div>
      </article>`;
    }
    document.title = `${title} · 栖居 3D`;
  }

  function renderDocDetail(file, marked, path) {
    state.workspace.baseDir = dirOf(path);
    const name = file.name || fileName(path);
    const title = titleOf(path);
    const meta = [dirOf(path) || '方案文档', file.size ? formatBytes(file.size) : ''].filter(Boolean).join(' · ');
    let body = '';
    try { body = marked.parse(String(file.content || '')); } catch (_) { throw new Error('Markdown 解析失败'); }
    const notice = file.truncated ? '<div class="file-doc-notice">文档较大，仅展示前 2 MB 内容。</div>' : '';
    if (els['detail-content']) {
      els['detail-content'].innerHTML = `<article class="detail-card doc-detail">
        <header class="detail-heading">
          <div>
            <p class="section-kicker">DESIGN NOTES</p>
            <h1>${escapeHtml(title)}</h1>
            <p class="detail-meta">${escapeHtml(meta)}</p>
          </div>
          <div class="detail-actions">
            <a class="button primary" href="${escapeHtml(workspaceRawUrl(path, true))}">下载原文件</a>
          </div>
        </header>
        ${notice}
        <div class="markdown-scroll"><div class="markdown-body">${body}</div></div>
      </article>`;
    }
    document.title = `${name} · 栖居 3D`;
  }

  /* ---------- File browser ---------- */

  function renderFileTreeNode(dir, selectedDir) {
    const expanded = state.workspace.expandedDirs && state.workspace.expandedDirs.has(dir.path);
    const dirs = childDirectories(dir);
    const files = childPreviewFiles(dir);
    const hasChildren = dirs.length + files.length > 0;
    const children = `${dirs.map((child) => renderFileTreeNode(child, selectedDir)).join('')}${files.map(renderTreeFile).join('')}`;
    const caret = hasChildren
      ? `<button type="button" class="file-tree-caret" data-tree-toggle="${escapeHtml(dir.path)}" aria-expanded="${expanded}" aria-label="${expanded ? '折叠' : '展开'} ${escapeHtml(dir.name)}">▶</button>`
      : '<span class="file-tree-caret" aria-hidden="true"></span>';
    return `<li class="file-tree-item">
      <div class="file-tree-row-wrap">
        ${caret}
        <a class="file-tree-label${selectedDir === dir.path ? ' is-current' : ''}" href="${escapeHtml(filesHash(dir.path))}">
          <span class="file-tree-icon">${FOLDER_ICON_SVG}</span>
          <span class="file-tree-name">${escapeHtml(dir.name)}</span>
          <span class="file-tree-count">${recursiveFileCount(dir)}</span>
        </a>
      </div>
      ${hasChildren ? `<ul class="file-tree-children"${expanded ? '' : ' hidden'}>${children}</ul>` : ''}
    </li>`;
  }

  function renderTreeFile(entry) {
    return `<li class="file-tree-item"><a class="file-tree-file" href="${escapeHtml(detailHashForEntry(entry, 'files'))}">${fileTreeIcon(entry)}<span class="file-tree-name">${escapeHtml(entry.name)}</span></a></li>`;
  }

  function renderFileTree(selectedDir = '') {
    if (!els['file-tree']) return;
    if (!state.workspace.tree) {
      els['file-tree'].innerHTML = '<div class="file-dir-empty">目录暂时无法读取。</div>';
      return;
    }
    const tree = state.workspace.tree;
    const dirs = childDirectories(tree);
    const files = childPreviewFiles(tree);
    const children = `${dirs.map((dir) => renderFileTreeNode(dir, selectedDir)).join('')}${files.map(renderTreeFile).join('')}`;
    els['file-tree'].innerHTML = `<ul class="file-tree-root" role="tree">
      <li class="file-tree-item">
        <a class="file-tree-row file-tree-root-row${selectedDir ? '' : ' is-current'}" href="#/files">
          <span class="file-tree-caret-spacer" aria-hidden="true"></span>
          <span class="file-tree-icon">${FOLDER_ICON_SVG}</span>
          <span class="file-tree-name">全部文件</span>
          <span class="file-tree-count">${recursiveFileCount(tree)}</span>
        </a>
        <ul class="file-tree-children">${children}</ul>
      </li>
    </ul>`;
  }

  function renderDirBreadcrumb(currentDir) {
    if (!els['file-dir-path']) return;
    const parts = cleanPath(currentDir).split('/').filter(Boolean);
    const crumbs = [`<a class="${parts.length ? '' : 'is-current'}" href="#/files">全部文件</a>`];
    let current = '';
    parts.forEach((part, index) => {
      current = current ? `${current}/${part}` : part;
      const last = index === parts.length - 1;
      crumbs.push('<span aria-hidden="true">/</span>');
      crumbs.push(last
        ? `<span class="is-current">${escapeHtml(part)}</span>`
        : `<a href="${escapeHtml(filesHash(current))}">${escapeHtml(part)}</a>`);
    });
    els['file-dir-path'].innerHTML = crumbs.join('');
  }

  function renderDirEntry(entry) {
    if (entry.type === 'directory') {
      return `<a class="file-entry file-entry-dir" href="${escapeHtml(filesHash(entry.path))}">
        <span class="file-entry-icon">${FOLDER_ICON_SVG}</span>
        <span class="file-entry-main">
          <strong>${escapeHtml(entry.name)}</strong>
          <span>${recursiveFileCount(entry)} 个文件 · 打开目录</span>
        </span>
        <span class="file-entry-arrow" aria-hidden="true">→</span>
      </a>`;
    }
    let visual;
    if (entry.kind === 'image') {
      visual = `<span class="file-entry-thumb"><img src="${escapeHtml(workspaceRawUrl(entry.path))}" alt="" loading="lazy"></span>`;
    } else if (entry.kind === 'pdf') {
      visual = '<span class="file-entry-thumb pdf-thumb">PDF</span>';
    } else {
      visual = `<span class="file-entry-icon">${DOC_ICON_SVG}</span>`;
    }
    const meta = [fileKindLabel(entry), formatBytes(entry.size), entry.modifiedAt ? `更新于 ${formatDate(entry.modifiedAt)}` : ''].filter(Boolean).join(' · ');
    return `<a class="file-entry file-entry-file" href="${escapeHtml(detailHashForEntry(entry, 'files'))}">
      ${visual}
      <span class="file-entry-main">
        <strong>${escapeHtml(entry.name)}</strong>
        <span>${escapeHtml(meta)}</span>
      </span>
      <span class="file-entry-arrow" aria-hidden="true">→</span>
    </a>`;
  }

  function showFilesView(dir = '') {
    showView('files-view');
    document.title = '文件目录 · 栖居 3D';
    if (!state.workspace.tree) {
      if (els['files-summary']) els['files-summary'].textContent = '暂时无法读取文件目录';
      if (els['file-tree']) els['file-tree'].innerHTML = '<div class="file-dir-empty">目录暂时无法读取，请稍后刷新页面重试。</div>';
      if (els['file-dir-list']) els['file-dir-list'].innerHTML = '<div class="file-dir-empty">文件目录暂时无法读取。</div>';
      return;
    }
    const current = cleanPath(dir);
    const node = current ? findWorkspaceNode(state.workspace.tree, current) : state.workspace.tree;
    if (!node || node.type !== 'directory') {
      if (current) {
        showToast('目录不存在', 'error');
        location.hash = '#/files';
        return;
      }
      if (els['file-dir-list']) els['file-dir-list'].innerHTML = '<div class="file-dir-empty">文件目录暂时无法读取。</div>';
      return;
    }
    state.workspace.currentDir = current;
    ensureExpandedPath(current);
    const counts = workspaceCounts();
    if (els['files-summary']) {
      els['files-summary'].textContent = `共 ${counts.dirs} 个目录 · ${counts.files} 个文件 · 按目录浏览并点击预览`;
    }
    renderFileTree(current);
    renderDirBreadcrumb(current);
    if (els['file-dir-title']) els['file-dir-title'].textContent = current ? node.name : '全部文件';
    const dirs = childDirectories(node);
    const files = childPreviewFiles(node);
    if (els['file-dir-count']) {
      els['file-dir-count'].textContent = `${dirs.length} 个目录 · ${files.length} 个文件`;
    }
    if (els['file-dir-list']) {
      const entries = `${dirs.map(renderDirEntry).join('')}${files.map(renderDirEntry).join('')}`;
      els['file-dir-list'].innerHTML = entries || '<div class="file-dir-empty">这个目录里还没有可预览的文件。</div>';
    }
  }

  /* ---------- View switching ---------- */

  function setVisibleView(viewId) {
    VIEW_IDS.forEach((id) => {
      if (els[id]) els[id].hidden = id !== viewId;
    });
  }

  function stopViewer() {
    ++state.viewerToken;
    disposeViewerComponent();
    state.currentViewId = null;
    if (els['viewer-stage'] && document.fullscreenElement === els['viewer-stage']) {
      document.exitFullscreen().catch(() => {});
    }
  }

  function showView(viewId) {
    ++state.routeToken;
    stopViewer();
    setVisibleView(viewId);
    document.body.dataset.route = viewId.replace(/-view$/, '');
  }

  /* ---------- Viewer routing ---------- */

  async function handleViewerRoute(id) {
    showView('viewer-view');
    const token = state.routeToken;
    const projectName = document.getElementById('viewer-project-name');
    const projectMeta = document.getElementById('viewer-project-meta');
    if (projectName) projectName.textContent = '正在打开…';
    if (projectMeta) projectMeta.textContent = '';
    const download = document.getElementById('viewer-download');
    if (download) download.href = `/api/projects/${encodeURIComponent(id)}/download`;
    showViewerLoading();
    document.title = '3D 户型预览 · 栖居 3D';
    let project;
    try {
      project = await resolveProject(id);
    } catch (error) {
      if (token !== state.routeToken) return;
      showToast(errorMessage(error, '户型不存在或已被删除'), 'error');
      location.hash = '#/';
      return;
    }
    if (token !== state.routeToken) return;
    state.currentViewId = project.id;
    if (projectName) projectName.textContent = project.name || '未命名户型';
    if (projectMeta) projectMeta.textContent = formatBytes(project.size);
    startViewer(project);
  }

  /* ---------- Viewer engine ---------- */

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = src;
      script.async = false;
      script.onload = () => resolve();
      script.onerror = () => {
        script.remove();
        reject(new Error(`3D 引擎文件加载失败：${src.split('/').pop()}`));
      };
      document.head.appendChild(script);
    });
  }

  function loadViewerScripts() {
    if (typeof window.viewHome === 'function') return Promise.resolve();
    if (!state.scriptsPromise) {
      state.scriptsPromise = VIEWER_SCRIPTS.reduce(
        (chain, name) => chain.then(() => loadScript(`${VIEWER_BASE}${name}`)),
        Promise.resolve(),
      ).then(() => {
        if (typeof window.viewHome !== 'function') throw new Error('3D 查看器脚本没有正确初始化');
      }).catch((error) => {
        state.scriptsPromise = null;
        throw error;
      });
    }
    return state.scriptsPromise;
  }

  function setViewerProgress(percent, text) {
    const p = Math.max(0, Math.min(100, Math.round(percent)));
    if (els['viewer-loading-bar']) els['viewer-loading-bar'].style.width = `${p}%`;
    if (text && els['viewer-loading-text']) els['viewer-loading-text'].textContent = text;
  }

  function showViewerLoading() {
    if (!els['viewer-loading'] || !els['viewer-error']) return;
    els['viewer-error'].hidden = true;
    els['viewer-loading'].hidden = false;
    els['viewer-canvas'].setAttribute('aria-busy', 'true');
    setViewerProgress(4, '读取 .sh3d 文件…');
  }

  function hideViewerLoading() {
    if (els['viewer-loading']) els['viewer-loading'].hidden = true;
    if (els['viewer-canvas']) els['viewer-canvas'].setAttribute('aria-busy', 'false');
  }

  function showViewerError(error) {
    if (state.viewer.finishTimer) {
      window.clearTimeout(state.viewer.finishTimer);
      state.viewer.finishTimer = null;
    }
    disposeViewerComponent();
    hideViewerLoading();
    if (els['viewer-error-text']) {
      els['viewer-error-text'].textContent = errorMessage(error, '请确认文件由 Sweet Home 3D 5.3 或更新版本保存，然后重试。');
    }
    if (els['viewer-error']) els['viewer-error'].hidden = false;
  }

  function disposeViewerComponent() {
    if (state.viewer.finishTimer) {
      window.clearTimeout(state.viewer.finishTimer);
      state.viewer.finishTimer = null;
    }
    stopMinimap();
    const component = state.viewer.component;
    state.viewer.component = null;
    if (component && typeof component.dispose === 'function') {
      try { component.dispose(); } catch (error) { console.warn('Viewer dispose failed', error); }
    }
  }

  function viewerProgress(part, info, percentage) {
    let phase = typeof part === 'string' ? part : '';
    let ratio = Number(percentage);
    if (typeof part === 'number') {
      ratio = part;
      phase = 'Reading model';
    }
    if (!Number.isFinite(ratio)) ratio = 0;
    ratio = Math.max(0, Math.min(1, ratio));
    if (phase === 'Reading home') {
      setViewerProgress(10 + ratio * 20, '读取压缩包内容…');
    } else if (phase === 'Parsing home') {
      setViewerProgress(32 + ratio * 22, '解析户型数据…');
    } else if (phase === 'Reading model') {
      setViewerProgress(56 + ratio * 42, ratio >= 1 ? '整理场景…' : '加载家具模型…');
      if (ratio >= 1) finishViewerLoading();
    }
  }

  function finishViewerLoading() {
    if (state.viewer.finishTimer) return;
    const token = state.viewerToken;
    state.viewer.finishTimer = window.setTimeout(() => {
      state.viewer.finishTimer = null;
      if (token !== state.viewerToken) return;
      setViewerProgress(100, '场景已就绪');
      window.setTimeout(() => {
        if (token !== state.viewerToken) return;
        hideViewerLoading();
        if (els['viewer-canvas']) {
          try { els['viewer-canvas'].focus({ preventScroll: true }); } catch (_) { /* ignore */ }
        }
      }, 140);
    }, 120);
  }

  function stopMinimap() {
    const minimap = state.viewer.minimap;
    state.viewer.minimap = null;
    if (minimap && minimap.timer) window.clearInterval(minimap.timer);
    if (els['viewer-minimap']) els['viewer-minimap'].hidden = true;
  }

  function minimapPoint(point) {
    if (Array.isArray(point)) {
      const x = Number(point[0]);
      const y = Number(point[1]);
      return Number.isFinite(x) && Number.isFinite(y) ? { x, y } : null;
    }
    if (point && typeof point === 'object') {
      const x = typeof point.getX === 'function' ? Number(point.getX()) : Number(point.x);
      const y = typeof point.getY === 'function' ? Number(point.getY()) : Number(point.y);
      return Number.isFinite(x) && Number.isFinite(y) ? { x, y } : null;
    }
    return null;
  }

  function buildMinimapScene(home) {
    let rooms = [];
    let walls = [];
    try { rooms = home.getRooms() || []; } catch (_) { rooms = []; }
    try { walls = home.getWalls() || []; } catch (_) { walls = []; }

    const roomShapes = [];
    rooms.forEach((room) => {
      let raw = [];
      try { raw = typeof room.getPoints === 'function' ? room.getPoints() || [] : []; } catch (_) { raw = []; }
      const points = raw.map(minimapPoint).filter(Boolean);
      if (points.length >= 3) roomShapes.push({ points });
    });

    const wallShapes = [];
    walls.forEach((wall) => {
      try {
        const shape = {
          x1: Number(wall.getXStart()), y1: Number(wall.getYStart()),
          x2: Number(wall.getXEnd()), y2: Number(wall.getYEnd()),
          thickness: Number(wall.getThickness()) || 0,
        };
        if ([shape.x1, shape.y1, shape.x2, shape.y2].every(Number.isFinite)) wallShapes.push(shape);
      } catch (_) { /* skip unreadable wall */ }
    });
    if (!roomShapes.length && !wallShapes.length) return null;

    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;
    const include = (x, y) => {
      if (x < minX) minX = x;
      if (x > maxX) maxX = x;
      if (y < minY) minY = y;
      if (y > maxY) maxY = y;
    };
    roomShapes.forEach(({ points }) => points.forEach((point) => include(point.x, point.y)));
    wallShapes.forEach((wall) => { include(wall.x1, wall.y1); include(wall.x2, wall.y2); });
    const spanX = maxX - minX;
    const spanY = maxY - minY;
    if (!(spanX > 0) || !(spanY > 0) || !Number.isFinite(spanX) || !Number.isFinite(spanY)) return null;

    const padding = 11;
    const scale = Math.min(
      (MINIMAP_WIDTH - padding * 2) / spanX,
      (MINIMAP_HEIGHT - padding * 2) / spanY,
    );
    const offsetX = (MINIMAP_WIDTH - spanX * scale) / 2 - minX * scale;
    const offsetY = (MINIMAP_HEIGHT - spanY * scale) / 2 - minY * scale;
    const project = (x, y) => ({ x: offsetX + x * scale, y: offsetY + y * scale });

    const base = document.createElement('canvas');
    base.width = MINIMAP_WIDTH * MINIMAP_SCALE;
    base.height = MINIMAP_HEIGHT * MINIMAP_SCALE;
    const b = base.getContext('2d');
    if (!b) return null;
    b.setTransform(MINIMAP_SCALE, 0, 0, MINIMAP_SCALE, 0, 0);
    const background = b.createLinearGradient(0, 0, MINIMAP_WIDTH, MINIMAP_HEIGHT);
    background.addColorStop(0, '#fbf7ee');
    background.addColorStop(1, '#f2ebde');
    b.fillStyle = background;
    b.fillRect(0, 0, MINIMAP_WIDTH, MINIMAP_HEIGHT);

    roomShapes.forEach((shape, index) => {
      b.beginPath();
      shape.points.forEach((point, i) => {
        const p = project(point.x, point.y);
        if (i === 0) b.moveTo(p.x, p.y); else b.lineTo(p.x, p.y);
      });
      b.closePath();
      b.fillStyle = index % 2 === 0 ? '#f7f0e3' : '#f3ebdc';
      b.fill();
      b.strokeStyle = 'rgba(63, 84, 68, .16)';
      b.lineWidth = .8;
      b.stroke();
    });

    b.lineCap = 'round';
    b.lineJoin = 'round';
    wallShapes.forEach((wall) => {
      const a = project(wall.x1, wall.y1);
      const c = project(wall.x2, wall.y2);
      b.strokeStyle = '#3c5445';
      b.lineWidth = Math.max(2, Math.min(4.4, wall.thickness * scale));
      b.beginPath();
      b.moveTo(a.x, a.y);
      b.lineTo(c.x, c.y);
      b.stroke();
    });
    return { base, project };
  }

  function drawMinimapFrame(context, canvas, scene, x, y, yaw) {
    context.setTransform(1, 0, 0, 1, 0, 0);
    context.clearRect(0, 0, canvas.width, canvas.height);
    context.drawImage(scene.base, 0, 0);
    context.setTransform(MINIMAP_SCALE, 0, 0, MINIMAP_SCALE, 0, 0);

    const point = scene.project(x, y);
    const px = Math.max(8, Math.min(MINIMAP_WIDTH - 8, point.x));
    const py = Math.max(8, Math.min(MINIMAP_HEIGHT - 8, point.y));
    const ux = Math.sin(yaw);
    const uy = Math.cos(yaw);

    const halfAngle = Math.PI / 6;
    const radius = 38;
    context.beginPath();
    context.moveTo(px, py);
    for (let i = 0; i <= 12; i += 1) {
      const angle = yaw - halfAngle + (i / 12) * halfAngle * 2;
      context.lineTo(px + Math.sin(angle) * radius, py + Math.cos(angle) * radius);
    }
    context.closePath();
    const gradient = context.createRadialGradient(px, py, 2, px, py, radius);
    gradient.addColorStop(0, 'rgba(47, 107, 79, .46)');
    gradient.addColorStop(.55, 'rgba(47, 107, 79, .2)');
    gradient.addColorStop(1, 'rgba(47, 107, 79, 0)');
    context.fillStyle = gradient;
    context.fill();

    const tipX = px + ux * 25;
    const tipY = py + uy * 25;
    context.strokeStyle = '#214b37';
    context.lineWidth = 1.6;
    context.lineCap = 'round';
    context.beginPath();
    context.moveTo(px + ux * 5, py + uy * 5);
    context.lineTo(tipX - ux * 2, tipY - uy * 2);
    context.stroke();
    const baseX = tipX - ux * 6;
    const baseY = tipY - uy * 6;
    const perpX = -uy;
    const perpY = ux;
    context.beginPath();
    context.moveTo(tipX, tipY);
    context.lineTo(baseX + perpX * 3.2, baseY + perpY * 3.2);
    context.lineTo(baseX - perpX * 3.2, baseY - perpY * 3.2);
    context.closePath();
    context.fillStyle = '#214b37';
    context.fill();

    context.beginPath();
    context.arc(px, py, 6.4, 0, Math.PI * 2);
    context.fillStyle = '#fffdf8';
    context.fill();
    context.beginPath();
    context.arc(px, py, 4.2, 0, Math.PI * 2);
    context.fillStyle = '#2f6b4f';
    context.fill();
  }

  function startMinimap(component, token) {
    stopMinimap();
    const panel = els['viewer-minimap'];
    const canvas = els['minimap-canvas'];
    const bearing = els['minimap-bearing'];
    if (!component || !panel || !canvas || !bearing) return;
    const context = canvas.getContext('2d');
    if (!context) return;
    panel.hidden = true;
    const minimap = { timer: null, home: null, scene: null, lastKey: '' };
    state.viewer.minimap = minimap;
    const bearings = ['南', '东南', '东', '东北', '北', '西北', '西', '西南'];

    const update = () => {
      if (token !== state.viewerToken || state.viewer.minimap !== minimap) return;
      if (!minimap.home) {
        if (els['viewer-loading'] && !els['viewer-loading'].hidden) return;
        let home = null;
        try { home = typeof component.getHome === 'function' ? component.getHome() : null; } catch (_) { home = null; }
        if (!home || typeof home.getRooms !== 'function') return;
        const scene = buildMinimapScene(home);
        if (!scene) return;
        minimap.home = home;
        minimap.scene = scene;
      }
      let camera = null;
      let observer = null;
      try {
        camera = typeof minimap.home.getCamera === 'function' ? minimap.home.getCamera() : null;
        observer = typeof minimap.home.getObserverCamera === 'function' ? minimap.home.getObserverCamera() : null;
      } catch (_) { return; }
      if (!camera || !observer || camera !== observer) {
        panel.hidden = true;
        minimap.lastKey = '';
        return;
      }
      const x = Number(camera.getX());
      const y = Number(camera.getY());
      const yaw = Number(camera.getYaw()) || 0;
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      const key = `${Math.round(x * 10)}:${Math.round(y * 10)}:${Math.round(yaw * 1000)}`;
      if (!panel.hidden && key === minimap.lastKey) return;
      minimap.lastKey = key;
      panel.hidden = false;
      drawMinimapFrame(context, canvas, minimap.scene, x, y, yaw);
      const fullTurn = Math.PI * 2;
      const normalized = ((yaw % fullTurn) + fullTurn) % fullTurn;
      const index = Math.round(normalized / (Math.PI / 4)) % 8;
      bearing.textContent = `朝${bearings[index]}`;
    };

    minimap.timer = window.setInterval(update, 60);
    update();
  }

  async function startViewer(project) {
    const token = ++state.viewerToken;
    disposeViewerComponent();
    showViewerLoading();
    const canvas = els['viewer-canvas'];
    try {
      await loadViewerScripts();
      if (token !== state.viewerToken) return;
      await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      if (token !== state.viewerToken) return;

      setViewerProgress(16, '读取 .sh3d 文件…');
      const fileUrl = `/api/projects/${encodeURIComponent(project.id)}/file?rev=${encodeURIComponent(project.uploadedAt || '')}`;
      let component = null;
      component = window.viewHome(
        canvas,
        fileUrl,
        (error) => {
          if (token !== state.viewerToken) return;
          showViewerError(error);
        },
        (part, info, percentage) => {
          if (token !== state.viewerToken) return;
          viewerProgress(part, info, percentage);
        },
        {
          navigationPanel: 'default',
          activateCameraSwitchKey: true,
          roundsPerMinute: 0,
        },
      );
      if (token !== state.viewerToken) {
        if (component && typeof component.dispose === 'function') {
          try { component.dispose(); } catch (_) { /* ignore */ }
        }
        return;
      }
      state.viewer.component = component;
      startMinimap(component, token);
    } catch (error) {
      if (token !== state.viewerToken) return;
      showViewerError(error);
    }
  }

  /* ---------- Routing ---------- */

  function parseRoute() {
    const raw = location.hash.replace(/^#\/?/, '');
    if (raw.startsWith('view/')) {
      let id = raw.slice(5).replace(/\/+$/, '');
      try { id = decodeURIComponent(id); } catch (_) { return { name: 'home' }; }
      if (/^[A-Za-z0-9_-]{6,32}$/.test(id)) return { name: 'view', id };
      return { name: 'home' };
    }
    const queryIndex = raw.indexOf('?');
    const pathPart = queryIndex >= 0 ? raw.slice(0, queryIndex) : raw;
    let path = '';
    let dir = '';
    let from = '';
    if (queryIndex >= 0) {
      try {
        const params = new URLSearchParams(raw.slice(queryIndex + 1));
        path = params.get('path') || '';
        dir = params.get('dir') || '';
        from = params.get('from') === 'files' ? 'files' : '';
      } catch (_) { /* keep empty */ }
    }
    if (pathPart === 'images' || pathPart === 'docs') {
      return { name: pathPart, path: cleanPath(path), from };
    }
    if (pathPart === 'files') return { name: 'files', dir: cleanPath(dir) };
    return { name: 'home' };
  }

  async function handleRoute() {
    const route = parseRoute();
    if (route.name === 'images') {
      if (route.path) handleDetail('image', route.path, route.from);
      else showImagesView();
      return;
    }
    if (route.name === 'docs') {
      if (route.path) handleDetail('doc', route.path, route.from);
      else showDocsView();
      return;
    }
    if (route.name === 'files') {
      showFilesView(route.dir);
      return;
    }
    if (route.name === 'view') {
      handleViewerRoute(route.id);
      return;
    }
    showHomeView();
  }

  /* ---------- Event bindings ---------- */

  function bindEvents() {
    if (els['home-viewer']) {
      els['home-viewer'].addEventListener('click', () => {
        if (!state.defaultProjectId) {
          showToast('服务器上还没有可预览的 3D 户型', 'error');
          return;
        }
        location.hash = `#view/${encodeURIComponent(state.defaultProjectId)}`;
      });
    }

    els['viewer-back'].addEventListener('click', () => { location.hash = '#/'; });
    els['viewer-error-back'].addEventListener('click', () => { location.hash = '#/'; });
    if (els['file-tree']) {
      els['file-tree'].addEventListener('click', (event) => {
        const toggle = event.target.closest('[data-tree-toggle]');
        if (!toggle) return;
        event.preventDefault();
        const path = toggle.getAttribute('data-tree-toggle') || '';
        if (!state.workspace.expandedDirs) ensureExpandedPath('');
        if (state.workspace.expandedDirs.has(path)) state.workspace.expandedDirs.delete(path);
        else state.workspace.expandedDirs.add(path);
        renderFileTree(state.workspace.currentDir || '');
      });
    }
    els['viewer-retry'].addEventListener('click', async () => {
      if (!state.currentViewId) return;
      try {
        const project = await resolveProject(state.currentViewId);
        if (state.currentViewId && parseRoute().id === project.id) startViewer(project);
      } catch (error) {
        showViewerError(error);
      }
    });

    els['viewer-fullscreen'].addEventListener('click', async () => {
      const stage = els['viewer-stage'];
      try {
        if (document.fullscreenElement) await document.exitFullscreen();
        else if (stage.requestFullscreen) await stage.requestFullscreen();
      } catch (error) {
        showToast(errorMessage(error, '无法进入全屏模式'), 'error');
      }
    });
    document.addEventListener('fullscreenchange', () => {
      const active = document.fullscreenElement === els['viewer-stage'];
      els['viewer-fullscreen'].setAttribute('aria-label', active ? '退出全屏' : '全屏查看');
      els['viewer-fullscreen'].title = active ? '退出全屏' : '全屏查看';
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
