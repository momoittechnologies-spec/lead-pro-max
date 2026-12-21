'use strict';
window.LPMCharts = Object.freeze({
  trendSvg(trend, key, maximum) {
    const ns = 'http://www.w3.org/2000/svg';
    const max = Math.max(1, maximum);
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 420 120');
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', key + ' trend chart');
    svg.className.baseVal = 'trend-svg';
    const title = document.createElementNS(ns, 'title');
    title.textContent = key + ' over selected period';
    svg.append(title);
    const bw = Math.max(12, Math.floor(380 / Math.max(1, trend.length)) - 6);
    trend.forEach((pt, i) => {
      const v = pt[key];
      const h = Math.max(2, Math.round((v / max) * 84));
      const x = 20 + i * (bw + 6);
      const y = 98 - h;
      const rect = document.createElementNS(ns, 'rect');
      rect.setAttribute('x', x);
      rect.setAttribute('y', y);
      rect.setAttribute('width', bw);
      rect.setAttribute('height', h);
      rect.setAttribute('rx', '4');
      rect.setAttribute('fill', '#0aa59d');
      const tt = document.createElementNS(ns, 'title');
      tt.textContent = pt.from.slice(5) + ': ' + v;
      rect.append(tt);
      const txt = document.createElementNS(ns, 'text');
      txt.setAttribute('x', x + bw / 2);
      txt.setAttribute('y', 113);
      txt.setAttribute('text-anchor', 'middle');
      txt.setAttribute('font-size', '9');
      txt.setAttribute('fill', '#526879');
      txt.textContent = pt.from.slice(5);
      svg.append(rect, txt);
    });
    return svg;
  },
});
