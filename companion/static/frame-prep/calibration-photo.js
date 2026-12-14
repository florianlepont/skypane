/*
 * SkyPane companion - frame-prep/calibration-photo.js.
 *
 * Reads a photo of the frame showing the calibration screen and proposes how
 * many pixels the mat hides on each of the four sides, or refuses with a
 * reason. Pure functions over an ImageData-shaped object ({width, height,
 * data}, RGBA bytes): no DOM, no network, no storage, no clock. A photo is
 * never kept or passed on; the module only returns four small integers, a
 * confidence for each and a residual.
 *
 * The reading, in steps:
 *  1. The photo is turned to grey and reduced to at most MAX_SIDE pixels on its
 *     long side.
 *  2. The four checker marks inside the screen's always-visible core are found
 *     by a correlation with the mark's pattern at several sizes, then fitted
 *     to sub-pixel positions with the exact pattern.
 *  3. A homography from the screen's pixels to the photo is fitted on the four
 *     mark centres. A photo whose marks form a shape far from the screen's own
 *     (too tilted) is refused.
 *  4. Each of the three rulers on a side is sampled along its length, in
 *     screen coordinates, in two strips (the ruler's line with the paper
 *     beside it, and the ticks). The ticks' pattern is taken out of the first
 *     strip and a step is fitted to what is left: a level for the mat, a level
 *     for the visible ruler and the position of the step between them. The mat
 *     may be any colour. The step's position is the first visible pixel.
 *  5. The rulers of a side that agree are averaged, weighted by how clear each
 *     one is, and the side's count is that position rounded up, so that a pixel
 *     the mat covers is never counted as visible.
 *
 * Accuracy is measured on synthetic photos only; the confidence says how
 * clearly a side could be read, not how close it is.
 */

/**
 * The geometry of the calibration screen the server draws, in screen pixels.
 * It is the dictionary the server's layout() returns.
 */
export const LAYOUT = Object.freeze({
  revision: 1,
  panel: [800, 480],
  pitch: 5,
  number_step: 25,
  ruler_length: 200,
  short_tick: 6,
  long_tick: 14,
  number_offset: 16,
  number_font_px: 12,
  sides: ["top", "bottom", "left", "right"],
  ruler_positions: {
    top: [260, 400, 540],
    bottom: [260, 400, 540],
    left: [120, 240, 360],
    right: [120, 240, 360],
  },
  ruler_tick_signs: {
    top: [1, 1, -1],
    bottom: [1, 1, -1],
    left: [1, 1, 1],
    right: [1, 1, 1],
  },
  mark_centres: [[235, 130], [565, 130], [235, 350], [565, 350]],
  mark_size: 36,
  mark_border: 2,
  mark_cells: 4,
});

/** The longest side, in pixels, the photo is reduced to before reading. */
export const MAX_SIDE = 1600;
/** A reading above this many hidden pixels is refused: the reader only handles photos where the marks stay visible. */
export const MARGIN_LIMIT = 100;
/** A side whose confidence is at least this is "confident"; a lower one should be checked by hand. */
export const CONFIDENCE_THRESHOLD = 0.6;
/** The photo's refusal reasons, a closed list. */
export const REFUSAL_REASONS = Object.freeze([
  "marks_not_found",
  "too_tilted",
  "residual_too_large",
  "unreadable_side",
  "margin_over_limit",
]);

const PANEL_W = LAYOUT.panel[0];
const PANEL_H = LAYOUT.panel[1];
const SIDES = LAYOUT.sides;
// A mark whose match with the pattern is below this share of the best mark's is
// taken to be partly under the mat (marks in full view match within about 8%).
const HIDDEN_MARK_RATIO = 0.88;
// A measured edge lies within a few tenths of a pixel of the true one, on
// either side; this much is allowed above a whole pixel before the count
// is rounded up to the next one.
const ROUND_SLACK = 0.6;

// ---------------------------------------------------------------------------
// Pixels

/** Grey levels (0 to 255, float) of an ImageData-shaped object. */
export function greyscale(image) {
  const { width, height, data } = image;
  const pixels = new Float32Array(width * height);
  for (let i = 0, j = 0; i < pixels.length; i += 1, j += 4) {
    pixels[i] = 0.299 * data[j] + 0.587 * data[j + 1] + 0.114 * data[j + 2];
  }
  return { width, height, pixels };
}

function resizePass(src, srcW, srcH, dstW, vertical) {
  // Area average along one axis; `dstW` is the new length along it.
  const length = vertical ? srcH : srcW;
  const lines = vertical ? srcW : srcH;
  const ratio = length / dstW;
  const out = new Float32Array(vertical ? srcW * dstW : dstW * srcH);
  for (let o = 0; o < dstW; o += 1) {
    const a = o * ratio;
    const b = (o + 1) * ratio;
    const first = Math.floor(a);
    const last = Math.min(length - 1, Math.ceil(b) - 1);
    for (let line = 0; line < lines; line += 1) {
      let sum = 0;
      for (let i = first; i <= last; i += 1) {
        const weight = Math.min(b, i + 1) - Math.max(a, i);
        const index = vertical ? i * srcW + line : line * srcW + i;
        sum += weight * src[index];
      }
      out[vertical ? o * srcW + line : line * dstW + o] = sum / ratio;
    }
  }
  return out;
}

