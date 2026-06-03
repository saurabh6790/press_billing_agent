export const money = (v, currency = '₹') =>
  `${currency} ${Number(v || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}`;
export const titleCase = (s) => (!s ? '' : String(s).split('_').map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(' '));
export const enforceTheme = (s) => ({ running: 'green', stopped: 'orange', terminated: 'red' }[s] || 'gray');
