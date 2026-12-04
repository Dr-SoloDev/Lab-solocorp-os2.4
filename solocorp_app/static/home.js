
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
      if (window.matchMedia('(max-width: 720px)').matches) {
        document.getElementById('app')?.classList.remove('sb-open');
      }
    });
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
