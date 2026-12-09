// Site Doctor's page: start an audit and watch it crawl, the scorecard with its rings, issues grouped with their fixes, compare two audits, and the history and watched sites.
(function () {
  'use strict';
  const { h, api, toast, guard, table, empty, badge, stat, bar, subtitle, when, num, sheet } = window.kit;
  const NS = 'http://www.w3.org/2000/svg';
  const LABELS = { seo: 'SEO', accessibility: 'Accessibility', links: 'Links', security: 'Security', privacy: 'Privacy', performance: 'Performance' };
  const CATS = Object.keys(LABELS);
  const SEVS = ['critical', 'error', 'warning', 'notice'];
  const root = document.getElementById('app');
  const state = { audit: null, audits: [], meta: null, filter: { category: '', severity: '', q: '', rule: '' }, watching: null };
  let showTab = () => {};

  function s(tag, attrs, ...kids) {
    const el = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v != null) el.setAttribute(k, v);
    for (const kid of kids.flat()) if (kid != null) el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    return el;
  }
  function tone(score) { return score >= 90 ? 'var(--s-pass)' : score >= 70 ? 'var(--s-run)' : score >= 50 ? 'var(--s-error)' : 'var(--s-fail)'; }
  function ring(score, size, width, label, sub) {
    const r = (size - width) / 2, c = size / 2, circ = 2 * Math.PI * r;
    const arc = s('circle', { class: 'arc', cx: c, cy: c, r, fill: 'none', stroke: tone(score), 'stroke-width': width, 'stroke-linecap': 'round',
      'stroke-dasharray': `0 ${circ}`, transform: `rotate(-90 ${c} ${c})` });
    requestAnimationFrame(() => requestAnimationFrame(() => arc.setAttribute('stroke-dasharray', `${circ * Math.max(0, Math.min(100, score)) / 100} ${circ}`)));
    return s('svg', { class: 'sd-ring', width: size, height: size, viewBox: `0 0 ${size} ${size}`, role: 'img', 'aria-label': `${label} ${score} of 100` },
      s('circle', { cx: c, cy: c, r, fill: 'none', stroke: 'color-mix(in srgb, var(--ink) 10%, transparent)', 'stroke-width': width }), arc,
      s('text', { x: c, y: sub ? c + size * 0.07 : c + size * 0.11, 'text-anchor': 'middle', fill: 'var(--ink)', 'font-size': size * (sub ? 0.3 : 0.3), 'font-weight': 700 }, label),
      sub ? s('text', { x: c, y: c + size * 0.24, 'text-anchor': 'middle', fill: 'var(--ink-3)', 'font-size': size * 0.085, 'font-weight': 600 }, sub) : null);
  }
  function sev(name) { return h('span', { class: `sd-sev sev-${name}`, text: name }); }
  function short(url, site) { try { const u = new URL(url); return u.host.replace(/^www\./, '') === site ? (u.pathname + u.search) : url; } catch (e) { return url; } }
  function stateBadge(st) { return badge(st, st === 'done' ? 'ok' : st === 'failed' ? 'bad' : st === 'cancelled' ? 'warn' : 'info'); }

  const urlInput = h('input', { class: 'k-input', placeholder: 'https://your-site.com', type: 'url', 'aria-label': 'Site address', onkeydown: (e) => { if (e.key === 'Enter') start(); } });
  const pagesInput = h('input', { class: 'k-input', type: 'number', min: 1, max: 5000, 'aria-label': 'Pages to crawl' });
  const runBtn = h('button', { class: 'k-btn k-btn--primary', text: 'Run audit', onclick: () => start() });
  const auditBar = h('div', { class: 'k-card' },
    h('div', { class: 'sd-bar' },
      h('label', { class: 'k-field' }, h('span', { text: 'Website to audit' }), urlInput),
      h('label', { class: 'k-field' }, h('span', { text: 'Max pages' }), pagesInput),
      runBtn,
      h('button', { class: 'k-btn', text: 'Check one page', onclick: () => checkOne() })));
  const progressBox = h('div', { hidden: true });
  const view = h('div', { style: { display: 'grid', gap: '16px' } });
  root.append(auditBar, progressBox, view);

  async function start(url, pages) {
    url = (url || urlInput.value).trim();
    if (!url) { urlInput.focus(); toast('Type the address of the site first, like example.com', 'error'); return; }
    runBtn.disabled = true;
    const got = await guard(() => api('api/audits', { body: { url, max_pages: Number(pages || pagesInput.value) || null } }));
    runBtn.disabled = false;
    if (!got) return;
    toast('Audit started', 'ok');
    follow(got.audit_id, got.job_id);
  }

  async function follow(auditId, jobId) {
    if (state.watching === jobId) return;
    state.watching = jobId;
    showTab('report');
    const head = h('div', { class: 'sd-progress__head' }, h('span', { class: 'k-spin' }), h('b', { class: 'k-grow', text: 'Starting the audit…' }),
      h('button', { class: 'k-btn k-btn--danger', text: 'Cancel', onclick: () => guard(() => api('api/_kit/jobs/' + jobId + '/cancel', { method: 'POST' }), 'Stopping…') }));
    const meter = bar(0, 1), line = h('div', { class: 'k-muted k-small', text: 'Reading robots.txt and the sitemap' });
    progressBox.replaceChildren(h('div', { class: 'k-card sd-progress' }, head, meter, line));
    progressBox.hidden = false;
    try {
      const job = await kit.watchJob(jobId, (j) => {
        const done = Math.round(j.done || 0), total = Math.round(j.total || 0);
        head.children[1].textContent = j.title + (total ? ` · ${done} of ${total} pages` : done ? ` · ${done} pages` : '');
        meter.firstChild.style.width = (total ? Math.min(100, 100 * done / total) : 5) + '%';
        if (j.message) line.textContent = j.message;
      }, 800);
      if (job.state === 'failed') toast(job.text || 'The audit failed', 'error', 9000);
      else if (job.state === 'cancelled') toast('Audit stopped; the partial results are kept', 'info');
      else toast('Audit finished', 'ok');
    } catch (e) { toast(e.message, 'error'); }
    progressBox.hidden = true;
    state.watching = null;
    await loadAudits();
    await open(auditId);
  }

  async function loadAudits() {
    const got = await guard(() => api('api/audits', { query: { limit: 100 } }));
    state.audits = got ? got.audits : [];
  }

  async function open(id) {
    const got = await guard(() => api('api/audits/' + encodeURIComponent(id)));
    if (!got) return;
    state.audit = got;
    state.filter.rule = '';
    if (!urlInput.value) urlInput.value = got.url;
    subtitle(`${got.site} · ${got.state === 'done' ? 'grade ' + got.grade : got.state} · ${when(got.ended || got.started)}`);
    if ((got.state === 'running' || got.state === 'queued') && got.job) follow(got.id, got.job);
    showTab(location.hash.slice(1) || 'report');
  }

  function renderReport() {
    const a = state.audit;
    if (!a) {
      view.replaceChildren(h('div', { class: 'k-card' }, empty('Audit your first site',
        'Type its address above and press Run audit. Site Doctor crawls it politely and grades SEO, accessibility, links, security, privacy and performance, with a fix for every problem.')));
      return;
    }
    if (a.state === 'running' || a.state === 'queued') { view.replaceChildren(h('div', { class: 'k-card' }, empty('This audit is still running', 'Its scorecard appears here when it finishes.'))); return; }
    if (a.state === 'failed') { view.replaceChildren(h('div', { class: 'k-card' }, empty('This audit failed', a.message || '', h('button', { class: 'k-btn k-btn--primary', text: 'Try again', onclick: () => start(a.url, a.max_pages) })))); return; }
    const st = a.stats || {};
    const counts = a.counts || {};
    const hero = h('section', { class: 'sd-hero', style: { '--hero': tone(a.score) } },
      h('div', { class: 'sd-hero__top' },
        h('div', { class: 'k-grow' }, h('div', { class: 'sd-kicker', text: 'Site Doctor report' }), h('h2', { text: a.site }),
          h('div', { class: 'k-muted', text: `${when(a.ended || a.started)} · ${st.pages || 0} pages checked` + (a.state === 'cancelled' ? ' · stopped early (partial)' : '') })),
        h('div', { class: 'k-row' },
          h('button', { class: 'k-btn k-btn--primary', text: 'Export report', onclick: () => exportReport(a.id) }),
          h('button', { class: 'k-btn', text: 'Watch weekly', onclick: () => watch(a.url) }),
          h('button', { class: 'k-btn', text: 'Run again', onclick: () => start(a.url, a.max_pages) }))),
      h('div', { class: 'sd-hero__body' },
        h('div', { style: { display: 'grid', justifyItems: 'center', gap: '6px' } }, ring(a.score, 220, 18, a.grade, `${a.score} / 100`)),
        h('div', { class: 'sd-cats' }, CATS.map((c) => h('div', { class: 'sd-cat', title: 'Show the ' + LABELS[c] + ' issues', onclick: () => { state.filter.category = c; showTab('issues'); } },
          ring(a.scores[c] || 0, 104, 10, String(a.scores[c] || 0)), h('span', { text: LABELS[c] }))))),
      h('div', { class: 'sd-pills' }, SEVS.map((x) => h('span', { class: `sd-pill sev-${x}`, text: `${counts[x] || 0} ${x}${counts[x] === 1 || x === 'critical' ? '' : 's'}` }))));
    const top = (a.groups || []).slice(0, 6);
    const fixes = h('div', { class: 'k-card' }, h('h2', { text: 'Fix these first' }),
      top.length ? h('ul', { class: 'sd-top' }, top.map((g) => h('li', { onclick: () => { state.filter = { category: '', severity: '', q: '', rule: g.rule }; showTab('issues'); } },
        sev(g.severity), h('div', null, h('b', { text: g.title }), h('div', null, h('small', { text: g.fix }))), h('small', { text: `${g.count} page${g.count === 1 ? '' : 's'}` }))))
        : empty('Nothing to fix', 'Every check passed. Share the scorecard.'));
    const facts = h('div', { class: 'k-card' }, h('h2', { text: 'At a glance' }), h('div', { class: 'sd-facts' },
      stat(`${st.avg_ms || 0} ms`, 'average response'),
      stat(kit.bytes(st.html_bytes || 0), 'HTML crawled'),
      stat(st.cert_days == null ? '–' : `${st.cert_days} d`, 'certificate left'),
      stat(String((st.trackers || []).length), 'trackers: ' + ((st.trackers || []).join(', ') || 'none')),
      stat(String((st.third_parties || []).length), 'third-party domains'),
      stat(`${st.external_broken || 0} / ${st.external_checked || 0}`, 'external links broken'),
      stat(String(st.robots_blocked || 0), 'pages robots.txt keeps out'),
      stat(String(st.skipped || 0), 'pages over the limit')));
    view.replaceChildren(hero, fixes, facts);
  }

  async function renderIssues() {
    const a = state.audit;
    if (!a || a.state === 'failed' || a.state === 'running' || a.state === 'queued') { view.replaceChildren(h('div', { class: 'k-card' }, empty('No issues to show', 'Run or open an audit first.'))); return; }
    view.replaceChildren(h('div', { class: 'k-card' }, h('span', { class: 'k-spin' })));
    const got = await guard(() => api(`api/audits/${a.id}/issues`));
    if (!got) return;
    const f = state.filter;
    const cat = h('select', { class: 'k-select', 'aria-label': 'Category', onchange: (e) => { f.category = e.target.value; draw(); } },
      h('option', { value: '', text: 'All categories' }), CATS.map((c) => h('option', { value: c, text: LABELS[c], selected: f.category === c })));
    const sv = h('select', { class: 'k-select', 'aria-label': 'Severity', onchange: (e) => { f.severity = e.target.value; draw(); } },
      h('option', { value: '', text: 'All severities' }), SEVS.map((x) => h('option', { value: x, text: x, selected: f.severity === x })));
    const q = h('input', { class: 'k-input k-grow', placeholder: 'Search issues or pages', value: f.q, oninput: (e) => { f.q = e.target.value; draw(); } });
    const ruleTag = h('span');
    const list = h('div', { style: { display: 'grid', gap: '14px' } });
    view.replaceChildren(h('div', { class: 'k-card' }, h('div', { class: 'sd-filters' }, cat, sv, q, ruleTag)), list);
    function draw() {
      ruleTag.replaceChildren(f.rule ? h('button', { class: 'k-btn k-btn--ghost', text: `${f.rule} ✕`, onclick: () => { f.rule = ''; draw(); } }) : '');
      const needle = f.q.toLowerCase();
      const groups = got.groups.filter((g) => (!f.category || g.category === f.category) && (!f.severity || g.severity === f.severity) && (!f.rule || g.rule === f.rule)
        && (!needle || (g.title + ' ' + g.rule + ' ' + g.fix).toLowerCase().includes(needle) || g.pages.some((p) => (p.url + ' ' + p.detail).toLowerCase().includes(needle))));
      if (!groups.length) { list.replaceChildren(h('div', { class: 'k-card' }, empty(got.groups.length ? 'No issues match' : 'No issues at all', got.groups.length ? 'Clear a filter.' : 'This site passed every check.'))); return; }
      list.replaceChildren(...CATS.map((c) => {
        const mine = groups.filter((g) => g.category === c);
        if (!mine.length) return null;
        return h('section', { class: 'sd-catblock' },
          h('h3', null, ring(a.scores[c] || 0, 34, 4, ''), LABELS[c], h('span', { class: 'k-muted', text: `${a.scores[c]} / 100 · ${mine.length} kinds of issue` })),
          mine.map((g) => h('details', { class: 'sd-group', open: !!f.rule || g.severity === 'critical' },
            h('summary', null, sev(g.severity), h('b', { text: g.title }), h('span', { class: 'k-muted k-small', text: `${g.count} page${g.count === 1 ? '' : 's'}` })),
            h('div', { class: 'sd-group__body' },
              h('div', { class: 'sd-fix' }, h('b', { text: 'How to fix' }), g.fix),
              table(g.pages.slice(0, 100), [
                { label: 'Page', render: (p) => h('span', { class: 'sd-url', text: short(p.url, a.site) }) },
                { label: 'What we found', key: 'detail' }], { height: '320px' }),
              g.pages.length > 100 ? h('div', { class: 'k-muted k-small', text: `and ${g.pages.length - 100} more pages: export the CSV for all of them` }) : null,
              h('div', { class: 'k-muted k-small mono', text: g.rule })))));
      }));
    }
    draw();
  }

  async function renderCompare() {
    const a = state.audit;
    const done = state.audits.filter((x) => x.state === 'done' && (!a || x.site === a.site));
    if (done.length < 2) {
      view.replaceChildren(h('div', { class: 'k-card' }, empty('Nothing to compare yet', 'Run the same site again after a fix: then see what got better or worse.',
        a ? h('button', { class: 'k-btn k-btn--primary', text: 'Run ' + a.site + ' again', onclick: () => start(a.url, a.max_pages) }) : null)));
      return;
    }
    const label = (x) => `${when(x.started)} · ${x.grade} (${x.score}) · ${x.id}`;
    const newer = h('select', { class: 'k-select' }, done.map((x, i) => h('option', { value: x.id, text: label(x), selected: i === 0 })));
    const older = h('select', { class: 'k-select' }, done.map((x, i) => h('option', { value: x.id, text: label(x), selected: i === 1 })));
    const out = h('div', { style: { display: 'grid', gap: '12px' } });
    const go = async () => {
      const got = await guard(() => api('api/compare', { query: { old: older.value, new: newer.value } }));
      if (!got) return;
      const sign = (n) => h('span', { class: n > 0 ? 'sd-up' : n < 0 ? 'sd-down' : 'sd-same', text: n > 0 ? `▲ +${n}` : n < 0 ? `▼ ${n}` : '–' });
      const rows = (list, empt) => list.length ? h('div', { class: 'sd-mini' }, list.map((r) => h('div', null, sev(r.severity), h('span', { class: 'k-grow', text: r.title }), h('span', { class: 'k-muted', text: `${r.pages} page${r.pages === 1 ? '' : 's'}` })))) : h('div', { class: 'k-muted', text: empt });
      out.replaceChildren(
        h('div', { class: 'k-card' }, h('div', { class: 'sd-delta' },
          ring(got.old.score, 84, 8, got.old.grade), h('span', { class: 'k-muted', text: '→' }), ring(got.new.score, 84, 8, got.new.grade),
          h('div', null, h('b', null, sign(got.delta)), h('div', { class: 'k-muted', text: `${got.fixed_count} fixed · ${got.new_count} new · ${got.still} still open` })))),
        h('div', { class: 'k-card' }, h('h2', { text: 'By category' }), table(got.categories, [
          { label: 'Category', key: 'label' }, { label: 'Before', key: 'old', num: true }, { label: 'After', key: 'new', num: true },
          { label: 'Change', render: (c) => sign(c.delta), num: true }])),
        h('div', { class: 'sd-two' },
          h('div', { class: 'k-card' }, h('h2', { text: 'Better: fixed' }), rows(got.fixed, 'Nothing was fixed.')),
          h('div', { class: 'k-card' }, h('h2', { text: 'Worse: new issues' }), rows(got.new_issues, 'No new issues.'))));
    };
    newer.onchange = go; older.onchange = go;
    view.replaceChildren(h('div', { class: 'k-card' }, h('div', { class: 'sd-filters' }, h('span', { text: 'Before' }), older, h('span', { text: 'After' }), newer)), out);
    go();
  }

  async function renderHistory() {
    await loadAudits();
    const w = await guard(() => api('api/watches'));
    const watchInput = h('input', { class: 'k-input k-grow', placeholder: 'https://your-site.com', value: state.audit ? state.audit.url : '' });
    view.replaceChildren(
      h('div', { class: 'k-card' }, h('h2', { text: 'Audits' }), table(state.audits, [
        { label: 'Site', render: (x) => h('b', { text: x.site }) },
        { label: 'Grade', render: (x) => x.grade ? h('span', { style: { color: tone(x.score), fontWeight: 700 }, text: `${x.grade} (${x.score})` }) : '' },
        { label: 'Pages', key: 'pages', num: true },
        { label: 'State', render: (x) => stateBadge(x.state) },
        { label: 'By', render: (x) => x.source === 'watch' ? 'watch' : 'you' },
        { label: 'When', render: (x) => when(x.started) }], { onclick: (x) => { open(x.id).then(() => showTab('report')); }, empty: 'No audits yet.', height: '50vh' })),
      h('div', { class: 'k-card' }, h('h2', { text: 'Watched sites' }),
        h('p', { class: 'k-muted', text: 'Watched sites are audited again on a schedule. Automations can start on audit_done, score_dropped and cert_expiring.' }),
        h('div', { class: 'k-row', style: { marginBottom: '10px' } }, watchInput, h('button', { class: 'k-btn k-btn--primary', text: 'Watch weekly', onclick: () => watch(watchInput.value).then(renderHistory) })),
        table(w ? w.watches : [], [
          { label: 'Site', key: 'site' }, { label: 'Every', render: (x) => `${num(x.every_days)} days` },
          { label: 'Next audit', render: (x) => when(x.next_at) }, { label: 'Last', key: 'last_audit' },
          { label: '', render: (x) => h('button', { class: 'k-btn k-btn--ghost k-btn--danger', text: 'Stop', onclick: async (e) => { e.stopPropagation(); if (await guard(() => api('api/watches/remove', { body: { site: x.site } }), 'Stopped watching ' + x.site)) renderHistory(); } }) }],
          { empty: 'No site is watched.' })));
  }

  async function exportReport(id) {
    const got = await guard(() => api(`api/audits/${id}/export`, { body: {} }));
    if (!got) return;
    sheet('Report saved', h('div', { style: { display: 'grid', gap: '8px' } },
      h('p', { text: 'The HTML report opens in any browser and can be sent to your developer as it is. The CSV lists every issue; the SVG is the scorecard to share.' }),
      h('ul', { class: 'k-list' }, got.files.map((f) => h('li', { class: 'mono', text: f })))));
  }

  async function watch(url) {
    if (!url) { toast('Give the address to watch', 'error'); return; }
    const got = await guard(() => api('api/watches', { body: { url } }));
    if (got) toast(`Watching ${got.site}: next audit ${when(got.next_at)}`, 'ok', 6000);
  }

  async function checkOne() {
    const input = h('input', { class: 'k-input', style: { width: '100%' }, placeholder: 'https://your-site.com/contact', value: urlInput.value });
    const out = h('div', { style: { display: 'grid', gap: '10px', marginTop: '10px' } });
    const run = async () => {
      out.replaceChildren(h('div', { class: 'k-row' }, h('span', { class: 'k-spin' }), 'Checking the page and its links…'));
      const got = await guard(() => api('api/check', { body: { url: input.value } }));
      if (!got) { out.replaceChildren(); return; }
      out.replaceChildren(
        h('div', { class: 'k-row' }, ring(got.score, 72, 7, got.grade), h('div', null, h('b', { class: 'sd-url', text: got.url }), h('div', { class: 'k-muted', text: `status ${got.status} · ${got.ms} ms · ${kit.bytes(got.bytes)}` }))),
        got.groups.length ? h('div', { style: { display: 'grid', gap: '6px' } }, got.groups.map((g) => h('details', { class: 'sd-group' },
          h('summary', null, sev(g.severity), h('b', { text: g.title }), h('span', { class: 'k-muted k-small', text: LABELS[g.category] })),
          h('div', { class: 'sd-group__body' }, h('div', { class: 'sd-fix' }, h('b', { text: 'How to fix' }), g.fix),
            g.pages.filter((p) => p.detail).map((p) => h('div', { class: 'k-small k-muted', text: p.detail }))))))
          : empty('No problems on this page'));
    };
    input.addEventListener('keydown', (e) => { if (e.key === 'Enter') run(); });
    sheet('Check one page', h('div', null, h('div', { class: 'k-row' }, input, h('button', { class: 'k-btn k-btn--primary', text: 'Check', onclick: run })), out));
    setTimeout(() => input.focus(), 50);
  }

  async function boot() {
    const meta = await guard(() => api('api/meta'));
    state.meta = meta;
    pagesInput.value = meta ? meta.max_pages : 200;
    await loadAudits();
    showTab = kit.tabs([['report', 'Report'], ['issues', 'Issues'], ['compare', 'Compare'], ['history', 'History']], (id) => {
      ({ report: renderReport, issues: renderIssues, compare: renderCompare, history: renderHistory })[id]();
    });
    const running = meta && meta.status.running[0];
    const first = running ? running.id : (state.audits[0] && state.audits[0].id);
    if (first) await open(first);
    else renderReport();
  }
  boot();
})();