/** The grey image averaged down to width x height. */
export function resizeArea(grey, width, height) {
  const across = resizePass(grey.pixels, grey.width, grey.height, width, false);
  const down = resizePass(across, width, grey.height, height, true);
  return { width, height, pixels: down };
}

function limitSize(grey) {
  const longSide = Math.max(grey.width, grey.height);
  if (longSide <= MAX_SIDE) return grey;
  const factor = MAX_SIDE / longSide;
  return resizeArea(grey, Math.max(1, Math.round(grey.width * factor)),
    Math.max(1, Math.round(grey.height * factor)));
}

function sampleAt(grey, x, y) {
  // Bilinear value at a point of the photo; pixel (i, j) covers [i, i+1) x [j, j+1).
  const fx = x - 0.5;
  const fy = y - 0.5;
  const x0 = Math.floor(fx);
  const y0 = Math.floor(fy);
  const ax = fx - x0;
  const ay = fy - y0;
  const { width, height, pixels } = grey;
  const xa = Math.min(width - 1, Math.max(0, x0));
  const xb = Math.min(width - 1, Math.max(0, x0 + 1));
  const ya = Math.min(height - 1, Math.max(0, y0));
  const yb = Math.min(height - 1, Math.max(0, y0 + 1));
  const top = pixels[ya * width + xa] * (1 - ax) + pixels[ya * width + xb] * ax;
  const bottom = pixels[yb * width + xa] * (1 - ax) + pixels[yb * width + xb] * ax;
  return top * (1 - ay) + bottom * ay;
}

// ---------------------------------------------------------------------------
// Homography

/** Solves a x = b for a square system by Gaussian elimination, or null. */
function solve(a, b) {
  const n = b.length;
  const m = a.map((row, i) => [...row, b[i]]);
  for (let col = 0; col < n; col += 1) {
    let pivot = col;
    for (let r = col + 1; r < n; r += 1) {
      if (Math.abs(m[r][col]) > Math.abs(m[pivot][col])) pivot = r;
    }
    if (Math.abs(m[pivot][col]) < 1e-12) return null;
    [m[col], m[pivot]] = [m[pivot], m[col]];
    for (let r = 0; r < n; r += 1) {
      if (r === col) continue;
      const factor = m[r][col] / m[col][col];
      for (let c = col; c <= n; c += 1) m[r][c] -= factor * m[col][c];
    }
  }
  return m.map((row, i) => row[n] / row[i]);
}

/**
 * The homography (nine numbers, row-major, the last one 1) taking four
 * points `from` to four points `to`, each a list of [x, y]; null when the
 * points are degenerate.
 */
export function fitHomography(from, to) {
  const a = [];
  const b = [];
  for (let i = 0; i < 4; i += 1) {
    const [x, y] = from[i];
    const [u, v] = to[i];
    a.push([x, y, 1, 0, 0, 0, -u * x, -u * y]);
    b.push(u);
    a.push([0, 0, 0, x, y, 1, -v * x, -v * y]);
    b.push(v);
  }
  const h = solve(a, b);
  return h === null ? null : [...h, 1];
}

/** The point [x, y] taken through homography `h`. */
export function applyHomography(h, x, y) {
  const w = h[6] * x + h[7] * y + h[8];
  return [(h[0] * x + h[1] * y + h[2]) / w, (h[3] * x + h[4] * y + h[5]) / w];
}

// ---------------------------------------------------------------------------
// The checker marks

// Cell widths, in pixels of a level, searched first; the levels are the photo
// and the photo averaged down by 2 and by 4, so the marks are found whatever
// the photo's scale.
const COARSE_WIDTHS = [2.4, 2.9, 3.5, 4.2];
const LEVEL_FACTORS = [1, 0.5, 0.25];
const COARSE_THRESHOLD = 0.4;
const PEAKS_PER_PASS = 30;
const FINE_CANDIDATES = 24;
const CELL_PANEL_PX = (LAYOUT.mark_size - 2 * LAYOUT.mark_border) / LAYOUT.mark_cells;
const RING_RATIO = LAYOUT.mark_border / CELL_PANEL_PX;

function integralImages(grey) {
  const { width, height, pixels } = grey;
  const stride = width + 1;
  const sum = new Float64Array(stride * (height + 1));
  const sq = new Float64Array(stride * (height + 1));
  for (let y = 0; y < height; y += 1) {
    let rowSum = 0;
    let rowSq = 0;
    for (let x = 0; x < width; x += 1) {
      const v = pixels[y * width + x];
      rowSum += v;
      rowSq += v * v;
      const at = (y + 1) * stride + x + 1;
      sum[at] = sum[at - stride] + rowSum;
      sq[at] = sq[at - stride] + rowSq;
    }
  }
  return { stride, sum, sq };
}

