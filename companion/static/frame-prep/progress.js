/*
 * SkyPane companion - frame-prep/progress.js.
 *
 * The arithmetic of the progress bar of a frame write, with no DOM and no
 * imports. The library reports progress per region in the bytes it sends
 * (compressed ones when compression is on), so one bar over every region
 * weighs each region by its raw length and uses the library's own
 * written/total ratio inside it. The model keeps only names and lengths, never
 * a region's data, and its fraction never goes back: a region written again
 * after a failed check starts at its own best so far.
 */

/** A count that is a finite number of at least zero, else zero. */
function count(value) {
  return Number.isFinite(value) && value > 0 ? value : 0;
}

/**
 * The progress model of a write of `regions` ([{name, data}], the write plan's
 * region objects). onWrite(name, written, total) takes one library callback
 * and returns the overall fraction in 0..1; complete() is for the stages after
 * the write and returns 1; fraction() is the current value.
 */
export function createProgress(regions) {
  const weights = new Map();
  for (const region of regions) weights.set(region.name, count(region.data.length));
  const weightSum = [...weights.values()].reduce((sum, weight) => sum + weight, 0);
  const done = new Map([...weights.keys()].map((name) => [name, 0]));
  let best = 0;

  function overall() {
    if (weightSum === 0) return 1;
    let sum = 0;
    for (const [name, weight] of weights) sum += weight * done.get(name);
    return sum / weightSum;
  }

  return {
    onWrite(name, written, total) {
      if (!weights.has(name)) return best;
      const ratio = count(total) === 0 ? 1 : Math.min(1, count(written) / count(total));
      done.set(name, Math.max(done.get(name), ratio));
      best = Math.max(best, overall());
      return best;
    },
    complete() {
      for (const name of done.keys()) done.set(name, 1);
      best = 1;
      return best;
    },
    fraction() {
      return best;
    },
  };
}
