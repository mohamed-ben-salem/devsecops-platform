export const statusMeta = {
  paid: { label: 'Paid', color: '#2f7d5c', bg: '#eaf4ee' },
  pending: { label: 'Pending', color: '#b26a12', bg: '#fdf3e2' },
  refunded: { label: 'Refunded', color: '#b0463d', bg: '#fbecea' },
  cancelled: { label: 'Cancelled', color: '#6b7280', bg: '#f1f0ec' }
};

export function currency(value) {
  const amount = Number(value || 0);
  return `${amount.toLocaleString('en-US', { minimumFractionDigits: 3, maximumFractionDigits: 3 })} TND`;
}

export function formatDate(value) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit'
  }).format(date);
}

export function formatShortDate(value) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit'
  }).format(date);
}

export function initials(name = '') {
  return (
    String(name)
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase())
      .join('') || '?'
  );
}

export function statusLabel(status) {
  return (statusMeta[status] || statusMeta.cancelled).label;
}