function checkerKernel(width) {
  // Weight of each pixel of a window that is four cells of `width` wide, the
  // cells alternating +1 and -1 and a pixel straddling two cells counting the
  // overlap of each.
  const length = Math.ceil(4 * width);
  const kernel = new Float64Array(length);
  for (let i = 0; i < length; i += 1) {
    const a = i;
    const b = Math.min(i + 1, 4 * width);
    let value = 0;
    for (let cell = 0; cell < 4; cell += 1) {
      const overlap = Math.max(0, Math.min(b, (cell + 1) * width) - Math.max(a, cell * width));
      value += (cell % 2 === 0 ? 1 : -1) * overlap;
    }
    kernel[i] = value;
  }
  return kernel;
}

function checkerPeaks(grey, integral, width, level) {
  const kernel = checkerKernel(width);
  const size = kernel.length;
  const outW = grey.width - size + 1;
  const outH = grey.height - size + 1;
  if (outW < 3 || outH < 3) return [];
  const { pixels } = grey;
  const across = new Float32Array(outW * grey.height);
  for (let y = 0; y < grey.height; y += 1) {
    const row = y * grey.width;
    for (let x = 0; x < outW; x += 1) {
      let s = 0;
      for (let i = 0; i < size; i += 1) s += kernel[i] * pixels[row + x + i];
      across[y * outW + x] = s;
    }
  }
  let energy = 0;
  for (let i = 0; i < size; i += 1) energy += kernel[i] * kernel[i];
  const cells = size * size;
  const score = new Float32Array(outW * outH);
  const { stride, sum, sq } = integral;
  for (let y = 0; y < outH; y += 1) {
    for (let x = 0; x < outW; x += 1) {
      let s = 0;
      for (let j = 0; j < size; j += 1) s += kernel[j] * across[(y + j) * outW + x];
      const a = y * stride + x;
      const d = (y + size) * stride + x;
      const total = sum[d + size] - sum[d] - sum[a + size] + sum[a];
      const total2 = sq[d + size] - sq[d] - sq[a + size] + sq[a];
      const variance = total2 - (total * total) / cells;
      if (variance < cells * 9) continue;
      // The mark's top-left cell is black, so the pattern is the kernel's negative.
      score[y * outW + x] = -s / (energy * Math.sqrt(variance));
    }
  }
  return pickPeaks(score, outW, outH, width, size, level);
}

function pickPeaks(score, outW, outH, width, size, level) {
  const peaks = [];
  for (let y = 1; y < outH - 1; y += 1) {
    for (let x = 1; x < outW - 1; x += 1) {
      const v = score[y * outW + x];
      if (v < COARSE_THRESHOLD) continue;
      let top = true;
      for (let dy = -1; dy <= 1 && top; dy += 1) {
        for (let dx = -1; dx <= 1; dx += 1) {
          if ((dx || dy) && score[(y + dy) * outW + x + dx] > v) {
            top = false;
            break;
          }
        }
      }
      if (top) peaks.push({ score: v, x: x + size / 2, y: y + size / 2, w: width, level });
    }
  }
  peaks.sort((a, b) => b.score - a.score);
  return peaks.slice(0, PEAKS_PER_PASS);
}

function coverage(low, high, first, count) {
  // Share of each of `count` unit cells starting at `first` that [low, high) covers.
  const out = new Float64Array(count);
  for (let i = 0; i < count; i += 1) {
    out[i] = Math.max(0, Math.min(high, first + i + 1) - Math.max(low, first + i));
  }
  return out;
}

/**
 * The mark's pattern over a patch of pixels: 1 for paper, 0 for ink, each
 * pixel the average over its area, for a mark centred at (cx, cy) whose cells
 * are `w` pixels wide.
 */
function markPatch(cx, cy, w, first, count) {
  const outer = (2 + RING_RATIO) * w;
  const [fx, fy] = first;
  const ox = coverage(cx - outer, cx + outer, fx, count[0]);
  const oy = coverage(cy - outer, cy + outer, fy, count[1]);
  const ix = coverage(cx - 2 * w, cx + 2 * w, fx, count[0]);
  const iy = coverage(cy - 2 * w, cy + 2 * w, fy, count[1]);
  const cellX = [];
  const cellY = [];
  for (let k = 0; k < 4; k += 1) {
    cellX.push(coverage(cx - 2 * w + k * w, cx - 2 * w + (k + 1) * w, fx, count[0]));
    cellY.push(coverage(cy - 2 * w + k * w, cy - 2 * w + (k + 1) * w, fy, count[1]));
  }
  const patch = new Float64Array(count[0] * count[1]);
  for (let j = 0; j < count[1]; j += 1) {
    for (let i = 0; i < count[0]; i += 1) {
      let ink = ox[i] * oy[j] - ix[i] * iy[j];
      for (let r = 0; r < 4; r += 1) {
        for (let c = 0; c < 4; c += 1) {
          if ((r + c) % 2 === 0) ink += cellX[c][i] * cellY[r][j];
        }
      }
      patch[j * count[0] + i] = 1 - ink;
    }
  }
  return patch;
}

