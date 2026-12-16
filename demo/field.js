// The needle field: one needle per past bug. Needles drift in the wind, and
// after a search they turn to the bug that matches best.

const TURN = Math.PI * 2;
const STIFFNESS = 70;
const DAMPING = 9;
const WAVE_SPEED = 1500;
const REACH = 130;
const SHADES = 6;

/** Return the free vertical parts of a column as [top, bottom] pairs. */
function freeParts(x, height, solids) {
  let parts = [[0, height]];
  for (const solid of solids) {
    if (x < solid.left || x > solid.right) continue;
    parts = parts.flatMap(([top, bottom]) => [[top, Math.min(bottom, solid.top)], [Math.max(top, solid.bottom), bottom]]
      .filter(([from, to]) => to > from));
  }
  return parts;
}

/**
 * Give every point of the map its own place in a width by height area.
 *
 * points holds x, y pairs. Places are spread evenly, neighbours on the map
 * stay neighbours, and nothing is put on a solid.
 */
export function layout(points, width, height, solids = []) {
  const count = points.length / 2;
  const places = new Float32Array(points.length);
  let columns = Math.max(1, Math.round(Math.sqrt((count * width) / height)));
  let parts;
  let lengths;
  let free;
  // The solids take space away, so the right number of columns needs a second pass.
  for (let pass = 0; pass < 2; pass += 1) {
    parts = Array.from({ length: columns }, (_, c) => freeParts(((c + 0.5) * width) / columns, height, solids));
    lengths = parts.map((column) => column.reduce((sum, [top, bottom]) => sum + bottom - top, 0));
    free = lengths.reduce((sum, length) => sum + length, 0);
    if (!free) return places;
    if (pass === 0) columns = Math.max(1, Math.round(width / Math.sqrt((free * width) / columns / count)));
  }

  const order = Array.from({ length: count }, (_, i) => i).sort((a, b) => points[2 * a] - points[2 * b] || a - b);
  let used = 0;
  let passed = 0;
  for (let c = 0; c < columns; c += 1) {
    passed += lengths[c];
    const end = c === columns - 1 ? count : Math.round((count * passed) / free);
    const members = order.slice(used, end).sort((a, b) => points[2 * a + 1] - points[2 * b + 1] || a - b);
    used = end;
    members.forEach((member, i) => {
      let along = ((i + 0.5) * lengths[c]) / members.length;
      let y = 0;
      for (const [top, bottom] of parts[c]) {
        y = top + along;
        if (y <= bottom) break;
        along -= bottom - top;
      }
      places[2 * member] = ((c + 0.5) * width) / columns;
      places[2 * member + 1] = y;
    });
  }
  return places;
}

/** How strong the wind is at a place, from 0 to 1. Gusts travel to the right. */
function gust(x, y, time) {
  const wave = Math.sin(x * 0.0052 - time * 0.75 + 1.9 * Math.sin(y * 0.0046 + time * 0.16))
    + 0.6 * Math.sin(y * 0.011 - x * 0.003 + time * 0.3);
  return Math.max(0, Math.min(1, 0.5 + wave * 0.36));
}

/** A fixed random-looking number from -0.5 to 0.5 for a needle. */
function scatter(i, salt) {
  const value = Math.sin(i * 127.1 + salt * 311.7) * 43758.5453;
  return value - Math.floor(value) - 0.5;
}

/** The direction the wind blows at a place, in radians. 0 is to the right. */
function wind(x, y, time) {
  return 0.5 * Math.sin(x * 0.0042 + time * 0.4 + 1.6 * Math.sin(y * 0.0034 - time * 0.22))
    + 0.32 * Math.sin(y * 0.0085 + x * 0.0021 - time * 0.55);
}

/** How far a solid bends the wind that passes it, as around a wing. */
function bend(x, y, solids) {
  let u = 1;
  let v = 0;
  for (const { left, right, top, bottom } of solids) {
    const rx = (right - left) * 0.6;
    const ry = (bottom - top) * 0.6;
    const dx = (x - (left + right) / 2) / rx;
    const dy = (y - (top + bottom) / 2) / ry;
    const far = Math.max(dx * dx + dy * dy, 0.8);
    u -= (dx * dx - dy * dy) / (far * far);
    v -= (2 * dx * dy * (ry / rx)) / (far * far);
  }
  return Math.max(-1.2, Math.min(1.2, Math.atan2(v, Math.max(u, 0.25))));
}

