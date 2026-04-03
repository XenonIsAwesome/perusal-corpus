export function formatDate(seconds) {
  return new Date(seconds * 1000).toISOString().slice(0, 10);
}