function zncc(grey, patch, first, count) {
  const [fx, fy] = first;
  const n = count[0] * count[1];
  let sa = 0;
  let sb = 0;
  let saa = 0;
  let sbb = 0;
  let sab = 0;
  for (let j = 0; j < count[1]; j += 1) {
    const row = (fy + j) * grey.width + fx;
    for (let i = 0; i < count[0]; i += 1) {
      const a = grey.pixels[row + i];
      const b = patch[j * count[0] + i];
      sa += a;
      sb += b;
      saa += a * a;
      sbb += b * b;
      sab += a * b;
    }
  }
  const va = saa - (sa * sa) / n;
  const vb = sbb - (sb * sb) / n;
  if (va < n * 4 || vb < 1e-9) return -1;
  return (sab - (sa * sb) / n) / Math.sqrt(va * vb);
}

function scoreMark(grey, cx, cy, w) {
  // Correlation of the photo with the mark's pattern placed at (cx, cy).
  const reach = Math.ceil((2 + RING_RATIO + 0.35) * w) + 1;
  const fx = Math.round(cx) - reach;
  const fy = Math.round(cy) - reach;
  const count = 2 * reach + 1;
  if (fx < 0 || fy < 0 || fx + count > grey.width || fy + count > grey.height) return -1;
  return zncc(grey, markPatch(cx, cy, w, [fx, fy], [count, count]), [fx, fy], [count, count]);
}

const COARSE_STAGES = [
  { step: 0.5, span: 3, scales: [1] },
  { step: 0.2, span: 5, scales: [0.9, 0.95, 1, 1.05, 1.1] },
  { step: 0.05, span: 4, scales: [0.99, 1, 1.01] },
  { step: 0.02, span: 3, scales: [1] },
];
// Applied to the photo itself once the marks are known, so a mark found on a
// reduced copy of the photo ends up exact on the photo's own pixels.
const FINAL_STAGES = [
  { step: 0.25, span: 4, scales: [0.97, 1, 1.03] },
  { step: 0.05, span: 5, scales: [0.99, 1, 1.01] },
  { step: 0.01, span: 3, scales: [1] },
];

function refineMark(grey, start, stages) {
  let best = { x: start.x, y: start.y, w: start.w, score: scoreMark(grey, start.x, start.y, start.w) };
  for (const { step, span, scales } of stages) {
    const centre = best;
    for (const scale of scales) {
      const w = centre.w * scale;
      for (let j = -span; j <= span; j += 1) {
        for (let i = -span; i <= span; i += 1) {
          const x = centre.x + i * step;
          const y = centre.y + j * step;
          const score = scoreMark(grey, x, y, w);
          if (score > best.score) best = { x, y, w, score };
        }
      }
    }
  }
  return best;
}

function withinGap(a, b, factor) {
  return Math.hypot(a.x - b.x, a.y - b.y) < factor * Math.max(a.w, b.w);
}

function dedupe(marks) {
  const kept = [];
  for (const mark of [...marks].sort((a, b) => b.score - a.score)) {
    if (!kept.some((other) => withinGap(mark, other, 6))) kept.push(mark);
  }
  return kept;
}

function detectCandidates(levels) {
  const found = [];
  levels.forEach(({ grey }, level) => {
    const integral = integralImages(grey);
    for (const width of COARSE_WIDTHS) found.push(...checkerPeaks(grey, integral, width, level));
  });
  const toPhoto = (p, factors) => ({
    ...p, x: p.x / factors.x, y: p.y / factors.y, w: p.w / factors.x,
  });
  const pooled = dedupe(found.map((p) => toPhoto(p, levels[p.level]))).slice(0, FINE_CANDIDATES);
  const fine = pooled.map((p) => {
    const { grey, x, y } = levels[p.level];
    const refined = refineMark(grey, { x: p.x * x, y: p.y * y, w: p.w * x }, COARSE_STAGES);
    return toPhoto({ score: refined.score, x: refined.x, y: refined.y, w: refined.w }, levels[p.level]);
  });
  return dedupe(fine).filter((m) => m.score > 0.5).slice(0, 12);
}

const MARK_SPAN_X = LAYOUT.mark_centres[1][0] - LAYOUT.mark_centres[0][0];
const MARK_SPAN_Y = LAYOUT.mark_centres[2][1] - LAYOUT.mark_centres[0][1];
const ANGLE_LIMIT = 0.45;

function nearSize(a, b) {
  return Math.abs(a.w / b.w - 1) < 0.25;
}

function edgeFits(a, b, span, vertical) {
  // Whether b lies where the screen's geometry puts it from a, along the
  // photo's horizontal (or vertical) direction, roughly upright.
  const scale = a.w / CELL_PANEL_PX;
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const length = Math.hypot(dx, dy);
  if (Math.abs(length / (span * scale) - 1) > 0.2) return false;
  const angle = vertical ? Math.atan2(-dx, dy) : Math.atan2(dy, dx);
  return Math.abs(angle) < ANGLE_LIMIT;
}