export class Field {
  constructor(canvas, points, { still = false } = {}) {
    this.canvas = canvas;
    this.context = canvas.getContext('2d');
    this.points = points;
    this.count = points.length / 2;
    this.motionless = still;
    this.ready = 0;
    this.mode = 'wind';
    this.pointer = null;
    this.hovered = -1;
    const make = () => new Float32Array(this.count);
    Object.assign(this, { x: make(), y: make(), angle: make().fill(Math.PI / 2), speed: make(), shade: make(), size: make().fill(1), turn: make(), closeness: make() });
    this.matches = [];
    this.seen = true;
    new IntersectionObserver(([entry]) => {
      this.seen = entry.isIntersecting;
      this.wake();
    }).observe(canvas);
    document.addEventListener('visibilitychange', () => this.wake());
  }

  /** Fit the field to its box, around the solids. Needles glide to their new places. */
  resize(width, height, solids) {
    const ratio = Math.min(devicePixelRatio || 1, 2);
    this.width = width;
    this.height = height;
    this.canvas.width = Math.round(width * ratio);
    this.canvas.height = Math.round(height * ratio);
    this.context.setTransform(ratio, 0, 0, ratio, 0, 0);
    const first = !this.places;
    this.places = layout(this.points, width, height, solids);
    const area = width * height - solids.reduce((sum, s) => sum + (s.right - s.left) * (s.bottom - s.top), 0);
    this.gap = Math.sqrt(Math.max(area, 1) / this.count);
    for (let i = 0; i < this.count; i += 1) {
      // Straight rows would look like a grid and not like wind.
      this.places[2 * i] += scatter(i, 1) * this.gap * 0.55;
      this.places[2 * i + 1] += scatter(i, 2) * this.gap * 0.55;
      this.turn[i] = bend(this.places[2 * i], this.places[2 * i + 1], solids);
      if (first || this.motionless) {
        this.x[i] = this.places[2 * i];
        this.y[i] = this.places[2 * i + 1];
      }
    }
    this.wake();
  }

  colours(ink, mark) {
    this.ink = ink;
    this.mark = mark;
    this.wake();
  }

  /** The wind comes in from the left as the model loads. */
  load(part) {
    this.ready = Math.max(this.ready, part);
    this.wake();
  }

  /** Turn every needle to the best match. Longer needles are more similar. */
  point(scored, shown) {
    this.closeness.fill(-1);
    const best = scored[0].similarity;
    const worst = scored[scored.length - 1].similarity;
    for (const { row, similarity } of scored) this.closeness[row] = ((similarity - worst) / (best - worst || 1)) ** 2;
    this.matches = scored.slice(0, shown).map(({ row }) => row);
    this.mode = 'point';
    this.since = performance.now();
    this.wake();
  }

  /** No match: the wind drops and the needles hang down. */
  calm() {
    this.matches = [];
    this.mode = 'calm';
    this.since = performance.now();
    this.wake();
  }

  blow() {
    if (this.mode === 'wind') return;
    this.matches = [];
    this.mode = 'wind';
    this.wake();
  }

  place(row) {
    return { x: this.places[2 * row], y: this.places[2 * row + 1] };
  }

  /** The needle under the pointer, or -1. */
  nearest(x, y) {
    let best = -1;
    let distance = Math.max(this.gap, 14) ** 2;
    for (let i = 0; i < this.count; i += 1) {
      const d = (this.x[i] - x) ** 2 + (this.y[i] - y) ** 2;
      if (d < distance) [best, distance] = [i, d];
    }
    return best;
  }

  wake() {
    if (this.frame || !this.places || !this.seen || document.hidden) return;
    this.last = performance.now();
    this.frame = requestAnimationFrame((now) => this.step(now));
  }

  step(now) {
    this.frame = 0;
    const delta = Math.min((now - this.last) / 1000, 1 / 30);
    this.last = now;
    this.move(now, delta);
    this.draw();
    if (!this.motionless && this.seen && !document.hidden) {
      this.frame = requestAnimationFrame((next) => this.step(next));
    }
  }

