
  const app = document.getElementById('app');

  const isMobile = () => window.matchMedia('(max-width: 720px)').matches;

  document.getElementById('collapseBtn').addEventListener('click', () => {
    if (isMobile()) {
      app.classList.remove('sb-open');
    } else {
      app.classList.toggle('sb-collapsed');
    }
  });
  const sidebarBackdrop = document.getElementById('sbBackdrop');
  sidebarBackdrop?.addEventListener('click', () => app.classList.remove('sb-open'));

  document.getElementById('mobileSidebar').addEventListener('click', () => {
    if (isMobile()) {
      const open = app.classList.toggle('sb-open');
      if (open) app.classList.remove('sb-collapsed');
    } else {
      app.classList.toggle('sb-collapsed');
    }
  });

  const panelButtons = [
    document.getElementById('panelBtn'),
    document.getElementById('panelBtnMobile'),
  ].filter(Boolean);
  const setPanelExpanded = (open) => {
    panelButtons.forEach((btn) => btn.setAttribute('aria-expanded', String(open)));
  };
  panelButtons.forEach((btn) => {
    btn.addEventListener('click', () => {
      app.classList.toggle('rp-closed');
      setPanelExpanded(!app.classList.contains('rp-closed'));
    });
  });

  // M1 (AXIS-HOME-DESIGN-v1 §1): mobile is a single column — the right panel
  // starts closed (the header toggle still opens it as an overlay).
  const mobileMq = window.matchMedia('(max-width: 720px)');
  const closePanelOnMobile = (matches) => {
    if (!matches) return;
    app.classList.add('rp-closed');
    setPanelExpanded(false);
  };
  closePanelOnMobile(mobileMq.matches);
  mobileMq.addEventListener?.('change', (e) => closePanelOnMobile(e.matches));
  document.getElementById('rpClose').addEventListener('click', () => {
    app.classList.add('rp-closed');
    setPanelExpanded(false);
  });

  const tabs = [...document.querySelectorAll('.rp-tab')];
  function activateTab(tab) {
    tabs.forEach((t) => {
      const on = t === tab;
      t.classList.toggle('active', on);
      t.setAttribute('aria-selected', String(on));
      t.tabIndex = on ? 0 : -1;
    });
    document.querySelectorAll('.rp-view').forEach(v => v.classList.toggle('active', v.dataset.view === tab.dataset.tab));
    if (tab.dataset.tab === 'terminal') loadTerminal();
  }
  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => activateTab(tab));
    tab.addEventListener('keydown', (e) => {
      if (!['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(e.key)) return;
      e.preventDefault();
      let next;
      if (e.key === 'Home') next = tabs[0];
      else if (e.key === 'End') next = tabs[tabs.length - 1];
      else next = tabs[(index + (e.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length];
      next.focus();
      activateTab(next);
    });
  });

  document.querySelectorAll('.nav-item').forEach((item) => {
    item.addEventListener('click', () => {
      document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
      item.classList.add('active');
      if (isMobile()) app.classList.remove('sb-open');
    });
  });

  const themeBtn = document.getElementById('themeBtn');
  const themeLabel = document.getElementById('themeLabel');
  const themeIcon = document.getElementById('themeIcon');
  // P1a: one storage key (axis-theme) shared by every page; theme.js already
  // applied the stored value before paint, so read the live attribute here.
  const applyThemeUi = () => {
    const dark = document.documentElement.getAttribute('data-theme') === 'dark';
    themeLabel.textContent = dark ? 'โหมดสว่าง' : 'โหมดมืด';
    themeIcon.querySelector('use').setAttribute('href', dark ? '#i-sun' : '#i-moon');
  };
  applyThemeUi();
  themeBtn.addEventListener('click', () => {
    const html = document.documentElement;
    const toLight = html.getAttribute('data-theme') === 'dark';
    html.setAttribute('data-theme', toLight ? 'light' : 'dark');
    try {
      localStorage.setItem('axis-theme', toLight ? 'light' : 'dark');
    } catch (error) {
      /* storage disabled: the choice still applies for this page */
    }
    applyThemeUi();
  });

  // Home composer: submit the brief to the existing CEO chat route.
  const composer = document.getElementById('homeComposer');
  const brief = document.getElementById('brief');
  brief?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      composer?.requestSubmit();
    }
  });
  document.querySelectorAll('.suggestion').forEach((btn) => {
    btn.addEventListener('click', () => {
      if (!brief) return;
      brief.value = btn.dataset.fill || btn.textContent.trim();
      brief.focus();
    });
  });

  // Client-side filter for the real task history.
  const historySearch = document.getElementById('historySearch');
  historySearch?.addEventListener('input', () => {
    const q = historySearch.value.trim().toLowerCase();
    document.querySelectorAll('.history-item').forEach((item) => {
      item.hidden = Boolean(q) && !item.textContent.toLowerCase().includes(q);
    });
  });


  // ---------- resizable panes (drag like OpenCode) ----------
  const leftHandle = document.getElementById('resizeSidebar');
  const rightHandle = document.getElementById('resizePanel');
  const clamp = (v, min, max) => Math.min(max, Math.max(min, v));
  const savedSidebar = Number(localStorage.getItem('axis.home.sidebarW') || 0);
  const savedPanel = Number(localStorage.getItem('axis.home.panelW') || 0);
  if (savedSidebar) app.style.setProperty('--sidebar-expanded-w', savedSidebar + 'px');
  if (savedPanel) app.style.setProperty('--panel-expanded-w', savedPanel + 'px');

  function startResize(kind, ev) {
    if (ev.button !== undefined && ev.button !== 0) return;
    ev.preventDefault();
    const pane = kind === 'sidebar' ? document.querySelector('.sidebar') : document.querySelector('.rightpanel');
    let startW = pane.getBoundingClientRect().width;
    if (kind === 'sidebar' && app.classList.contains('sb-collapsed')) {
      app.classList.remove('sb-collapsed');
      app.style.setProperty('--sidebar-expanded-w', '72px');
      startW = 72;
    }
    const startX = ev.clientX;
    app.classList.add('resizing');
    document.body.style.cursor = 'col-resize';

    const move = (e) => {
      const dx = e.clientX - startX;
      if (kind === 'sidebar') {
        const w = clamp(startW + dx, 220, 420);
        app.style.setProperty('--sidebar-expanded-w', w + 'px');
        localStorage.setItem('axis.home.sidebarW', String(w));
      } else {
        const w = clamp(startW - dx, 300, 640);
        app.style.setProperty('--panel-expanded-w', w + 'px');
        localStorage.setItem('axis.home.panelW', String(w));
      }
    };
    const stop = () => {
      app.classList.remove('resizing');
      document.body.style.cursor = '';
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', stop);
      window.removeEventListener('pointercancel', stop);
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', stop, { once: true });
    window.addEventListener('pointercancel', stop, { once: true });
  }

  leftHandle?.addEventListener('pointerdown', (e) => startResize('sidebar', e));
  rightHandle?.addEventListener('pointerdown', (e) => startResize('panel', e));

  function nudge(kind, delta) {
    const current = kind === 'sidebar'
      ? document.querySelector('.sidebar').getBoundingClientRect().width
      : document.querySelector('.rightpanel').getBoundingClientRect().width;
    if (kind === 'sidebar') {
      const w = clamp(current + delta, 220, 420);
      app.classList.remove('sb-collapsed');
      app.style.setProperty('--sidebar-expanded-w', w + 'px');
      localStorage.setItem('axis.home.sidebarW', String(w));
    } else {
      const w = clamp(current - delta, 300, 640);
      app.style.setProperty('--panel-expanded-w', w + 'px');
      localStorage.setItem('axis.home.panelW', String(w));
    }
  }
  leftHandle?.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowLeft') { e.preventDefault(); nudge('sidebar', -10); }
    if (e.key === 'ArrowRight') { e.preventDefault(); nudge('sidebar', 10); }
  });
  rightHandle?.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowLeft') { e.preventDefault(); nudge('panel', 10); }
    if (e.key === 'ArrowRight') { e.preventDefault(); nudge('panel', -10); }
  });

  leftHandle?.addEventListener('dblclick', () => {
    app.classList.remove('sb-collapsed');
    app.style.setProperty('--sidebar-expanded-w', '280px');
    localStorage.removeItem('axis.home.sidebarW');
  });
  rightHandle?.addEventListener('dblclick', () => {
    app.classList.remove('rp-closed');
    app.style.setProperty('--panel-expanded-w', '380px');
    localStorage.removeItem('axis.home.panelW');
    panelBtn.setAttribute('aria-expanded', 'true');
  });

  // ---------- Phase 3: read-only terminal status ----------
  async function loadTerminal() {
    const out = document.getElementById('terminalOutput');
    if (!out) return;
    try {
      const res = await fetch('/api/home/terminal', { headers: { Accept: 'application/json' } });
      if (!res.ok) throw new Error('http');
      const data = await res.json();
      out.textContent = '';
      (data.lines || []).forEach((line) => {
        const row = document.createElement('div');
        row.className = 'line-' + (line.kind || 'info');
        row.textContent = line.text || '';
        out.appendChild(row);
      });
    } catch (e) {
      out.textContent = 'โหลดสถานะไม่ได้ — ลองรีเฟรช';
    }
  }
  document.getElementById('termRefresh')?.addEventListener('click', loadTerminal);

  // ---------- Phase 3: local page launcher (no iframe until CSP review) ----------
  const browserPath = document.getElementById('browserPath');
  const browserOpen = document.getElementById('browserOpen');
  function openLocalPage() {
    if (!browserPath) return;
    const raw = browserPath.value.trim();
    try {
      const url = new URL(raw, window.location.origin);
      if (url.origin !== window.location.origin) throw new Error('external');
      const target = url.pathname + url.search + url.hash;
      window.open(target, '_blank', 'noopener');
    } catch (e) {
      browserPath.setCustomValidity('เปิดได้เฉพาะหน้าในเครื่องนี้');
      browserPath.reportValidity();
      window.setTimeout(() => browserPath.setCustomValidity(''), 1800);
    }
  }
  browserOpen?.addEventListener('click', openLocalPage);
  browserPath?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { e.preventDefault(); openLocalPage(); }
    if (e.key === 'Escape') browserPath.setCustomValidity('');
  });
  browserPath?.addEventListener('input', () => browserPath.setCustomValidity(''));

  // ---------- Phase 3: live status refresh ----------
  function setInspect(key, value, tone) {
    const row = document.querySelector('[data-inspect="' + key + '"]');
    if (!row) return;
    const dot = row.querySelector('.dot-ok, .dot-warn, .dot-bad');
    if (dot) dot.className = 'dot-' + tone;
    const target = row.querySelector('b');
    if (target) target.textContent = value;
  }

  let refreshing = false;
  async function refreshHome() {
    if (document.hidden || refreshing) return;
    refreshing = true;
    try {
      const res = await fetch('/api/home/summary', { headers: { Accept: 'application/json' } });
      if (!res.ok) return;
      const data = await res.json();
      const pill = document.getElementById('homeStatusPill');
      const label = document.getElementById('homeStatusLabel');
      if (pill) pill.className = 'status-pill status-pill--' + data.status_tone;
      if (label) label.textContent = data.status_label;

      const dot = document.getElementById('sbStatusDot');
      const mcpLabel = document.getElementById('sbStatusLabel');
      const count = document.getElementById('sbStatusCount');
      const names = document.getElementById('sbStatusNames');
      if (dot) dot.className = 'dot-' + data.status_tone;
      if (mcpLabel) mcpLabel.textContent = data.mcp_label;
      if (count) count.textContent = data.counts.connected + '/' + data.counts.total;
      if (names) names.textContent = data.connected_names.length ? data.connected_names.join(' · ') : 'ยังไม่มี MCP เชื่อมต่อ';

      setInspect('registry', data.registry_ok ? 'valid' : 'invalid', data.registry_ok ? 'ok' : 'bad');
      setInspect('modules', String(data.counts.total), 'ok');
      setInspect('connected', String(data.counts.connected), data.counts.connected ? 'ok' : 'warn');
      setInspect('errors', String(data.counts.error), data.counts.error ? 'bad' : 'ok');
      setInspect('provider', data.provider_state, data.provider_state === 'configured' ? 'ok' : 'warn');
      setInspect('tasks', String(data.task_count), 'ok');
    } catch (e) {
      // Keep the last rendered state; this is a local status widget.
    } finally {
      refreshing = false;
    }
  }
  // M2.3: composer autosize 1–5 lines (spec §2). No inline handlers.
  if (brief) {
    const lineHeight = parseFloat(getComputedStyle(brief).lineHeight) || 21;
    const maxHeight = lineHeight * 5;
    const autosizeBrief = () => {
      brief.style.height = 'auto';
      brief.style.height = Math.min(brief.scrollHeight, maxHeight) + 'px';
    };
    brief.addEventListener('input', autosizeBrief);
    autosizeBrief();
  }

  window.setInterval(refreshHome, 10000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refreshHome(); });