/** The four marks as [top-left, top-right, bottom-left, bottom-right], or null. */
function chooseQuad(candidates) {
  let best = null;
  for (const a of candidates) {
    for (const b of candidates) {
      if (b === a || !nearSize(a, b) || !edgeFits(a, b, MARK_SPAN_X, false)) continue;
      for (const c of candidates) {
        if (c === a || c === b || !nearSize(a, c) || !edgeFits(a, c, MARK_SPAN_Y, true)) continue;
        const guess = { x: b.x + c.x - a.x, y: b.y + c.y - a.y, w: a.w };
        const d = candidates.find((m) => m !== a && m !== b && m !== c && nearSize(a, m)
          && withinGap(m, guess, 0.12 * MARK_SPAN_X / CELL_PANEL_PX));
        if (!d) continue;
        const total = a.score + b.score + c.score + d.score;
        if (best === null || total > best.total) best = { total, marks: [a, b, c, d] };
      }
    }
  }
  return best === null ? null : best.marks;
}

/**
 * Finds the four checker marks in a grey image: [top-left, top-right,
 * bottom-left, bottom-right], each {x, y, w, score} in the image's pixels
 * (w is the width of one cell), or null when they are not all there.
 */
export function findMarks(grey) {
  const levels = LEVEL_FACTORS.map((factor) => {
    if (factor === 1) return { grey, x: 1, y: 1 };
    const width = Math.max(1, Math.floor(grey.width * factor));
    const height = Math.max(1, Math.floor(grey.height * factor));
    return { grey: resizeArea(grey, width, height), x: width / grey.width, y: height / grey.height };
  });
  const quad = chooseQuad(detectCandidates(levels));
  return quad === null ? null : quad.map((mark) => refineMark(grey, mark, FINAL_STAGES));
}

// ---------------------------------------------------------------------------
// Rulers
//
// A ruler is a one pixel line running in from the panel's edge with a tick at
// every pitch. Where the mat ends the ruler appears: the first visible pixel.
//
// Two strips are summed across the ruler, one over the line and the paper
// beside it and one over the ticks. A photo pixel that holds the line often
// holds part of a tick too, so the first strip carries a share of the ticks'
// periodic pattern; subtracting the second strip with the weight that removes
// that pattern from the stretch the ruler always shows leaves a profile with
// only the ruler's line and the mat in it: a level for the mat, a level for
// the visible ruler and one step between them, whatever the photo's blur or
// the mat's colour. The step's mid-point is the first visible pixel.

const T_START = -6;
const T_STEP = 0.25;
// The profile is sampled at every second step.
const SAMPLE_STEP = 2 * T_STEP;
const NEAR_END = 112;
const FAR_WINDOW = [152, 194];
const LATERAL_STEP = 0.5;
// Columns beside the ruler's line: the paper strip on the line's own side
// and the tick strip.
const LINE_COLUMNS = 6;
const TICK_COLUMNS = 8;
// Share of the marks' contrast a ruler's step must reach for full quality, and
// the profile's misfit, against the step, at which its quality is nil.
const STEP_FULL_SHARE = 0.5;
const MISFIT_LIMIT = 0.3;
const RULER_MIN_QUALITY = 0.2;
const EDGE_PLAUSIBLE = 110;
const AGREEMENT_LIMIT = 1.5;
const MAX_SHIFT = 4;

function panelPoint(side, u, t) {
  switch (side) {
    case "top": return [u, t];
    case "bottom": return [u, PANEL_H - t];
    case "left": return [t, u];
    default: return [PANEL_W - t, u];
  }
}

function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  const mid = sorted.length >> 1;
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

function mean(values) {
  return values.reduce((sum, v) => sum + v, 0) / values.length;
}

function makeSampler(grey, homography, side) {
  return (u, t) => {
    const [x, y] = panelPoint(side, u, t);
    const [px, py] = applyHomography(homography, x, y);
    return sampleAt(grey, px, py);
  };
}

function sum(at, from, columns, t) {
  // Grey levels summed across `columns` panel columns starting at `from`.
  let total = 0;
  const n = columns / LATERAL_STEP;
  for (let i = 0; i < n; i += 1) total += at(from + (i + 0.5) * LATERAL_STEP, t);
  return total * LATERAL_STEP;
}

function strips(centre, sign) {
  // Where the line strip and the tick strip start, in panel columns.
  return sign > 0
    ? { line: centre - LINE_COLUMNS + 2, tick: centre + 2 }
    : { line: centre - 1, tick: centre - TICK_COLUMNS - 1 };
}

function sampleTimes(from, to) {
  const out = [];
  for (let t = from; t < to - 1e-9; t += T_STEP) out.push(t);
  return out;
}

function leakWeight(line, tick) {
  // Least squares line = a + w tick: how much of the tick strip's pattern the
  // line strip holds.
  const mt = mean(tick);
  const ml = mean(line);
  let spread = 0;
  let together = 0;
  for (let i = 0; i < tick.length; i += 1) {
    spread += (tick[i] - mt) ** 2;
    together += (tick[i] - mt) * (line[i] - ml);
  }
  return spread > 1e-9 ? together / spread : 0;
}

function periodAverage(values) {
  // Each value averaged over exactly one tick pitch around it (the ends over
  // what is there): a profile averaged over a whole period of the ticks has
  // none of their pattern left, and the step in it is a ramp as wide as a pitch.
  const half = Math.round(LAYOUT.pitch / (2 * SAMPLE_STEP));
  return values.map((_, k) => {
    let total = 0;
    let weight = 0;
    for (let j = -half; j <= half; j += 1) {
      const at = k + j;
      if (at < 0 || at >= values.length) continue;
      const w = Math.abs(j) === half ? 0.5 : 1;
      total += w * values[at];
      weight += w;
    }
    return total / weight;
  });
}

