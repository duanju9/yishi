/* 知枝 · 前端 */
(function () {
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  let S = { profile: null, branches: [], nodes: [], links: [], events: [] };
  let health = null;
  let layerFilter = 'all';
  let current = 'tree';

  // 前端出错别静默：至少弹一条 toast，用户在页面里就能看到是哪一步坏了。
  // 限次，避免一个连环错误把页面刷成 toast 墙。
  let errShown = 0;
  const errOnce = (msg) => {
    if (errShown >= 3) return;
    errShown += 1;
    try { toast(msg, true); } catch (_) { /* toast 还没就绪 */ }
  };
  addEventListener('error', (e) => errOnce('脚本错误：' + ((e && e.message) || '未知')));
  addEventListener('unhandledrejection', (e) =>
    errOnce('请求失败：' + ((e.reason && e.reason.message) || e.reason || '未知')));

  const etagCache = new Map();
  async function api(path, body) {
    const isGet = body === undefined;
    const opt = isGet ? { headers: {} } : {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    };
    const hit = isGet ? etagCache.get(path) : null;
    if (hit && hit.etag) opt.headers['If-None-Match'] = hit.etag;
    const r = await fetch(path, opt);
    if (r.status === 304 && hit) return hit.data;   // 没变就不重传、不重绘
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const data = await r.json();
    if (isGet) {
      const etag = r.headers.get('ETag');
      if (etag) etagCache.set(path, { etag, data });
    }
    return data;
  }

  function toast(msg, err) {
    const t = document.createElement('div');
    t.className = 'toast' + (err ? ' err' : '');
    t.textContent = msg;
    $('#toasts').appendChild(t);
    setTimeout(() => {
      t.style.transition = 'opacity .4s, transform .4s';
      t.style.opacity = '0'; t.style.transform = 'translateY(8px)';
      setTimeout(() => t.remove(), 420);
    }, 3200);
  }

  /* ─────────────────────────────────────────── 状态 */
  async function loadState() {
    S = await api('/api/state');
    health = null;
    paintRail();
  }
  async function loadHealth() {
    if (!health) health = await api('/api/health');
    return health;
  }

  function paintRail() {
    const deep = S.nodes.filter((n) => n.layer === 'deep').length;
    const unused = S.nodes.filter((n) => !n.usedCount).length;
    $('#rail-deep').textContent = deep;
    $('#rail-unused').textContent = unused;
    $('#nav-tree-count').textContent = S.nodes.length;
    $('#nav-fav-count').textContent = S.nodes.reduce((a, n) => a + (n.sources || []).length, 0);
    $('#tree-sub').textContent =
      `${S.branches.length} 根枝 · ${S.nodes.length} 个知识点 · 压缩自 ${S.nodes.reduce((a, n) => a + (n.sources || []).length, 0)} 条收藏`;
  }

  /* ─────────────────────────────────────────── 树 */
  /* ─────────────────────────────────────────── 复习提醒 */
  async function paintDue() {
    const bar = $('#due-bar');
    if (!bar) return;
    let d = { due: [] };
    try { d = await api('/api/reminders'); } catch (e) { return; }
    const due = d.due || [];
    if (!due.length) { bar.innerHTML = ''; bar.className = 'due-bar'; return; }
    const practical = due.filter((x) => x.kind === 'practical').length;
    const curious = due.length - practical;
    bar.className = 'due-bar show';
    bar.innerHTML = `
      <div class="db-head">
        <b>回来先看这几条</b>
        <em>${practical ? practical + ' 条马上用得上' : ''}${practical && curious ? ' · ' : ''}${curious ? curious + ' 条想知道' : ''}</em>
      </div>
      <div class="db-list">
        ${due.slice(0, 3).map((x) => `
          <div class="db-item" data-node="${esc(x.nodeId)}">
            <span class="db-kind ${x.kind}">${esc(x.kindLabel)}</span>
            <b>${esc(x.title)}</b>
            <span class="db-scn">${esc(x.scenario || '')}</span>
            <button class="db-btn ok" data-ok="1" data-node="${esc(x.nodeId)}">记得</button>
            <button class="db-btn no" data-ok="0" data-node="${esc(x.nodeId)}">忘了</button>
          </div>`).join('')}
      </div>`;
    bar.querySelectorAll('.db-btn').forEach((b) => b.addEventListener('click', async (e) => {
      e.stopPropagation();
      const remembered = b.dataset.ok === '1';
      const r = await api('/api/review', { nodeId: b.dataset.node, remembered });
      toast(r.msg || '');
      await loadState();
      paintTree();
    }));
    bar.querySelectorAll('.db-item').forEach((el) => el.addEventListener('click', () => openDrawer(el.dataset.node)));
  }

  function isNarrow() { return window.innerWidth <= 760; }

  function paintTreeList() {
    const host = $('#tree-list');
    if (!host) return;
    const by = {};
    S.nodes.forEach((n) => { (by[n.branch] = by[n.branch] || []).push(n); });
    host.innerHTML = S.branches.filter((b) => (by[b.id] || []).length).map((b) => {
      const list = (by[b.id] || []).slice().sort((x, y) => (y.mastery || 0) - (x.mastery || 0));
      return `<section class="tl-branch">
        <header style="color:${esc(b.color)}">
          <span class="tl-icon">${esc(b.icon || '·')}</span>
          <b>${esc(b.name)}</b>
          <em>${list.length} 点 · ${b.mastery || 0}%</em>
        </header>
        ${list.map((n) => `
          <button class="tl-node" data-node="${esc(n.id)}">
            <i style="background:${n.layer === 'surface' ? 'transparent' : esc(b.color)};border-color:${esc(b.color)};opacity:${n.layer === 'deep' ? 1 : n.layer === 'mid' ? .75 : .5}"></i>
            <span class="tl-title">${esc(n.title)}</span>
            <span class="tl-meta">${n.mastery || 0}%${(n.sources || []).length ? ' · ' + (n.sources || []).length + '源' : ''}</span>
          </button>`).join('')}
      </section>`;
    }).join('');
    host.querySelectorAll('[data-node]').forEach((el) =>
      el.addEventListener('click', () => openDrawer(el.dataset.node)));
  }

  function paintTree() {
    const narrow = isNarrow();
    const svg = $('#tree'), list = $('#tree-list'), lg = $('#legend');
    if (narrow) {
      if (svg) svg.style.display = 'none';
      if (lg) lg.style.display = 'none';
      if (list) list.style.display = 'block';
      paintTreeList();
    } else {
      if (svg) svg.style.display = '';
      if (lg) lg.style.display = '';
      if (list) list.style.display = 'none';
      if (window.KTree) window.KTree.render(S, { layer: layerFilter, onSelect: openDrawer, onHover: hoverTip, onMove: moveTip });
      if (lg) {
        lg.innerHTML = S.branches.filter((b) => b.id !== 'b_inbox').map((b) =>
          `<span><i style="background:${esc(b.color)}"></i>${esc(b.name)}</span>`).join('') +
          `<span style="margin-left:8px;opacity:.6">实心＝已下沉 · 虚线＝潜在关联</span>`;
      }
    }
    const cta = $('#eval-cta');
    if (cta) cta.classList.toggle('show', !(S.profile && S.profile.evalRounds));
  }

  function hoverTip(n) {
    const tip = $('#tip');
    if (!n) { tip.style.opacity = 0; return; }
    const br = S.branches.find((b) => b.id === n.branch) || {};
    tip.innerHTML = `<b>${esc(n.title)}</b><span>${esc(br.name || '')} · 掌握 ${n.mastery}% · ${(n.sources || []).length} 个来源</span>`;
    tip.style.opacity = 1;
  }
  function moveTip(n, e) {
    if (!n) return;
    const wrap = $('.canvas-wrap').getBoundingClientRect();
    const tip = $('#tip');
    tip.style.left = (e.clientX - wrap.left) + 'px';
    tip.style.top = (e.clientY - wrap.top) + 'px';
  }

  /* ─────────────────────────────────────────── 抽屉 */
  function openDrawer(id) {
    const n = S.nodes.find((x) => x.id === id);
    if (!n) return;
    const br = S.branches.find((b) => b.id === n.branch) || {};
    const layerName = { deep: '深层 · 已经沉下去了', mid: '中层 · 正在变成本能', surface: '表层 · 还浮着' }[n.layer || 'surface'];
    const pre = (n.prereq || []).map((p) => S.nodes.find((x) => x.id === p)).filter(Boolean);
    const rel = S.links.filter((l) => l.a === n.id || l.b === n.id)
      .map((l) => ({ why: l.why, w: l.w, other: S.nodes.find((x) => x.id === (l.a === n.id ? l.b : l.a)) }))
      .filter((x) => x.other);

    $('#drawer').innerHTML = `
      <button class="dw-close" id="dw-close">×</button>
      <div class="dw-branch" style="color:${esc(br.color)}">${esc(br.icon || '')} ${esc(br.name || '未分类')}</div>
      <h2 class="dw-title">${esc(n.title)}</h2>
      <p class="dw-essence">${esc(n.essence || '')}</p>
      <div class="dw-meta">
        <div><span>掌握</span><b>${n.mastery}%</b><div class="bar"><i style="width:${n.mastery}%;background:${esc(br.color)}"></i></div></div>
        <div><span>调用</span><b>${n.usedCount || 0}</b></div>
        <div><span>来源</span><b>${(n.sources || []).length}</b></div>
      </div>
      <div style="font-size:11px;color:var(--faint);letter-spacing:.06em">${esc(layerName)}</div>
      ${n.core ? `<div class="dw-core">
        <div class="dc-row"><b>表层</b><span>${esc(n.surface || '')}</span></div>
        <div class="dc-row"><b>内核</b><span class="hl">${esc(n.core)}</span></div>
        ${(n.transfers || []).length ? `<div class="dc-row"><b>可迁移</b><span>${n.transfers.map((t) => `<i>${esc(t)}</i>`).join('')}</span></div>` : ''}
      </div>` : ''}
      <div class="dw-sec-h">这条对你有用吗</div>
      <div class="dw-commit" data-node="${esc(n.id)}">
        <div class="dc-agree">
          ${[['yes', '认可'], ['partial', '部分'], ['no', '不认可']].map(([v, t]) =>
        `<button data-agree="${v}" class="${(n.commitment && n.commitment.agree === v) ? 'on' : ''}">${t}</button>`).join('')}
        </div>
        <input class="dc-scn" placeholder="用在什么场景？比如：公司值班、线上故障" value="${esc((n.commitment && n.commitment.scenario) || '')}" />
        <div class="dc-kind">
          ${[['practical', '马上用得上'], ['curiosity', '想知道']].map(([v, t]) =>
        `<button data-kind="${v}" class="${(n.commitment && n.commitment.kind === v) || (!n.commitment && v === 'practical') ? 'on' : ''}">${t}</button>`).join('')}
        </div>
        <div class="dc-when">
          ${['这周', '这个月', '说不好'].map((t) =>
          `<button data-when="${t}" class="${(n.commitment && n.commitment.when === t) ? 'on' : ''}">${t}</button>`).join('')}
        </div>
        <button class="dc-save">记下来</button>
        <div class="dc-state">${n.commitment
          ? `${n.commitment.agree === 'no' ? '已标记用不上' : '已加入复习'} · ${n.commitment.kind === 'curiosity' ? '想知道' : '马上用得上'}${n.commitment.done ? ' · 已内化' : (n.commitment.due ? ` · 下次 ${n.commitment.due}` : '')}`
          : '两类知识分开复习：马上用得上按 1/3/7/15/30 天，想知道按 7/30/90 天'}</div>
        ${n.commitment ? `<a class="dc-ics" href="/api/calendar.ics" target="_blank">加入手机日历 →</a>` : ''}
      </div>
      <div class="dw-sec-h">可以照着做的</div>
      ${(n.moves || []).map((m) => `<div class="dw-move${m.status === 'conflict' ? ' conflicted' : ''}">${esc(m.t)}${m.why ? `<em>${esc(m.why)}</em>` : ''}${(m.support || 0) > 1 ? `<span class="dw-supp">${m.support} 个来源说同一件事</span>` : ''}</div>`).join('')}
      ${(n.conflicts || []).length ? `<div class="dw-sec-h" style="color:#f5b455">两种说法 · 你来定</div>
        ${n.conflicts.map((c) => `<div class="dw-conflict">
          <div class="cf-a"><b>${esc(c.aFrom || '这支视频')}</b><span>${esc(c.a)}</span></div>
          <div class="cf-vs">vs</div>
          <div class="cf-b"><b>${esc(c.bFrom || '已有')}</b><span>${esc(c.b)}</span></div>
          <div class="cf-why">${esc(c.why || '')}${c.aQuality ? ` · 质量 ${c.aQuality}` : ''}</div>
        </div>`).join('')}` : ''}
      <div class="dw-detail-slot"></div>
      ${pre.length ? `<div class="dw-sec-h">前置</div><div>${pre.map((p) => `<span class="dw-chip" data-jump="${esc(p.id)}">${esc(p.title)}</span>`).join('')}</div>` : ''}
      ${rel.length ? `<div class="dw-sec-h">潜在关联</div>${rel.map((r) => `<div class="gap-item"><b style="cursor:pointer" data-jump="${esc(r.other.id)}">${esc(r.other.title)}</b><span>${esc(r.why || '')}</span></div>`).join('')}` : ''}
      <div class="dw-sec-h">原始来源</div>
      ${(n.sources || []).map((s) => `
        <a class="dw-src" href="${esc(s.url)}" target="_blank" rel="noreferrer">
          ${s.cover ? `<img src="/api/cover?u=${encodeURIComponent(s.cover)}" alt="" onerror="this.style.visibility='hidden'">` : `<div class="ph-cover" style="border-color:${esc(br.color)}33;background:linear-gradient(135deg,${esc(br.color)}1f,#0d1118)"><span>▶</span></div>`}
          <div><div class="t">${esc(s.title)}</div><div class="m">${esc(s.up || '')} · ${fmtDur(s.duration)}</div></div>
        </a>`).join('')}
      <div class="dw-actions">
        <button class="btn primary" data-use="${esc(n.id)}" style="flex:1">用上了</button>
        <button class="btn" data-use="${esc(n.id)}" data-kind="learned">学会了</button>
        <button class="btn" data-use="${esc(n.id)}" data-kind="forgot">忘了</button>
      </div>`;
    $('#drawer').classList.add('open');
    $('#drawer').querySelectorAll('[data-jump]').forEach((b) =>
      b.addEventListener('click', () => openDrawer(b.dataset.jump)));
    $('#drawer').querySelectorAll('[data-use]').forEach((b) =>
      b.addEventListener('click', () => useNode(b.dataset.use, b.dataset.kind || 'used')));
    $('#dw-close').addEventListener('click', closeDrawer);

    // 认可 / 场景 / 提醒
    const box = $('#drawer').querySelector('.dw-commit');
    if (box) {
      let agree = (S.nodes.find((x) => x.id === box.dataset.node) || {}).commitment?.agree || 'yes';
      let when = (S.nodes.find((x) => x.id === box.dataset.node) || {}).commitment?.when || '';
      let kind = (S.nodes.find((x) => x.id === box.dataset.node) || {}).commitment?.kind || 'practical';
      box.querySelectorAll('[data-agree]').forEach((b) => b.addEventListener('click', () => {
        agree = b.dataset.agree;
        box.querySelectorAll('[data-agree]').forEach((x) => x.classList.toggle('on', x === b));
      }));
      box.querySelectorAll('[data-kind]').forEach((b) => b.addEventListener('click', () => {
        kind = b.dataset.kind;
        box.querySelectorAll('[data-kind]').forEach((x) => x.classList.toggle('on', x === b));
      }));
      box.querySelectorAll('[data-when]').forEach((b) => b.addEventListener('click', () => {
        when = b.dataset.when;
        box.querySelectorAll('[data-when]').forEach((x) => x.classList.toggle('on', x === b));
      }));
      box.querySelector('.dc-save').addEventListener('click', async () => {
        const scenario = box.querySelector('.dc-scn').value.trim();
        const r = await api('/api/commitment', { nodeId: box.dataset.node, agree, scenario, when, kind });
        if (!r.ok) return toast(r.error || '失败', true);
        toast(r.msg);
        await loadState();
        paintTree();
        openDrawer(box.dataset.node);
      });
    }

    // 如果这个知识点来自真实视频，把它的画面和原话补进来
    api('/api/node/' + id).then((d) => {
      if (!d || !(d.segments || []).length) return;
      const host = $('#drawer').querySelector('.dw-detail-slot');
      if (!host) return;
      const rid = d.resource ? d.resource.id : '';
      host.innerHTML = `
        <div class="dw-sec-h">来自视频的画面</div>
        <div class="dw-shots">
          ${d.segments.filter((s) => s.frame).map((s) => `
            <figure class="dw-shot" data-rid="${esc(rid)}" data-t="${s.start}">
              <img src="/media/${esc(rid)}/${esc(s.frame)}" alt="" loading="lazy" />
              <figcaption>${fmtTime(s.start)} ${esc(s.title)}</figcaption>
            </figure>`).join('')}
        </div>
        <div class="dw-sec-h">视频里原话</div>
        ${d.knowledge.slice(0, 4).map((k) => `<div class="dw-quote"><button class="kn-t" data-rid="${esc(rid)}" data-t="${k.t}">${fmtTime(k.t)}</button>${esc(k.statement)}</div>`).join('')}`;

      // 同一知识点的不同说法：把 claim_variants 挂到抽屉里（数据来自 /api/variants）
      const kids = new Set((d.knowledge || []).map((k) => k.id));
      if (kids.size) {
        api('/api/variants').then((v) => {
          const host2 = $('#drawer').querySelector('.dw-detail-slot');
          if (!host2) return;
          const pairs = (v.items || []).filter((p) => kids.has(p.a.id) || kids.has(p.b.id)).slice(0, 4);
          if (!pairs.length) return;
          host2.insertAdjacentHTML('beforeend',
            `<div class="dw-sec-h">同一知识点的不同说法</div>` +
            pairs.map((p) => {
              const mine = kids.has(p.a.id) ? p.a : p.b;
              const other = mine === p.a ? p.b : p.a;
              const tag = p.kind === 'same' ? '同一说法' : '近似说法';
              return `<div class="gap-item"><b>${esc(other.statement)}</b>
                <span>${tag} · ${p.score} · ${esc(other.title || '')}</span></div>`;
            }).join(''));
        }).catch(() => {});
      }
      host.querySelectorAll('[data-rid]').forEach((el) =>
        el.addEventListener('click', () => { location.hash = '#/read/' + el.dataset.rid; setTimeout(() => seekInReader(+el.dataset.t), 400); }));
    }).catch(() => {});
  }
  function closeDrawer() { $('#drawer').classList.remove('open'); }

  async function useNode(id, kind) {
    const r = await api('/api/use', { id, kind });
    if (!r.ok) return toast(r.error || '失败', true);
    toast(r.msg);
    await loadState();
    paintTree();
    if (current === 'me') paintMe();
    if (current === 'fav') paintFav();
    if ($('#drawer').classList.contains('open')) openDrawer(id);
  }

  /* ─────────────────────────────────────────── 调用 */
  const SAMPLES = [
    '明天下午去咖啡店，想用手机拍几张有氛围的人像',
    '这周末去海边，想出片但只有手机',
    '剪一个 60 秒的旅行 vlog，卡在配乐上',
    '晚上在街上拍人，灯很杂怎么拍',
    '帮我把这周拍的素材快速出片',
    '拍一组显高显瘦的全身照',
  ];

  function paintSamples() {
    $('#samples').innerHTML = SAMPLES.map((s) => `<button class="sample">${esc(s)}</button>`).join('');
    $$('#samples .sample').forEach((b) => b.addEventListener('click', () => {
      $('#ask-input').value = b.textContent;
      ask(b.textContent);
    }));
  }

  async function ask(q) {
    const out = $('#recall-out');
    out.innerHTML = `<div class="intent-bar"><span class="lab">检索中</span><div class="meter"><i style="width:30%"></i></div></div>
      <div class="steps">${'<div class="step" style="padding-left:18px"><div class="sk" style="height:14px;width:70%;margin-bottom:8px"></div><div class="sk" style="height:11px;width:45%"></div></div>'.repeat(3)}</div>`;
    let r;
    try { r = await api('/api/recall', { query: q }); }
    catch (e) { out.innerHTML = ''; return toast('检索失败：' + e.message, true); }

    if (r.empty) {
      out.innerHTML = `<div class="note">这句话里没有能对上树的东西。换个更具体的场景试试：你在做什么、给谁看、手上有什么设备。</div>`;
      return;
    }
    const st = r.stats || {};
    out.innerHTML = `
      <div class="intent-bar">
        <span class="lab">识别</span>
        <span class="intent-name" style="color:${esc(r.intent.color)}">${esc(r.intent.name)}</span>
        <div class="meter"><i style="width:${Math.round((r.intent.confidence || 0) * 100)}%"></i></div>
        <span class="meta">${Math.round((r.intent.confidence || 0) * 100)}% · ${st.nodes} 个知识点</span>
      </div>
      <div class="recall-cols">
        <div class="steps">
          ${r.steps.map((s, i) => `
            <div class="step" style="animation-delay:${i * 60}ms">
              <div class="idx">${String(i + 1).padStart(2, '0')}</div>
              <div class="move">${esc(s.move)}</div>
              ${s.why ? `<div class="why">${esc(s.why)}</div>` : ''}
              <div class="foot">
                <span class="badge ${s.badge === '地基' ? 'foundation' : s.badge === '复习' ? 'review' : ''}">${esc(s.badge)}</span>
                <span style="font-size:10.5px;color:var(--faint)">${esc(s.nodeTitle)}</span>
                ${s.source && s.source.url ? `<a class="src-link" href="${esc(s.source.at || s.source.url)}" target="_blank" rel="noreferrer">↗ ${esc(s.source.title || '')}${s.source.t ? ' · ' + fmtClock(s.source.t) : ''}</a>` : ''}
                <button class="use-btn" data-used="${esc(s.nodeId)}">用上了</button>
              </div>
            </div>`).join('')}
        </div>
        <div>
          <div class="side-card">
            <h4>替你读过的</h4>
            <div class="big-num">${st.minutes || 0}<small>分钟视频</small></div>
            <p style="margin-top:8px">压缩成 ${r.steps.length} 步，读完约 ${Math.ceil((st.seconds || 30) / 60)} 分钟。这些内容来自 ${st.sources || 0} 个收藏。</p>
          </div>
          ${r.gaps.length ? `<div class="side-card"><h4>这条路缺一块</h4>${r.gaps.map((g) => `<div class="gap-item"><b>${esc(g.title)}</b><span>${esc(g.hint)}</span></div>`).join('')}</div>` : ''}
          ${r.links.length ? `<div class="side-card"><h4>顺带想起</h4>${r.links.map((l) => `<div class="link-item" data-jump="${esc(l.to)}"><b>${esc(l.b)}</b><br>${esc(l.why || '')}</div>`).join('')}</div>` : ''}
          <div class="side-card"><h4>下一步</h4><p>用完之后点「用上了」，这条知识会往下沉一层；下次它就只在你需要的时候出现。</p></div>
        </div>
      </div>`;
    out.querySelectorAll('[data-used]').forEach((b) => b.addEventListener('click', async () => {
      b.textContent = '已记录'; b.disabled = true;
      await useNode(b.dataset.used, 'used');
    }));
    out.querySelectorAll('[data-jump]').forEach((b) => b.addEventListener('click', () => {
      location.hash = '#/tree'; openDrawer(b.dataset.jump);
    }));
  }

  /* ─────────────────────────────────────────── 收藏 / 体检 */
  function paintFav() {
    loadHealth().then(paintHealth);
    const out = $('#ingest-out');
    if (!out.innerHTML.trim()) {
      out.innerHTML = `
        <div class="ingest-steps">
          <div><b>01</b><span>贴一个 B 站链接。公开视频就行，不用登录。</span></div>
          <div><b>02</b><span>抓标题、UP 主、时长、标签，抽出可以照着做的要点。</span></div>
          <div><b>03</b><span>判断它该挂在哪根枝上：讲的是同一件事就合并，只多一条来源。</span></div>
        </div>
        <div class="ingest-hint">收藏夹里 80% 的重复，都是这样被压掉的。</div>`;
    }
    $('#feed-out').innerHTML = (S.events || []).length
      ? S.events.map((e) => `<div class="feed-item"><time>${esc(fmtEventTime(e.t))}</time><span class="ft">${esc(feedType(e.type))}</span><p>${esc(e.text)}</p></div>`).join('')
      : `<p class="muted" style="font-size:12px">还没有事件。贴一个链接，或者去「调用」里用掉一条知识。</p>`;
  }

  function paintHealth(h) {
    const c = h.counts;
    const rows = [
      { lab: '收藏', v: c.sources, w: 100, color: 'rgba(255,255,255,.22)' },
      { lab: '知识点', v: c.nodes, w: Math.max(6, (c.nodes / c.sources) * 100), color: '#6fe3c4' },
      { lab: '调用过', v: c.used, w: Math.max(3, (c.used / c.sources) * 100), color: '#f5b455' },
      { lab: '沉入深层', v: c.deep, w: Math.max(2, (c.deep / c.sources) * 100), color: '#b69cff' },
    ];
    $('#health-out').innerHTML = `
      <div class="funnel">
        ${rows.map((r) => `<div class="f-row"><span class="f-lab">${r.lab}</span><div class="f-bar"><i style="width:${r.w}%;background:${r.color}"></i></div><b>${r.v}</b></div>`).join('')}
      </div>
      ${h.insights.map((t) => `<div class="insight">${esc(t)}</div>`).join('')}
      ${h.redundant.length ? `<div class="redundant"><div class="card-h" style="margin-bottom:6px"><span style="font-size:11px;color:var(--dim)">可以不必再存的</span><em>你已经会了</em></div>
        ${h.redundant.map((r) => `<div class="red-item"><b>${esc(r.title)}</b><em>${esc(r.branch)}</em></div>`).join('')}</div>` : ''}
      <div class="redundant"><div class="card-h" style="margin-bottom:6px"><span style="font-size:11px;color:var(--dim)">在降温的</span><em>用得越少，越容易忘</em></div>
        ${h.cold.length ? h.cold.map((r) => `<div class="red-item"><b>${esc(r.title)}</b><em>${r.days} 天</em></div>`).join('') : '<div class="red-item"><em>都有在正常使用</em></div>'}</div>`;
  }

  async function doIngest() {
    const url = $('#ingest-url').value.trim();
    if (!url) return toast('先贴一个链接', true);
    const out = $('#ingest-out');
    out.innerHTML = `<div class="note">正在排队…</div>`;
    let d;
    try { d = await api('/api/resources', { url }); }
    catch (e) { out.innerHTML = ''; return toast('发起失败：' + e.message, true); }
    if (d && d.ok === false) {
      out.innerHTML = `<div class="note warn">${esc(d.error || '解析失败')}</div>`;
      return;
    }
    $('#ingest-url').value = '';
    out.innerHTML = `<div class="note">${d.duplicate ? '这条已经在库里了。' : '已开始拆解，约 30 秒。'}</div>`;
    toast(d.duplicate ? '这条已经在库里了' : '已开始拆解');
    if (d.id) setTimeout(() => { location.hash = '#/read/' + d.id; }, 400);
  }

  /* ─────────────────────────────────────────── 自评 */
  function radar(profile) {
    const dims = profile.dimensions || [];
    const N = dims.length, R = 116, cx = 180, cy = 180;
    const pt = (i, r) => {
      const a = -Math.PI / 2 + (i / N) * Math.PI * 2;
      return [cx + Math.cos(a) * r, cy + Math.sin(a) * r];
    };
    let g = '';
    for (let ring = 1; ring <= 4; ring++) {
      const rr = (R * ring) / 4;
      g += `<polygon points="${dims.map((_, i) => pt(i, rr).join(',')).join(' ')}" fill="none" stroke="rgba(255,255,255,.08)" stroke-width="1"/>`;
    }
    dims.forEach((_, i) => {
      const [x, y] = pt(i, R);
      g += `<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="rgba(255,255,255,.06)"/>`;
    });
    const poly = dims.map((d, i) => pt(i, Math.max(10, R * (d.score || 0)))).map((p) => p.join(',')).join(' ');
    g += `<polygon points="${poly}" fill="rgba(111,227,196,.18)" stroke="#6fe3c4" stroke-width="1.6"/>`;
    dims.forEach((d, i) => {
      const [x, y] = pt(i, Math.max(10, R * (d.score || 0)));
      g += `<circle cx="${x}" cy="${y}" r="3" fill="#8ff0d6"/>`;
      const [lx, ly] = pt(i, R + 27);
      const anchor = Math.abs(lx - cx) < 8 ? 'middle' : lx > cx ? 'start' : 'end';
      g += `<text x="${lx}" y="${ly + 3}" text-anchor="${anchor}" font-size="11.5" fill="#c3cbdb">${esc(d.name)}</text>`;
      const [vx, vy] = pt(i, R + 44);
      g += `<text x="${vx}" y="${vy + 3}" text-anchor="${anchor}" font-size="9.5" fill="#767e90" font-family="monospace">${Math.round((d.score || 0) * 100)}</text>`;
    });
    return `<svg viewBox="0 0 360 360" width="340" height="340" style="display:block;margin:6px auto">${g}</svg>`;
  }

  function paintMe() {
    $('#radar').innerHTML = radar(S.profile || { dimensions: [] });
    $('#me-rounds').textContent = S.profile && S.profile.evalRounds ? `第 ${S.profile.evalRounds} 轮` : '未评测';
    const reading = window.__reading;
    if (reading) {
      $('#reading-out').innerHTML = reading.map((t) => `<p>${esc(t)}</p>`).join('');
    } else {
      $('#reading-out').innerHTML = `<p class="muted">还没有做过完整评测。它会问 3 个场景题，再按你最弱的那一维追问 1 个。</p>
        <ul class="eval-list">
          <li>你上次卡在哪一步</li>
          <li>你为什么会收藏一个东西</li>
          <li>收藏夹现在对你意味着什么</li>
        </ul>
        <p class="muted">答完的用途不是给你打分，而是决定树上哪些枝该下沉、哪些该浮上来。</p>`;
    }
    const groups = { surface: [], mid: [], deep: [] };
    S.nodes.forEach((n) => (groups[n.layer || 'surface'] || groups.surface).push(n));
    const meta = {
      surface: ['表层', '还没变成手上的动作。常来调用，它们就会往下沉。'],
      mid: ['中层', '正在变成习惯。偶尔需要提醒自己一句。'],
      deep: ['深层', '已经沉进树干。平时不出现，用的时候直接调用。'],
    };
    $('#layers').innerHTML = ['surface', 'mid', 'deep'].map((k) => `
      <div class="layer">
        <h3>${meta[k][0]} <span style="color:var(--faint);font-weight:400;font-family:var(--mono);font-size:11px">${groups[k].length}</span></h3>
        <div class="lg">${meta[k][1]}</div>
        ${groups[k].slice(0, 9).map((n) => `<span class="ln" data-node="${esc(n.id)}">${esc(n.title.length > 14 ? n.title.slice(0, 13) + '…' : n.title)}</span>`).join('') || '<span class="lg">空的</span>'}
      </div>`).join('');
    $$('#layers [data-node]').forEach((b) => b.addEventListener('click', () => openDrawer(b.dataset.node)));
  }

  /* ── 自评流程 ── */
  let evalData = null, answers = [], stepIdx = 0, queue = [];
  async function startEval() {
    evalData = await api('/api/eval');
    answers = []; stepIdx = 0;
    queue = evalData.questions[0].slice();
    window.__deltas = {};
    openModal();
    renderQ();
  }
  function openModal() { $('#modal-wrap').classList.add('open'); }
  function closeModal() { $('#modal-wrap').classList.remove('open'); }

  function renderQ() {
    const total = 4;
    const q = queue[0];
    if (!q || stepIdx >= total) return finishEval();
    const prog = Array.from({ length: total }, (_, i) =>
      `<i class="${i < stepIdx ? 'done' : ''}"><b style="width:${i < stepIdx ? 100 : 0}%"></b></i>`).join('');
    $('#modal').innerHTML = `
      <div class="m-step">递归自评 · ${stepIdx + 1} / ${total}${stepIdx >= 3 ? ' · 追问问你' : ''}</div>
      <div class="m-progress">${prog}</div>
      <h3 class="m-q">${esc(q.q)}</h3>
      <div class="m-opts">${q.opts.map((o, i) => `<button class="m-opt" data-i="${i}">${esc(o.label)}</button>`).join('')}</div>`;
    $$('#modal .m-opt').forEach((b) => b.addEventListener('click', () => pick(q.opts[+b.dataset.i], q)));
  }

  async function pick(opt, q) {
    answers.push({ id: q.id, label: opt.label, delta: opt.delta });
    for (const k in opt.delta) window.__deltas[k] = (window.__deltas[k] || 0) + opt.delta[k];
    queue.shift(); stepIdx++;

    if (stepIdx === 3) {
      // 递归：根据前三题的最弱项生成追问
      const dims = evalData.dims;
      let weakest = dims[0].key, low = 1;
      dims.forEach((d) => { const v = window.__deltas[d.key] || 0; if (v < low) { low = v; weakest = d.key; } });
      const pool = (evalData.followups[weakest] || []);
      queue = pool.slice(0, 1);
      if (!queue.length) return finishEval();
    }
    if (!queue.length) return finishEval();
    renderQ();
  }

  async function finishEval() {
    $('#modal').innerHTML = `<div class="m-step">正在重排</div><h3 class="m-q">树在按你的形状长…</h3>
      <div style="display:flex;gap:8px"><div class="sk" style="height:8px;flex:1"></div><div class="sk" style="height:8px;flex:1"></div><div class="sk" style="height:8px;flex:1"></div></div>`;
    let r;
    try { r = await api('/api/eval', { answers }); }
    catch (e) { closeModal(); return toast('评测失败', true); }
    window.__reading = r.reading;
    await loadState();
    paintTree(); paintMe();
    $('#modal').innerHTML = `
      <div class="m-step">评测完成</div>
      <h3 class="m-q">这是你的形状</h3>
      <div style="display:flex;gap:20px;align-items:center;flex-wrap:wrap">
        <div style="flex:0 0 240px">${radar(S.profile)}</div>
        <div style="flex:1;min-width:200px">${r.reading.map((t) => `<p style="font-size:12.5px;color:var(--dim);line-height:1.8">${esc(t)}</p>`).join('')}</div>
      </div>
      <button class="btn primary" id="m-done" style="margin-top:22px;width:100%">去看重新排布后的树</button>`;
    $('#m-done').addEventListener('click', () => { closeModal(); location.hash = '#/tree'; });
  }

  /* ─────────────────────────────────────────── 资源库 */
  let resPoll = null;

  function fmtTime(s) {
    s = Math.max(0, Math.round(s || 0));
    const m = Math.floor(s / 60), sec = s % 60;
    return `${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`;
  }

  function statusBadge(r) {
    const map = {
      done: ['已完成', 'ok'], running: ['处理中', 'run'], queued: ['排队中', 'wait'],
      error: ['失败', 'err'],
    };
    const [txt, cls] = map[r.status] || [r.status, ''];
    return `<span class="st ${cls}">${txt}</span>`;
  }

  function resCard(r) {
    const cover = r.cover ? `/api/cover?u=${encodeURIComponent(r.cover)}` : '';
    const pct = r.progress || 0;
    return `<a class="res-card" href="#/read/${esc(r.id)}" data-id="${esc(r.id)}">
      <div class="rc-cover" ${cover ? `style="background-image:url('${cover}')"` : ''}>
        <span class="rc-dur">${fmtTime(r.duration)}</span>
        ${statusBadge(r)}
      </div>
      <div class="rc-body">
        <div class="rc-title">${esc(r.title || '')}</div>
        <div class="rc-meta">P${r.page} · ${esc(r.part || '')} · ${esc(r.up || '')}</div>
        <div class="rc-foot">
          <span>${r.chapters || 0} 章</span><span>${r.knowledge || 0} 个知识单元</span>
          <span class="rc-src">${esc((r.transcript_source || '').startsWith('local') ? '本地识别' : (r.transcript_source ? '平台字幕' : ''))}</span>
        </div>
        ${r.status === 'done' && (r.added || r.merged || r.conflicts) ? `<div class="rc-rel">
          <span class="rel-new">新增 ${r.added || 0}</span>
          <span class="rel-merge">补充 ${r.merged || 0}</span>
          ${r.conflicts ? `<span class="rel-conflict">冲突 ${r.conflicts}</span>` : ''}
          ${r.quality ? `<span class="rel-q">质量 ${r.quality}</span>` : ''}
        </div>` : ''}
        ${r.status === 'running' || r.status === 'queued'
        ? `<div class="rc-prog"><i style="width:${pct}%"></i></div><div class="rc-stage">${esc(r.stage || '')} ${pct}%</div>` : ''}
        ${r.status === 'error' ? `<div class="rc-stage err">${esc((r.error || '').slice(0, 80))}</div>` : ''}
      </div>
    </a>`;
  }

  async function paintRes() {
    let d;
    try { d = await api('/api/resources'); } catch (e) { return toast('资源库读取失败', true); }
    const st = d.stats || {};
    const items = d.items || [];
    $('#res-stats').innerHTML = `
      <span><b>${st.resources || 0}</b>资源</span>
      <span><b>${st.segments || 0}</b>章节</span>
      <span><b>${st.knowledge || 0}</b>知识单元</span>
      <span><b>${st.minutes || 0}</b>分钟被读懂</span>`;
    $('#nav-res-count').textContent = st.resources || 0;
    $('#res-list').innerHTML = items.length
      ? items.map(resCard).join('')
      : `<div class="empty-res">还没有资源。上面贴一条 B 站链接，第一次拆解大约 30 秒。</div>`;
    const busy = items.some((r) => r.status === 'running' || r.status === 'queued');
    if (busy && !resPoll) {
      resPoll = setInterval(async () => {
        if (current !== 'res') { clearInterval(resPoll); resPoll = null; return; }
        if (document.hidden) return;          // 切到后台就别刷了
        await paintRes();
      }, 2500);
    }
    if (!busy && resPoll) { clearInterval(resPoll); resPoll = null; }
  }

  async function uploadFile(file) {
    if (!file) return;
    const hint = $('#res-drop-hint');
    if (!/\.(mp4|mkv|mov|webm|flv|m4v|avi)$/i.test(file.name)) {
      return toast('只支持 mp4/mkv/mov/webm/flv/m4v/avi', true);
    }
    if (file.size > 800 * 1024 * 1024) return toast('文件超过 800MB', true);
    hint.textContent = `上传中 ${(file.size / 1048576).toFixed(1)}MB，别关页面…`;
    try {
      const r = await fetch('/api/upload', {
        method: 'POST',
        headers: { 'Content-Type': file.type || 'application/octet-stream',
                   'X-Filename': encodeURIComponent(file.name) },
        body: file,
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok || !d.ok) {
        hint.textContent = '';
        return toast('上传失败：' + (d.error || ('HTTP ' + r.status)), true);
      }
      hint.textContent = `已收到（${(d.size / 1048576).toFixed(1)}MB），开始拆解…`;
      toast('已收到，开始拆解（默认前 30 分钟）');
      await paintRes();
      setTimeout(() => { location.hash = '#/read/' + d.id; }, 600);
    } catch (e) {
      hint.textContent = '';
      toast('上传失败：' + e.message, true);
    }
  }

  async function lookupPages() {
    const url = $('#res-url').value.trim();
    if (!url) return;
    try {
      const d = await api('/api/tasks', { url });
      if (d && d.ok === false) { toast(d.error || '读不到这条视频', true); return; }
      const info = d.info || {};
      const sel = $('#res-page');
      sel.innerHTML = (info.pages || []).map((p) =>
        `<option value="${p.page}">P${p.page} ${esc((p.part || '').slice(0, 12))} · ${fmtTime(p.duration)}</option>`).join('');
      if (info.default_page) sel.value = info.default_page;
      toast(`共 ${info.pages.length} P，选一个开始拆解`);
    } catch (e) {
      toast('读不到这条视频：' + e.message, true);
    }
  }

  async function startIngest() {
    const url = $('#res-url').value.trim();
    if (!url) return toast('先粘一条链接', true);
    const body = {
      url,
      page: +($('#res-page').value || 0) || null,
      seconds: +($('#res-len').value || 420),
    };
    const btn = $('#btn-res-ingest');
    btn.disabled = true; btn.textContent = '解析中';
    try {
      const d = await api('/api/resources', body);
      if (d && d.ok === false) { toast(d.error || '解析失败', true); return; }
      toast(d.duplicate ? '这条已经在库里了' : '已开始拆解，约 30 秒');
      $('#res-url').value = '';
      await paintRes();
      if (d.id) setTimeout(() => { location.hash = '#/read/' + d.id; }, 400);
    } catch (e) {
      toast('发起失败：' + e.message, true);
    } finally {
      btn.disabled = false; btn.textContent = '拆解';
    }
  }

  /* ─────────────────────────────────────────── 阅读器 */
  const KN_STATE = [
    ['unknown', '没见过'], ['exposed', '看过'], ['understood', '懂了'],
    ['practicing', '在练'], ['demonstrated', '做出来了'],
  ];

  async function paintRead(rid) {
    const host = $('#view-read');
    host.innerHTML = `<div class="rd-loading"><div class="sk" style="height:220px;border-radius:14px"></div></div>`;
    let d;
    try { d = await api('/api/resources/' + rid); }
    catch (e) { host.innerHTML = `<div class="note warn">读不到这个资源</div>`; return; }
    const r = d.resource, segs = d.segments || [], kn = d.knowledge || [];
    const byKn = {};
    kn.forEach((k) => { (byKn[k.segment_id] = byKn[k.segment_id] || []).push(k); });
    const srcLabel = (r.transcript_source || '').startsWith('local') ? '本地 ASR 识别' : '平台字幕';

    host.innerHTML = `
      <div class="rd-top">
        <div class="rd-player">
          <video id="rd-video" src="/media/${esc(r.id)}/clip.mp4" controls preload="metadata" playsinline></video>
        </div>
        <div class="rd-meta">
          <div class="rd-crumb">${esc(r.up || '')} · P${r.page} ${esc(r.part || '')}</div>
          <h2>${esc(r.title || '')}</h2>
          <div class="rd-badges">
            <span>${fmtTime(r.duration)}</span>
            <span>${segs.length} 章</span>
            <span>${kn.length} 个知识单元</span>
            <span class="src">${srcLabel}</span>
          </div>
          <p class="rd-note">下面每一条都来自这支视频本身：时间戳来自语音分段，画面是从视频里真实抽出来的帧。</p>
          ${r.overview ? `<p class="rd-overview">${esc(r.overview)}</p>` : ''}
          ${(() => { try { const t = JSON.parse(r.tags || '[]'); return t.length ? `<div class="rd-tags">${t.map((x) => `<span>${esc(x)}</span>`).join('')}</div>` : ''; } catch (e) { return ''; } })()}
          <div class="rd-badges" style="margin-top:12px">
            <span>${r.analyzer === 'deepseek' ? 'DeepSeek 理解' : '规则抽取'}</span>
          </div>
          <div class="rd-actions">
            <a class="btn" href="${esc(r.url)}?p=${r.page}" target="_blank" rel="noreferrer">去 B 站原片</a>
            <button class="btn" id="rd-back">回资源库</button>
          </div>
        </div>
      </div>
      <div class="rd-cols">
        <aside class="rd-rail">
          <div class="rail-h">章节</div>
          ${segs.map((s) => `<button class="rail-item" data-t="${s.start}">
            <span class="rt">${fmtTime(s.start)}</span><span class="rn">${esc(s.title)}</span></button>`).join('')}
        </aside>
        <div class="rd-flow">
          ${segs.map((s) => `
            <article class="chap" id="ch-${s.idx}">
              <div class="chap-head">
                <button class="chap-t" data-t="${s.start}">${fmtTime(s.start)}</button>
                <h3>${esc(s.title)}</h3>
                <span class="chap-range">${fmtTime(s.start)} – ${fmtTime(s.end)}</span>
              </div>
              ${s.storyboard
                ? `<figure class="chap-sb"><img src="/media/${esc(r.id)}/${esc(s.storyboard)}" alt="" loading="lazy" />
                     <figcaption>分镜 · 一格一个镜头，格子宽度随时长</figcaption></figure>`
                : (s.frame ? `<figure class="chap-shot"><img src="/media/${esc(r.id)}/${esc(s.frame)}" alt="" loading="lazy" /></figure>` : '')}
              <p class="chap-sum">${esc(s.summary)}</p>
              <div class="kn-list">
                ${(byKn[s.id] || []).map((k) => `
                  <div class="kn" data-kid="${esc(k.id)}">
                    <div class="kn-head">
                      <span class="kn-kind k-${esc(k.kind)}">${({ concept: '概念', method: '方法', principle: '原理', point: '要点' })[k.kind] || '要点'}</span>
                      <button class="kn-t" data-t="${k.t}">${fmtTime(k.t)}</button>
                    </div>
                    <p class="kn-st">${esc(k.statement)}</p>
                    <div class="kn-states">
                      ${KN_STATE.map(([v, label]) => `<button class="ks ${k.mastery === v ? 'on' : ''}" data-kid="${esc(k.id)}" data-m="${v}">${label}</button>`).join('')}
                    </div>
                  </div>`).join('')}
              </div>
              <details class="chap-tr"><summary>这章的字幕原文</summary><p>${esc(s.text)}</p></details>
            </article>`).join('')}
        </div>
      </div>`;

    const video = $('#rd-video');
    const seek = (t) => {
      if (!video) return;
      video.currentTime = Math.max(0, t - 0.2);
      video.play().catch(() => {});
      video.scrollIntoView({ behavior: 'smooth', block: 'center' });
    };
    host.querySelectorAll('[data-t]').forEach((b) =>
      b.addEventListener('click', () => seek(parseFloat(b.dataset.t))));
    host.querySelectorAll('.ks').forEach((b) => b.addEventListener('click', async () => {
      await api('/api/knowledge/' + b.dataset.kid, { mastery: b.dataset.m, note: '阅读器里标记' });
      const box = b.closest('.kn-states');
      box.querySelectorAll('.ks').forEach((x) => x.classList.remove('on'));
      b.classList.add('on');
      toast('已记录：' + b.textContent);
    }));
    const back = $('#rd-back');
    if (back) back.addEventListener('click', () => { location.hash = '#/res'; });
    if (window.__seekTo != null) {
      const t = window.__seekTo;
      window.__seekTo = null;
      setTimeout(() => seek(t), 300);
    }
  }

  function seekInReader(t) { window.__seekTo = t; }

  /* ─────────────────────────────────────────── 路由 */
  function route() {
    const raw = (location.hash || '#/tree').replace('#/', '');
    const [head, qs] = raw.split('?');
    const parts = head.split('/');
    const h = parts[0] || 'tree';
    const params = new URLSearchParams(qs || '');
    const view = ['tree', 'recall', 'fav', 'me', 'res', 'read'].includes(h) ? h : 'tree';
    current = view;
    $$('.view').forEach((v) => v.classList.toggle('on', v.id === 'view-' + view));
    const navKey = view === 'read' ? 'res' : view;
    $$('.nav-item').forEach((a) => a.classList.toggle('on', a.dataset.view === navKey));
    $('#crumb').textContent = { tree: '知识树', recall: '调用', fav: '收藏夹', me: '自评', res: '资源', read: '阅读器' }[view];
    if (view === 'tree') { paintTree(); paintDue(); }
    if (view === 'recall' && !$('#recall-out').innerHTML) paintSamples();
    if (view === 'fav') paintFav();
    if (view === 'me') paintMe();
    if (view === 'res') paintRes();
    if (view === 'read') paintRead(parts[1] || '');
    if (params.get('ask')) {
      const q = params.get('ask');
      const inp = $('#ask-input');
      if (inp) inp.value = q;
      if (!$('#recall-out').dataset.busy) {
        $('#recall-out').dataset.busy = '1';
        setTimeout(() => { ask(q).finally(() => { delete $('#recall-out').dataset.busy; }); }, 200);
      }
    }
    if (params.get('node')) setTimeout(() => openDrawer(params.get('node')), 300);
  }

  /* ─────────────────────────────────────────── 背景 */
  function bg() {
    const cv = document.getElementById('bg');
    const ctx = cv.getContext('2d');
    let W, H, pts = [];
    function size() {
      W = cv.width = innerWidth; H = cv.height = innerHeight;
      pts = Array.from({ length: 54 }, () => ({
        x: Math.random() * W, y: Math.random() * H,
        r: Math.random() * 1.2 + .3, vx: (Math.random() - .5) * .12, vy: (Math.random() - .5) * .12,
        a: Math.random() * .5 + .1,
      }));
    }
    size(); addEventListener('resize', size);
    (function loop() {
      ctx.clearRect(0, 0, W, H);
      pts.forEach((p) => {
        p.x += p.vx; p.y += p.vy;
        if (p.x < 0 || p.x > W) p.vx *= -1;
        if (p.y < 0 || p.y > H) p.vy *= -1;
        ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, 7);
        ctx.fillStyle = `rgba(140,200,190,${p.a * .35})`; ctx.fill();
      });
      requestAnimationFrame(loop);
    })();
  }

  /* ─────────────────────────────────────────── 工具 */
  function fmtDur(s) {
    if (!s) return '—';
    s = Math.round(s);
    const m = Math.floor(s / 60), sec = s % 60;
    return `${m}:${String(sec).padStart(2, '0')}`;
  }
  function fmtClock(s) { return fmtDur(s); }
  function fmtViews(v) {
    if (!v && v !== 0) return '';
    return v >= 10000 ? (v / 10000).toFixed(1) + ' 万播放' : v + ' 播放';
  }
  function fmtEventTime(t) {
    if (!t) return '';
    const d = new Date(t.replace(' ', 'T'));
    if (isNaN(d)) return '';
    const now = new Date();
    const same = d.toDateString() === now.toDateString();
    return same ? `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
      : `${d.getMonth() + 1}/${d.getDate()}`;
  }
  function feedType(t) {
    return { graft: '新枝', merge: '合并', use: '调用', decay: '降温', eval: '自评' }[t] || t;
  }

  /* ─────────────────────────────────────────── 绑定 */
  function bind() {
    $$('#tree-filters .chip').forEach((b) => b.addEventListener('click', () => {
      $$('#tree-filters .chip').forEach((x) => x.classList.remove('on'));
      b.classList.add('on');
      layerFilter = b.dataset.layer;
      paintTree();
    }));

    $('#btn-eval').addEventListener('click', startEval);
    $('#btn-eval-2').addEventListener('click', startEval);

    const chip3d = $('#chip-3d');
    if (chip3d) chip3d.addEventListener('click', () => {
      const wrap = $('.canvas-wrap');
      const on = wrap.classList.toggle('is3d');
      chip3d.classList.toggle('on', on);
    });
    $('#btn-ask').addEventListener('click', () => ask($('#ask-input').value.trim()));
    $('#ask-input').addEventListener('keydown', (e) => { if (e.key === 'Enter') ask(e.target.value.trim()); });
    $('#btn-ingest').addEventListener('click', doIngest);
    $('#ingest-url').addEventListener('keydown', (e) => { if (e.key === 'Enter') doIngest(); });

    const resUrl = $('#res-url');
    if (resUrl) {
      $('#btn-res-ingest').addEventListener('click', startIngest);
      resUrl.addEventListener('keydown', (e) => { if (e.key === 'Enter') startIngest(); });
      let last = '';
      resUrl.addEventListener('blur', () => {
        const v = resUrl.value.trim();
        if (v && v !== last && /bilibili|b23\.tv|BV[0-9A-Za-z]{10}/i.test(v)) { last = v; lookupPages(); }
      });
    }

    // 本机视频：拖进来或选文件，走 /api/upload（原始字节 + X-Filename）
    const drop = $('#res-drop');
    if (drop) {
      const over = (on) => drop.classList.toggle('over', on);
      ['dragenter', 'dragover'].forEach((ev) => drop.addEventListener(ev, (e) => {
        e.preventDefault(); over(true);
      }));
      ['dragleave', 'drop'].forEach((ev) => drop.addEventListener(ev, (e) => {
        e.preventDefault(); over(false);
      }));
      drop.addEventListener('drop', (e) => {
        const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
        uploadFile(f);
      });
      $('#btn-res-pick').addEventListener('click', () => $('#res-file').click());
      $('#res-file').addEventListener('change', (e) => uploadFile(e.target.files && e.target.files[0]));
    }

    $('#omni').addEventListener('keydown', (e) => {
      if (e.key !== 'Enter') return;
      const v = e.target.value.trim();
      if (!v) return;
      if (/bilibili|b23\.tv|BV[0-9A-Za-z]{10}|av\d+/i.test(v)) {
        location.hash = '#/fav';
        $('#ingest-url').value = v;
        e.target.value = '';
        setTimeout(doIngest, 120);
      } else {
        location.hash = '#/recall';
        $('#ask-input').value = v;
        e.target.value = '';
        setTimeout(() => ask(v), 80);
      }
    });
    document.addEventListener('keydown', (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault(); $('#omni').focus(); $('#omni').select();
      }
      if (e.key === 'Escape') { closeDrawer(); closeModal(); }
    });
    $('#modal-wrap').addEventListener('click', (e) => { if (e.target.id === 'modal-wrap') closeModal(); });
    addEventListener('hashchange', route);
    let rt = null;
    addEventListener('resize', () => {
      clearTimeout(rt);
      rt = setTimeout(() => { if (current === 'tree') paintTree(); }, 250);
    });
  }

  async function boot() {
    if (location.search.indexOf('notrans') >= 0) document.body.classList.add('notrans');
    bind(); bg();
    try { await loadState(); } catch (e) { toast('连不上本地服务', true); }
    route();
  }
  boot();
})();
