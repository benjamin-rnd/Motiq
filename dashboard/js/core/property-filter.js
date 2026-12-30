// Filters for the values of an event property, in the format of the API:
//   { values: ['home', 'detail'] }  one of these values
//   { min: 350, max: 400 }          from min up to, but not including, max;
//                                   without max, the range is open
// A property without a filter has null.
const PropertyFilter = (() => {
  // 1, '1' and true are different values
  function key(value) {
    return JSON.stringify(value);
  }

  function hasValue(filter, value) {
    return filter?.values?.some((other) => key(other) === key(value)) ?? false;
  }

  // Adds or removes a value. Removing the last one gives null.
  function toggleValue(filter, value) {
    const values = filter?.values ?? [];
    if (!hasValue(filter, value)) return { values: [...values, value] };
    const remaining = values.filter((other) => key(other) !== key(value));
    return remaining.length > 0 ? { values: remaining } : null;
  }

  // The first and last of the bins a range covers, or null
  function coveredBins(filter, bins) {
    if (filter === null || filter.values) return null;
    const { min = -Infinity, max = Infinity } = filter;
    const covered = bins.map((bin) => (bin.max ?? Infinity) > min && bin.min < max);
    return covered.includes(true) ? [covered.indexOf(true), covered.lastIndexOf(true)] : null;
  }

  function fromBins(bins, first, last) {
    const filter = { min: bins[first].min };
    if (bins[last].max !== null) filter.max = bins[last].max;
    return filter;
  }

  // 'home or detail', '350 to 400'
  function label(filter) {
    if (!filter.values) return Format.range(filter);
    return filter.values.map((value) => Format.propertyValue(value)).join(' or ');
  }

  return { key, hasValue, toggleValue, coveredBins, fromBins, label };
})();
