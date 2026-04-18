export function formatDate(seconds) {
  return new Date(seconds * 1000).toISOString().slice(0, 10);
}

export function formatWeight(grams) {
  if (grams < 1000) return `${grams} g`;
  return `${(grams / 1000).toFixed(2)} kg`;
}
