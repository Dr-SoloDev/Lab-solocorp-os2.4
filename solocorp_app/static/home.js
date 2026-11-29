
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

  const panelBtn = document.getElementById('panelBtn');
  panelBtn.addEventListener('click', () => {
    app.classList.toggle('rp-closed');
    const open = !app.classList.contains('rp-closed');
    panelBtn.setAttribute('aria-expanded', String(open));
  });
  document.getElementById('rpClose').addEventListener('click', () => {
    app.classList.add('rp-closed');
    panelBtn.setAttribute('aria-expanded', 'false');
  });

  document.querySelectorAll('.rp-tab').forEach((tab) => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('.rp-tab').forEach(t => {
        t.classList.remove('active');
        t.setAttribute('aria-selected', 'false');
      });
      tab.classList.add('active');
      tab.setAttribute('aria-selected', 'true');
      const view = tab.dataset.tab;
      document.querySelectorAll('.rp-view').forEach(v => v.classList.toggle('active', v.dataset.view === view));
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
  const savedTheme = localStorage.getItem('axis.home.theme');
  if (savedTheme === 'light' || savedTheme === 'dark') {
    document.documentElement.setAttribute('data-theme', savedTheme);
    themeLabel.textContent = savedTheme === 'light' ? 'โหมดมืด' : 'โหมดสว่าง';
    themeIcon.querySelector('use').setAttribute('href', savedTheme === 'light' ? '#i-moon' : '#i-sun');
  }
  themeBtn.addEventListener('click', () => {
    const html = document.documentElement;
    const toLight = html.getAttribute('data-theme') === 'dark';
    html.setAttribute('data-theme', toLight ? 'light' : 'dark');
    themeLabel.textContent = toLight ? 'โหมดมืด' : 'โหมดสว่าง';
    themeIcon.querySelector('use').setAttribute('href', toLight ? '#i-moon' : '#i-sun');
    localStorage.setItem('axis.home.theme', toLight ? 'light' : 'dark');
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
