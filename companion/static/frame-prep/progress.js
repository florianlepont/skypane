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
 * the write and returns 1; fraction() is the current value; fail(stage, region)
 * marks where the run failed and returns {stage, region, fraction}, with the
 * fraction as it stood (a failure never moves the bar); failure() is that mark
 * or null.
 */
export function createProgress(regions) {
  const weights = new Map();
  for (const region of regions) weights.set(region.name, count(region.data.length));
  const weightSum = [...weights.values()].reduce((sum, weight) => sum + weight, 0);
  const done = new Map([...weights.keys()].map((name) => [name, 0]));
  let best = 0;
  let failure = null;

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
    fail(stage, region) {
      failure = { stage: String(stage), region: String(region || ""), fraction: best };
      return failure;
    },
    failure() {
      return failure;
    },
    regionFraction(name) {
      return done.has(name) ? done.get(name) : 0;
    },
  };
}

/**
 * What an event says is happening, as plain data with no wording:
 * {stage, region, again, attempt}. `stage` is "connect", "erase", "write",
 * "verify", "register" or "restart"; `region` is "" for a stage that has
 * none; `again` is true for a region written once more after a check found a
 * difference, and `attempt` is then the number of that pass (1 or 2), else 0.
 */
export function describeEvent(event) {
  const again = event.stage === "write" && Number(event.attempt) > 0;
  return {
    stage: event.stage,
    region: event.region || "",
    again,
    attempt: again ? Number(event.attempt) : 0,
  };
}

/** A string that differs when, and only when, what is said about the stage does. */
export function stageKey(described) {
  return [described.stage, described.region, described.attempt].join("|");
}

/**
 * The rows of the stage list for a write of `regions`, in order: the
 * connection, one row per region, then the verification, the registration
 * and the restart. A row is named by its region, or by the stage for the
 * others (no region carries one of those four names).
 */
export function stageRows(regions) {
  return ["connect", ...regions.map((region) => region.name), "verify", "register", "restart"];
}

/** The row a described stage belongs to: its region for an erase or a write, else the stage. */
export function rowOf(described) {
  return described.stage === "erase" || described.stage === "write"
    ? described.region
    : described.stage;
}

/**
 * The state of each of `rows` when `current` is the row in progress: "current"
 * for it, "done" for a row before it or one `isDone(row)` says is finished (a
 * region already written when another is written again), "later" for the
 * rest. A current row that is not in the list leaves every row later.
 */
export function rowStates(rows, current, isDone = () => false) {
  const at = rows.indexOf(current);
  return rows.map((row, index) => {
    if (at < 0) return "later";
    if (index === at) return "current";
    return index < at || isDone(row) ? "done" : "later";
  });
}
