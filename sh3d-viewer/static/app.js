/* 栖居 3D — 空间档案与 Sweet Home 3D Web 查看器前端 */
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
  const BASE_TITLE = '栖居 3D · SH3D 户型查看';
  const MINIMAP_WIDTH = 176;
  const MINIMAP_HEIGHT = 142;
  const MINIMAP_SCALE = 2;
  const COVER_PALETTES = [
    { bg1: '#dde7d8', bg2: '#bfd0ba', floor: '#f5efe0', wall: '#3f5746', accent: '#b66345', soft: '#cbd9c2' },
    { bg1: '#e9e2d2', bg2: '#d2c5ad', floor: '#faf4e8', wall: '#4a5042', accent: '#a4573c', soft: '#d9cfba' },
    { bg1: '#dce5e5', bg2: '#bccdce', floor: '#f1f0e8', wall: '#3e5457', accent: '#b06a47', soft: '#c8d8d7' },
    { bg1: '#e8e0d8', bg2: '#d1c4b6', floor: '#f7f0e5', wall: '#4c4a41', accent: '#9a6b46', soft: '#d9cec0' },
    { bg1: '#e2e6d4', bg2: '#c7cfb2', floor: '#f6f1e4', wall: '#485139', accent: '#bd6846', soft: '#d0d8be' },
  ];

  const state = {
    projects: [],
    defaultProjectId: '',
    pendingDelete: null,
    currentViewId: null,
    routeToken: 0,
    viewerToken: 0,
    viewer: { id: null, component: null, finishTimer: null, minimap: null },
    workspace: { tree: null, treePromise: null, baseDir: '' },
    scriptsPromise: null,
  };

  const els = {};

  function $(id) {
    return document.getElementById(id);
  }

  function init() {
    [
      'library-view', 'viewer-view', 'empty-state', 'project-grid', 'project-count',
      'viewer-back', 'viewer-project-name', 'viewer-project-meta', 'viewer-download',
      'viewer-fullscreen', 'viewer-stage', 'viewer-canvas', 'viewer-loading',
      'viewer-loading-text', 'viewer-loading-bar', 'viewer-error', 'viewer-error-text',
      'viewer-retry', 'viewer-error-back', 'toast-region', 'delete-dialog',
      'delete-project-name', 'confirm-delete', 'viewer-minimap', 'minimap-canvas',
      'minimap-bearing', 'files-view', 'files-root-name', 'files-refresh',
      'files-tree', 'files-breadcrumb', 'files-content', 'nav-library', 'nav-files',
    ].forEach((id) => { els[id] = $(id); });

    bindEvents();
    window.addEventListener('hashchange', handleRoute);
    Promise.allSettled([loadConfig(), loadProjects()]).then(() => handleRoute());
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
      if (response.status === 413) message = message || '文件过大，超出服务器允许的上传上限';
      if (!message) message = `请求失败（HTTP ${response.status}）`;
      const err = new Error(message);
      err.status = response.status;
      throw err;
    }
    return payload;
  }

  /* ---------- Config & projects ---------- */

  async function loadConfig() {
    try {
      const data = await apiFetch('/api/config');
      if (data && typeof data.defaultProjectId === 'string') {
        state.defaultProjectId = data.defaultProjectId;
      }
    } catch (_) {
      /* 无配置时仍可浏览已有列表，首页会在 handleRoute 中回退到空间档案 */
    }
  }

  async function loadProjects() {
    try {
      const data = await apiFetch('/api/projects');
      state.projects = Array.isArray(data && data.projects) ? data.projects : [];
      renderProjects();
    } catch (error) {
      showToast(errorMessage(error, '无法读取空间列表'), 'error');
      if (!state.projects.length) renderProjects();
    }
  }

  function hashString(value) {
    let h = 2166136261;
    const str = String(value || 'sh3d');
    for (let i = 0; i < str.length; i += 1) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }

  function coverSvg(project) {
    const h = hashString(project.id || project.name || 'sh3d');
    const key = h.toString(36);
    const p = COVER_PALETTES[h % COVER_PALETTES.length];
    const x0 = 62;
    const y0 = 40;
    const w = 276;
    const hgt = 156;
    const splitX = x0 + Math.round(w * (0.44 + ((h >>> 4) & 7) / 100));
    const splitY = y0 + Math.round(hgt * (0.42 + ((h >>> 8) & 7) / 100));
    const n = (v) => Math.round(v);
    const furniture = [
      [x0 + 18, y0 + 16, 68, 38],
      [splitX + 16, y0 + 18, 74, 44],
      [splitX + 22, splitY + 22, 90, 36],
      [x0 + 20, splitY + 24, 52, 44],
    ];
    const blocks = furniture.map(([x, y, bw, bh], i) => (
      `<rect x="${n(x)}" y="${n(y)}" width="${n(bw)}" height="${n(bh)}" rx="3" fill="${p.soft}" opacity="${i === 2 ? '.72' : '.55'}"/>`
    )).join('');
    return `
      <svg viewBox="0 0 400 235" preserveAspectRatio="xMidYMid slice" aria-hidden="true" focusable="false">
        <defs>
          <linearGradient id="cover-bg-${key}" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stop-color="${p.bg1}"/>
            <stop offset="1" stop-color="${p.bg2}"/>
          </linearGradient>
          <pattern id="cover-grid-${key}" width="20" height="20" patternUnits="userSpaceOnUse">
            <path d="M20 0H0V20" fill="none" stroke="${p.wall}" stroke-opacity=".07" stroke-width="1"/>
          </pattern>
        </defs>
        <rect width="400" height="235" fill="url(#cover-bg-${key})"/>
        <rect width="400" height="235" fill="url(#cover-grid-${key})"/>
        <ellipse cx="200" cy="202" rx="150" ry="18" fill="${p.wall}" opacity=".12"/>
        <g>
          <rect x="${x0}" y="${y0}" width="${w}" height="${hgt}" rx="3" fill="${p.floor}" stroke="${p.wall}" stroke-width="2.6"/>
          <path d="M${splitX} ${y0}V${y0 + hgt}M${x0} ${splitY}H${splitX}M${splitX} ${splitY}H${x0 + w}" fill="none" stroke="${p.wall}" stroke-width="2" opacity=".78"/>
          <path d="M${x0} ${y0 + 28}V${y0 + 62}M${x0 + w} ${splitY + 18}V${splitY + 54}M${x0 + 74} ${y0 + hgt}H${x0 + 124}" fill="none" stroke="${p.accent}" stroke-width="4" stroke-linecap="round" opacity=".82"/>
          ${blocks}
          <circle cx="${splitX + 52}" cy="${y0 + 73}" r="9" fill="none" stroke="${p.accent}" stroke-width="2"/>
          <path d="M${x0 + 70} ${y0 + 17}v17M${x0 + 58} ${y0 + 26}h24" stroke="${p.wall}" stroke-width="1.5" opacity=".35"/>
        </g>
        <g opacity=".5" stroke="${p.wall}" stroke-width="1" fill="none">
          <path d="M34 28V15h13M366 28V15h-13M34 207v13h13M366 207v13h-13"/>
        </g>
        <circle cx="332" cy="195" r="4" fill="${p.accent}" opacity=".8"/>
      </svg>`;
  }

  function makeStat(label, value) {
    const span = document.createElement('span');
    const b = document.createElement('b');
    b.textContent = String(value);
    span.appendChild(b);
    span.appendChild(document.createTextNode(` ${label}`));
    return span;
  }

  function renderProjects() {
    const grid = els['project-grid'];
    const badge = els['project-count'];
    const empty = els['empty-state'];
    if (!grid || !badge || !empty) return;
    grid.replaceChildren();

    const count = state.projects.length;
    badge.hidden = count === 0;
    badge.textContent = String(count);
    empty.hidden = count !== 0;
    if (!count) return;

    const fragment = document.createDocumentFragment();
    state.projects.forEach((project) => {
      if (!project || !project.id) return;
      const card = document.createElement('article');
      card.className = 'project-card';
      card.innerHTML = `
        <a class="card-cover" aria-label="打开 3D 视图">
          ${coverSvg(project)}
          <span class="card-file-tag">.SH3D</span>
          <span class="card-open-cue">进入 3D 视图 →</span>
        </a>
        <div class="card-body">
          <h3 class="card-title"></h3>
          <p class="card-stats"></p>
          <div class="card-foot">
            <span class="card-date"></span>
            <div class="card-actions">
              <a class="card-open" aria-label="查看 3D">
                <svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M4 10h11m0 0-4-4m4 4-4 4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>
                查看
              </a>
              <button type="button" class="card-icon-button danger" title="删除" aria-label="删除空间">
                <svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M5 6.5h10M8 6.5V5h4v1.5m-5.5 0 .7 8.5h5.6l.7-8.5M8.5 9v3.5M11.5 9v3.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
              </button>
            </div>
          </div>
        </div>`;

      const viewUrl = `#view/${encodeURIComponent(project.id)}`;
      const cover = card.querySelector('.card-cover');
      const openLink = card.querySelector('.card-open');
      const title = card.querySelector('.card-title');
      const stats = card.querySelector('.card-stats');
      const date = card.querySelector('.card-date');
      const deleteBtn = card.querySelector('.card-icon-button');

      cover.href = viewUrl;
      openLink.href = viewUrl;
      title.textContent = project.name || '未命名户型';
      title.title = project.name || '未命名户型';
      const nameLabel = `${project.name || '这个空间'}`;
      cover.setAttribute('aria-label', `打开 ${nameLabel} 的 3D 视图`);
      openLink.setAttribute('aria-label', `查看 ${nameLabel} 的 3D 视图`);
      deleteBtn.setAttribute('aria-label', `删除 ${nameLabel}`);

      const info = project.stats || {};
      const statDefs = [];
      if (Number.isFinite(Number(info.rooms))) statDefs.push(['房间', info.rooms]);
      if (Number.isFinite(Number(info.furniture))) statDefs.push(['家具', info.furniture]);
      if (Number.isFinite(Number(info.walls))) statDefs.push(['墙体', info.walls]);
      if (!statDefs.length) statDefs.push(['文件', formatBytes(project.size)]);
      statDefs.forEach(([label, value]) => stats.appendChild(makeStat(label, value)));

      const uploaded = formatDate(project.uploadedAt);
      date.textContent = [uploaded, formatBytes(project.size)].filter(Boolean).join(' · ');

      deleteBtn.addEventListener('click', () => askDelete(project));
      fragment.appendChild(card);
    });
    grid.appendChild(fragment);
  }

  /* ---------- Delete dialog ---------- */

  function askDelete(project) {
    if (!project || !els['delete-dialog']) return;
    state.pendingDelete = project;
    els['delete-project-name'].textContent = project.name || '未命名户型';
    const dialog = els['delete-dialog'];
    if (typeof dialog.showModal === 'function') {
      if (!dialog.open) dialog.showModal();
    } else {
      dialog.setAttribute('open', '');
    }
  }

  async function confirmDelete() {
    const project = state.pendingDelete;
    if (!project) return;
    const button = els['confirm-delete'];
    const dialog = els['delete-dialog'];
    const previousLabel = button.textContent;
    button.disabled = true;
    button.textContent = '删除中…';
    try {
      await apiFetch(`/api/projects/${encodeURIComponent(project.id)}`, { method: 'DELETE' });
      if (dialog.open) dialog.close('deleted');
      else dialog.removeAttribute('open');
      state.pendingDelete = null;
      state.projects = state.projects.filter((item) => item.id !== project.id);
      if (state.defaultProjectId === project.id) {
        state.defaultProjectId = state.projects[0]?.id || '';
      }
      if (state.currentViewId === project.id) {
        state.currentViewId = null;
        if (location.hash !== '#/') location.hash = '#/';
        else handleRoute();
      }
      renderProjects();
      showToast(`已删除「${project.name || '未命名户型'}」`);
    } catch (error) {
      showToast(errorMessage(error, '删除失败'), 'error');
    } finally {
      button.disabled = false;
      button.textContent = previousLabel;
    }
  }

  /* ---------- Project files ---------- */

  let markedPromise = null;
  let markedConfigured = false;

  function escapeHtml(value) {
    const entities = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
    return String(value ?? '').replace(/[&<>"']/g, (ch) => entities[ch]);
  }

  function filesHash(path) {
    const clean = String(path || '').replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
    return clean ? `#/files?path=${encodeURIComponent(clean)}` : '#/files';
  }

  function workspaceRawUrl(path, download = false) {
    const query = `path=${encodeURIComponent(path)}`;
    return `/api/workspace/raw?${query}${download ? '&download=1' : ''}`;
  }

  function isMarkdownPath(path) {
    return /\.(?:md|markdown)$/i.test(String(path || ''));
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
          if (isMarkdownPath(path)) return `<a href="${escapeHtml(filesHash(path))}">${label}</a>`;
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

  function workspaceIcon(kind, className = 'tree-icon') {
    const paths = {
      directory: '<path d="M2.7 5.7h4.7l1.5 2h8.4v8a1 1 0 0 1-1 1H3.7a1 1 0 0 1-1-1V5.7Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>',
      folder: '<path d="M2.7 5.7h4.7l1.5 2h8.4v8a1 1 0 0 1-1 1H3.7a1 1 0 0 1-1-1V5.7Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>',
      image: '<rect x="2.6" y="3.6" width="14.8" height="12.8" rx="2" stroke="currentColor" stroke-width="1.5"/><circle cx="7" cy="8" r="1.25" fill="currentColor"/><path d="m3.7 14.5 4-4 3.1 3.1 2.2-2.2 3.4 3.4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>',
      markdown: '<path d="M5 2.8h6.2L15 6.6v10.6H5V2.8Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M11 2.9v3.9h4M7.5 10h5M7.5 12.7h5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>',
      sh3d: '<path d="m10 2.7 6.6 3.6v7.3L10 17.3l-6.6-3.7V6.3L10 2.7Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M3.6 6.5 10 10m0 0 6.4-3.5M10 10v7" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/>',
      other: '<path d="M5 2.8h6.2L15 6.6v10.6H5V2.8Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M11 2.9v3.9h4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>',
    };
    const inner = paths[kind] || paths.other;
    return `<svg class="${className}" viewBox="0 0 20 20" fill="none" aria-hidden="true">${inner}</svg>`;
  }

  function loadWorkspaceTree(force = false) {
    if (!force && state.workspace.tree) return Promise.resolve(state.workspace.tree);
    if (!force && state.workspace.treePromise) return state.workspace.treePromise;
    const promise = apiFetch('/api/workspace/tree').then((data) => {
      if (!data || !data.workspace || typeof data.workspace !== 'object') throw new Error('项目文件目录数据格式异常');
      state.workspace.tree = data.workspace;
      return data.workspace;
    });
    state.workspace.treePromise = promise;
    return promise.finally(() => {
      if (state.workspace.treePromise === promise) state.workspace.treePromise = null;
    });
  }

  function findWorkspaceNode(node, path) {
    if (!node) return null;
    if (!path) return node;
    if (node.path === path) return node;
    for (const child of node.children || []) {
      const found = findWorkspaceNode(child, path);
      if (found) return found;
    }
    return null;
  }

  function shouldOpenTreePath(nodePath, activePath) {
    return activePath === nodePath || activePath.startsWith(`${nodePath}/`);
  }

  function renderTreeItem(node, activePath) {
    if (node.type === 'directory') {
      const children = node.children || [];
      const active = node.path === activePath ? ' is-active' : '';
      if (!children.length) {
        return `<li><a href="${escapeHtml(filesHash(node.path))}" class="tree-dir-link${active}" data-tree-path="${escapeHtml(node.path)}">${workspaceIcon('folder')}<span class="tree-name">${escapeHtml(node.name)}</span></a></li>`;
      }
      const open = shouldOpenTreePath(node.path, activePath) ? ' open' : '';
      const kids = children.map((child) => renderTreeItem(child, activePath)).join('');
      return `<li><details class="tree-branch"${open}><summary>${workspaceIcon('folder')}<a href="${escapeHtml(filesHash(node.path))}" class="tree-dir-link tree-name${active}" data-tree-path="${escapeHtml(node.path)}">${escapeHtml(node.name)}</a></summary><ul class="tree-children">${kids}</ul></details></li>`;
    }
    const active = node.path === activePath ? ' is-active' : '';
    return `<li><a href="${escapeHtml(filesHash(node.path))}" class="tree-file-link${active}" data-tree-path="${escapeHtml(node.path)}">${workspaceIcon(node.kind)}<span class="tree-name">${escapeHtml(node.name)}</span></a></li>`;
  }

  function renderWorkspaceTree(tree, activePath) {
    if (!els['files-tree']) return;
    if (els['files-root-name']) els['files-root-name'].textContent = tree.name ? `根目录 · ${tree.name}` : '项目目录';
    const rootActive = activePath ? '' : ' is-active';
    const root = `<a href="#/files" class="tree-root-link${rootActive}" data-tree-path="">${workspaceIcon('folder')}<span class="tree-name">项目根目录</span></a>`;
    const children = (tree.children || []).map((child) => renderTreeItem(child, activePath)).join('');
    els['files-tree'].innerHTML = `${root}<ul>${children || '<li class="tree-empty">这里还没有文件</li>'}</ul>`;
  }

  function renderWorkspaceBreadcrumb(path) {
    if (!els['files-breadcrumb']) return;
    const crumbs = [{ name: '项目文件', path: '' }];
    const pieces = path ? path.split('/') : [];
    let acc = '';
    for (const piece of pieces) {
      acc = acc ? `${acc}/${piece}` : piece;
      crumbs.push({ name: piece, path: acc });
    }
    els['files-breadcrumb'].innerHTML = crumbs.map((crumb, index) => {
      const sep = index ? '<span class="crumb-sep" aria-hidden="true">/</span>' : '';
      if (index === crumbs.length - 1) {
        return `${sep}<span class="crumb-current" aria-current="page">${escapeHtml(crumb.name)}</span>`;
      }
      return `${sep}<a href="${escapeHtml(filesHash(crumb.path))}">${escapeHtml(crumb.name)}</a>`;
    }).join('');
  }

  function renderWorkspaceLoading(text) {
    if (!els['files-content']) return;
    els['files-content'].innerHTML = `<div class="files-content-inner"><div class="files-loading"><span class="loading-spinner" aria-hidden="true"></span><span>${escapeHtml(text)}</span></div></div>`;
  }

  function renderWorkspaceError(message) {
    if (!els['files-content']) return;
    els['files-content'].innerHTML = `<div class="files-content-inner"><div class="files-error"><p>${escapeHtml(message)}</p><p style="margin-bottom:0"><a class="button ghost" href="#/files">返回项目文件</a></p></div></div>`;
  }

  function workspaceFileMeta(entry, path) {
    const chips = [`<span>${escapeHtml(path)}</span>`];
    if (entry && Number.isFinite(Number(entry.size))) chips.push(`<span>${escapeHtml(formatBytes(entry.size))}</span>`);
    if (entry && entry.modifiedAt) chips.push(`<span>更新于 ${escapeHtml(formatDate(entry.modifiedAt))}</span>`);
    return `<div class="files-meta">${chips.join('')}</div>`;
  }

  function workspaceCard(entry) {
    const isDir = entry.type === 'directory';
    const labels = { directory: '目录', image: '图片', markdown: '文档', sh3d: '3D', other: '文件' };
    const label = labels[isDir ? 'directory' : entry.kind] || '文件';
    const media = !isDir && entry.kind === 'image'
      ? `<img src="${escapeHtml(workspaceRawUrl(entry.path))}" alt="" loading="lazy">`
      : workspaceIcon(isDir ? 'directory' : entry.kind, 'file-glyph');
    const sub = isDir ? `${(entry.children || []).length} 项` : `${formatBytes(entry.size)}${entry.modifiedAt ? ` · ${formatDate(entry.modifiedAt)}` : ''}`;
    return `<a class="files-card" href="${escapeHtml(filesHash(entry.path))}" title="${escapeHtml(entry.path || entry.name)}">
      <div class="files-card-media"><span class="files-card-tag">${label}</span>${media}</div>
      <div class="files-card-body"><div class="files-card-name">${escapeHtml(entry.name)}</div><div class="files-card-sub">${escapeHtml(sub)}</div></div>
    </a>`;
  }

  function renderWorkspaceDirectory(node, path) {
    renderWorkspaceBreadcrumb(path);
    const children = node.children || [];
    const dirCount = children.filter((child) => child.type === 'directory').length;
    const fileCount = children.length - dirCount;
    const heading = path ? node.name : '项目文件';
    const description = path ? `当前目录：${path}` : '项目根目录下的文件夹、效果图、设计文档与 Markdown 笔记。';
    const meta = [`共 ${children.length} 项`];
    if (dirCount) meta.push(`${dirCount} 个目录`);
    if (fileCount) meta.push(`${fileCount} 个文件`);
    const grid = children.length
      ? `<div class="files-grid">${children.map(workspaceCard).join('')}</div>`
      : '<div class="files-empty">这个目录还没有文件。</div>';
    els['files-content'].innerHTML = `<div class="files-content-inner">
      <div class="files-heading"><div><p class="section-kicker">PROJECT FILES</p><h1>${escapeHtml(heading)}</h1><p>${escapeHtml(description)}</p><div class="files-meta">${meta.map((item) => `<span>${escapeHtml(item)}</span>`).join('')}</div></div></div>
      ${grid}
    </div>`;
    document.title = path ? `${heading} · 项目文件 · 栖居 3D` : '项目文件 · 栖居 3D';
  }

  function renderMarkdownDocument(file, marked, path) {
    const name = file.name || path.split('/').pop() || '文档';
    state.workspace.baseDir = path.includes('/') ? path.slice(0, path.lastIndexOf('/')) : '';
    let body = '';
    try { body = marked.parse(String(file.content || '')); } catch (_) { throw new Error('Markdown 解析失败'); }
    renderWorkspaceBreadcrumb(path);
    const notice = file.truncated ? '<div class="file-doc-notice">文档较大，仅展示前 2 MB 内容。</div>' : '';
    els['files-content'].innerHTML = `<div class="files-content-inner">
      <div class="file-doc">
        <div class="file-doc-head">
          <div><p class="section-kicker">MARKDOWN</p><h1>${escapeHtml(name)}</h1>${workspaceFileMeta(file, path)}</div>
          <div class="file-doc-actions"><a class="button primary" href="${escapeHtml(workspaceRawUrl(path, true))}">下载原文件</a></div>
        </div>
        ${notice}
        <div class="markdown-scroll"><article class="markdown-body">${body}</article></div>
      </div>
    </div>`;
    document.title = `${name} · 项目文件 · 栖居 3D`;
  }

  function renderWorkspaceFile(entry) {
    const path = entry.path;
    const name = entry.name || path.split('/').pop() || '文件';
    let content = '';
    let actions = '';
    if (entry.kind === 'image') {
      content = `<div class="file-image-stage"><img src="${escapeHtml(workspaceRawUrl(path))}" alt="${escapeHtml(name)}"></div>`;
      actions = `<a class="button ghost" href="${escapeHtml(workspaceRawUrl(path))}" target="_blank" rel="noopener">新窗口查看</a><a class="button primary" href="${escapeHtml(workspaceRawUrl(path, true))}">下载原图</a>`;
    } else {
      const note = entry.kind === 'sh3d'
        ? '这是一个 Sweet Home 3D 项目文件，可下载后在桌面端或项目中继续编辑。'
        : '这个文件类型暂不支持在线预览，可以下载后使用本地应用打开。';
      content = `<div class="file-other-card"><p>${note}</p><a class="button primary" href="${escapeHtml(workspaceRawUrl(path, true))}">下载文件</a></div>`;
    }
    renderWorkspaceBreadcrumb(path);
    els['files-content'].innerHTML = `<div class="files-content-inner">
      <div class="files-heading"><div><p class="section-kicker">${entry.kind === 'image' ? 'IMAGE' : 'FILE'}</p><h1>${escapeHtml(name)}</h1>${workspaceFileMeta(entry, path)}</div>${actions ? `<div class="file-doc-actions">${actions}</div>` : ''}</div>
      ${content}
    </div>`;
    document.title = `${name} · 项目文件 · 栖居 3D`;
  }

  function setNavActive(name) {
    for (const [id, key] of [['nav-library', 'library'], ['nav-files', 'files']]) {
      const link = els[id];
      if (!link) continue;
      const active = key === name;
      link.classList.toggle('is-active', active);
      if (active) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    }
  }

  function showFilesView() {
    ++state.viewerToken;
    disposeViewerComponent();
    state.currentViewId = null;
    if (els['viewer-stage'] && document.fullscreenElement === els['viewer-stage']) {
      document.exitFullscreen().catch(() => {});
    }
    if (els['library-view']) els['library-view'].hidden = true;
    if (els['viewer-view']) els['viewer-view'].hidden = true;
    if (els['files-view']) els['files-view'].hidden = false;
    document.body.dataset.route = 'files';
    setNavActive('files');
  }

  async function handleWorkspaceRoute(path) {
    const token = ++state.routeToken;
    showFilesView();
    renderWorkspaceBreadcrumb(path);
    document.title = '项目文件 · 栖居 3D';
    renderWorkspaceLoading('读取项目目录…');
    try {
      const tree = await loadWorkspaceTree();
      if (token !== state.routeToken) return;
      renderWorkspaceTree(tree, path);
      const node = findWorkspaceNode(tree, path);
      if (!node) throw new Error('文件或目录不存在');
      if (node.type === 'directory') {
        renderWorkspaceDirectory(node, path);
        return;
      }
      if (node.kind === 'markdown') {
        renderWorkspaceLoading('读取 Markdown 文档…');
        const data = await apiFetch(`/api/workspace/file?path=${encodeURIComponent(path)}`);
        if (token !== state.routeToken) return;
        if (!data || !data.file) throw new Error('文件内容为空或读取失败');
        const marked = await loadMarked();
        if (token !== state.routeToken) return;
        renderMarkdownDocument(data.file, marked, path);
        return;
      }
      renderWorkspaceFile(node);
    } catch (error) {
      if (token !== state.routeToken) return;
      renderWorkspaceError(errorMessage(error, '无法读取项目文件'));
      document.title = '项目文件 · 栖居 3D';
    }
  }

  async function refreshWorkspaceTree() {
    const button = els['files-refresh'];
    if (button) button.disabled = true;
    try {
      await loadWorkspaceTree(true);
      const route = parseRoute();
      if (route.name === 'files') {
        await handleWorkspaceRoute(route.path);
      } else {
        showToast('项目文件目录已刷新');
      }
    } catch (error) {
      showToast(errorMessage(error, '刷新项目文件失败'), 'error');
    } finally {
      if (button) button.disabled = false;
    }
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
    if (raw === 'files' || raw.startsWith('files?') || raw.startsWith('files/')) {
      let path = '';
      if (raw.startsWith('files?')) {
        try { path = new URLSearchParams(raw.slice(raw.indexOf('?') + 1)).get('path') || ''; } catch (_) { path = ''; }
      } else if (raw.startsWith('files/')) {
        try { path = decodeURIComponent(raw.slice(6)); } catch (_) { path = ''; }
      }
      path = path.replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
      return { name: 'files', path };
    }
    if (raw.startsWith('view/')) {
      let id = raw.slice(5);
      id = id.replace(/\/+$/, '');
      try { id = decodeURIComponent(id); } catch (_) { return { name: 'library' }; }
      if (/^[A-Za-z0-9_-]{6,32}$/.test(id)) return { name: 'view', id };
    }
    return { name: 'library' };
  }

  async function resolveProject(id) {
    const local = state.projects.find((project) => project.id === id);
    if (local) return local;
    const data = await apiFetch(`/api/projects/${encodeURIComponent(id)}`);
    if (!data || !data.project) throw new Error('空间不存在或已被删除');
    return data.project;
  }

  function updateViewerMeta(project) {
    if (els['viewer-project-name']) els['viewer-project-name'].textContent = project.name || '未命名户型';
    const stats = project.stats || {};
    const parts = [];
    if (Number.isFinite(Number(stats.rooms))) parts.push(`${stats.rooms} 个房间`);
    if (Number.isFinite(Number(stats.furniture))) parts.push(`${stats.furniture} 件家具`);
    if (Number.isFinite(Number(stats.levels)) && Number(stats.levels) > 1) parts.push(`${stats.levels} 层`);
    else parts.push(formatBytes(project.size));
    if (els['viewer-project-meta']) els['viewer-project-meta'].textContent = parts.join(' · ');
    if (els['viewer-download']) els['viewer-download'].href = `/api/projects/${encodeURIComponent(project.id)}/download`;
    document.title = `${project.name || '未命名户型'} · 栖居 3D`;
  }

  function showLibraryView() {
    ++state.routeToken;
    ++state.viewerToken;
    disposeViewerComponent();
    state.currentViewId = null;
    if (els['viewer-stage'] && document.fullscreenElement === els['viewer-stage']) {
      document.exitFullscreen().catch(() => {});
    }
    if (els['library-view']) els['library-view'].hidden = false;
    if (els['viewer-view']) els['viewer-view'].hidden = true;
    if (els['files-view']) els['files-view'].hidden = true;
    document.body.dataset.route = 'library';
    setNavActive('library');
    document.title = BASE_TITLE;
  }

  async function handleRoute() {
    const route = parseRoute();
    if (route.name === 'files') {
      handleWorkspaceRoute(route.path);
      return;
    }
    if (route.name !== 'view') {
      const hash = location.hash;
      if ((!hash || hash === '#') && state.defaultProjectId) {
        location.replace(`#view/${encodeURIComponent(state.defaultProjectId)}`);
        return;
      }
      showLibraryView();
      return;
    }

    const token = ++state.routeToken;
    disposeViewerComponent();
    ++state.viewerToken;
    state.currentViewId = route.id;

    if (els['library-view']) els['library-view'].hidden = true;
    if (els['files-view']) els['files-view'].hidden = true;
    if (els['viewer-view']) els['viewer-view'].hidden = false;
    document.body.dataset.route = 'viewer';
    setNavActive('library');
    if (els['viewer-project-name']) els['viewer-project-name'].textContent = '正在打开…';
    if (els['viewer-project-meta']) els['viewer-project-meta'].textContent = '';
    if (els['viewer-download']) els['viewer-download'].href = `/api/projects/${encodeURIComponent(route.id)}/download`;
    showViewerLoading();

    let project;
    try {
      project = await resolveProject(route.id);
    } catch (error) {
      if (token !== state.routeToken) return;
      showToast(errorMessage(error, '空间不存在或已被删除'), 'error');
      state.currentViewId = null;
      location.hash = '#/';
      return;
    }
    if (token !== state.routeToken) return;
    updateViewerMeta(project);
    startViewer(project);
  }

  /* ---------- Event bindings ---------- */

  function bindEvents() {
    els['confirm-delete'].addEventListener('click', confirmDelete);
    els['delete-dialog'].addEventListener('close', () => { state.pendingDelete = null; });
    els['delete-dialog'].addEventListener('cancel', () => { state.pendingDelete = null; });

    els['viewer-back'].addEventListener('click', () => { location.hash = '#/'; });
    els['viewer-error-back'].addEventListener('click', () => { location.hash = '#/'; });
    els['viewer-retry'].addEventListener('click', async () => {
      if (!state.currentViewId) return;
      try {
        const project = await resolveProject(state.currentViewId);
        if (state.currentViewId && parseRoute().id === project.id) startViewer(project);
      } catch (error) {
        showViewerError(error);
      }
    });

    if (els['files-refresh']) els['files-refresh'].addEventListener('click', refreshWorkspaceTree);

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
