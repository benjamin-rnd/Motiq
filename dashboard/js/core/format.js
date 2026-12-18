// Turns API values into display text. Every formatter shows PLACEHOLDER
// for a missing value.
const Format = (() => {
  function number(n) {
    if (n == null) return PLACEHOLDER;
    return Number(n).toLocaleString('en-US');
  }

  function decimal(n, digits = 1) {
    if (n == null) return PLACEHOLDER;
    return Number(n).toFixed(digits);
  }

  function duration(seconds) {
    if (seconds == null) return PLACEHOLDER;
    return `${Math.round(seconds / 60)} min`;
  }

  // An API key as a label: 'larger_text' → 'Larger Text', 'dark' → 'Dark'.
  // Keys listed in LABEL_OVERRIDES get their spelling from there.
  function label(key) {
    if (Object.hasOwn(LABEL_OVERRIDES, key)) return LABEL_OVERRIDES[key];
    return key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
  }

  return { number, decimal, duration, label };
})();
