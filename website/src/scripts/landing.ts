// トップ（LP）の動き。index.astro から読み込む。
// - スクロールで現れる要素（data-reveal）
// - 事例のカードから記事パネルを開くイベントの発火
// - ラベル付きカーソル（data-cursor）と、題名が回るカーソル（data-cursor-ring）
// - 問い合わせフォームが見えているあいだ、右下のボタンを隠す

const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const finePointer = window.matchMedia('(hover: hover) and (pointer: fine)').matches;

/* ---------- スクロールで現れる要素 ---------- */
const revealIO = new IntersectionObserver(
  (entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      e.target.classList.add('is-in');
      revealIO.unobserve(e.target);
    }
  },
  { threshold: 0.12, rootMargin: '0px 0px -8% 0px' },
);
document.querySelectorAll('[data-reveal]').forEach((el) => revealIO.observe(el));

/* ---------- 事例のカード（押すと、その写真から記事へ変形して開く） ---------- */
document.querySelectorAll<HTMLElement>('[data-case-row]').forEach((row) => {
  row.addEventListener('click', () => {
    const thumb = row.querySelector<HTMLElement>('[data-case-thumb]');
    const from = thumb && thumb.offsetWidth > 0 ? thumb : row;
    window.dispatchEvent(new CustomEvent('doba:open-case', { detail: { id: row.dataset.caseRow, from } }));
  });
});

/* ---------- ラベル付きカーソル ---------- */
const cursor = document.getElementById('lp-cursor');
if (cursor && finePointer && !reduced) {
  document.documentElement.classList.add('lp-cursor-on');
  const label = cursor.querySelector('span');
  const ringText = cursor.querySelector<SVGTextElement>('text');
  const ringPath = cursor.querySelector<SVGTextPathElement>('textPath');
  const RING_LENGTH = 2 * Math.PI * 44;
  const RING_FONT = 11;
  const RING_SPACING = 1.6;
  const SELECTOR = '[data-cursor], [data-cursor-ring]';

  // 題名を円の内側に沿ってぐるりと並べる。短ければ繰り返し、字間だけで一周ぴったりに合わせる
  // （字の形はつぶさず、題名も省略しない。長すぎるときだけ字を小さくする）。
  let ringTitle = '';
  const setRing = (title: string) => {
    if (title === ringTitle || !ringText || !ringPath) return;
    ringTitle = title;
    const unit = `${title}　・　`;
    ringText.style.fontSize = `${RING_FONT}px`;
    ringText.style.letterSpacing = `${RING_SPACING}px`;
    ringPath.textContent = unit;
    const width = ringText.getComputedTextLength();
    if (!width) return;
    const count = Array.from(unit).length;
    if (width > RING_LENGTH) {
      const k = RING_LENGTH / width;
      ringText.style.fontSize = `${(RING_FONT * k).toFixed(2)}px`;
      ringText.style.letterSpacing = `${(RING_SPACING * k).toFixed(2)}px`;
      return;
    }
    const repeat = Math.max(1, Math.floor(RING_LENGTH / width));
    const extra = (RING_LENGTH - width * repeat) / (count * repeat);
    ringPath.textContent = unit.repeat(repeat);
    ringText.style.letterSpacing = `${(RING_SPACING + extra).toFixed(3)}px`;
  };

  let cx = 0;
  let cy = 0;
  let tx = 0;
  let ty = 0;
  let active = false;
  let running = false;
  let current: HTMLElement | null = null;
  const apply = (target: HTMLElement | null) => {
    const ring = target?.dataset.cursorRing;
    cursor.classList.toggle('is-ring', Boolean(ring));
    if (ring) setRing(ring);
    else if (target && label) label.textContent = target.dataset.cursor ?? '';
  };
  const loop = () => {
    cx += (tx - cx) * 0.22;
    cy += (ty - cy) * 0.22;
    cursor.style.transform = `translate3d(${cx.toFixed(1)}px, ${cy.toFixed(1)}px, 0)`;
    if (Math.abs(tx - cx) > 0.5 || Math.abs(ty - cy) > 0.5) requestAnimationFrame(loop);
    else running = false;
  };
  // スライドが切り替わると、止まったカーソルの下でも題名が変わる
  const titleWatch = new MutationObserver(() => {
    if (active && current?.dataset.cursorRing) setRing(current.dataset.cursorRing);
  });
  const watch = (target: HTMLElement | null) => {
    if (target === current) return;
    current = target;
    titleWatch.disconnect();
    if (target?.dataset.cursorRing) titleWatch.observe(target, { attributeFilter: ['data-cursor-ring'] });
  };
  window.addEventListener(
    'pointermove',
    (e) => {
      if (e.pointerType !== 'mouse') return;
      tx = e.clientX;
      ty = e.clientY;
      const target = (e.target as Element | null)?.closest?.(SELECTOR) as HTMLElement | null;
      // 空の data-cursor は「ここではラベルを出さない」の指定（記事の本文など）
      const next = Boolean(target?.dataset.cursor || target?.dataset.cursorRing);
      if (next && !active) {
        cx = tx;
        cy = ty;
      }
      watch(target);
      if (next) apply(target);
      if (next !== active) {
        active = next;
        cursor.classList.toggle('on', active);
      }
      if (!running) {
        running = true;
        requestAnimationFrame(loop);
      }
    },
    { passive: true },
  );
  // スクロールでカーソルの下から外れたら引っ込める（マウスを動かさなくても）
  window.addEventListener(
    'scroll',
    () => {
      if (!active) return;
      const el = document.elementFromPoint(tx, ty)?.closest<HTMLElement>(SELECTOR) ?? null;
      watch(el);
      if (el?.dataset.cursor || el?.dataset.cursorRing) apply(el);
      else {
        active = false;
        cursor.classList.remove('on');
      }
    },
    { passive: true },
  );
  // 記事パネルが開いたら引っ込める
  window.addEventListener('pointerdown', () => {
    window.setTimeout(() => {
      const el = document.elementFromPoint(tx, ty)?.closest<HTMLElement>(SELECTOR);
      if (!el?.dataset.cursor && !el?.dataset.cursorRing) {
        active = false;
        cursor.classList.remove('on');
      }
    }, 250);
  });
}

/* ---------- 問い合わせフォームが見えているあいだは、右下の「材をリクエスト」を隠す ---------- */
const askForm = document.querySelector('.lp-ask-form');
if (askForm) {
  new IntersectionObserver(([e]) => document.body.classList.toggle('in-request', e.isIntersecting), {
    rootMargin: '0px 0px -20% 0px',
  }).observe(askForm);
}
