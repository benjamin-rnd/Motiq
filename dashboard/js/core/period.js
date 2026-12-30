// The period the Event Explorer shows: whole days in the browser's time zone.
//
// A period is either { preset: '7d' } (a key of PERIODS, ending today) or
// { first, last } with the first and last day. Days are Dates at midnight.
const Period = (() => {
  const MS_PER_DAY = 24 * 60 * 60 * 1000;

  function today() {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), now.getDate());
  }

  function addDays(day, count) {
    return new Date(day.getFullYear(), day.getMonth(), day.getDate() + count);
  }

  // Rounded, because a day has 23 or 25 hours when the clocks change
  function countDays({ first, last }) {
    return Math.round((last - first) / MS_PER_DAY) + 1;
  }

  // The first and last day of a period. A preset moves on at midnight.
  function range(period) {
    if (!period.preset) return { first: period.first, last: period.last };
    const last = today();
    return { first: addDays(last, 1 - PERIODS[period.preset].days), last };
  }

  // '2026-12-03', as in the API and in date inputs
  function toIso(day) {
    const pad = (number, length = 2) => String(number).padStart(length, '0');
    return `${pad(day.getFullYear(), 4)}-${pad(day.getMonth() + 1)}-${pad(day.getDate())}`;
  }

  function fromIso(text) {
    const [year, month, day] = text.split('-').map(Number);
    return new Date(year, month - 1, day);
  }

  // '3 Dec' or '3 Dec – 9 Dec'
  function label({ first, last }) {
    return +first === +last ? Format.day(first) : `${Format.day(first)} – ${Format.day(last)}`;
  }

  // The query parameters for the API
  function params(period) {
    const { first, last } = range(period);
    return {
      start: toIso(first),
      end: toIso(last),
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    };
  }

  return { today, addDays, countDays, range, toIso, fromIso, label, params };
})();
