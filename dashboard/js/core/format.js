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

  // Any number an app may send, shortened to what is worth reading: 211.1538 → '211.2'
  function measure(n) {
    if (n == null) return PLACEHOLDER;
    return Number.isInteger(n) ? number(n) : n.toLocaleString('en-US', { maximumSignificantDigits: 4 });
  }

  // '1 event', '1,234 events'
  function count(n, noun) {
    return `${number(n)} ${noun}${n === 1 ? '' : 's'}`;
  }

  // A part of a whole: '42%'. A small part never looks like none.
  function share(part, whole) {
    if (!whole) return PLACEHOLDER;
    const percentage = part / whole * 100;
    return percentage > 0 && percentage < 1 ? '<1%' : `${Math.round(percentage)}%`;
  }

  // Dates in the time zone of the browser: '3 Dec' and '3 Dec, 14:05:09'
  function day(date) {
    return date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
  }

  function dateTime(date) {
    return `${day(date)}, ${date.toLocaleTimeString('en-GB')}`;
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

  return { number, decimal, measure, count, share, day, dateTime, duration, label };
})();