const RAMP_HALF_WIDTHS = [1.6, 2.2, 2.8, 3.6];
const EDGE_RANGE = [-2, 110];

function stepFit(times, values, edge, half) {
  // Least squares of a mat level, a visible level and a linear ramp of the
  // given half width between them centred on `edge`.
  let a = 0;
  let b = 0;
  let c = 0;
  let p = 0;
  let q = 0;
  for (let k = 0; k < values.length; k += 1) {
    const g = Math.max(0, Math.min(1, (times[k] - edge) / (2 * half) + 0.5));
    const f = 1 - g;
    a += f * f;
    b += f * g;
    c += g * g;
    p += values[k] * f;
    q += values[k] * g;
  }
  const det = a * c - b * b;
  if (det < 1e-9) return null;
  const mat = (p * c - q * b) / det;
  const visible = (q * a - p * b) / det;
  let sse = 0;
  for (let k = 0; k < values.length; k += 1) {
    const g = Math.max(0, Math.min(1, (times[k] - edge) / (2 * half) + 0.5));
    const e = values[k] - mat * (1 - g) - visible * g;
    sse += e * e;
  }
  return { sse, mat, visible };
}

function bestStep(times, values) {
  // The edge position, mat level and visible level of the step that fits the
  // profile best, over a coarse and then a fine grid of positions and widths.
  let best = null;
  const consider = (edge, half) => {
    const fit = stepFit(times, values, edge, half);
    if (fit !== null && (best === null || fit.sse < best.sse)) best = { edge, half, ...fit };
  };
  for (let edge = EDGE_RANGE[0]; edge <= EDGE_RANGE[1]; edge += 0.5) {
    for (const half of RAMP_HALF_WIDTHS) consider(edge, half);
  }
  if (best === null) return null;
  const centre = best;
  for (let edge = centre.edge - 0.5; edge <= centre.edge + 0.5 + 1e-9; edge += 0.05) {
    for (const half of [centre.half * 0.7, centre.half, centre.half * 1.4]) consider(edge, half);
  }
  return best;
}

// The strip the line's position is measured over: three columns of paper on
// the line's own side, the line, and ten columns on the tick side (the longest
// ticks reach further and are cut off).
const SHIFT_FREE = 3;
const SHIFT_TICK = 10;

function inkColumnsAt(row) {
  // Columns of ink, beyond the line itself, a ruler has at a distance from the edge.
  if (row % LAYOUT.pitch !== 0) return 0;
  const length = row % LAYOUT.number_step === 0 ? LAYOUT.long_tick : LAYOUT.short_tick;
  return Math.min(length, SHIFT_TICK);
}

function expectedCentre(centre, sign) {
  // Where the ink of one repeat of the ruler has its centre of mass across the
  // strip, whatever the photo's blur.
  let weight = 0;
  let moment = 0;
  for (let row = 0; row < LAYOUT.number_step; row += 1) {
    weight += 1;
    moment += centre + 0.5;
    for (let j = 0; j < inkColumnsAt(row); j += 1) {
      weight += 1;
      moment += sign > 0 ? centre + 1.5 + j : centre - 0.5 - j;
    }
  }
  return moment / weight;
}

function lineShift(at, centre, sign) {
  // Across the ruler, how far its ink sits from where the homography puts it:
  // the first moment of the darkness over the stretch the ruler always shows,
  // against the expected one.
  const start = sign > 0 ? centre - SHIFT_FREE : centre + 1 - SHIFT_TICK - 1;
  const columns = SHIFT_FREE + 1 + SHIFT_TICK;
  const means = [];
  for (let i = 0; i < columns / LATERAL_STEP; i += 1) {
    let total = 0;
    let count = 0;
    for (let t = FAR_WINDOW[0]; t < FAR_WINDOW[1]; t += 1) {
      total += at(start + (i + 0.5) * LATERAL_STEP, t);
      count += 1;
    }
    means.push(total / count);
  }
  const free = sign > 0 ? means.slice(0, 4) : means.slice(-4);
  const paper = mean(free);
  let weight = 0;
  let moment = 0;
  means.forEach((m, i) => {
    const dark = Math.max(0, paper - m);
    weight += dark;
    moment += dark * (start + (i + 0.5) * LATERAL_STEP);
  });
  if (weight <= 0) return null;
  return Math.max(-MAX_SHIFT, Math.min(MAX_SHIFT, moment / weight - expectedCentre(centre, sign)));
}

/**
 * Reads one ruler: where, in pixels from the panel's edge, the visible part
 * begins (`edge`, null when it could not be told), and how clearly the step
 * showed (`quality`, 0 to 1). `shift` is how far the ruler's line lies from
 * where the homography put it, across the ruler.
 */
