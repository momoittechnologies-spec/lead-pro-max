'use strict';
window.LPMCharts = Object.freeze({
  trendSvg(trend, key, maximum) {
    const ns = 'http://www.w3.org/2000/svg';
    const rawMax = Math.max(1, maximum);
    const max = rawMax > 1 && rawMax % 2 === 1 ? rawMax + 1 : rawMax;
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 420 140');
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', key + ' trend chart');
    svg.className.baseVal = 'trend-svg';
    const title = document.createElementNS(ns, 'title');
    title.textContent = key + ' over selected period';
    svg.append(title);
    // Baseline & subtle mid/top grid lines with unique integer Y-axis labels
    const ticks = max === 1
      ? [[18, '1'], [60, ''], [102, '0']]
      : [[18, String(max)], [60, String(max / 2)], [102, '0']];
    for (const [gy, lbl] of ticks) {
      const line = document.createElementNS(ns, 'line');
      line.setAttribute('x1', '28'); line.setAttribute('x2', '412');
      line.setAttribute('y1', gy); line.setAttribute('y2', gy);
      line.setAttribute('stroke', gy === 102 ? '#cbd5e1' : '#eef2f6');
      line.setAttribute('stroke-width', '1');
      svg.append(line);
      if (lbl) {
        const yl = document.createElementNS(ns, 'text');
        yl.setAttribute('x', '22'); yl.setAttribute('y', gy + 3);
        yl.setAttribute('text-anchor', 'end'); yl.setAttribute('font-size', '9');
        yl.setAttribute('fill', '#64748b'); yl.textContent = lbl;
        svg.append(yl);
      }
    }
    const usable = 376;
    const slot = usable / Math.max(1, trend.length);
    const bw = Math.max(12, Math.min(48, Math.floor(slot) - 8));
    trend.forEach((pt, i) => {
      const v = pt[key];
      const h = v > 0 ? Math.max(4, Math.round((v / max) * 84)) : 2;
      const x = Math.round(32 + i * slot + (slot - bw) / 2);
      const y = 102 - h;
      const rect = document.createElementNS(ns, 'rect');
      rect.setAttribute('x', x); rect.setAttribute('y', y);
      rect.setAttribute('width', bw); rect.setAttribute('height', h);
      rect.setAttribute('rx', '4');
      rect.setAttribute('fill', v > 0 ? '#0aa59d' : '#dbe4ee');
      const tt = document.createElementNS(ns, 'title');
      tt.textContent = pt.from.slice(5) + (pt.from === pt.to ? '' : ' to ' + pt.to.slice(5)) + ': ' + v;
      rect.append(tt);
      if (v > 0) {
        const vt = document.createElementNS(ns, 'text');
        vt.setAttribute('x', x + bw / 2); vt.setAttribute('y', y - 4);
        vt.setAttribute('text-anchor', 'middle'); vt.setAttribute('font-size', '9.5');
        vt.setAttribute('font-weight', '700'); vt.setAttribute('fill', '#0f766e');
        vt.textContent = String(v);
        svg.append(vt);
      }
      const txt = document.createElementNS(ns, 'text');
      txt.setAttribute('x', x + bw / 2); txt.setAttribute('y', 118);
      txt.setAttribute('text-anchor', 'middle'); txt.setAttribute('font-size', '9');
      txt.setAttribute('fill', '#526879');
      txt.textContent = pt.from.slice(5);
      svg.append(rect, txt);
    });
    return svg;
  },
});
