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
  const COVER_PALETTES = [
    { bg1: '#dde7d8', bg2: '#bfd0ba', floor: '#f5efe0', wall: '#3f5746', accent: '#b66345', soft: '#cbd9c2' },
    { bg1: '#e9e2d2', bg2: '#d2c5ad', floor: '#faf4e8', wall: '#4a5042', accent: '#a4573c', soft: '#d9cfba' },
    { bg1: '#dce5e5', bg2: '#bccdce', floor: '#f1f0e8', wall: '#3e5457', accent: '#b06a47', soft: '#c8d8d7' },
    { bg1: '#e8e0d8', bg2: '#d1c4b6', floor: '#f7f0e5', wall: '#4c4a41', accent: '#9a6b46', soft: '#d9cec0' },
    { bg1: '#e2e6d4', bg2: '#c7cfb2', floor: '#f6f1e4', wall: '#485139', accent: '#bd6846', soft: '#d0d8be' },
  ];

  const state = {
    projects: [],
    maxUploadMb: 200,
    uploading: false,
    pendingDelete: null,
    currentViewId: null,
    routeToken: 0,
    viewerToken: 0,
    viewer: { id: null, component: null, finishTimer: null },
    scriptsPromise: null,
  };

  const els = {};

  function $(id) {
    return document.getElementById(id);
  }

  function init() {
    [
      'library-view', 'viewer-view', 'dropzone', 'file-input', 'choose-button',
      'upload-progress', 'upload-file-name', 'upload-percent', 'upload-bar',
      'max-upload-label', 'empty-state', 'project-grid', 'project-count',
      'viewer-back', 'viewer-project-name', 'viewer-project-meta', 'viewer-download',
      'viewer-fullscreen', 'viewer-stage', 'viewer-canvas', 'viewer-loading',
      'viewer-loading-text', 'viewer-loading-bar', 'viewer-error', 'viewer-error-text',
      'viewer-retry', 'viewer-error-back', 'toast-region', 'delete-dialog',
      'delete-project-name', 'confirm-delete',
    ].forEach((id) => { els[id] = $(id); });

    bindEvents();
    loadConfig();
    loadProjects();
    window.addEventListener('hashchange', handleRoute);
    handleRoute();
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
      if (data && Number.isFinite(Number(data.maxUploadMb)) && Number(data.maxUploadMb) > 0) {
        state.maxUploadMb = Number(data.maxUploadMb);
        if (els['max-upload-label']) els['max-upload-label'].textContent = `${state.maxUploadMb} MB`;
      }
    } catch (_) {
      /* keep default label; uploads are still validated by the server */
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

  /* ---------- Upload ---------- */

  function updateUploadProgress(percent, fileName) {
    const clamped = Math.max(0, Math.min(100, Math.round(percent)));
    if (fileName !== undefined && els['upload-file-name']) {
      els['upload-file-name'].textContent = fileName;
    }
    if (els['upload-percent']) els['upload-percent'].textContent = `${clamped}%`;
    if (els['upload-bar']) els['upload-bar'].style.width = `${clamped}%`;
  }

  function setUploading(active, fileName) {
    state.uploading = active;
    if (!els.dropzone || !els['upload-progress']) return;
    els.dropzone.classList.toggle('busy', active);
    els.dropzone.setAttribute('aria-disabled', active ? 'true' : 'false');
    els['upload-progress'].hidden = !active;
    if (active) {
      updateUploadProgress(0, fileName || '正在上传…');
    } else {
      els['file-input'].value = '';
      updateUploadProgress(0, '正在上传…');
    }
  }

  function handleFiles(fileList) {
    if (state.uploading) return;
    const files = Array.from(fileList || []);
    if (!files.length) return;
    if (files.length > 1) showToast('一次上传一个文件，已选择第一个', 'error');
    uploadFile(files[0]);
  }

  function uploadFile(file) {
    if (!file) return;
    if (!/\.sh3d$/i.test(file.name)) {
      showToast('请选择 Sweet Home 3D 的 .sh3d 文件', 'error');
      els['file-input'].value = '';
      return;
    }
    const maxBytes = state.maxUploadMb * 1024 * 1024;
    if (Number.isFinite(maxBytes) && file.size > maxBytes) {
      showToast(`文件过大，最大支持 ${state.maxUploadMb} MB`, 'error');
      els['file-input'].value = '';
      return;
    }

    setUploading(true, file.name);
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/projects', true);
    xhr.setRequestHeader('Content-Type', 'application/octet-stream');
    xhr.setRequestHeader('X-File-Name', encodeURIComponent(file.name));

    xhr.upload.addEventListener('progress', (event) => {
      if (!event.lengthComputable) return;
      const percent = Math.min(99, (event.loaded / event.total) * 100);
      updateUploadProgress(percent);
    });

    xhr.addEventListener('load', () => {
      let payload = null;
      try { payload = xhr.responseText ? JSON.parse(xhr.responseText) : null; } catch (_) { payload = null; }
      if (xhr.status >= 200 && xhr.status < 300 && payload && payload.project && payload.project.id) {
        updateUploadProgress(100);
        const project = payload.project;
        state.projects = [project, ...state.projects.filter((item) => item.id !== project.id)];
        renderProjects();
        window.setTimeout(() => setUploading(false), 180);
        showToast(`「${project.name || '户型'}」已上传`);
        location.hash = `#view/${encodeURIComponent(project.id)}`;
      } else {
        let message = payload && payload.error ? payload.error : `上传失败（HTTP ${xhr.status}）`;
        if (xhr.status === 401) message = '需要登录后才能上传，请刷新页面并重新认证';
        showToast(message, 'error');
        setUploading(false);
      }
    });
    xhr.addEventListener('error', () => {
      showToast('网络错误，上传失败', 'error');
      setUploading(false);
    });
    xhr.addEventListener('abort', () => setUploading(false));
    xhr.send(file);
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
    } catch (error) {
      if (token !== state.viewerToken) return;
      showViewerError(error);
    }
  }

  /* ---------- Routing ---------- */

  function parseRoute() {
    const raw = location.hash.replace(/^#\/?/, '');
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
    document.body.dataset.route = 'library';
    document.title = BASE_TITLE;
  }

  async function handleRoute() {
    const route = parseRoute();
    if (route.name !== 'view') {
      showLibraryView();
      return;
    }

    const token = ++state.routeToken;
    disposeViewerComponent();
    ++state.viewerToken;
    state.currentViewId = route.id;

    if (els['library-view']) els['library-view'].hidden = true;
    if (els['viewer-view']) els['viewer-view'].hidden = false;
    document.body.dataset.route = 'viewer';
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
    const dropzone = els.dropzone;
    const input = els['file-input'];
    const choose = els['choose-button'];

    choose.addEventListener('click', (event) => {
      event.stopPropagation();
      if (!state.uploading) input.click();
    });

    input.addEventListener('change', () => {
      if (input.files && input.files.length) handleFiles(input.files);
    });

    dropzone.addEventListener('click', (event) => {
      if (state.uploading) return;
      if (event.target.closest('button, a, input')) return;
      input.click();
    });

    dropzone.addEventListener('keydown', (event) => {
      if (event.target !== dropzone) return;
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        if (!state.uploading) input.click();
      }
    });

    let dragDepth = 0;
    dropzone.addEventListener('dragenter', (event) => {
      if (state.uploading) return;
      event.preventDefault();
      dragDepth += 1;
      dropzone.classList.add('dragging');
    });
    dropzone.addEventListener('dragover', (event) => {
      if (state.uploading) return;
      event.preventDefault();
      if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy';
    });
    dropzone.addEventListener('dragleave', (event) => {
      event.preventDefault();
      dragDepth = Math.max(0, dragDepth - 1);
      if (dragDepth === 0) dropzone.classList.remove('dragging');
    });
    dropzone.addEventListener('drop', (event) => {
      event.preventDefault();
      dragDepth = 0;
      dropzone.classList.remove('dragging');
      if (state.uploading) return;
      if (event.dataTransfer && event.dataTransfer.files) handleFiles(event.dataTransfer.files);
    });
    window.addEventListener('dragover', (event) => {
      if (event.dataTransfer && Array.from(event.dataTransfer.types || []).includes('Files')) {
        event.preventDefault();
      }
    });
    window.addEventListener('drop', (event) => {
      if (event.defaultPrevented) return;
      if (event.dataTransfer && Array.from(event.dataTransfer.types || []).includes('Files')) {
        event.preventDefault();
      }
    });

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
