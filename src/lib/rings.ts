// 木口（丸太の切り口）の形と年輪を線で描くための形状生成。Hero の丸太と、締めの背景で使う。

/** 種から決まる乱数。同じ丸太はいつも同じ形になる。 */
function seeded(seed: number) {
  let a = (seed * 9973 + 7) | 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * 木口の形をつくる。100×100 の座標に、芯を少しずらし、外へ行くほど歪む輪を重ねる。
 * 正円ではなく、径も重心もやや偏った輪郭になる（輪郭は必ず 100×100 の内側に収まる）。
 *
 * - `outer`: 樹皮の輪郭（塗りにも使う）
 * - `rings` / `crack`: 年輪と、芯から走る割れ
 * - `path(k)` / `clip(k)` / `points(k)`: 外周を 1 としたときの k の位置の輪。SVG のパス、CSS の clip-path、点列
 */
export function makeRings(seed: number) {
  const rnd = seeded(seed);
  const harm = [2, 3, 4, 5].map((n) => ({ n, a: (rnd() * 0.03 + 0.009) / (n * 0.5), ph: rnd() * Math.PI * 2 }));
  const px = (rnd() - 0.5) * 14;
  const py = (rnd() - 0.5) * 14;
  // 歪みのぶんだけ基準の半径を小さくして、輪郭がはみ出さないようにする
  const R = 49.2 / (1 + harm.reduce((s, h) => s + h.a, 0));
  const radii: number[] = [];
  let r = 2 + rnd() * 2.5;
  while (r < R - 2.2) {
    radii.push(r);
    r += 2.4 + rnd() * 3.6;
  }
  const N = 56;
  const point = (rad: number, th: number): [number, number] => {
    const k = rad / R;
    let rr = rad;
    for (const h of harm) rr += rad * h.a * k * Math.cos(h.n * th + h.ph);
    return [50 + px * (1 - k) + rr * Math.cos(th), 50 + py * (1 - k) + rr * Math.sin(th)];
  };
  const loop = (rad: number) => Array.from({ length: N }, (_, i) => point(rad, (i / N) * Math.PI * 2));
  const toPath = (pts: [number, number][]) =>
    `${pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join('')}Z`;

  // 芯から走る割れ
  const th = rnd() * Math.PI * 2;
  const len = R * (0.45 + rnd() * 0.45);
  let crack = '';
  for (let i = 0; i <= 5; i++) {
    const [x, y] = point((len * i) / 5, th + (rnd() - 0.5) * 0.09);
    crack += `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`;
  }

  return {
    rings: radii.map((rad) => toPath(loop(rad))),
    outer: toPath(loop(R)),
    crack,
    path: (k: number) => toPath(loop(R * k)),
    /** k の位置の輪を、100×100 に対する％の点列で返す（clip-path の変形用） */
    points: (k: number) => loop(R * k),
    clip: (k: number) =>
      `polygon(${loop(R * k)
        .map(([x, y]) => `${x.toFixed(2)}% ${y.toFixed(2)}%`)
        .join(',')})`,
  };
}
