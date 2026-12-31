/* 三线 · 每日选题雷达 — 前端（无框架、无外部依赖） */
(function () {
  'use strict';

  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const REPO_URL = 'https://github.com/uinton/sanxian-daily-radar';
  const WEEKDAYS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
  const GROUP_LABEL = { action: '今日卡位', reserve: '备选 / 待补', hold: '暂缓', drop: '归档' };
  const GROUP_RANK = { action: 0, reserve: 1, hold: 2, drop: 3 };
  const ARCH_STATUS = { ok: '扫描正常', partial: '部分探针失败', failed: '扫描失败', missing: '未运行 / 无记录', archive: '参考站归档' };
  const PROBE_STATUS = { ok: '正常', empty: '无结果', filtered: '已过滤', no_match: '无命中', timeout: '超时', error: '失败' };
  const ICON = {
    search: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.2-3.2"/></svg>',
    warn: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 2.8 19h18.4L12 3Z"/><path d="M12 9v4M12 16.5h.01"/></svg>',
    check: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m8 12 2.7 2.7L16 9.2"/></svg>',
    copy: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h8"/></svg>',
    arrow: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 17 17 7M9 7h8v8"/></svg>',
    ext: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 14 20 4M14 4h6v6"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>',
    empty: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16v12H4zM8 4h8v3H8zM8 12h8M8 16h5"/></svg>'
  };

  /* ------------------------------ 数据与状态 ------------------------------ */
  let ARCHIVE = window.RADAR_ARCHIVE || { meta: null, snapshots: {} };
  let ARCHIVE_META = ARCHIVE.meta || null;
  let TODAY_DATA = window.RADAR_DATA || null;
  let DATA = null;
  let OK = false;
  let ITEMS = [];
  let BRANDS = {};
  let ORDER = ['beidirui', 'xinguoshe', 'pianai'];
  let BRAND_RUNS = {};
  let HISTORY = [];
  let SITE = {};

  function applyData(rec) {
    DATA = rec || {};
    OK = !!(DATA && Array.isArray(DATA.items));
    ITEMS = OK ? DATA.items : [];
    BRANDS = (OK && DATA.brands) || {};
    ORDER = (OK && Array.isArray(DATA.order) && DATA.order.length) ? DATA.order : ['beidirui', 'xinguoshe', 'pianai'];
    BRAND_RUNS = (OK && DATA.brandRuns) || {};
    HISTORY = (OK && Array.isArray(DATA.history)) ? DATA.history : [];
    SITE = (OK && DATA.site) || {};
  }
  function pad2(n) { return String(n).padStart(2, '0'); }
  function beijingToday() {
    try {
      return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
    } catch (e) {
      return (TODAY_DATA && TODAY_DATA.date) || '';
    }
  }
  function shiftIso(iso, delta) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ''));
    if (!m) return '';
    const d = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]) + delta));
    return `${d.getUTCFullYear()}-${pad2(d.getUTCMonth() + 1)}-${pad2(d.getUTCDate())}`;
  }
  function requestedDate() {
    const m = /^\d{4}-\d{2}-\d{2}$/.exec(new URLSearchParams(location.search).get('date') || '');
    return m ? m[0] : '';
  }
  function manifestEntry(dateStr) {
    const days = (ARCHIVE_META && Array.isArray(ARCHIVE_META.days)) ? ARCHIVE_META.days : [];
    return days.find(d => d && d.date === dateStr) || null;
  }
  function archiveDays() {
    const today = beijingToday();
    if (!/^\d{4}-\d{2}-\d{2}$/.test(today)) return [];
    return Array.from({ length: 8 }, (_, offset) => {
      const dateStr = shiftIso(today, -offset);
      const m = manifestEntry(dateStr);
      if (m && m.available) return Object.assign({}, m, { date: dateStr, weekday: m.weekday || weekdayOf(dateStr), available: true });
      const embedded = ARCHIVE && ARCHIVE.snapshots && Object.prototype.hasOwnProperty.call(ARCHIVE.snapshots, dateStr) ? ARCHIVE.snapshots[dateStr] : null;
      if (embedded && (Array.isArray(embedded.items) || embedded.lines)) {
        const runs = embedded.brandRuns || {};
        const lines = {};
        ORDER.forEach(b => { lines[b] = (embedded.lines && embedded.lines[b]) || (runs[b] && runs[b].verdict) || ''; });
        return { date: dateStr, weekday: embedded.weekday || weekdayOf(dateStr), available: true, status: embedded.status || 'ok', generatedAt: embedded.generatedAt, total: Array.isArray(embedded.items) ? embedded.items.length : (embedded.total || 0), lines, counts: embedded.counts || {}, newLive: embedded.newLive || {} };
      }
      if (OK && DATA && DATA.date === dateStr) {
        const lines = {};
        ORDER.forEach(b => { lines[b] = (BRAND_RUNS[b] && BRAND_RUNS[b].verdict) || ''; });
        return { date: dateStr, weekday: weekdayOf(dateStr), available: true, status: DATA.status || 'ok', generatedAt: DATA.generatedAt, total: ITEMS.length, lines, counts: {}, newLive: {} };
      }
      return { date: dateStr, weekday: weekdayOf(dateStr), available: false, status: 'missing', total: 0, lines: {}, counts: {}, newLive: {} };
    });
  }
  function isHistoricalView() { return !!(OK && DATA && DATA.date && beijingToday() && DATA.date < beijingToday()); }
  function currentBrandHash() {
    return (state.brand && state.brand !== 'all' && BRANDS[state.brand]) ? '#/brand/' + encodeURIComponent(state.brand) : '#/';
  }
  function dayHref(dateStr) { return '?date=' + encodeURIComponent(dateStr) + currentBrandHash(); }
  function latestDate() { return (TODAY_DATA && TODAY_DATA.date) || (ARCHIVE_META && ARCHIVE_META.latestDate) || (OK && DATA && DATA.date) || ''; }

  const state = {
    brand: 'all', status: 'action', category: 'all', q: '', sort: 'default',
    activeId: null, appRendered: false, lastFocus: null,
    ui: { sidebar: false, modal: null }
  };

  function esc(v) {
    return String(v == null ? '' : v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function safeColor(v, fallback) { return /^#[0-9a-fA-F]{3,8}$/.test(String(v || '')) ? v : fallback; }
  function safeUrl(u) { return /^https?:\/\//i.test(String(u || '')) ? String(u) : ''; }
  function brandOf(id) { return BRANDS[id] || { name: id, short: id, mark: '线', color: '#1f6b63', dark: '#123f3a', soft: '#e2eee9' }; }
  function brandName(id) { const b = brandOf(id); return b.short || b.name || id; }
  function brandStyle(id, fallback) {
    const b = brandOf(id);
    const f = fallback || { color: '#1f6b63', dark: '#123f3a', soft: '#e2eee9' };
    return `--brand:${safeColor(b.color, f.color)};--brand-dark:${safeColor(b.dark, f.dark)};--brand-soft:${safeColor(b.soft, f.soft)}`;
  }
  function actionLabel(brand) {
    if (brand === 'xinguoshe') return '候选卡位';
    if (brand === 'pianai') return '今日卡位';
    if (brand === 'beidirui') return '成稿卡';
    return '今日卡位';
  }
  function reserveLabel(brand) {
    if (brand === 'xinguoshe') return '备选人物';
    if (brand === 'beidirui') return '备选线索';
    if (brand === 'pianai') return '备选';
    return '备选 / 待补';
  }
  function splitDate(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ''));
    if (!m) return null;
    const y = Number(m[1]), mo = Number(m[2]), d = Number(m[3]);
    const wd = new Date(Date.UTC(y, mo - 1, d)).getUTCDay();
    return { y, m: mo, d, wd: WEEKDAYS[wd] };
  }
  function cnDateShort(iso) { const p = splitDate(iso); return p ? `${p.m}月${p.d}日` : ''; }
  function mmdd(iso) { const p = splitDate(iso); return p ? `${String(p.m).padStart(2, '0')}-${String(p.d).padStart(2, '0')}` : ''; }
  function fullDate(iso) { const p = splitDate(iso); return p ? `${p.y}.${String(p.m).padStart(2, '0')}.${String(p.d).padStart(2, '0')}` : ''; }
  function weekdayOf(iso) { const p = splitDate(iso); return p ? p.wd : ''; }
  function updateTime(iso) {
    if (!iso) return '';
    try {
      const parts = new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false }).formatToParts(new Date(iso));
      const o = {}; parts.forEach(p => { o[p.type] = p.value; });
      return `${o.month}-${o.day} ${o.hour}:${o.minute}`;
    } catch (e) { return cnDateShort(iso); }
  }
  function scanStatusText() { return { ok: '扫描正常', partial: '部分探针失败', failed: '全部探针失败' }[DATA.status] || '人工基线'; }
  function scanStateOf(r) { return (r && r.brief) ? { on: true, label: '今日已扫描' } : { on: false, label: '人工基线' }; }
  function dotClass() { return DATA.status === 'failed' ? 'bad' : (DATA.status === 'partial' ? 'warn' : ''); }
  function itemsForBrand(brand) { return brand === 'all' ? ITEMS : ITEMS.filter(it => it.brand === brand); }
  function countsByGroup(arr) {
    const c = { action: 0, reserve: 0, hold: 0, drop: 0, total: arr.length };
    arr.forEach(it => { c[it.statusGroup || 'reserve'] = (c[it.statusGroup || 'reserve'] || 0) + 1; });
    return c;
  }
  function allCounts() {
    const c = { action: 0, reserve: 0, hold: 0, drop: 0, total: ITEMS.length };
    ORDER.forEach(b => { const bc = countsByGroup(itemsForBrand(b)); ['action', 'reserve', 'hold', 'drop'].forEach(k => { c[k] += bc[k]; }); });
    return c;
  }
  function tabLabel(brand, key) {
    if (key === 'action') return brand === 'all' ? GROUP_LABEL.action : actionLabel(brand);
    return GROUP_LABEL[key];
  }
  function tabDefs(brand) { return ['action', 'reserve', 'hold', 'drop'].map(k => ({ key: k, label: tabLabel(brand, k) })); }
  function brandCategories(brand) {
    if (brand !== 'pianai') return [];
    const pref = ['风物', '人情', '景致', '记忆'];
    const seen = new Set();
    itemsForBrand('pianai').forEach(it => { if (it.meta && it.meta.category) seen.add(it.meta.category); });
    return Array.from(seen).sort((a, b) => { const ia = pref.indexOf(a), ib = pref.indexOf(b); return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib); });
  }
  function defaultSort(arr) {
    return arr.slice().sort((a, b) => {
      const ba = ORDER.indexOf(a.brand), bb = ORDER.indexOf(b.brand);
      if (state.brand === 'all' && ba !== bb) return ba - bb;
      const ga = GROUP_RANK[a.statusGroup] ?? 9, gb = GROUP_RANK[b.statusGroup] ?? 9;
      if (ga !== gb) return ga - gb;
      return (b.score ?? -1) - (a.score ?? -1);
    });
  }
  function defaultStatusFor(brand) {
    const c = countsByGroup(itemsForBrand(brand));
    if (c.action > 0) return 'action';
    if (c.reserve > 0) return 'reserve';
    if (c.hold > 0) return 'hold';
    return 'action';
  }
  function sortItems(arr) {
    const a = defaultSort(arr);
    if (state.sort === 'score') { a.sort((x, y) => (y.score ?? -1) - (x.score ?? -1)); }
    else if (state.sort === 'new') {
      a.sort((x, y) => {
        if ((x.carried ? 1 : 0) !== (y.carried ? 1 : 0)) return (x.carried ? 1 : 0) - (y.carried ? 1 : 0);
        const fx = x.firstSeen || '', fy = y.firstSeen || '';
        if (fx !== fy) return fy.localeCompare(fx);
        return (y.score ?? -1) - (x.score ?? -1);
      });
    }
    return a;
  }
  function visibleItems() {
    const q = state.q.trim().toLowerCase();
    let arr = itemsForBrand(state.brand);
    if (q) {
      arr = arr.filter(it => {
        const group = it.statusGroup || 'reserve';
        if (state.status === 'drop' ? group !== 'drop' : group === 'drop') return false;
        const hay = [it.title, it.dek, it.verdict, it.rawTitle, (it.tags || []).join(' '), it.meta && it.meta.category, it.meta && it.meta.person, it.meta && it.meta.city].filter(Boolean).join(' ').toLowerCase();
        return hay.indexOf(q) >= 0;
      });
    } else {
      arr = arr.filter(it => (it.statusGroup || 'reserve') === state.status);
    }
    if (state.category !== 'all') arr = arr.filter(it => it.meta && it.meta.category === state.category);
    return sortItems(arr);
  }
  function reviewGap(it) {
    const group = it.statusGroup || 'reserve';
    if (group === 'drop') return { tone: 'clear', text: '归档：' + (it.statusLabel || '已排除') };
    if (group === 'hold') return { tone: '', text: '暂缓：' + (it.statusLabel || '等待窗口') };
    const missing = it.missing || [];
    const blocker = missing.find(m => m.level === 'blocker');
    if (blocker) return { tone: 'blocker', text: '卡点：' + blocker.label };
    const needed = missing.find(m => m.level === 'needed') || missing[0];
    if (needed) return { tone: '', text: '待补：' + needed.label };
    const pending = (it.gates || []).find(g => g.state === 'pending');
    if (pending) return { tone: '', text: '待核：' + pending.label };
    if ((it.gates || []).length) return { tone: 'clear', text: '基础闸门通过，待编辑复核排期' };
    return { tone: '', text: '线索入池：方向可跟，尚未立项' };
  }
  function itemMetaLine(it) {
    const m = it.meta || {};
    if (m.deadline) return '截止 ' + mmdd(m.deadline);
    if (it.origin === 'live') return '发现 ' + mmdd(it.firstSeen);
    if (it.brand === 'pianai') return [m.city, m.category].filter(Boolean).join(' · ');
    if (it.brand === 'xinguoshe') return m.city || m.slice || m.pushWindow || '';
    if (it.brand === 'beidirui') {
      if (m.window) return String(m.window).split('·')[0].trim();
      if (m.region) return m.region;
    }
    return m.window ? String(m.window).split('·')[0].trim() : '';
  }
  function verdictOf(it) {
    return it.verdict || (it.angle && it.angle.lead) || (it.whyNow && it.whyNow[0]) || it.dek || '';
  }

  /* ------------------------------ 侧栏 / 顶栏 ------------------------------ */
  function renderChrome() {
    const p = splitDate(DATA.date) || { y: '', m: '', d: '', wd: DATA.weekday || '' };
    const counts = allCounts();
    const actionTotal = counts.action;
    const histCount = archiveDays().filter(d => d.available).length;
    const sd = $('#sidebarDate');
    if (sd) {
      sd.innerHTML = `<div class="sd-top"><div class="sd-day"><b>${esc(String(p.d).padStart(2, '0'))}</b><span>${esc(p.m)}月 · ${esc(p.wd)}<i>${esc(p.y)}</i></span></div></div><div class="sd-weather"><span>${esc(DATA.runLabel || '每日扫描')}</span><em>${esc(scanStatusText())}</em></div><p class="sd-summary"><span><b>${ORDER.length}</b> 个品牌</span><span><b>${ITEMS.length}</b> 条线索</span><span><b>${actionTotal}</b> 个今日卡位</span></p>`;
    }
    const navAll = $('#navAllCount'); if (navAll) navAll.textContent = String(ITEMS.length);
    const navHist = $('#navHistCount'); if (navHist) { navHist.textContent = String(histCount); navHist.title = '最近 8 天中已有快照的天数'; }
    $$('.nav-item[data-nav]').forEach(el => el.classList.toggle('active', el.dataset.nav === state.brand));
    const chip = $('#scanChip'), chipText = $('#scanChipText');
    if (chip) { const d = chip.querySelector('.pulse-dot'); if (d) d.className = 'pulse-dot ' + dotClass(); }
    if (chipText) chipText.textContent = '更新 ' + (updateTime(DATA.generatedAt) || DATA.date || '—');
    const footDot = $('.sidebar-foot .pulse-dot'); if (footDot) footDot.className = 'pulse-dot ' + dotClass();
    const topDate = $('#topDate'); if (topDate) topDate.textContent = `${fullDate(DATA.date)} ${DATA.weekday || weekdayOf(DATA.date)}`;
    const crumb = $('#crumbCurrent'); if (crumb) crumb.textContent = state.brand === 'all' ? '全部雷达' : brandName(state.brand) + ' · 品牌台';
    document.title = (state.brand === 'all' ? '全部雷达' : brandName(state.brand) + ' · 品牌台') + ' — 三线 · 每日选题雷达';
  }
  function renderNavs() {
    const nav = $('#brandNav');
    if (nav) {
      nav.innerHTML = ORDER.map(id => {
        const b = brandOf(id), c = countsByGroup(itemsForBrand(id));
        return `<a class="nav-item brand-item" href="#/brand/${esc(id)}" data-nav="${esc(id)}" style="${brandStyle(id)}"><span class="nav-glyph" aria-hidden="true">${esc(b.mark || brandName(id).slice(0, 1))}</span><span class="nav-text"><strong>${esc(brandName(id))}</strong><small>${esc(b.tagline || '')}</small></span><span class="nav-count" title="共 ${c.total} 条线索 · ${esc(actionLabel(id))} ${c.action} 条">${c.total}</span></a>`;
      }).join('');
    }
    const mob = $('#mobileBrandNav');
    if (mob) {
      mob.innerHTML = `<a class="mobile-brand ${state.brand === 'all' ? 'active' : ''}" href="#/" style="--brand:#c54a2d"><i></i>全部雷达</a>` + ORDER.map(id => `<a class="mobile-brand ${state.brand === id ? 'active' : ''}" href="#/brand/${esc(id)}" style="${brandStyle(id)}"><i></i>${esc(brandName(id))}</a>`).join('');
    }
  }

  /* ------------------------------ 页面主体 ------------------------------ */
  function pageCopy() {
    if (state.brand === 'all') return {
      eyebrow: 'DAILY TOPIC RADAR · 三线选题台',
      title: '今天，先看这三件事',
      lede: '三个账号，每天按各自规则独立扫描。先看今天扫到了什么，再核原文、再判断；每条线索都标出还缺什么。'
    };
    if (state.brand === 'beidirui') return {
      eyebrow: 'BRAND DESK · 倍迪瑞',
      title: '把空间异味，写成经营题',
      lede: '只做 B 端，不做消费者测评或纯科普。A 轨追政策、监管与行业新动作，B 轨随时令找经营刚需；每条先问：常规切法是什么，反差在哪。'
    };
    if (state.brand === 'xinguoshe') return {
      eyebrow: 'BRAND DESK · 新果社',
      title: '写人，不写年龄奇观',
      lede: '先找人的具体动作，再谈意义；候选卡位不等于成稿，没有双源宁可只做备选。'
    };
    return {
      eyebrow: 'BRAND DESK · 偏爱',
      title: '在熟悉的地方，找新的故事',
      lede: '时令不等于吃。从时令物候、城市变化与时事里找审美点，先问：她会不会为这件事停下来？'
    };
  }
  function pageHeadHTML() {
    const c = pageCopy();
    const p = splitDate(DATA.date) || { y: '', m: '', d: '' };
    return `<header class="page-head"><div><div class="eyebrow">${esc(c.eyebrow)}<span class="sep">/</span><span class="eyebrow-run">${esc(DATA.runLabel || '每日扫描')}</span></div><h1>${esc(c.title)}<span class="dot">。</span></h1><p class="lede">${esc(c.lede)}</p></div><div class="head-aside"><div class="head-date"><b>${String(p.m).padStart(2, '0')}.${String(p.d).padStart(2, '0')}</b><span>${esc(p.y)} · ${esc(DATA.weekday || weekdayOf(DATA.date))}</span></div><div class="head-rule"><em>${esc(scanStatusText())}</em> · ${esc(updateTime(DATA.generatedAt) || DATA.date)}</div></div></header>`;
  }
  function brandGridHTML() {
    return `<section class="brand-grid" aria-label="三个品牌今日扫描">${ORDER.map(id => {
      const b = brandOf(id), r = BRAND_RUNS[id] || {}, c = countsByGroup(itemsForBrand(id));
      const liveNew = r.newLive || 0;
      const runText = (liveNew ? `自动新增 ${liveNew} · ` : '') + (r.run || DATA.runAt || '07:30');
      const scan = scanStateOf(r);
      return `<a class="brand-card" href="#/brand/${esc(id)}" style="${brandStyle(id)}" data-mark="${esc(b.mark || brandName(id).slice(0, 1))}" aria-label="进入${esc(brandName(id))}品牌台：${esc(actionLabel(id))} ${c.action} 条">
        <div class="brand-card-top"><div class="brand-id"><span class="brand-dot" aria-hidden="true"></span><div><strong>${esc(brandName(id))}</strong><small>${esc(b.english || id)}</small></div></div><span class="brand-arrow" aria-hidden="true">${ICON.arrow}</span></div>
        <div class="brand-call"><div class="brand-call-label">今日初筛 / SCAN</div><p>${esc(r.verdict || b.tagline || '')}</p></div>
        <div class="brand-stats"><div class="bstat"><b>${c.action}</b><span>${esc(actionLabel(id))}</span></div><div class="bstat"><b>${c.reserve}</b><span>${esc(reserveLabel(id))}</span></div><div class="bstat"><b>${c.total}</b><span>线索总数</span></div></div>
        <div class="brand-foot"><span class="scan-flag ${scan.on ? 'on' : ''}" title="${esc(r.verdict || '')}"><i></i>${esc(scan.label)}</span><span class="run" title="${esc(r.verdict || '')}">${esc(runText)}</span></div>
      </a>`;
    }).join('')}</section>`;
  }
  function brandNoteHTML(id) {
    const b = brandOf(id), r = BRAND_RUNS[id] || {};
    const tags = [];
    const scan = scanStateOf(r);
    if (r.probes && r.probes.total) tags.push(`探针 · ${r.probes.ok}/${r.probes.total} 正常`);
    if (r.newLive) tags.push(`今日自动新增 ${r.newLive} 条`);
    if (r.carried) tags.push(`延续 ${r.carried} 条`);
    if (r.brief && r.brief.seasonalCount) tags.push(`B 轨时令题眼 ${r.brief.seasonalCount} 个`);
    return `<section class="brand-note" style="${brandStyle(id)}" aria-label="${esc(brandName(id))}今日扫描概览"><div class="brand-note-side"><span class="k">DAILY SCAN</span><div class="brand-title">今日扫描</div><span class="scan-flag ${scan.on ? 'on' : ''}"><i></i>${esc(scan.label)}</span></div><div class="brand-note-main"><p><strong>${esc(brandName(id))}：</strong>${esc(r.verdict || b.tagline || '')}</p><p class="tiny">每天按账号规则独立扫描，不绑定发稿日；自动初筛只入线索池待核，是否成稿由编辑核原文后决定。</p><div class="brand-note-tags">${tags.map(t => `<span class="note-tag">${esc(t)}</span>`).join('')}</div></div></section>`;
  }
  const DESK_STATE = { hit: '命中', clear: '本日无', failed: '失败未补写', partial: '部分正常', editorial: '编辑补源', seasonal: '时令题眼', missing: '未配置' };
  function brandScanDeskHTML(id) {
    const b = brandOf(id), r = BRAND_RUNS[id] || {}, brief = r.brief;
    if (!brief) return '';
    const sources = (brief.sources || []).map(s => `<div class="sd-source ${esc(s.tone || '')}"><div class="sd-source-head"><span class="sd-source-dot" aria-hidden="true"></span><strong>${esc(s.label)}</strong><span class="sd-source-state">${esc(DESK_STATE[s.state] || s.state || '')}</span></div><p>${esc(s.note || '')}</p></div>`).join('');
    let tally = '';
    if (id === 'beidirui') {
      const tr = (brief.tally && brief.tally.track) || {};
      const sig = brief.tally || {};
      tally = `<span class="sd-tally-item"><b>A 轨</b>热点初筛线索<em>${tr.A || 0}</em></span>`
        + `<span class="sd-tally-item"><b>B 轨</b>时令观察题眼<em>${tr.B || 0}</em></span>`
        + [['policy', '政策 / 管理'], ['enforcement', '监管 / 事件'], ['industry', '行业 / 场景']]
          .map(([k, l]) => `<span class="sd-tally-item">${esc(l)}<em>${sig[k] || 0}</em></span>`).join('');
    } else if (id === 'xinguoshe') {
      const sl = (brief.tally && brief.tally.slice) || {};
      const names = ['微小连接', '慢价值', '专业思维的第二人生', '私人记忆的公共性', '笨拙权'];
      const extra = sl['待判'] ? [['待判', '待编辑先找到切片']] : [];
      tally = [...names.map(n => [n, n]), ...extra].map(([k, l]) => `<span class="sd-tally-item">${esc(l)}<em>${sl[k] || 0}</em></span>`).join('');
    } else {
      const cat = (brief.tally && brief.tally.category) || {};
      const names = ['风物', '人情', '景致', '记忆'];
      const extra = cat['待判'] ? [['待判', '待编辑判断']] : [];
      const food = (brief.tally && brief.tally.food) || 0;
      const outside = (brief.tally && brief.tally.outside) || 0;
      tally = [...names.map(n => [n, n]), ...extra].map(([k, l]) => `<span class="sd-tally-item">${esc(l)}<em>${cat[k] || 0}</em></span>`).join('')
        + `<span class="sd-tally-item food ${food > 1 ? 'warn' : ''}">吃食初判<em>${food}</em></span><span class="sd-tally-item outside ${outside ? 'ok' : 'warn'}">外地可发初判<em>${outside}</em></span>`;
    }
    const autoCards = brief.autoCards || [];
    const seasonalCards = brief.seasonalCards || [];
    const autoList = autoCards.length ? autoCards.map(c => `<a class="sd-auto-card" href="#/item/${esc(c.id)}" aria-label="打开自动初筛线索：${esc(c.title)}">
        <div class="sd-auto-main"><span class="sd-auto-title">${esc(c.title)}</span><div class="sd-auto-meta"><span class="sd-auto-pill">${esc(c.pill || '自动初筛')}</span>${c.probe ? `<span>${esc(c.probe)}</span>` : ''}<span>待补：${esc(c.firstGap || '原文核验')}</span></div></div>
        <div class="sd-auto-score">${esc(c.score)}<small>/100</small>${ICON.arrow}</div>
      </a>`).join('') : `<div class="sd-empty"><b>${id === 'beidirui' ? 'A 轨本日无合格热点线索' : '本日无自动初筛线索'}</b><span>${id === 'xinguoshe' ? '没有合格人物线索就留空，不拿政策、旧稿或旧闻凑数；等编辑主动补源与二源核验。' : (id === 'beidirui' ? '探针照常全跑；不拿旧闻、招标或 C 端内容凑数。B 轨时令题眼仍在下方，每天按规则生成。' : '两路照常扫描；时令不硬凑吃食，等编辑结合近三篇台账做配比判断。')}</span></div>`;
    const seasonalHTML = id === 'beidirui' ? `<div class="sd-seasonal">
      <div class="sd-seasonal-head"><div><span class="sd-seasonal-kicker">B 轨 · 时令观察题眼</span><h3>不追今天的热搜，也能每天跑的题</h3></div><em>${seasonalCards.length} 个方向 · 非新闻 · 先用搜一搜 / 问一问验证刚需</em></div>
      <div class="sd-season-grid">${seasonalCards.map(sc => `<article class="sd-season-card">
        <div class="sd-season-top"><span class="sd-season-track">B 轨 · 时令</span><span class="sd-season-window">${esc(sc.window || '')}</span></div>
        <h4>${esc(sc.title || '')}</h4>
        <div class="sd-season-tags"><span>${esc(sc.industryLabel || '')}</span><span>${esc(sc.painLabel || '')}</span><span>${esc(sc.triggerLabel || '')}</span></div>
        <p class="sd-season-contrast"><b>常规切法不讲</b>${esc(sc.conventional || '')}<b>换个反差</b>${esc(sc.contrast || '')}</p>
        <div class="sd-season-move"><span>标题改题方向</span>${esc(sc.titleDirection || '')}</div>
        <div class="sd-season-verify"><span>写前先验刚需</span>${esc((sc.searchHints || []).join(' / '))}</div>
        <p class="sd-season-note">${esc(sc.evidenceNote || '时令观察题眼，不是新闻；未核原文，不直接写成稿。')}</p>
      </article>`).join('')}</div>
    </div>` : '';
    const bdB = id === 'beidirui';
    const autoHead = bdB ? 'A 轨 · 热点初筛线索（只进线索池）' : '今日自动初筛 · 只进线索池';
    const tallyLabel = bdB ? '双轨初筛统计（A 轨待核原文 · B 轨非新闻）' : (id === 'pianai' ? '自动初筛配比（待与近三篇台账复核）' : '自动初筛落点（仅标题词初判）');
    const autoFootnote = bdB
      ? 'A 轨只负责把可能有新动作的线索摆出来，是否成稿由编辑核原文、补第二来源再定；B 轨只给时令方向，不是新闻，也不能直接写成稿。'
      : `${b.tagline || ''}。自动发现只负责把“可能值得看”的线索按规则摆到台面上；是否成稿，仍以原文、双源与编辑判断为准。`;
    const p = r.probes || {};
    return `<section class="scan-desk" style="${brandStyle(id)}" aria-labelledby="scanDeskTitle">
      <div class="scan-desk-head"><div><div class="section-index">02 / 品牌扫描台 · LIVE SCAN</div><h2 id="scanDeskTitle">${esc(brandName(id))}，今天扫到了什么</h2></div><div class="scan-desk-meta"><span class="scan-desk-pill">${p.total ? `${esc(p.ok)}/${esc(p.total)} 路探针正常` : '探针待运行'}</span>${r.run ? `<span>运行 ${esc(r.run)}</span>` : ''}</div></div>
      <p class="scan-desk-lede">${esc(brief.headline || '')}${brief.failureNote ? ` <strong>${esc(brief.failureNote)}</strong>` : ''}</p>
      <div class="scan-desk-grid">
        <div class="sd-panel">
          <div class="sd-subhead"><span>源覆盖与探针状态</span><em>每天全跑 · 失败如实留痕</em></div>
          <div class="sd-sources">${sources}</div>
          <div class="sd-rule"><span>账号规则 · 初判口径</span><p>${esc(brief.ruleNote || '')}</p></div>
          <div class="sd-tally"><span class="sd-tally-label">${tallyLabel}</span><div class="sd-tally-items">${tally}</div></div>
        </div>
        <div class="sd-panel sd-panel-auto">
          <div class="sd-subhead"><span>${autoHead}</span><em>${autoCards.length} 条 · 不成稿</em></div>
          <div class="sd-auto-list">${autoList}</div>
          <p class="sd-footnote">${esc(autoFootnote)}</p>
        </div>
      </div>
      ${seasonalHTML}
    </section>`;
  }
  function categoryRowHTML() {
    if (state.brand !== 'pianai') return '';
    const cats = brandCategories('pianai');
    if (!cats.length) return '';
    return `<div class="category-row" aria-label="按四类对象筛选"><span class="category-label">四类对象</span><button class="cat-chip ${state.category === 'all' ? 'active' : ''}" type="button" data-action="category" data-category="all">全部</button>${cats.map(c => `<button class="cat-chip ${state.category === c ? 'active' : ''}" type="button" data-action="category" data-category="${esc(c)}">${esc(c)}</button>`).join('')}</div>`;
  }
  function boardHTML() {
    const brandItems = itemsForBrand(state.brand);
    const c = countsByGroup(brandItems);
    const tabs = tabDefs(state.brand).map(t => `<button class="tab ${state.status === t.key ? 'active' : ''}" type="button" role="tab" aria-selected="${state.status === t.key}" data-action="tab" data-status="${t.key}">${esc(t.label)}<b>${c[t.key] || 0}</b></button>`).join('');
    const hint = state.brand === 'all'
      ? '每天按规则独立扫描；自动新增只进线索池，是否写、何时写由编辑另行判断。'
      : '自动新增只进线索池待核；其余为编辑研判基线，可随时切换状态。';
    const sortOpts = [['default', '默认排序'], ['score', '分数从高到低'], ['new', '最新发现优先']].map(([v, l]) => `<option value="${v}" ${state.sort === v ? 'selected' : ''}>${l}</option>`).join('');
    return `<section class="decision-section" id="board" aria-labelledby="boardTitle">
      <div class="section-head"><div class="section-title-wrap"><div class="section-index">${state.brand === 'all' ? '02' : '03'} / 今日行动台 · ACTION BOARD</div><h2 id="boardTitle">${state.brand === 'all' ? '今天能动手的题' : esc(brandName(state.brand)) + '·今日行动台'}<small>点开任意一条，看判断、证据缺口与下一步</small></h2></div><div class="section-hint">${esc(hint)}</div></div>
      <div class="board-toolbar"><div class="tabs" role="tablist" aria-label="按状态筛选">${tabs}</div><div class="board-tools"><div class="search-field">${ICON.search}<input id="searchInput" type="search" value="${esc(state.q)}" placeholder="搜标题、角度、城市…" aria-label="搜索选题" autocomplete="off"><button class="search-clear" type="button" data-action="clear-search" aria-label="清空搜索" ${state.q ? '' : 'hidden'}>×</button></div><div class="select-field"><select id="sortSelect" aria-label="排序方式">${sortOpts}</select></div></div></div>
      ${categoryRowHTML()}
      <div class="board-resultline"><span id="boardSummaryText"></span><span id="boardClearWrap"></span></div>
      <div id="boardGrid" class="item-grid"></div>
    </section>`;
  }
  function archiveBarHTML() {
    const days = archiveDays();
    if (!days.length) return '';
    const today = beijingToday();
    const latest = latestDate();
    const req = requestedDate();
    const active = DATA.date;
    const hist = isHistoricalView();
    const todayReady = !!(days[0] && days[0].available);
    const missingReq = !!(req && req !== active);
    const pill = d => {
      const short = d.date === today ? '今天' : mmdd(d.date);
      if (!d.available) {
        return `<span class="day-pill is-off" title="${esc(d.date)} 尚无快照 · 未运行或缺失"><b>${esc(short)}</b><small>${esc(d.weekday || '')}</small></span>`;
      }
      return `<a class="day-pill ${d.date === active ? 'is-active' : ''} ${d.date === today ? 'is-today' : ''}" href="${esc(dayHref(d.date))}" aria-current="${d.date === active ? 'page' : 'false'}" title="查看 ${esc(d.date)} 当天的完整快照"><b>${esc(short)}</b><small>${esc(d.weekday || '')}</small></a>`;
    };
    const latestLink = (latest && latest !== active) ? `<a class="day-strip-now" href="${esc(dayHref(latest))}">回最新一期 ${esc(mmdd(latest))} ${ICON.arrow}</a>` : '';
    let note = '';
    if (missingReq) {
      note = `<div class="archive-banner warn"><span>没有找到 ${esc(req)} 的快照，当前展示的是 ${esc(fullDate(active))}。</span><a href="${esc(dayHref(latest))}">看最新一期</a></div>`;
    } else if (hist && latest && active !== latest) {
      note = `<div class="archive-banner"><span>正在回看 ${esc(fullDate(active))} 的历史快照；最新一期是 ${esc(fullDate(latest))}。</span><a href="${esc(dayHref(latest))}">回到最新</a></div>`;
    } else if (!todayReady) {
      note = `<div class="archive-banner warn"><span>${esc(mmdd(today))} 今日扫描尚未生成，当前展示最新一期 ${esc(fullDate(latest))}。</span><a href="#/system">看运行状态</a></div>`;
    }
    return `<nav class="day-strip" aria-label="最近 8 天快照"><div class="day-strip-label"><span>近 8 天</span><small>每天 07:30 云端自动扫描</small></div><div class="day-strip-days">${days.map(pill).join('')}</div><div class="day-strip-side"><span class="day-strip-hint">当天最新 + 前 7 天</span>${latestLink}</div></nav>${note}`;
  }
  function renderApp() {
    const app = $('#app');
    if (!app) return;
    if (!OK) {
      app.innerHTML = `<div class="error-card"><h2>还没有可展示的选题数据</h2><p>页面暂时找不到可用的快照。请稍后刷新一次；如果云端自动任务刚在运行，通常几分钟内会出现新一期。</p></div>`;
      return;
    }
    renderChrome();
    renderNavs();
    app.innerHTML = pageHeadHTML() + archiveBarHTML() + (state.brand === 'all' ? brandGridHTML() : brandNoteHTML(state.brand) + brandScanDeskHTML(state.brand)) + boardHTML();
    renderGridOnly();
    state.appRendered = true;
  }
  function gridSummaryText(arr) {
    const bLabel = state.brand === 'all' ? '全部雷达' : brandName(state.brand);
    const q = state.q.trim();
    let text;
    if (q) {
      text = `<b>${arr.length}</b> 条匹配 · “${esc(q)}” · ${esc(bLabel)} · ${state.status === 'drop' ? '仅归档' : '全部状态（不含归档）'}`;
    } else {
      text = `<b>${arr.length}</b> 条 · ${esc(bLabel)} · ${esc(tabLabel(state.brand, state.status))}`;
    }
    if (state.category !== 'all') text += ` · 四类：${esc(state.category)}`;
    if (state.sort === 'score') text += ' · 按分数';
    if (state.sort === 'new') text += ' · 最新优先';
    return text;
  }
  function emptyHTML() {
    const q = state.q.trim();
    const brandItems = itemsForBrand(state.brand);
    const c = countsByGroup(brandItems);
    const title = q ? '没有找到匹配的选题' : '这个状态下暂时是空的';
    const desc = q ? `“${esc(q)}”不在当前${state.status === 'drop' ? '归档' : '（不含归档）'}结果里。可以换一个关键词，或到其他状态看看。` : '可以切换状态，或回看今日研判与备选线索；归档只保留明确不做的题。';
    let btn = '';
    if (q) btn = `<button class="link-btn" type="button" data-action="clear-search">清空搜索</button>`;
    else {
      const next = state.status === 'action' ? 'reserve' : 'action';
      if (c[next] > 0) btn = `<button class="link-btn" type="button" data-action="jump-status" data-status="${next}">看看「${esc(tabLabel(state.brand, next))}」${c[next]} 条</button>`;
    }
    return `<div class="empty-state" style="grid-column:1/-1"><div class="empty-mark">${ICON.empty}</div><h3>${title}</h3><p>${desc}</p>${btn}</div>`;
  }
  function renderGridOnly() {
    const grid = $('#boardGrid');
    if (!grid) return;
    const arr = visibleItems();
    grid.innerHTML = arr.length ? arr.map((it, i) => cardHTML(it, i)).join('') : emptyHTML();
    const sum = $('#boardSummaryText'); if (sum) sum.innerHTML = gridSummaryText(arr);
    const clearWrap = $('#boardClearWrap');
    if (clearWrap) {
      const dirty = state.q.trim() || state.category !== 'all' || state.sort !== 'default';
      clearWrap.innerHTML = dirty ? '<button class="clear-link" type="button" data-action="clear-filters">重置筛选</button>' : '';
    }
  }
  function cardHTML(it, idx) {
    const group = it.statusGroup || 'reserve';
    const score = typeof it.score === 'number' ? `<span class="ic-score">${it.score}<small>/100</small></span>` : '<span class="ic-score na">未评分</span>';
    const pills = [];
    if (it.meta && it.meta.category) pills.push(`<span class="soft-pill">${esc(it.meta.category)}</span>`);
    const firstTag = (it.tags || []).find(t => !['P0', 'P1', 'P2', '自动发现', '招标'].includes(t) && (!it.meta || t !== it.meta.category));
    if (firstTag) pills.push(`<span class="soft-pill">${esc(firstTag)}</span>`);
    if (it.origin === 'live' && !it.carried) pills.push('<span class="soft-pill new">自动发现</span>');
    if (it.carried) pills.push('<span class="soft-pill carried">延续</span>');
    const gap = reviewGap(it);
    const meta = itemMetaLine(it);
    const statusLabel = it.statusLabel || GROUP_LABEL[group] || '';
    const delay = idx < 8 ? '' : '';
    return `<a class="item-card" href="#/item/${encodeURIComponent(it.id)}" style="${brandStyle(it.brand)};${delay}" aria-label="${esc(it.title)}" >
      <div class="ic-head"><span class="brand-pill">${esc(brandName(it.brand))}</span>${pills.slice(0, 3).join('')}${score}</div>
      <h3 class="ic-title">${esc(it.title)}</h3>
      <p class="ic-dek">${esc(it.dek || '')}</p>
      <p class="ic-verdict">${esc(verdictOf(it))}</p>
      <p class="ic-gap ${gap.tone}">${gap.tone === 'clear' ? ICON.check : ICON.warn}<span>${esc(gap.text)}</span></p>
      <div class="ic-foot"><span class="status-pill ${group}" title="${esc(statusLabel)}"><i></i><span>${esc(statusLabel)}</span></span>${meta ? `<span class="ic-meta" title="${esc(meta)}">${esc(meta)}</span>` : ''}</div>
    </a>`;
  }

  /* ------------------------------ 选题档案抽屉 ------------------------------ */
  function listHTML(arr, cls, numbered) {
    if (!arr || !arr.length) return '';
    return `<ul class="d-list ${cls || ''} ${numbered ? 'numbered' : ''}">${arr.map(x => `<li>${esc(x)}</li>`).join('')}</ul>`;
  }
  function drawerHTML(it) {
    const group = it.statusGroup || 'reserve';
    const b = brandOf(it.brand);
    const gap = reviewGap(it);
    const angle = it.angle || {};
    const facts = Array.isArray(it.facts) ? it.facts : [];
    const sources = Array.isArray(it.sourceChain) ? it.sourceChain : [];
    const gates = Array.isArray(it.gates) ? it.gates : [];
    const missing = Array.isArray(it.missing) ? it.missing : [];
    const nextActions = Array.isArray(it.nextActions) ? it.nextActions : [];
    const risks = Array.isArray(it.risks) ? it.risks : [];
    const sections = Array.isArray(it.sections) ? it.sections : [];
    const whyNow = Array.isArray(it.whyNow) ? it.whyNow : [];
    const tags = Array.isArray(it.tags) ? it.tags : [];
    const cls = (it.brand === 'beidirui' && it.meta && it.meta.classification) || {};
    const scoreHTML = typeof it.score === 'number' ? `<div class="d-score-block">${it.score}<small>/100</small></div>` : '<div class="d-score-block na">未评分</div>';
    const metaLine = itemMetaLine(it);
    const badge = it.origin === 'live' && !it.carried ? '<span class="soft-pill new">今日自动发现</span>' : '';
    const carried = it.carried ? '<span class="soft-pill carried">延续 · 今日待复核</span>' : '';
    const headlines = Array.isArray(angle.headlines) ? angle.headlines : [];
    const summarize = [it.title, verdictOf(it)].concat(nextActions.slice(0, 2)).join('\n');
    let html = `<div class="d-top"><span class="brand-pill">${esc(brandName(it.brand))}</span>${it.meta && it.meta.category ? `<span class="soft-pill">${esc(it.meta.category)}</span>` : ''}<span class="d-status ${group}">${esc(it.statusLabel || GROUP_LABEL[group] || '')}</span>${badge}${carried}</div>`;
    html += `<h2 class="d-title" id="drawerTitle">${esc(it.title)}</h2><p class="d-dek">${esc(it.dek || '')}</p>`;
    html += `<div class="d-meta-row">${scoreHTML}<div class="d-score-meta"><div><b>${esc(it.scoreModel || '五维选题评分')}</b>${typeof it.score === 'number' ? '' : ' · 线索初筛，待评估'}</div><div>首次记录 ${esc(cnDateShort(it.firstSeen) || '—')} · 最近核查 ${esc(cnDateShort(it.lastChecked) || '—')}${metaLine ? ` · ${esc(metaLine)}` : ''}</div>${it.meta && it.meta.window ? `<div>窗口：${esc(it.meta.window)}</div>` : ''}${it.meta && it.meta.deadline ? `<div>截止 / 开标：<b>${esc(cnDateShort(it.meta.deadline) || it.meta.deadline)}</b></div>` : ''}</div></div>`;
    if (tags.length) html += `<div class="d-tags">${tags.map(t => `<span class="tag">${esc(t)}</span>`).join('')}</div>`;
    html += `<div class="d-section"><h3 class="d-section-title">编辑判断<span class="d-kicker">VERDICT</span></h3><div class="verdict-box"><p>${esc(verdictOf(it))}</p></div>${gap.text ? `<p class="d-gap-line ${gap.tone === 'blocker' ? 'is-blocker' : ''}">${gap.tone === 'clear' ? ICON.check : ICON.warn}<span>${esc(gap.text)}</span></p>` : ''}</div>`;
    if (whyNow.length) html += `<div class="d-section"><h3 class="d-section-title">为什么是现在<span class="d-kicker">WHY NOW</span></h3>${listHTML(whyNow)}</div>`;
    if (angle.lead || headlines.length || angle.structure || angle.avoid || it.quote) {
      html += `<div class="d-section"><h3 class="d-section-title">角度与写法<span class="d-kicker">ANGLE</span></h3>`;
      if (angle.lead) html += `<p class="angle-lead">${esc(angle.lead)}</p>`;
      if (it.quote && it.quote.text) html += `<blockquote class="quote-box"><p>“${esc(it.quote.text)}”</p><cite>${esc(it.quote.by || '')}</cite></blockquote>`;
      if (headlines.length) {
        html += `<div class="angle-sub">备选标题 · 点右侧复制</div><div class="headline-list">${headlines.map(h => `<div class="headline-item"><span>${esc(h)}</span><button class="copy-btn" type="button" data-action="copy" data-copy="${esc(h)}" aria-label="复制标题：${esc(h)}">${ICON.copy}复制</button></div>`).join('')}</div>`;
      }
      if (Array.isArray(angle.structure) && angle.structure.length) { html += `<div class="angle-sub">写法结构</div>${listHTML(angle.structure, '', true)}`; }
      if (Array.isArray(cls.titleAudit) && cls.titleAudit.length) { html += `<div class="angle-sub">B 端标题三审 · 自动初判</div><ul class="audit-list">${cls.titleAudit.map(a => { const s = ['pass', 'check', 'risk'].includes(a.state) ? a.state : 'check'; return `<li class="audit-item ${s}"><div><b>${esc(a.label || '')}</b><span>${esc(a.note || '')}</span></div></li>`; }).join('')}</ul>`; }
      if (Array.isArray(angle.avoid) && angle.avoid.length) { html += `<div class="angle-sub">不要写成这样</div><ul class="avoid-list">${angle.avoid.map(a => `<li>${esc(a)}</li>`).join('')}</ul>`; }
      html += '</div>';
    }
    if (facts.length) {
      html += `<div class="d-section"><h3 class="d-section-title">已核事实<span class="d-kicker">FACTS</span></h3><dl class="facts-grid">${facts.map(f => `<dt>${esc(f.label || '')}</dt><dd>${esc(f.value || '')}</dd>`).join('')}</dl></div>`;
    }
    if (sources.length) {
      html += `<div class="d-section"><h3 class="d-section-title">来源链<span class="d-kicker">SOURCES</span></h3><ul class="source-list">${sources.map(s => {
        const url = safeUrl(s.url);
        return `<li class="source-item"><div class="source-top"><span class="source-name">${esc(s.name || '未命名来源')}</span>${s.level ? `<span class="source-level" title="${esc(s.level)}">${esc(s.level)}</span>` : ''}</div><p class="source-role">${esc([s.date, s.role].filter(Boolean).join(' · '))}</p>${s.note ? `<p class="source-note">${esc(s.note)}</p>` : ''}${url ? `<a class="source-link" href="${esc(url)}" target="_blank" rel="noopener noreferrer">查看检索页 ${ICON.ext}</a>` : '<span class="source-pending">原文链接待补 · 引用前需回查原件</span>'}</li>`;
      }).join('')}</ul></div>`;
    }
    if (gates.length || missing.length) {
      html += `<div class="d-section"><h3 class="d-section-title">证据闸门<span class="d-kicker">GATES</span></h3>`;
      if (gates.length) html += `<ul class="gate-list">${gates.map(g => {
        const s = ['pass', 'pending', 'warn', 'fail'].includes(g.state) ? g.state : 'pending';
        const mark = s === 'pass' ? '✓' : (s === 'pending' ? '!' : '×');
        return `<li class="gate-item"><div class="gate-top"><span class="gate-dot ${s}" aria-hidden="true">${mark}</span>${esc(g.label || '检查项')}</div><p>${esc(g.note || '')}</p></li>`;
      }).join('')}</ul>`;
      if (missing.length) html += `<div class="angle-sub">还缺什么</div><ul class="missing-list">${missing.map(m => `<li class="missing-item ${m.level === 'blocker' ? 'blocker' : ''}"><span class="missing-flag">${m.level === 'blocker' ? '卡点' : '待补'}</span><div class="missing-text"><b>${esc(m.label || '缺口')}</b><p>${esc(m.detail || '')}</p></div></li>`).join('')}</ul>`;
      html += '</div>';
    }
    if (nextActions.length) {
      html += `<div class="d-section"><h3 class="d-section-title">下一步<span class="d-kicker">NEXT</span><button class="copy-btn" type="button" data-action="copy" data-copy="${esc(nextActions.map((a, i) => `${i + 1}. ${a}`).join('\n'))}" style="margin-left:auto">${ICON.copy}复制清单</button></h3><ol class="d-actions">${nextActions.map(a => `<li>${esc(a)}</li>`).join('')}</ol></div>`;
    }
    if (risks.length) html += `<div class="d-section"><h3 class="d-section-title">写作风险<span class="d-kicker">RISKS</span></h3>${listHTML(risks, 'warn')}</div>`;
    if (sections.length) {
      html += `<div class="d-section"><h3 class="d-section-title">编辑自查<span class="d-kicker">CHECKS</span></h3>${sections.map(sec => `<div class="structure-block"><h4>${esc(sec.title || '')}</h4>${listHTML(sec.items || [])}</div>`).join('')}</div>`;
    }
    html += `<div class="drawer-footer"><button class="outline-btn" type="button" data-action="copy" data-copy="${esc(summarize)}">${ICON.copy}复制选题摘要</button><span class="tiny">${it.origin === 'live' ? '自动发现：来源链接来自检索索引，须打开原文核对后才能写成稿。' : '评分与判断为编辑辅助，不替代原文核对与终审。'}</span></div>`;
    return html;
  }
  function openDrawer(id, opts) {
    const it = ITEMS.find(x => x.id === id);
    if (!it) { toast('这条选题已不在今日快照中'); if (!(opts && opts.fromRoute)) history.replaceState(null, '', state.brand === 'all' ? '#/' : '#/brand/' + state.brand); return; }
    state.activeId = id;
    if (!(opts && opts.fromRoute) && !(opts && opts.keepFocus)) state.lastFocus = document.activeElement;
    const body = $('#drawerBody');
    body.setAttribute('style', brandStyle(it.brand));
    body.innerHTML = drawerHTML(it);
    body.scrollTop = 0;
    const drawer = $('#drawer'), scrim = $('#drawerScrim');
    drawer.classList.add('open'); drawer.setAttribute('aria-hidden', 'false');
    scrim.classList.add('open');
    state.ui.drawer = true; syncLock();
    requestAnimationFrame(() => { const btn = drawer.querySelector('.drawer-close'); if (btn) btn.focus({ preventScroll: true }); });
  }
  function closeDrawer(restoreHash) {
    if (!state.ui.drawer) return;
    const drawer = $('#drawer'), scrim = $('#drawerScrim');
    drawer.classList.remove('open'); drawer.setAttribute('aria-hidden', 'true'); scrim.classList.remove('open');
    state.ui.drawer = false; syncLock();
    if (restoreHash !== false && /^#\/item\//.test(location.hash)) {
      const target = state.brand === 'all' ? '#/' : '#/brand/' + state.brand;
      history.replaceState(null, '', target);
    }
    if (state.lastFocus && document.contains(state.lastFocus)) { try { state.lastFocus.focus({ preventScroll: true }); } catch (e) { /* noop */ } }
    state.lastFocus = null;
  }

  /* ------------------------------ 弹窗内容 ------------------------------ */
  function briefPlainText() {
    const lines = [`三线 · 今日扫描简报 · ${DATA.date} ${DATA.weekday || ''}`, `${DATA.runLabel || ''} · ${scanStatusText()} · 更新 ${updateTime(DATA.generatedAt)}`];
    ORDER.forEach(id => {
      const r = BRAND_RUNS[id] || {};
      lines.push('', `【${brandName(id)}】${r.brief ? '今日已扫描' : '人工基线'}`);
      if (r.verdict) lines.push(r.verdict);
      if (r.brief && r.brief.ruleNote) lines.push(r.brief.ruleNote);
    });
    lines.push('', '注：每天按账号规则独立扫描，不绑定发稿日；自动新增只进线索池待核，编辑判断不替代原文核对与终审。');
    return lines.join('\n');
  }
  function briefHTML() {
    const top = `<p class="modal-lede">把每天按规则扫描的结果压成一页：三个品牌今天扫到了什么、哪些只是待核线索、哪些边界不能越过。是否写、何时写，由编辑另行判断。</p><div class="brief-top"><span class="brief-pill">${esc(fullDate(DATA.date))} ${esc(DATA.weekday || weekdayOf(DATA.date))}</span><span class="brief-pill">${esc(DATA.runLabel || '每日扫描')}</span><span class="brief-pill">${esc(scanStatusText())}</span></div>`;
    const brands = ORDER.map(id => {
      const b = brandOf(id), r = BRAND_RUNS[id] || {};
      const scan = scanStateOf(r);
      return `<div class="brief-brand" style="${brandStyle(id)}"><div class="brief-brand-head"><span class="brand-dot"></span><strong>${esc(brandName(id))}</strong><span class="scan-flag ${scan.on ? 'on' : ''}"><i></i>${esc(scan.label)}</span></div><p>${esc(r.verdict || b.tagline || '')}</p><p class="small">${esc((r.brief && r.brief.ruleNote) || '人工基线研判；每日自动扫描开启后，将按账号规则独立给出初筛。')}</p></div>`;
    }).join('');
    return top + brands + `<div class="brief-note">${esc(SITE.truthPolicy || '抓取失败不补写；未打开原文的条目标“待核原件”。')} ${esc(SITE.aiPolicy || 'AI 相关条目在入库前剔除。')}</div><div style="margin-top:14px"><button class="outline-btn" type="button" data-action="copy" data-copy="${esc(briefPlainText())}">${ICON.copy}复制文字版简报</button></div>`;
  }
  function archiveHTML() {
    const days = archiveDays();
    if (!days.length) return '<div class="empty-state"><div class="empty-mark">' + ICON.empty + '</div><h3>还没有历史归档</h3><p>第一轮云端扫描完成后，这里会按天留下快照与摘要。</p></div>';
    const today = beijingToday();
    const readyCount = days.filter(d => d.available).length;
    return `<p class="modal-lede">每天 07:30（北京时间）在云端自动扫描，保留<strong> 当天最新 + 前 7 天 </strong>。点任意一天，就打开那一天的完整选题台快照；未运行、失败或缺失的日期如实标记，不补写、不拿其他日期的内容代填。</p><div class="archive-meta"><span>当前窗口 ${esc(days[days.length - 1].date)} → ${esc(days[0].date)}</span><span>已有完整快照 <b>${readyCount}/8</b> 天</span></div><div class="archive-list">${days.map(d => {
      const st = ARCH_STATUS[d.status] || '已记录';
      const tag = d.date === DATA.date ? '<span class="archive-today">当前查看</span>' : (d.date === today ? '<span class="archive-today">今天</span>' : '');
      if (!d.available) {
        return `<article class="archive-item archive-missing"><div class="archive-head"><span class="archive-date">${esc(fullDate(d.date) || d.date)}</span><span class="archive-weekday">${esc(d.weekday || weekdayOf(d.date))}</span>${tag}<span class="arch-status missing">${esc(st)}</span></div><p class="archive-note">当天没有生成快照，系统不会拿其他日期的内容补写。等当天 07:30 云端任务跑完后，这里会出现完整快照。</p></article>`;
      }
      const sums = ORDER.filter(id => d.lines && d.lines[id]).map(id => `<li><span class="archive-brand" style="${brandStyle(id)}">${esc(brandName(id))}</span><span>${esc(d.lines[id])}</span></li>`).join('');
      return `<a class="archive-item archive-link ${d.date === DATA.date ? 'is-current' : ''}" href="${esc(dayHref(d.date))}"><div class="archive-head"><span class="archive-date">${esc(fullDate(d.date) || d.date)}</span><span class="archive-weekday">${esc(d.weekday || weekdayOf(d.date))}</span>${tag}<span class="arch-status ${esc(d.status || '')}">${esc(st)}</span></div>${sums ? `<ul class="archive-sums">${sums}</ul>` : ''}<span class="archive-jump">打开 ${esc(mmdd(d.date))} 完整快照 ${ICON.arrow}</span></a>`;
    }).join('')}</div>`;
  }
  function guideHTML() {
    const steps = [
      ['先看日期条', '每天 07:30 云端自动扫描；页面顶部保留当天最新 + 前 7 天，随时点开任意一天回看完整快照。'],
      ['再看编辑研判', '编辑研判卡是参考站迁移的人工基线；自动扫描新增只进线索池，不会直接变成成稿。'],
      ['点开看证据', '每条都给出：编辑判断、为什么是现在、角度与写法、来源链、证据闸门、下一步与风险。'],
      ['最后切换状态', '备选 / 待补是正在排队的线索池；暂缓写清为什么等；归档只留明确不做的题，默认隐藏。']
    ].map(([t, d], i) => `<div class="guide-step"><span class="num">${i + 1}</span><h3>${t}</h3><p>${d}</p></div>`).join('');
    const legend = [
      ['成稿卡', '倍迪瑞：编辑研判认为证据较齐的线索；是否写稿仍以原文与编辑复核为准。'],
      ['候选卡位', '新果社：有潜力的备稿，但可能仍缺第二采写链；不能当已过审稿。'],
      ['今日卡位', '偏爱：参考站迁移的人工研判样本；不是自动扫描的产出，也不代表今天必须发稿。'],
      ['备选 / 待补', '线索池：方向可跟，评分、来源、写法或时令至少一项未定。'],
      ['暂缓', '如“超级奶奶”类题：窗口、同题或写法冲突，先放着等条件变化。'],
      ['归档', '明确排除：过期、重复、入口不符或过不了闸门。'],
      ['自动发现', '系统从检索索引新增的线索，只入线索池待核原文；不会自动成为成稿卡。'],
      ['延续', '前一天的自动初筛线索带到今天，降级为待复核；不会沿用昨天的判断。']
    ].map(([k, v]) => `<li><b>${k}</b><span>${v}</span></li>`).join('');
    return `<p class="modal-lede">这张选题台不是“更多新闻”，而是把热点变成可执行的选题判断：什么能做、什么不能做、还缺什么。</p><div class="guide-steps">${steps}</div><h3 style="font-family:var(--font-display);font-size:19px;margin:0 0 8px">状态与标签的意思</h3><ul class="legend-list">${legend}</ul><div class="rule-box"><h3>三条底线</h3><p>1. 先核源，再判断：没有打开原文的条目只作线索，来源链接标为索引。<br>2. AI 相关在入库前剔除，不进入候选、历史摘要或计数。<br>3. 自动扫描不伪造成功：探针失败照实写失败，前一天候选降级为待复核。</p></div>`;
  }
  function systemHTML() {
    const probes = Array.isArray(DATA.probes) ? DATA.probes : [];
    const failed = probes.filter(p => p.status === 'timeout' || p.status === 'error').length;
    const cards = `<div class="sys-grid"><div class="sys-card"><span class="k">Schedule</span><b>每天 07:30</b><small>北京时间 · GitHub Actions 云端定时运行，不依赖你的电脑或浏览器</small></div><div class="sys-card"><span class="k">Latest</span><b>${esc(DATA.date || '—')} · ${esc(scanStatusText())}</b><small>${esc(DATA.runLabel || '')}${DATA.generatedAt ? ' · 写入 ' + esc(updateTime(DATA.generatedAt)) : ''}</small></div><div class="sys-card"><span class="k">Pipeline</span><b>360资讯 → 必应网页 / Google 新闻 RSS 兜底 → 规则匹配 → AI 剔除 → 去重</b><small>${probes.length ? `${probes.length} 个探针，${failed} 个失败；` : ''}结果先入线索池待核原文，不入成稿卡</small></div><div class="sys-card"><span class="k">AI Policy</span><b>入库前剔除</b><small>人工智能、大模型、机器人、算力、AI 应用等关键词命中即不进候选</small></div></div>`;
    let table = '';
    if (probes.length) {
      const rows = probes.map(p => {
        const st = PROBE_STATUS[p.status] || p.status || '—';
        const bad = p.status === 'timeout' || p.status === 'error';
        const zero = !bad && (p.fetched || 0) === 0;
        return `<tr class="${bad ? 'failed' : ''}"><td>${esc(brandName(p.brand))}</td><td>${esc(p.label || p.query || '')}${p.error ? `<span class="probe-error">${esc(p.error)}</span>` : ''}</td><td><span class="probe-status ${bad ? 'err' : (zero ? 'zero' : '')}">${esc(st)}</span></td><td>${p.fetched == null ? '—' : p.fetched}</td><td>${p.aiDropped == null ? '—' : p.aiDropped}</td><td>${p.matched == null ? '—' : p.matched}</td><td>${p.durationMs == null ? '—' : Math.round(p.durationMs / 100) / 10 + 's'}</td></tr>`;
      }).join('');
      table = `<h3 style="font-family:var(--font-display);font-size:19px;margin:4px 0 0">逐探针日志</h3><div class="probe-wrap"><table class="probe-table"><thead><tr><th>品牌</th><th>检索式 / 探针</th><th>状态</th><th>抓取</th><th>AI 剔除</th><th>命中</th><th>用时</th></tr></thead><tbody>${rows}</tbody></table></div>`;
    } else {
      table = `<div class="brief-note" style="margin:0 0 16px">${esc(DATA.date || '今日')}展示的是人工基线（参考站复核后的判断与线索）。下一轮 07:30 自动扫描开始后，这里会显示每个探针的抓取、剔除与失败日志；扫描结果只新增到线索池，不会覆盖人工判断。</div>`;
    }
    const links = `<div class="cloud-links"><a class="outline-btn" href="${REPO_URL}/actions" target="_blank" rel="noopener">查看云端运行记录 ${ICON.ext}</a><button class="outline-btn" type="button" data-action="copy" data-copy="${esc(REPO_URL)}">${ICON.copy}复制云端仓库地址</button></div>`;
    const foot = `<p class="fine-print">每天北京时间 07:30 由 GitHub Actions 抓取公开索引并写出当天快照；打开本页时会带缓存校验拉取最新一期和前 7 天归档，所以链接始终展示最新可用的内容。云端调度可能有几分钟延迟；未运行、失败或缺失的日期会如实显示，不补写、不拿旧内容代填。昨日自动初筛线索会在新的一天降级为“延续备选 · 待复核”，只入线索池，不替你判断成稿。</p>`;
    return `<p class="modal-lede">更新不靠你打开页面，也不靠你的电脑开机。云端每天 07:30 自动完成：抓取 → 规则过滤 AI → 去重 → 入线索池 → 写快照。每天按同一套账号规则独立扫描，不判断今天是不是发稿日；这里能看到它最近一次运行与每个探针的结果。</p>${cards}${table}${links}${foot}`;
  }
  const MODAL_META = {
    brief: { eyebrow: '今日扫描简报 / DAILY BRIEF', title: '一页看完今天扫到了什么', builder: briefHTML },
    archive: { eyebrow: '历史归档 / ARCHIVE', title: '最近 8 天，都留痕可查', builder: archiveHTML },
    guide: { eyebrow: '使用说明 / FIELD GUIDE', title: '怎么用这张选题台', builder: guideHTML },
    system: { eyebrow: '扫描与自动化 / AUTOMATION', title: '每天 07:30，云端自己更新', builder: systemHTML }
  };
  function openModal(kind) {
    const meta = MODAL_META[kind]; if (!meta || !OK) return;
    closeSidebar();
    state.lastFocus = document.activeElement;
    const backdrop = $('#modalBackdrop'), panel = $('#modalPanel');
    $('#modalEyebrow').textContent = meta.eyebrow;
    $('#modalTitle').textContent = meta.title;
    $('#modalBody').innerHTML = meta.builder();
    $('#modalBody').scrollTop = 0;
    backdrop.hidden = false;
    state.ui.modal = kind; syncLock();
    requestAnimationFrame(() => panel.focus({ preventScroll: true }));
  }
  function closeModal() {
    if (!state.ui.modal) return;
    const backdrop = $('#modalBackdrop');
    backdrop.hidden = true;
    state.ui.modal = null; syncLock();
    if (state.lastFocus && document.contains(state.lastFocus)) { try { state.lastFocus.focus({ preventScroll: true }); } catch (e) { /* noop */ } }
    state.lastFocus = null;
  }

  /* ------------------------------ 侧栏 / 锁定 / 复制 ------------------------------ */
  function syncLock() {
    const locked = !!(state.ui.sidebar || state.ui.drawer || state.ui.modal);
    document.body.classList.toggle('locked', locked);
  }
  function openSidebar() { state.ui.sidebar = true; document.body.classList.add('sidebar-open'); syncLock(); }
  function closeSidebar() { state.ui.sidebar = false; document.body.classList.remove('sidebar-open'); syncLock(); }
  let toastTimer = null;
  function toast(msg) {
    const t = $('#toast'); if (!t) return;
    t.textContent = msg; t.classList.add('show');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove('show'), 2200);
  }
  async function copyText(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); }
      else {
        const ta = document.createElement('textarea'); ta.value = text; ta.setAttribute('readonly', '');
        ta.style.position = 'fixed'; ta.style.top = '-1000px'; ta.style.opacity = '0';
        document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove();
      }
      toast('已复制到剪贴板');
    } catch (e) { toast('复制失败，请手动选择文本'); }
  }

  /* ------------------------------ 路由与事件 ------------------------------ */
  function goBrand(id, opts) {
    if (id !== 'all' && !BRANDS[id]) id = 'all';
    closeDrawer(false); closeModal(); closeSidebar();
    state.brand = id;
    state.status = defaultStatusFor(id); state.category = 'all'; state.q = ''; state.sort = 'default';
    renderApp();
    renderChrome();
    if (!(opts && opts.noScroll)) { try { window.scrollTo({ top: 0, behavior: 'auto' }); } catch (e) { window.scrollTo(0, 0); } }
  }
  function handleRoute() {
    const raw = location.hash.replace(/^#\/?/, '');
    if (raw.indexOf('brand/') === 0) {
      const id = decodeURIComponent(raw.slice('brand/'.length).split(/[?/]/)[0]);
      if (BRANDS[id]) { goBrand(id); return; }
    }
    if (raw.indexOf('item/') === 0) {
      const id = decodeURIComponent(raw.slice('item/'.length));
      if (!state.appRendered) { goBrand('all', { noScroll: true }); }
      if (state.ui.drawer && state.activeId === id) return;
      openDrawer(id, { fromRoute: true });
      return;
    }
    goBrand('all');
  }
  function closeDrawerAndSync() { closeDrawer(true); }

  function bindEvents() {
    const root = $('#app');
    if (root) {
      root.addEventListener('input', e => {
        if (e.target && e.target.id === 'searchInput') {
          state.q = e.target.value;
          const clear = $('.search-clear', root); if (clear) clear.hidden = !state.q;
          renderGridOnly();
        }
      });
      root.addEventListener('change', e => {
        if (e.target && e.target.id === 'sortSelect') { state.sort = e.target.value; renderGridOnly(); }
      });
    }
    document.addEventListener('click', e => {
      const link = e.target.closest('a[href^="#/"]');
      if (link && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey) {
        const href = link.getAttribute('href');
        if (href === location.hash || (href === '#/' && (location.hash === '' || location.hash === '#/'))) {
          e.preventDefault();
          closeSidebar();
          if (href === '#/') goBrand('all'); else handleRoute();
          return;
        }
      }
      const t = e.target.closest('[data-action]');
      if (!t) return;
      const action = t.dataset.action;
      if (action === 'open-sidebar') { openSidebar(); return; }
      if (action === 'close-sidebar') { closeSidebar(); return; }
      if (action === 'close-drawer') { closeDrawer(true); return; }
      if (action === 'close-modal') { closeModal(); return; }
      if (action === 'archive') { openModal('archive'); return; }
      if (action === 'guide') { openModal('guide'); return; }
      if (action === 'system') { openModal('system'); return; }
      if (action === 'brief') { openModal('brief'); return; }
      if (action === 'copy') { copyText(t.dataset.copy || ''); return; }
      if (action === 'tab') { state.status = t.dataset.status || 'action'; state.q = ''; state.category = 'all'; renderApp(); return; }
      if (action === 'category') { state.category = t.dataset.category || 'all'; renderApp(); return; }
      if (action === 'jump-status') { state.status = t.dataset.status || 'action'; state.q = ''; state.category = 'all'; renderApp(); return; }
      if (action === 'clear-search') {
        state.q = '';
        const input = $('#searchInput');
        if (input) { input.value = ''; input.focus(); const clear = $('.search-clear'); if (clear) clear.hidden = true; }
        renderGridOnly(); return;
      }
      if (action === 'clear-filters') {
        state.q = ''; state.category = 'all'; state.sort = 'default';
        renderApp(); return;
      }
    });
    const backdrop = $('#modalBackdrop');
    if (backdrop) backdrop.addEventListener('click', e => { if (e.target === backdrop) closeModal(); });
    window.addEventListener('hashchange', handleRoute);
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape') {
        if (state.ui.modal) { closeModal(); return; }
        if (state.ui.drawer) { closeDrawer(true); return; }
        if (state.ui.sidebar) { closeSidebar(); return; }
      }
      if (e.key === 'Tab') {
        let scope = null;
        if (state.ui.modal) scope = $('#modalPanel');
        else if (state.ui.drawer) scope = $('#drawer');
        if (!scope) return;
        const f = $$('a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])', scope).filter(el => el.offsetParent !== null || el === document.activeElement);
        if (!f.length) return;
        const first = f[0], last = f[f.length - 1];
        if (!scope.contains(document.activeElement)) { e.preventDefault(); first.focus(); return; }
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    });
  }

  /* ------------------------------ 启动 ------------------------------ */
  async function fetchJSON(url) {
    try {
      const res = await fetch(url, { cache: 'no-store' });
      if (!res.ok) return null;
      return await res.json();
    } catch (e) { return null; }
  }
  async function hydrate() {
    // 先用嵌入的最新快照秒开；再从云端无缓存校验，拉到更新就原地换新。
    applyData(window.RADAR_DATA || {});
    if (!window.fetch || location.protocol === 'file:') return;
    const stamp = Date.now();
    const [index, manifest] = await Promise.all([
      fetchJSON('data/index.json?v=' + stamp),
      fetchJSON('data/manifest.json?v=' + stamp)
    ]);
    if (manifest && Array.isArray(manifest.days)) {
      ARCHIVE_META = manifest;
      ARCHIVE.meta = manifest;
    } else if (index && index.generatedAt) {
      ARCHIVE_META = { schemaVersion: 1, windowDays: 8, latestDate: index.date, updatedAt: index.generatedAt, days: [] };
      ARCHIVE.meta = ARCHIVE_META;
    }
    const latestId = (manifest && manifest.latestDate) || (index && index.latestDate) || '';
    let latestRec = null;
    if (latestId) latestRec = await fetchJSON('data/days/' + latestId + '.json?v=' + stamp);
    if (!latestRec && index) {
      // index.json 本身可能包含完整快照（兼容测试环境）；否则回退 snapshot.json
      latestRec = Array.isArray(index.items) ? index : null;
    }
    if (!latestRec) latestRec = await fetchJSON('data/snapshot.json?v=' + stamp);
    if (latestRec && Array.isArray(latestRec.items)) TODAY_DATA = latestRec;
    else TODAY_DATA = window.RADAR_DATA || window.RADAR_SNAPSHOT || null;
    let rec = TODAY_DATA;
    const req = requestedDate();
    if (req && (!rec || req !== rec.date)) {
      const entry = manifestEntry(req);
      const canTry = !manifestEntry(req) || entry.available;
      if (canTry) {
        const hist = await fetchJSON('data/days/' + req + '.json?v=' + stamp);
        if (hist && Array.isArray(hist.items)) {
          rec = hist;
          if (ARCHIVE && ARCHIVE.snapshots) ARCHIVE.snapshots[req] = hist;
        }
      }
    }
    if (rec) applyData(rec);
    // 若 manifest 显示今天已有快照、但快照拉取失败，则保留嵌入快照，不假装成功。
  }
  async function boot() {
    bindEvents();
    try { await hydrate(); } catch (e) { /* 网络异常时保留嵌入快照 */ }
    if (!OK) { renderApp(); return; }
    renderChrome();
    renderNavs();
    handleRoute();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
