/* 知枝 · 知识树渲染器（原生 SVG，无依赖）
   布局：你 → 枝（branch hub）→ 簇（cluster of knowledge nodes）
   知识点的径向位置由掌握度决定：越熟越往里沉。 */
(function () {
  const NS = 'http://www.w3.org/2000/svg';
  const CX = 600, CY = 400;
  const HUB_R = 186;
  const CLUSTER_R = 300;
  const TAU = Math.PI * 2;

  function el(tag, attrs, parent) {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs || {}) {
      if (attrs[k] === undefined || attrs[k] === null) continue;
      n.setAttribute(k, attrs[k]);
    }
    if (parent) parent.appendChild(n);
    return n;
  }
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const polar = (a, r) => ({ x: CX + Math.cos(a) * r, y: CY + Math.sin(a) * r });
  function hash(s) {
    let h = 2166136261;
    for (let i = 0; i < (s || '').length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
    return (h >>> 0) / 4294967295;
  }

  let svg, viewport, tf = { k: 1, x: 0, y: 0 };

  function init() {
    svg = document.getElementById('tree');
    viewport = el('g', { id: 'viewport' });
    svg.appendChild(viewport);
    bindZoom();
  }

  function bindZoom() {
    let drag = null;
    svg.addEventListener('pointerdown', (e) => {
      if (e.target.closest('.node') || e.target.closest('.hub')) return;
      drag = { x: e.clientX, y: e.clientY, ox: tf.x, oy: tf.y };
      svg.classList.add('dragging');
      try { svg.setPointerCapture(e.pointerId); } catch (_) {}
    });
    svg.addEventListener('pointermove', (e) => {
      if (!drag) return;
      tf.x = drag.ox + (e.clientX - drag.x);
      tf.y = drag.oy + (e.clientY - drag.y);
      apply();
    });
    svg.addEventListener('pointerup', (e) => {
      if (!drag) return;
      drag = null; svg.classList.remove('dragging');
      try { svg.releasePointerCapture(e.pointerId); } catch (_) {}
    });
    svg.addEventListener('wheel', (e) => {
      e.preventDefault();
      const pt = toSvg(e);
      const k2 = clamp(tf.k * Math.exp(-e.deltaY * 0.0014), 0.6, 3.2);
      tf.x = pt.x - k2 * (pt.x - tf.x) / tf.k;
      tf.y = pt.y - k2 * (pt.y - tf.y) / tf.k;
      tf.k = k2;
      apply();
    }, { passive: false });
  }

  function toSvg(e) {
    const r = svg.getBoundingClientRect();
    const vb = svg.viewBox.baseVal;
    const s = Math.min(r.width / vb.width, r.height / vb.height);
    const ox = (r.width - vb.width * s) / 2, oy = (r.height - vb.height * s) / 2;
    return { x: (e.clientX - r.left - ox) / s, y: (e.clientY - r.top - oy) / s };
  }

  function apply() {
    viewport.setAttribute('transform', `translate(${tf.x},${tf.y}) scale(${tf.k})`);
  }

  function layout(st) {
    const all = (st.branches || []);
    const withNodes = all.filter((b) => (st.nodes || []).some((n) => n.branch === b.id));
    const branches = withNodes.length ? withNodes : all;
    const groups = branches.map((b) => ({
      b, nodes: (st.nodes || []).filter((n) => n.branch === b.id),
    }));
    const N = groups.length || 1;
    const RX = 330, RY = 250, HRX = 200, HRY = 152;
    const placed = [];
    groups.forEach((g, gi) => {
      g.angle = -Math.PI / 2 + (gi / N) * TAU;
      const ca = Math.cos(g.angle), sa = Math.sin(g.angle);
      g.hub = { x: CX + ca * HRX, y: CY + sa * HRY };
      g.side = ca >= 0 ? 1 : -1;
      const n = g.nodes.length;
      const gap = n > 8 ? Math.max(17, 300 / (n - 1)) : 30;
      const anchor = { x: CX + ca * RX, y: CY + sa * RY };
      g.nodes.forEach((node, i) => {
        const layer = node.mastery >= 68 ? 'deep' : node.mastery >= 50 ? 'mid' : 'surface';
        const gap = n > 8 ? Math.max(17, 300 / (n - 1)) : 30;
        placed.push(Object.assign({}, node, {
          x: anchor.x + (hash(node.id) - 0.5) * 8,
          y: anchor.y + (i - (n - 1) / 2) * gap,
          layer, side: g.side, cluster: gi, angle: g.angle,
        }));
      });
    });
    return { groups, placed };
  }

  function bow(a, b, bend) {
    const dx = b.x - a.x, dy = b.y - a.y;
    const mx = (a.x + b.x) / 2 - dy * bend, my = (a.y + b.y) / 2 + dx * bend;
    return `M${a.x.toFixed(1)},${a.y.toFixed(1)} Q${mx.toFixed(1)},${my.toFixed(1)} ${b.x.toFixed(1)},${b.y.toFixed(1)}`;
  }

  function defs() {
    const d = el('defs', {}, viewport);
    const g1 = el('radialGradient', { id: 'rootGlow' }, d);
    el('stop', { offset: '0%', 'stop-color': '#6fe3c4', 'stop-opacity': '.5' }, g1);
    el('stop', { offset: '60%', 'stop-color': '#6fe3c4', 'stop-opacity': '.12' }, g1);
    el('stop', { offset: '100%', 'stop-color': '#6fe3c4', 'stop-opacity': '0' }, g1);
    const g2 = el('radialGradient', { id: 'trunk' }, d);
    el('stop', { offset: '0%', 'stop-color': '#123029', 'stop-opacity': '.9' }, g2);
    el('stop', { offset: '100%', 'stop-color': '#123029', 'stop-opacity': '0' }, g2);
  }

  function render(st, opts) {
    if (!svg) init();
    const layerFilter = (opts && opts.layer) || 'all';
    const { groups, placed } = layout(st);
    const byId = {};
    placed.forEach((p) => (byId[p.id] = p));
    viewport.innerHTML = '';
    defs();

    /* 层环 */
    const grid = el('g', {}, viewport);
    [[200, '深层'], [262, '中层'], [318, '表层']].forEach(([r]) => {
      el('circle', { cx: CX, cy: CY, r, fill: 'none', stroke: 'rgba(255,255,255,.045)', 'stroke-width': 1, 'stroke-dasharray': '1 11' }, grid);
    });

    /* 根 */
    const rootG = el('g', {}, viewport);
    el('circle', { cx: CX, cy: CY, r: 150, fill: 'url(#trunk)' }, rootG);
    el('circle', { cx: CX, cy: CY, r: 78, fill: 'url(#rootGlow)', class: 'root-halo' }, rootG);
    el('circle', { cx: CX, cy: CY, r: 30, fill: 'none', stroke: 'rgba(111,227,196,.28)', 'stroke-width': 1 }, rootG);
    el('circle', { cx: CX, cy: CY, r: 17, fill: 'rgba(111,227,196,.14)', stroke: 'rgba(111,227,196,.6)', 'stroke-width': 1 }, rootG);
    el('circle', { cx: CX, cy: CY, r: 5, fill: '#9df3dc' }, rootG);
    const rt = el('text', { x: CX, y: CY + 50, 'text-anchor': 'middle', fill: '#9ec4b8', 'font-size': 11, 'letter-spacing': '.3em' }, rootG);
    rt.textContent = '你';

    /* 枝 */
    const trunkG = el('g', {}, viewport);
    groups.forEach((g) => {
      const color = g.b.color || '#8b93a7';
      el('line', {
        x1: CX, y1: CY, x2: g.hub.x.toFixed(1), y2: g.hub.y.toFixed(1),
        stroke: color, 'stroke-width': 1.2, opacity: '.25',
      }, trunkG);
    });

    /* 枝→知识点 的短连接 */
    const twigG = el('g', {}, viewport);
    groups.forEach((g) => {
      const color = g.b.color || '#8b93a7';
      g.nodes.forEach((n) => {
        const p = byId[n.id];
        if (!p) return;
        el('path', {
          d: bow(g.hub, p, 0.055), fill: 'none', stroke: color, 'stroke-width': .9,
          opacity: '.2', class: 'edge', 'data-a': g.b.id, 'data-b': n.id,
        }, twigG);
      });
    });

    /* 枝 hub */
    const hubG = el('g', {}, viewport);
    groups.forEach((g) => {
      const color = g.b.color || '#8b93a7';
      const n = g.nodes.length;
      const h = el('g', { class: 'hub', 'data-branch': g.b.id }, hubG);
      el('circle', { cx: g.hub.x, cy: g.hub.y, r: 26, fill: color, opacity: '.08' }, h);
      el('circle', { cx: g.hub.x, cy: g.hub.y, r: 17, fill: 'rgba(9,12,17,.85)', stroke: color, 'stroke-width': 1.2 }, h);
      const ic = el('text', {
        x: g.hub.x, y: g.hub.y + 4.5, 'text-anchor': 'middle', 'font-size': 12, fill: color,
      }, h);
      ic.textContent = g.b.icon || '·';
      const above = Math.sin(g.angle) > 0.15;
      const ly = g.hub.y + (above ? -30 : 34);
      const t = el('text', { x: g.hub.x, y: ly, 'text-anchor': 'middle', 'font-size': 12.5, fill: color, 'letter-spacing': '.03em', 'font-weight': 500 }, h);
      t.textContent = g.b.name;
      const c = el('text', { x: g.hub.x, y: ly + (above ? -14 : 15), 'text-anchor': 'middle', 'font-size': 9, fill: '#767e90', 'font-family': 'ui-monospace,monospace' }, h);
      c.textContent = `${n} 点 · ${g.b.mastery || 0}%`;
    });

    /* 前置关系 */
    const preG = el('g', {}, viewport);
    placed.forEach((n) => {
      (n.prereq || []).forEach((pid) => {
        const p = byId[pid];
        if (!p) return;
        el('path', {
          d: bow(n, p, 0.12), fill: 'none', stroke: 'rgba(255,255,255,.45)', 'stroke-width': .8,
          'stroke-dasharray': '2 5', opacity: '.25', class: 'edge', 'data-a': n.id, 'data-b': p.id,
        }, preG);
      });
    });

    /* 潜在链接 */
    const linkG = el('g', {}, viewport);
    (st.links || []).forEach((l) => {
      const a = byId[l.a], b = byId[l.b];
      if (!a || !b) return;
      const lit = a.mastery >= 50 && b.mastery >= 50;
      el('path', {
        d: bow(a, b, 0.12), fill: 'none',
        stroke: lit ? 'rgba(245,180,85,.8)' : 'rgba(255,255,255,.35)',
        'stroke-width': lit ? 1 : .7,
        'stroke-dasharray': lit ? '6 6' : '2 10',
        opacity: 0,
        class: 'edge latent', 'data-a': l.a, 'data-b': l.b,
      }, linkG);
    });

    /* 知识点 */
    const nodeG = el('g', {}, viewport);
    placed.forEach((n, idx) => {
      const br = (st.branches || []).find((b) => b.id === n.branch) || {};
      const color = br.color || '#8b93a7';
      const srcs = (n.sources || []).length;
      const r = clamp(5 + srcs * 1.1 + n.mastery / 26, 5, 12);
      const dim = layerFilter !== 'all' && n.layer !== layerFilter;

      const g = el('g', {
        class: 'node' + (dim ? ' dim' : ''),
        'data-id': n.id,
        style: `transform:translate(${n.x.toFixed(1)}px,${n.y.toFixed(1)}px) scale(.2);opacity:0`,
      }, nodeG);

      el('circle', { r: r * 2.4, fill: color, opacity: n.layer === 'surface' ? '.08' : '.16', class: 'halo' }, g);
      el('circle', {
        r, fill: n.layer === 'surface' ? 'rgba(8,11,16,.9)' : color,
        stroke: color, 'stroke-width': n.layer === 'surface' ? 1.3 : 0,
        'fill-opacity': n.layer === 'deep' ? '.95' : '.85', class: 'core',
      }, g);
      if (n.usedCount) el('circle', { r: 1.8, cx: r * .95, cy: -r * .95, fill: '#f5b455' }, g);
      const ringR = r + 4.5, circ = 2 * Math.PI * ringR, frac = Math.max(0, Math.min(1, (n.mastery || 0) / 100));
      el('circle', {
        r: ringR, fill: 'none', stroke: color, 'stroke-width': 1.1, opacity: n.layer === 'surface' ? '.3' : '.5',
        'stroke-dasharray': `${(circ * frac).toFixed(1)} ${circ.toFixed(1)}`,
        transform: 'rotate(-90)',
      }, g);

      const t = el('text', {
        class: 'label', x: n.side * 11, y: 4,
        'text-anchor': n.side > 0 ? 'start' : 'end',
      }, g);
      t.textContent = n.title.length > 12 ? n.title.slice(0, 11) + '…' : n.title;

      g.addEventListener('click', () => opts.onSelect && opts.onSelect(n.id));
      g.addEventListener('pointerenter', (e) => {
        opts.onHover && opts.onHover(n, e);
        highlight(n.id, true);
      });
      g.addEventListener('pointerleave', () => {
        opts.onHover && opts.onHover(null);
        highlight(n.id, false);
      });
      g.addEventListener('pointermove', (e) => opts.onMove && opts.onMove(n, e));

      const from = { x: CX + (n.x - CX) * .45, y: CY + (n.y - CY) * .45 };
      g.style.transform = `translate(${from.x.toFixed(1)}px,${from.y.toFixed(1)}px) scale(.2)`;
      setTimeout(() => {
        g.style.transform = `translate(${n.x.toFixed(1)}px,${n.y.toFixed(1)}px) scale(1)`;
        g.style.opacity = dim ? '.1' : '1';
      }, 60 + Math.min(idx, 44) * 12);
    });

    apply();
    render.__placed = placed;
    return placed;
  }

  function highlight(id, on) {
    if (!viewport) return;
    const edges = viewport.querySelectorAll('.edge');
    if (!on) {
      edges.forEach((e) => { e.style.opacity = ''; e.removeAttribute('stroke-width'); });
      viewport.querySelectorAll('.node').forEach((n) => n.classList.remove('dim2'));
      return;
    }
    viewport.querySelectorAll('.node').forEach((n) => {
      if (n.dataset.id !== id) n.classList.add('dim2');
    });
    edges.forEach((e) => {
      if (e.dataset.a === id || e.dataset.b === id) {
        e.setAttribute('stroke-width', '1.8'); e.style.opacity = '.95';
      } else e.style.opacity = '.03';
    });
  }

  function focus(id) {
    const n = (render.__placed || []).find((p) => p.id === id);
    if (!n) return;
    tf.k = 1.55;
    tf.x = CX - n.x * tf.k;
    tf.y = CY - n.y * tf.k;
    apply();
  }

  window.KTree = { render, focus };
})();
