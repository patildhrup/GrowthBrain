export function parseDate(value) {
  if (!value) return null;
  let text = String(value);
  // SQLite returns naive datetimes; the API serialises them without an offset
  // even though they are UTC. Treat such strings as UTC so relative times and
  // countdowns are not shifted by the viewer's timezone.
  if (
    /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/.test(text) &&
    !/(Z|[+-]\d{2}:?\d{2})$/.test(text)
  ) {
    text = `${text.replace(" ", "T")}Z`;
  }
  const date = new Date(text);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatDate(value) {
  if (!value) return "—";
  const date = parseDate(value);
  if (!date) return "—";
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDay(value) {
  if (!value) return "—";
  const date = parseDate(value);
  if (!date) return "—";
  return date.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

export function timeAgo(value) {
  if (!value) return "—";
  const date = parseDate(value);
  if (!date) return "—";
  const seconds = Math.round((Date.now() - date.getTime()) / 1000);
  if (seconds < 0) return "just now";
  if (seconds < 45) return `${seconds}s ago`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days}d ago`;
  return formatDay(value);
}

export function countdown(value) {
  if (!value) return "—";
  const target = parseDate(value)?.getTime();
  if (!target) return "—";
  const diff = target - Date.now();
  if (diff <= 0) return "expired";
  const minutes = Math.floor(diff / 60000);
  if (minutes < 60) return `${minutes}m ${Math.floor((diff % 60000) / 1000)}s`;
  const hours = Math.floor(minutes / 60);
  return `${hours}h ${minutes % 60}m`;
}

export function pct(value, total) {
  if (!total) return "0%";
  return `${Math.round((value / total) * 100)}%`;
}

export function shortId(id, length = 8) {
  if (!id) return "—";
  return id.slice(0, length);
}

export function titleCase(value) {
  if (!value) return "";
  return String(value)
    .replace(/[_.-]+/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

export function platformLabel(value) {
  return { x: "X", linkedin: "LinkedIn", instagram: "Instagram" }[value] || titleCase(value);
}

export function errorMessage(error) {
  return (
    error?.friendlyMessage ||
    error?.response?.data?.detail ||
    error?.message ||
    "Something went wrong"
  );
}
