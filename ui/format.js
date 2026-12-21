'use strict';
window.LPMFormat = Object.freeze({
  roles: Object.freeze({
    CEO: 'CEO',
    HR: 'Human resources',
    HEAD: 'Marketing head',
    SUPERVISOR: 'Supervisor',
    EXECUTIVE: 'Marketing executive',
    SALES: 'Sales closer',
  }),
  managers: Object.freeze(['CEO', 'HEAD', 'SUPERVISOR']),
  $: id => document.getElementById(id),
  el(tag, txt, cls) {
    const n = document.createElement(tag);
    if (txt !== undefined) n.textContent = txt;
    if (cls) n.className = cls;
    return n;
  },
  humanLabel: s => String(s).replaceAll('_', ' ').toLowerCase().replace(/^./, c => c.toUpperCase()),
  plural: (n, one, many) => n + ' ' + (n === 1 ? one : (many || one + 's')),
  isHexId: s => typeof s === 'string' && /^[a-f0-9]{32}$/.test(s),
  istStamp: t => new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(t * 1000)) + ' IST',
  plusMinutesLocal: (sec, mins = 15) => new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Asia/Kolkata',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date((sec + mins * 60) * 1000)).replace(' ', 'T'),
  plusDaysIso: (sec, days = 30) => new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Kolkata',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date((sec + days * 86400) * 1000)),
  rupees: minor => new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 2,
  }).format(minor / 100),
  syntheticSource: s => ['Synthetic', 'Synthetic campaign'].includes(s),
});