export function readRuler(grey, homography, side, index, reference) {
  const centre = LAYOUT.ruler_positions[side][index];
  const sign = LAYOUT.ruler_tick_signs[side][index];
  const at = makeSampler(grey, homography, side);
  const result = { edge: null, quality: 0, shift: 0 };
  const lateral = lineShift(at, centre, sign);
  if (lateral !== null) result.shift = lateral;
  const where = strips(centre, sign);
  const farTimes = sampleTimes(FAR_WINDOW[0], FAR_WINDOW[1]);
  const tickAt = (t) => sum(at, where.tick, TICK_COLUMNS, t);
  const lineAt = (t) => sum(at, where.line, LINE_COLUMNS, t);
  const weight = leakWeight(farTimes.map(lineAt), farTimes.map(tickAt));
  const times = sampleTimes(T_START, NEAR_END).filter((_, k) => k % 2 === 0);
  const raw = times.map((t) => lineAt(t) - weight * tickAt(t));
  const profile = periodAverage(raw);
  const fit = bestStep(times, profile);
  if (fit === null) return result;
  const step = Math.abs(fit.visible - fit.mat);
  const misfit = step > 0 ? Math.sqrt(fit.sse / times.length) / step : 1;
  result.edge = fit.edge;
  // Clear when the step is a good share of the screen's own contrast and the
  // profile is close to a single step.
  const size = Math.min(1, step / (STEP_FULL_SHARE * reference));
  result.quality = Math.max(0, Math.min(1, size * (1 - misfit / MISFIT_LIMIT)));
  return result;
}

// ---------------------------------------------------------------------------
// The reading

export function markContrast(grey, marks) {
  // Paper minus ink over the four marks: how strong the screen's own contrast
  // is in this photo.
  const levels = [];
  for (const m of marks) {
    const reach = Math.ceil(2.5 * m.w);
    const patch = markPatch(m.x, m.y, m.w, [Math.round(m.x) - reach, Math.round(m.y) - reach],
      [2 * reach + 1, 2 * reach + 1]);
    let ink = 0;
    let inkWeight = 0;
    let paper = 0;
    let paperWeight = 0;
    for (let j = 0; j <= 2 * reach; j += 1) {
      for (let i = 0; i <= 2 * reach; i += 1) {
        const v = grey.pixels[(Math.round(m.y) - reach + j) * grey.width + Math.round(m.x) - reach + i];
        const p = patch[j * (2 * reach + 1) + i];
        ink += v * (1 - p);
        inkWeight += 1 - p;
        paper += v * p;
        paperWeight += p;
      }
    }
    levels.push(paper / paperWeight - ink / inkWeight);
  }
  return mean(levels);
}

function tiltProblem(points) {
  const [tl, tr, bl, br] = points;
  const top = Math.hypot(tr[0] - tl[0], tr[1] - tl[1]);
  const bottom = Math.hypot(br[0] - bl[0], br[1] - bl[1]);
  const left = Math.hypot(bl[0] - tl[0], bl[1] - tl[1]);
  const right = Math.hypot(br[0] - tr[0], br[1] - tr[1]);
  const aspect = ((top + bottom) / (left + right)) / (MARK_SPAN_X / MARK_SPAN_Y);
  const keystone = Math.max(Math.abs(Math.log(top / bottom)), Math.abs(Math.log(left / right)));
  const roll = Math.atan2(tr[1] - tl[1], tr[0] - tl[0]);
  return Math.abs(Math.log(aspect)) > 0.06 || keystone > 0.12 || Math.abs(roll) > 0.35;
}

export function combineSide(rulers) {
  // The side's edge and how far to trust it, from its rulers that could be
  // read: the readings that agree with the middle one, averaged by quality.
  // Null when no ruler can be read or none agrees with the middle one (two
  // rulers further apart than the agreement limit on either side of it).
  const usable = rulers.filter((r) => r.edge !== null && r.edge > -1.5 && r.edge < EDGE_PLAUSIBLE
    && r.quality >= RULER_MIN_QUALITY);
  if (usable.length === 0) return null;
  const middle = median(usable.map((r) => r.edge));
  const agreeing = usable.filter((r) => Math.abs(r.edge - middle) <= AGREEMENT_LIMIT);
  if (agreeing.length === 0) return null;
  const weight = agreeing.reduce((total, r) => total + r.quality, 0);
  const edge = agreeing.reduce((total, r) => total + r.quality * r.edge, 0) / weight;
  const edges = agreeing.map((r) => r.edge);
  const spread = Math.max(...edges) - Math.min(...edges);
  const quality = weight / agreeing.length;
  const agreement = Math.max(0, Math.min(1, (2.5 - spread) / 1.5));
  const share = [0, 0.55, 0.85, 1][agreeing.length] * (agreeing.length === usable.length ? 1 : 0.8);
  return { edge, confidence: Math.round(quality * agreement * share * 100) / 100 };
}

function refusal(reason) {
  return { ok: false, reason };
}

/** The least number of sides a reading must hold (any of them); a side that could not be read is null. */
const MIN_SIDES = 1;

/**
 * The reading as it is handed out: a refusal ("unreadable_side") unless at least MIN_SIDES
 * margins are whole, non-negative numbers of pixels (a side that could not be read is null,
 * with a confidence of 0) and every confidence and the residual are finite numbers.
 */