  move(now, delta) {
    const time = this.motionless ? 0 : now / 1000;
    const target = this.matches.length ? this.place(this.matches[0]) : null;
    const long = Math.min(this.gap * 1.35, 26);
    for (let i = 0; i < this.count; i += 1) {
      const px = this.places[2 * i];
      const py = this.places[2 * i + 1];
      this.x[i] += (px - this.x[i]) * Math.min(1, delta * 7);
      this.y[i] += (py - this.y[i]) * Math.min(1, delta * 7);

      let goal = wind(px, py, time) + this.turn[i];
      const force = gust(px, py, time);
      let size = long * (0.45 + 0.75 * force);
      let shade = force;
      if (px > this.ready * this.width) {
        goal = Math.PI / 2;
        size = long * 0.4;
        shade = 0;
      } else if (this.mode === 'point' && target) {
        const away = Math.hypot(target.x - px, target.y - py);
        if (this.motionless || now - this.since > (away / WAVE_SPEED) * 1000) {
          if (this.closeness[i] < 0) {
            goal = Math.PI / 2;
            size = long * 0.3;
            shade = 0;
          } else {
            goal = away < 1 ? -Math.PI / 2 : Math.atan2(target.y - py, target.x - px);
            size = long * (0.5 + 0.8 * this.closeness[i]);
            shade = 0.3 + 0.7 * this.closeness[i];
          }
        }
      } else if (this.mode === 'calm') {
        goal = Math.PI / 2;
        size = long * 0.55;
        shade = 0.3;
      }
      if (this.pointer && this.mode !== 'point') {
        const dx = this.pointer.x - px;
        const dy = this.pointer.y - py;
        const near = 1 - Math.hypot(dx, dy) / REACH;
        if (near > 0) {
          const pull = Math.atan2(dy, dx);
          goal += ((((pull - goal + Math.PI) % TURN) + TURN) % TURN) - Math.PI;
          size = Math.max(size, long * (0.7 + near * 0.5));
          shade = Math.max(shade, near);
        }
      }

      const off = ((((goal - this.angle[i] + Math.PI) % TURN) + TURN) % TURN) - Math.PI;
      if (this.motionless) {
        this.angle[i] = goal;
        this.size[i] = size;
        this.shade[i] = shade;
      } else {
        this.speed[i] += (off * STIFFNESS - this.speed[i] * DAMPING) * delta;
        this.angle[i] += this.speed[i] * delta;
        this.size[i] += (size - this.size[i]) * Math.min(1, delta * 6);
        this.shade[i] += (shade - this.shade[i]) * Math.min(1, delta * 6);
      }
    }
  }

  needle(i, size, wide) {
    const { context } = this;
    const ux = Math.cos(this.angle[i]);
    const uy = Math.sin(this.angle[i]);
    const half = size / 2;
    const tx = this.x[i] - ux * half;
    const ty = this.y[i] - uy * half;
    context.moveTo(this.x[i] + ux * half, this.y[i] + uy * half);
    context.lineTo(tx - uy * wide, ty + ux * wide);
    context.lineTo(tx + uy * wide, ty - ux * wide);
    context.closePath();
  }

  draw() {
    const { context } = this;
    context.clearRect(0, 0, this.width, this.height);
    const wide = Math.max(0.8, Math.min(this.gap * 0.095, 1.8));
    const marked = new Set(this.matches);
    // A few shades are enough, and one path for each keeps this fast.
    for (let level = 0; level < SHADES; level += 1) {
      context.beginPath();
      for (let i = 0; i < this.count; i += 1) {
        if (marked.has(i) || i === this.hovered) continue;
        if (Math.max(0, Math.min(SHADES - 1, Math.floor(this.shade[i] * SHADES))) === level) this.needle(i, this.size[i], wide);
      }
      context.globalAlpha = 0.26 + (0.74 * level) / (SHADES - 1);
      context.fillStyle = this.ink;
      context.fill();
    }
    context.globalAlpha = 1;
    context.fillStyle = this.mark;
    context.beginPath();
    for (const i of this.matches) this.needle(i, Math.max(this.size[i] * 1.7, 22), Math.max(wide * 2.2, 3));
    if (this.hovered >= 0 && !marked.has(this.hovered)) this.needle(this.hovered, Math.max(this.size[this.hovered] * 1.7, 16), Math.max(wide * 2, 2.4));
    context.fill();
  }
}
