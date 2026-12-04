// 角色共用的图表在文档内只存一份，交互状态仍各自独立。
for (const slot of document.querySelectorAll('template[data-figure-copy]')) {
  const copy = document.getElementById(slot.dataset.figureCopy).cloneNode(true);
  copy.removeAttribute('id');
  // SVG 的片段引用在整个页面按 ID 解析。副本引用自己的遮罩，包括另一身份隐藏时。
  for (const mask of copy.querySelectorAll('mask[id]')) {
    const id = mask.id;
    mask.id = id + '-' + slot.closest('section').classList.value.replaceAll(' ', '-');
    for (const group of copy.querySelectorAll(`[mask="url(#${id})"]`)) {
      group.setAttribute('mask', 'url(#' + mask.id + ')');
    }
  }
  slot.replaceWith(copy);
}

// ---------- 本地记录：身份、每张卡读到哪里。读写失败（隐私模式等）时不影响使用 ----------
const E = s => s.replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
const store = {
  get(k, d) { try { const v = localStorage.getItem('debpg.' + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem('debpg.' + k, JSON.stringify(v)); } catch (e) {} }
};
const ROLE_NAME = { city: '地市级', prov: '省级' };
const body = document.body;
const chooser = document.getElementById('chooser');

function setRole(r) {
  body.dataset.role = r;
  store.set('role', r);
  document.querySelector('#whoami b').textContent = ROLE_NAME[r];
  document.querySelectorAll('.mrole').forEach(b => b.setAttribute('aria-pressed', b.dataset.role === r));
  chooser.hidden = true;
}
chooser.addEventListener('click', e => {
  const b = e.target.closest('button.role');
  if (b) { setRole(b.dataset.role); go(); showProgress(); }
});
document.getElementById('whoami').addEventListener('click', () => { chooser.hidden = false; chooser.querySelector('button.role').focus(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !chooser.hidden && store.get('role')) chooser.hidden = true; });

// ---------- 单页路由：#w4、#w4/3（第 3 步）、#city/w4（同时指定身份） ----------
const ROUTES = [...document.querySelectorAll('.route')].map(a => a.dataset.route);
let current = null;
function parse() {
  let h = (location.hash || '#home').slice(1);
  const m = h.match(/^(city|prov)\/?(.*)$/);
  if (m) { setRole(m[1]); h = m[2] || 'home'; history.replaceState(null, '', '#' + h); }
  const [r, s] = h.split('/');
  return { route: ROUTES.includes(r) ? r : 'home', step: s ? +s - 1 : null };
}
function go() {
  const { route, step } = parse();
  document.querySelectorAll('.route').forEach(a => a.classList.toggle('show', a.dataset.route === route));
  body.dataset.route = route;
  document.querySelectorAll('.nav a').forEach(a => {
    const t = a.getAttribute('href').slice(1);
    a.classList.toggle('cur', t === route || (t === 'home' && /^[a-z][0-9]$/.test(route)));
  });
  current = document.querySelector(`article.card[data-route='${route}']`);
  if (current) {
    buildRail(current);
    const secs = visibleSteps(current);
    if (step !== null && secs[step]) secs[step].scrollIntoView({ behavior: 'instant', block: 'start' });
    else window.scrollTo({ top: 0, behavior: 'instant' });
    spy();
  } else {
    window.scrollTo({ top: 0, behavior: 'instant' });
    if (route === 'home') { showContinue(); showProgress(); }
  }
}
window.addEventListener('hashchange', go);

// ---------- 卡片左侧书签 ----------
const visibleSteps = art => [...art.querySelectorAll('section.step')].filter(s => s.offsetParent !== null);
const subsOf = sec => [...sec.querySelectorAll('.sb > h3, .sb > figure .fh b')];
const readKey = art => 'read.' + art.dataset.code;

function buildRail(art) {
  const rail = art.querySelector('.rail');
  const secs = visibleSteps(art);
  const items = secs.map((s, i) => {
    const subs = subsOf(s).map((h, j) => `<li><a href="#" data-sub="${j}">${h.textContent.replace(/^图表[〇一二三四五六七八九]+\s*/, '')}</a></li>`).join('');
    return `<li data-i="${i}"><a href="#" class="rs" data-i="${i}"><span class="ck"></span><span class="mono">${i + 1}</span>${s.querySelector('h2').textContent}</a>${subs ? `<ol class="subs">${subs}</ol>` : ''}</li>`;
  }).join('');
  rail.innerHTML = `<button type="button" class="rtoggle" aria-expanded="false"><span class="code">${art.dataset.code}</span><span class="rnow"></span><span class="caret">▾</span></button>
    <div class="rpanel"><div class="rhead"><span class="code">${art.dataset.code}</span><span class="rq">${art.dataset.q}</span></div>
    <ol class="rsteps">${items}</ol><div class="rfoot"><span class="rprog"></span><div class="bar2"><i></i></div></div></div>`;
}
document.addEventListener('click', e => {
  const t = e.target;
  const rs = t.closest('.rail a.rs');
  if (rs) { e.preventDefault(); jump(+rs.dataset.i); closeRail(); return; }
  const sub = t.closest('.rail .subs a');
  if (sub) {
    e.preventDefault();
    const i = +sub.closest('li[data-i]').dataset.i;
    const h = subsOf(visibleSteps(current)[i])[+sub.dataset.sub];
    (h.closest('figure') || h).scrollIntoView({ behavior: 'smooth', block: 'start' });
    closeRail(); return;
  }
  const tg = t.closest('.rtoggle');
  if (tg) { const r = tg.closest('.rail'); r.classList.toggle('open'); tg.setAttribute('aria-expanded', r.classList.contains('open')); return; }
  const nx = t.closest('button.next');
  if (nx) { jump(+nx.dataset.go); return; }
  const c = t.closest('button.copy[data-for]');
  if (c) { const txt = document.getElementById(c.dataset.for).textContent; copyRich(E(txt), txt, c); }
});
function jump(i) { const s = visibleSteps(current)[i]; if (s) s.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
function closeRail() { if (current) { const r = current.querySelector('.rail'); r.classList.remove('open'); r.querySelector('.rtoggle').setAttribute('aria-expanded', 'false'); } }

// 滚动时：高亮当前步、展开它的小节、标记读过的步、记住位置
let ticking = false;
window.addEventListener('scroll', () => { if (!ticking) { ticking = true; requestAnimationFrame(() => { ticking = false; spy(); }); } }, { passive: true });
function spy() {
  if (!current) return;
  const secs = visibleSteps(current);
  if (!secs.length) return;
  const line = 140, nowLine = Math.max(line, window.innerHeight * 0.35);
  let now = 0;
  secs.forEach((s, i) => { if (s.getBoundingClientRect().top <= nowLine) now = i; });
  const atEnd = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
  if (atEnd) now = secs.length - 1;
  const read = new Set(store.get(readKey(current), []));
  secs.forEach((s, i) => { if (s.getBoundingClientRect().bottom < line || (atEnd && i === now)) read.add(i); });
  store.set(readKey(current), [...read]);
  store.set('total.' + current.dataset.code, secs.length);
  store.set('last', { code: current.dataset.code, q: current.dataset.q, step: now, title: secs[now].querySelector('h2').textContent });
  const rail = current.querySelector('.rail');
  rail.querySelectorAll('li[data-i]').forEach(li => {
    const i = +li.dataset.i;
    li.classList.toggle('now', i === now);
    li.classList.toggle('done', read.has(i));
  });
  rail.querySelector('.rnow').textContent = `第 ${now + 1}/${secs.length} 步 ${secs[now].querySelector('h2').textContent}`;
  const n = [...read].filter(i => i < secs.length).length;
  rail.querySelector('.rprog').textContent = `已读 ${n}/${secs.length}`;
  rail.querySelector('.rfoot .bar2 i').style.width = (100 * n / secs.length) + '%';
}

// 首页：继续上次
function showContinue() {
  const last = store.get('last');
  document.querySelectorAll('a.cont').forEach(a => {
    if (!last || !ROUTES.includes(last.code.toLowerCase())) { a.hidden = true; return; }
    a.href = `#${last.code.toLowerCase()}/${last.step + 1}`;
    a.innerHTML = `<span class="note">继续上次</span><b><span class="code">${last.code}</span>${last.q}</b><span class="note">第 ${last.step + 1} 步 ${last.title} →</span>`;
    a.hidden = false;
  });
}

// 首页：每张卡的阅读进度
function showProgress() {
  const scope = homeScope();
  if (!scope) return;
  let done = 0, all = 0;
  scope.querySelectorAll('.crs').forEach(a => {
    const code = a.dataset.code, total = store.get('total.' + code, 5);
    const n = store.get('read.' + code, []).filter(i => i < total).length;
    all++; if (n >= total) done++;
    a.querySelector('.cprog i').style.width = (100 * n / total) + '%';
    a.querySelector('.cpt').textContent = n >= total ? '已学完' : n ? `${n}/${total} 步` : '未读';
    a.classList.toggle('read', n >= total);
  });
  const p = scope.querySelector('.catprog');
  if (p) p.textContent = done ? `已学完 ${done}/${all} 张` : `共 ${all} 张，点开任意一张开始`;
}
const homeScope = () => document.querySelector(`article[data-route='home'] .only-${body.dataset.role}`);

// 首页第一步：右边五步是一组标签，左边演示区可以换卡
function selectStep(tab, focus) {
  const walk = tab.closest('.walk2');
  const tabs = [...walk.querySelectorAll("[role='tab']")];
  for (const t of tabs) {
    const on = t === tab;
    t.setAttribute('aria-selected', on);
    t.tabIndex = on ? 0 : -1;
    t.toggleAttribute('focusgroupstart', on);
  }
  for (const p of walk.querySelectorAll("[role='tabpanel']")) {
    const on = p.getAttribute('aria-labelledby') === tab.id;
    if (on) { p.hidden = false; p.tabIndex = 0; } else { p.hidden = 'until-found'; p.removeAttribute('tabindex'); }
  }
  if (focus) tab.focus();
  tab.scrollIntoView({ block: 'nearest', inline: 'nearest', container: 'nearest' });
}
function pickCard(btn) {
  const walk = btn.closest('.walk2'), c = btn.dataset.c;
  walk.querySelectorAll('.cpick').forEach(b => b.setAttribute('aria-pressed', b === btn));
  walk.querySelectorAll('.ex[data-c], .wgo[data-c]').forEach(el => { el.hidden = el.dataset.c !== c; });
}
// 浏览器还不支持 focusgroup 时，自己处理方向键（选中跟随焦点）
const NATIVE_FOCUSGROUP = Object.hasOwn(HTMLElement.prototype, 'focusGroup');
document.addEventListener('keydown', e => {
  if (NATIVE_FOCUSGROUP) return;
  const tab = e.target.closest(".walk2 [role='tab']");
  if (!tab) return;
  const tabs = [...tab.parentElement.querySelectorAll("[role='tab']")];
  const i = tabs.indexOf(tab);
  const next = { ArrowDown: i + 1, ArrowRight: i + 1, ArrowUp: i - 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
  if (next === undefined) return;
  e.preventDefault();
  selectStep(tabs[(next + tabs.length) % tabs.length], true);
});
document.addEventListener('focusin', e => {
  const tab = e.target.closest?.(".walk2 [role='tab']");
  if (tab && tab.getAttribute('aria-selected') !== 'true') selectStep(tab, false);
});
// 页内查找命中隐藏的步骤时，同步选中对应的标签
document.addEventListener('beforematch', e => {
  const panel = e.target.closest?.(".walk2 [role='tabpanel']");
  if (panel) selectStep(document.getElementById(panel.getAttribute('aria-labelledby')), false);
});

// 首页：五步演示、换卡、滚动按钮、常见说法
document.addEventListener('click', e => {
  const tab = e.target.closest(".walk2 [role='tab']");
  if (tab) { selectStep(tab, false); return; }
  const pick = e.target.closest('.cpick');
  if (pick) { pickCard(pick); return; }
  const sc = e.target.closest('[data-scroll]');
  if (sc) { const t = homeScope().querySelector(`[data-anchor='${sc.dataset.scroll}']`); if (t) t.scrollIntoView({ behavior: 'smooth', block: 'start' }); return; }
  const chip = e.target.closest('.askchip');
  if (chip) {
    const box = homeScope().querySelector('.qsearch');
    const on = !chip.classList.contains('on');
    homeScope().querySelectorAll('.askchip').forEach(c => c.classList.remove('on'));
    chip.classList.toggle('on', on);
    box.value = on ? chip.textContent : '';
    search(on ? chip.dataset.q : '');
    if (on) homeScope().querySelector('.cat').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
});

// ---------- 搜索：只在当前身份的卡片里找；说法不同时按字的重合度匹配 ----------
const STOP = new Set('的了吗呢么怎什呀啊吧是不有没还会要能和跟与我们这那个一'.split(''));
// 领导的说法和卡片用词不一样时，换成卡片里的词再找
const SYN = [['去年', '同期'], ['同比', '同期'], ['往年', '同期'], ['扩散', '天气'], ['冷空气', '天气'], ['下雨', '降水'], ['报错', '报得准'],
  ['准不准', '报得准'], ['外地', '传来'], ['传输', '传来'], ['外来', '传来'], ['浮尘', '沙尘'], ['扬沙', '沙尘'], ['考核', '目标'], ['指标', '目标']];
function match(text, v) {
  if (!v) return true;
  if (text.includes(v)) return true;
  for (const [a, b] of SYN) if (v.includes(a) && text.includes(b)) return true;
  const chars = [...new Set([...v])].filter(c => !STOP.has(c) && c.trim());
  if (chars.length < 2) return false;
  return chars.filter(c => text.includes(c)).length / chars.length >= 0.75;
}
function search(raw) {
  const v = raw.trim().toLowerCase();
  const scope = homeScope();
  let n = 0;
  scope.querySelectorAll('.cardlink').forEach(a => {
    const hit = match(a.dataset.text.toLowerCase(), v);
    a.hidden = !hit;
    if (hit) n++;
  });
  scope.querySelectorAll('.grp').forEach(g => { g.hidden = !g.querySelector('.cardlink:not([hidden])'); });
  document.getElementById('nores').hidden = n > 0;
}
document.getElementById('q').addEventListener('input', e => {
  if (parse().route !== 'home') location.hash = '#home';
  search(e.target.value);
  if (e.target.value.trim()) homeScope().querySelector('.cat').scrollIntoView({ block: 'start' });
});
document.querySelectorAll('.qsearch').forEach(box => box.addEventListener('input', () => {
  homeScope().querySelectorAll('.askchip').forEach(c => c.classList.remove('on'));
  search(box.value);
}));

// ---------- 首页首屏：选身份的两个按钮。选完直接跳到“预报指令卡” ----------
document.addEventListener('click', e => {
  const rb = e.target.closest('.mrole');
  if (!rb) return;
  setRole(rb.dataset.role); showProgress(); showContinue();
  const t = homeScope().querySelector("[data-anchor='cards']");
  if (t) t.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
});

// ---------- 启动：没有选过身份时先请读者选择（首页首屏自带选择，不弹窗） ----------
const saved = store.get('role');
if (saved) setRole(saved);
const startRoute = (location.hash || '#home').slice(1).split('/')[0];
if (!saved && !/^#(city|prov)/.test(location.hash) && startRoute !== 'home' && startRoute !== '') { chooser.hidden = false; }
go();

// ---------- 图表与练习交互（零依赖） ----------
function flash(btn, text) { const t = btn.dataset.label || btn.textContent; btn.dataset.label = t; btn.textContent = text; setTimeout(() => { btn.textContent = t; }, 1600); }
function copyRich(html, text, btn) {
  const done = () => flash(btn, '已复制'), fail = () => flash(btn, '复制失败，请手动选中');
  const legacy = () => {   // 非 HTTPS 的内网地址没有剪贴板接口时，用选区复制，格式同样保留
    const box = document.createElement('div');
    box.contentEditable = 'true'; box.style.cssText = 'position:fixed;left:-9999px;top:0';
    box.innerHTML = html; document.body.appendChild(box);
    const r = document.createRange(); r.selectNodeContents(box);
    const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r);
    let ok = false; try { ok = document.execCommand('copy'); } catch (_) {}
    sel.removeAllRanges(); box.remove(); ok ? done() : fail();
  };
  if (window.ClipboardItem && navigator.clipboard && navigator.clipboard.write) {
    navigator.clipboard.write([new ClipboardItem({ 'text/html': new Blob([html], { type: 'text/html' }), 'text/plain': new Blob([text], { type: 'text/plain' }) })]).then(done, legacy);
  } else legacy();
}
function forPaste(t) {   // 粘到 Word、PPT 时保留边框和底色
  const c = t.cloneNode(true);
  for (const row of t.rows) {
    for (const cell of [...row.cells].reverse()) {
      if (!cell.getClientRects().length) c.rows[row.rowIndex].cells[cell.cellIndex].remove();
    }
  }
  c.setAttribute('style', 'border-collapse:collapse;font-size:10.5pt');
  c.querySelectorAll('th,td').forEach(x => { x.style.border = '1px solid #000'; x.style.padding = '2px 6px'; x.style.textAlign = 'center'; });
  return c.outerHTML;
}
function tableText(t) { return [...t.rows].map(r => [...r.cells].filter(c => c.getClientRects().length).map(c => c.innerText.replace(/\s+/g, ' ').trim()).join('\t')).join('\n'); }
document.addEventListener('click', e => {
  const t = e.target;
  const lg = t.closest('.legend .lg');
  if (lg) {
    const on = lg.getAttribute('aria-pressed') !== 'true';
    lg.setAttribute('aria-pressed', on);
    lg.closest('.chart').querySelectorAll('svg .' + lg.dataset.s).forEach(el => el.classList.toggle('off', !on));
    return;
  }
  const op = t.closest('.quiz .opt');
  if (op) {
    const q = op.closest('.quiz'), fb = q.querySelector('.qfb');
    q.querySelectorAll('.opt').forEach(b => { b.classList.remove('picked'); b.classList.toggle('right', b.dataset.ok === '1'); });
    op.classList.add('picked');
    fb.querySelector('.verdict').textContent = (op.dataset.ok === '1' ? '答对了。' : '再想想：') + op.dataset.fb;
    fb.hidden = false;
    const fig = q.closest('figure');
    if (fig) {
      const related = q.closest('article').querySelectorAll('.chart[data-reveal-group]');
      const figures = new Set([fig]);
      for (const chart of related) {
        if (chart.dataset.revealGroup === q.dataset.reveal) figures.add(chart.closest('figure'));
      }
      for (const target of figures) {
        target.classList.add('revealed');
        const selection = target.querySelector('.hit.selected');
        if (selection) readout(selection);
        for (const chart of target.querySelectorAll('.chart')) {
          const selected = stripeSelections.get(chart);
          if (selected) showStripe(chart, selected.hit, selected.index);
        }
      }
      const sc = fig.querySelector('.cscroll');
      const mark = sc && (sc.querySelector('.reveal[data-focus]') || sc.querySelector('.reveal'));
      if (mark && sc.scrollWidth > sc.clientWidth) {
        const left = q.dataset.reveal === 'w4' ? sc.scrollWidth :
          sc.scrollLeft + mark.getBoundingClientRect().left - sc.getBoundingClientRect().left - sc.clientWidth / 2;
        sc.scrollTo({ left, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' });
      }
    }
    return;
  }
  const cf = t.closest('button.copyfig');
  if (cf) {
    const fb = cf.closest('.fb'), tbs = [...fb.querySelectorAll('table')].filter(t => t.offsetParent !== null);
    if (tbs.length) copyRich(tbs.map(forPaste).join('<p></p>'), tbs.map(tableText).join('\n\n'), cf);
    else { const c = fb.cloneNode(true); c.querySelectorAll('.figtool,.note,button').forEach(x => x.remove()); copyRich(c.innerHTML, c.innerText.trim(), cf); }
    return;
  }
  const cs = t.closest('button.copysay');
  if (cs) {
    const say = cs.parentElement.previousElementSibling.cloneNode(true);
    const lab = say.querySelector('.lab'); if (lab) lab.remove();
    copyRich(say.innerHTML, say.innerText.trim(), cs);
    return;
  }
  const li = t.closest('ul.tick > li');
  if (li) {
    li.classList.toggle('done');
    const art = li.closest('article'), ul = li.parentElement, key = 'ticks:' + art.dataset.route + ':' + [...art.querySelectorAll('ul.tick')].indexOf(ul);
    store.set(key, [...ul.children].map(x => x.classList.contains('done') ? 1 : 0));
  }
});
document.querySelectorAll('article').forEach(art => art.querySelectorAll('ul.tick').forEach((ul, k) => {
  const v = store.get('ticks:' + art.dataset.route + ':' + k, []); [...ul.children].forEach((li, i) => li.classList.toggle('done', !!v[i]));
}));

const stripeSelections = new WeakMap();
const stripeData = new WeakMap();

function readout(h) {
  const chart = h.closest('.chart'), fig = chart.closest('figure');
  chart.querySelector('.readout').textContent = h.dataset.tip + (fig.classList.contains('revealed') ? h.dataset.after || '' : '');
  if (chart.dataset.chart === 'w4') return;
  chart.querySelector('.hit.selected')?.classList.remove('selected');
  h.classList.add('selected');
  const box = h.getBBox(), svg = h.ownerSVGElement;
  drawCursor(svg, box.x + box.width / 2, box.y, box.height);
}

function drawCursor(svg, x, y, height) {
  let line = svg.querySelector('.time-cursor');
  if (!line) {
    line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
    line.setAttribute('class', 'time-cursor');
    svg.append(line);
  }
  line.setAttribute('x1', x);
  line.setAttribute('x2', x);
  line.setAttribute('y1', y);
  line.setAttribute('y2', y + height);
}

// 整个图区都可以点选。热力带先按纵坐标选城市，再按横坐标取最近时刻。
function nearestHour(svg, clientX, clientY) {
  const point = new DOMPoint(clientX, clientY).matrixTransform(svg.getScreenCTM().inverse());
  let nearest, yMin = Infinity, xMin = Infinity;
  for (const hit of svg.querySelectorAll('.hit')) {
    const box = hit.getBBox();
    const dy = Math.max(box.y - point.y, point.y - box.y - box.height, 0);
    const dx = Math.abs(point.x - box.x - box.width / 2);
    if (dy < yMin || (dy === yMin && dx < xMin)) {
      nearest = hit; yMin = dy; xMin = dx;
    }
  }
  return nearest;
}
document.addEventListener('mouseover', e => {
  const hit = e.target.closest('svg .hit[data-tip]');
  if (hit) readout(hit);
});
document.addEventListener('click', e => {
  const step = e.target.closest('.hour-step button');
  if (step) {
    const chart = step.closest('.chart'), svg = chart.querySelector('.cscroll svg');
    const current = svg.querySelector('.hit.selected') || svg.querySelector('.hit');
    const row = [...svg.querySelectorAll('.hit')].filter(hit => hit.getAttribute('y') === current.getAttribute('y'));
    const index = Math.max(0, Math.min(row.length - 1, row.indexOf(current) + Number(step.dataset.step)));
    const hit = row[index];
    hit.scrollIntoView({block:'nearest', inline:'nearest', behavior:'instant'});
    readout(hit);
    return;
  }
  const svg = e.target.closest('.cscroll > svg');
  if (!svg) return;
  const hit = svg.closest('.chart').dataset.chart === 'w4' ? e.target.closest('.hit') : nearestHour(svg, e.clientX, e.clientY);
  if (hit) readout(hit);
});

document.addEventListener('click', function wk_select(event) {
  if (event.target.closest('.quiz[data-reveal^="wk_"] .opt')) {
    const figure = event.target.closest('figure');
    for (const hit of figure.querySelectorAll('.hit.selected')) {
      if (hit.getClientRects().length) readout(hit);
    }
    return;
  }
  const choice = event.target.closest('[data-wk-pick]');
  if (!choice) return;
  const picker = choice.closest('.wk_picker');
  const key = choice.dataset.wkPick;
  for (const button of picker.querySelectorAll('button[data-wk-pick]')) {
    button.setAttribute('aria-pressed', String(button.dataset.wkPick === key));
  }
  for (const cell of picker.querySelectorAll('td[data-wk-pick]')) {
    cell.classList.toggle('wk_active', cell.dataset.wkPick === key);
  }
  for (const panel of picker.querySelectorAll('[data-wk-panel]')) {
    panel.hidden = panel.dataset.wkPanel !== key;
    const hit = !panel.hidden && panel.querySelector('.hit.selected');
    if (hit) readout(hit);
  }
});

// 月卡的筛选器只切换同一图组内的数据，切换指标时保留各自选中的模式。
document.addEventListener('change', event => {
  const select = event.target.closest('select[data-mo-select]');
  if (!select) return;
  const key = select.dataset.moSelect;
  const scope = select.closest('.mo_models') || select.closest('figure');
  scope.querySelectorAll('[data-mo-' + key + ']').forEach(panel => {
    panel.hidden = panel.getAttribute('data-mo-' + key) !== select.value;
  });
});

function mo_annualMean(total, elapsed, days, remaining, target) {
  const mean = (total + remaining * days) / (elapsed + days);
  return {mean, meets: mean <= target};
}

function mo_updateSlider(input) {
  const values = input.dataset;
  const result = mo_annualMean(+values.total, +values.elapsed, +values.days, input.valueAsNumber, +values.target);
  const units = ' μg/m³';
  input.setAttribute('aria-valuetext', input.value + units);
  const formatter = new Intl.NumberFormat('zh-CN', {minimumFractionDigits: 2, maximumFractionDigits: 2, roundingMode: 'halfEven'});
  let shown = formatter.format(result.mean);
  if (shown === formatter.format(+values.target) && result.mean !== +values.target) {
    shown = new Intl.NumberFormat('zh-CN', {maximumFractionDigits: 6, roundingMode: 'halfEven'}).format(result.mean);
  }
  input.closest('.mo_slider').querySelector('output').textContent =
    '剩余日均 ' + input.value + units + '，全年均值 ' + shown + units +
    '，' + (result.meets ? '达标' : '超过目标') + '（按未修约值判断）。';
}

document.querySelectorAll('.mo_slider input').forEach(input => {
  mo_updateSlider(input);
  input.addEventListener('input', () => mo_updateSlider(input));
});

// 将含答案的原文移出文档，复制富文本、打开追问或切换身份时也只会得到当前内容。
document.querySelectorAll('.quiz[data-reveal^="mo_"]').forEach(quiz => {
  const article = quiz.closest('article');
  const saved = new Map();
  for (const node of article.querySelectorAll('.mo_gated, .say')) {
    saved.set(node, [...node.childNodes]);
    node.textContent = node.matches('.say') ? article.querySelector('[data-mo-preview]').dataset.moPreview :
      '完成本卡图表练习后显示';
  }
  quiz.addEventListener('click', event => {
    if (!event.target.closest('.opt')) return;
    for (const [node, children] of saved) node.replaceChildren(...children);
    saved.clear();
  });
});

// 触屏由点按选点，忽略横滑后浏览器合成的悬停，避免覆盖刚选中的日期。
document.querySelectorAll('.chart[data-chart^="mo_"] .cscroll').forEach(scroll => {
  scroll.addEventListener('mouseover', event => {
    if (matchMedia('(hover: none)').matches) event.stopPropagation();
  });
});

document.addEventListener('change', event => {
  const select = event.target.closest('.pr_switch > label > select');
  if (select) {
    const panels = select.closest('.pr_switch').querySelectorAll(':scope > .pr_panel');
    panels.forEach((panel, index) => { panel.hidden = index !== select.selectedIndex; });
  }
});

// 每条色带只保留一个热区，读数与光标共用同一个小时下标。
function showStripe(chart, hit, index) {
  if (!stripeData.has(chart)) {
    stripeData.set(chart, JSON.parse(chart.querySelector('.stripe-data').textContent));
  }
  const data = stripeData.get(chart);
  const [name, values, kinds, notes] = data.rows[Number(hit.dataset.row)];
  index = Math.max(0, Math.min(values.length - 1, index));
  const fields = [].concat(values[index]);
  let field = 0;
  const reading = data.formats[kinds[index]].replace(/\{\}/g, () => fields[field++]);
  const after = chart.closest('figure').classList.contains('revealed') && notes.length
    ? data.details[notes[index]] : '';
  chart.querySelector('.readout').textContent = [data.times[index], name, reading].filter(Boolean).join('　') + after;
  stripeSelections.set(chart, {hit, index});
  const b = hit.getBBox();
  drawCursor(hit.ownerSVGElement, b.x + (index + .5) * b.width / values.length, b.y, b.height);
}

function pickStripe(chart, hit, point) {
  const box = hit.getBBox();
  const count = Number(hit.dataset.count);
  showStripe(chart, hit, Math.floor((point.x - box.x) * count / box.width));
}

document.addEventListener('mousemove', event => {
  const hit = event.target.closest('.stripe-hit');
  if (!hit || matchMedia('(hover: none)').matches) return;
  const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(hit.ownerSVGElement.getScreenCTM().inverse());
  pickStripe(hit.closest('.chart'), hit, point);
});

// 行被隐藏后，触摸选点和逐小时步进仅在仍显示的行内进行。
document.addEventListener('click', event => {
  const chart = event.target.closest('.chart');
  if (!chart || !(chart.dataset.chart.startsWith('pr_') || chart.querySelector('.stripe-data'))) return;
  const step = event.target.closest('.hour-step button');
  const svg = chart.querySelector('.cscroll > svg');
  if (!step && !svg.contains(event.target)) return;
  event.stopImmediatePropagation();
  if (chart.querySelector('.stripe-data')) {
    const rows = [...svg.querySelectorAll('.stripe-hit')].filter(hit => !hit.closest('.off'));
    if (!rows.length) return;
    if (step) {
      const selected = stripeSelections.get(chart);
      const current = selected && rows.includes(selected.hit) ? selected : {hit: rows[0], index: 0};
      showStripe(chart, current.hit, current.index + Number(step.dataset.step));
      svg.querySelector('.time-cursor').scrollIntoView({block:'nearest', inline:'nearest', behavior:'instant'});
    } else {
      const pt = new DOMPoint(event.clientX, event.clientY).matrixTransform(svg.getScreenCTM().inverse());
      const distance = row => {
        const box = row.getBBox();
        return Math.max(0, box.y - pt.y, pt.y - box.y - box.height);
      };
      pickStripe(chart, rows.reduce((a,b) => distance(a) <= distance(b) ? a : b), pt);
    }
    return;
  }
  const target = event.target.closest('.hit');
  if (target && !target.closest('.off')) {
    readout(target);
    return;
  }
  const hits = [...svg.querySelectorAll('.hit')].filter(hit => !hit.closest('.off'));
  if (!hits.length) return;
  let hit;
  if (step) {
    const current = hits.find(el => el.classList.contains('selected')) || hits[0];
    const row = hits.filter(el => el.getAttribute('y') === current.getAttribute('y'));
    hit = row[Math.max(0, Math.min(row.length-1, row.indexOf(current) + Number(step.dataset.step)))];
    hit.scrollIntoView({block:'nearest', inline:'nearest', behavior:'instant'});
  } else {
    const pt = new DOMPoint(event.clientX, event.clientY).matrixTransform(svg.getScreenCTM().inverse());
    let bestY = Infinity, bestX = Infinity;
    for (const candidate of hits) {
      const box = candidate.getBBox();
      const y = Math.max(0, box.y - pt.y, pt.y - box.y - box.height);
      const x = Math.abs(pt.x - box.x - box.width/2);
      if (y < bestY || (y === bestY && x < bestX)) {
        hit = candidate; bestY = y; bestX = x;
      }
    }
  }
  readout(hit);
}, true);

// 触屏浏览器点按后可能补发另一格的 mouseover，保留实际点按的读数。
document.addEventListener('mouseover', event => {
  if (matchMedia('(hover: none)').matches && event.target.closest('.chart[data-chart^="pr_"] .hit')) {
    event.stopImmediatePropagation();
  }
}, true);