export function finishReading(margins, confidence, residual) {
  const whole = (side) => Number.isInteger(margins[side]) && margins[side] >= 0;
  const missing = (side) => margins[side] === null && confidence[side] === 0;
  const finite = SIDES.every((side) => Number.isFinite(confidence[side])) && Number.isFinite(residual);
  const readable = SIDES.filter(whole).length;
  if (!finite || readable < MIN_SIDES || !SIDES.every((side) => whole(side) || missing(side))) {
    return refusal("unreadable_side");
  }
  const over = (side) => whole(side) && margins[side] > MARGIN_LIMIT;
  if (over("top") || over("bottom")) return refusal("margin_over_limit");
  return {
    ok: true,
    margins: { left: margins.left, top: margins.top, right: margins.right, bottom: margins.bottom },
    confidence: {
      left: confidence.left, top: confidence.top, right: confidence.right, bottom: confidence.bottom,
    },
    residual,
  };
}

function readUpright(image) {
  if (!image || !(image.width > 8) || !(image.height > 8)) return refusal("marks_not_found");
  const grey = limitSize(greyscale(image));
  const marks = findMarks(grey);
  if (marks === null) return refusal("marks_not_found");
  const points = marks.map((m) => [m.x, m.y]);
  if (tiltProblem(points)) return refusal("too_tilted");
  const scores = marks.map((m) => m.score);
  // A mark the mat partly covers matches its pattern clearly worse than the
  // marks that are in full view.
  if (Math.min(...scores) < HIDDEN_MARK_RATIO * Math.max(...scores)) return refusal("marks_not_found");
  const homography = fitHomography(LAYOUT.mark_centres, points);
  if (homography === null) return refusal("too_tilted");
  const reference = markContrast(grey, marks);
  const margins = {};
  const confidence = {};
  const shifts = [];
  for (const side of SIDES) {
    const rulers = LAYOUT.ruler_positions[side].map((_, i) => readRuler(grey, homography, side, i, reference));
    for (const r of rulers) if (r.edge !== null) shifts.push(Math.abs(r.shift));
    const combined = combineSide(rulers);
    if (combined === null) {
      margins[side] = null;
      confidence[side] = 0;
    } else {
      margins[side] = Math.max(0, Math.ceil(combined.edge - ROUND_SLACK));
      confidence[side] = combined.confidence;
    }
  }
  const residual = shifts.length ? Math.round(median(shifts) * 100) / 100 : 0;
  if (residual > 2) return refusal("residual_too_large");
  return finishReading(margins, confidence, residual);
}

/** The picture turned `turns` quarter turns clockwise, as an ImageData-shaped object. */
export function rotateQuarterTurns(image, turns) {
  const quarter = ((turns % 4) + 4) % 4;
  if (quarter === 0) return image;
  const { width, height, data } = image;
  const swap = quarter % 2 === 1;
  const outWidth = swap ? height : width;
  const outHeight = swap ? width : height;
  const out = new Uint8ClampedArray(outWidth * outHeight * 4);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      let ox = x;
      let oy = y;
      if (quarter === 1) { ox = height - 1 - y; oy = x; }
      else if (quarter === 2) { ox = width - 1 - x; oy = height - 1 - y; }
      else { ox = y; oy = width - 1 - x; }
      const from = (y * width + x) * 4;
      const to = (oy * outWidth + ox) * 4;
      out[to] = data[from];
      out[to + 1] = data[from + 1];
      out[to + 2] = data[from + 2];
      out[to + 3] = data[from + 3];
    }
  }
  return { width: outWidth, height: outHeight, data: out };
}

// Every refusal but a margin over the limit can be an orientation's doing: turned, the
// marks are not found, or found with the rulers read the wrong way (a residual too large).
const FINAL_REASONS = ["margin_over_limit"];
// The orders tried after the upright picture: a phone held upright in front of a landscape
// frame gives a quarter turn either way, a phone held upside down a half turn.
const TURNS_TO_TRY = [1, 3, 2];

/**
 * Reads the photo, upright first and then turned a quarter turn each way and upside down
 * when its marks are not found, so a photo taken with the phone held upright is read too.
 * Returns {ok: true, margins: {left, top, right, bottom},
 * confidence: {left, top, right, bottom}, residual} (counts of hidden pixels, or null for
 * a side the rulers did not show, with a confidence of 0; at least one side is read;
 * confidence 0 to 1, residual in screen pixels), or {ok: false, reason} with
 * a reason from REFUSAL_REASONS.
 */
export function readCalibration(image) {
  const upright = readUpright(image);
  if (FINAL_REASONS.includes(upright.reason)) return upright;
  // A reading with every side wins at once; one with sides missing is kept in case a turn
  // reads more sides, and handed out when none does.
  let best = upright;
  if (upright.ok && !missingSide(upright)) return upright;
  for (const turns of TURNS_TO_TRY) {
    const reading = readUpright(rotateQuarterTurns(image, turns));
    if (!reading.ok) continue;
    if (!missingSide(reading)) return reading;
    if (!best.ok) best = reading;
  }
  return best;
}

function missingSide(reading) {
  return SIDES.some((side) => reading.margins[side] === null);
}
