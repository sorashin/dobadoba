import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { AnimatePresence, animate, motion, useReducedMotion } from 'motion/react';
import type { CaseStudy, HeroBefore } from '@/data/cases';
import { HeroWeather } from './HeroWeather';

/**
 * トップの Hero。
 *
 * - 中央上に大きなロゴ、左上に伊那市のいまの天気、右上に縦書きのナビ。
 * - ロゴの下を、材木データバンクの新着（材木ニュース）が右から左へ流れつづける。
 * - その下は 2 枚 1 組のスライドショー。左は木が暮らしに入る前（森や丸太）、右は使われたあと（事例）。
 *   左の写真は下から、右の写真は上から入ってくる。
 * - 右の写真を押すと 16:9 の写真へ弾みながら広がり、その下に事例の記事が続く。
 *   事例一覧（index.astro）からも `doba:open-case` イベントで同じ記事を開ける。
 */

export interface HeroNews {
  /** 表示用の投稿日（例: 2026.12.10） */
  date: string;
  /** 機械可読の投稿日（ISO） */
  iso: string;
  /** 木の名前（樹種） */
  name: string;
  /** 材木情報ページ */
  href: string;
}

interface Props {
  cases: CaseStudy[];
  /** 左のパネルに出す写真。cases と同じ並びで組になる。 */
  befores: HeroBefore[];
  news: HeroNews[];
}

interface Box {
  left: number;
  top: number;
  width: number;
  height: number;
}

interface OpenState {
  id: string;
  /** 写真が広がりはじめる位置（ビューポート座標） */
  from: Box;
  /** 出発点の角の丸み */
  r: number;
  el: Element | null;
}

/** 事例一覧など、Hero 以外から記事を開くときのイベント詳細。 */
interface OpenCaseDetail {
  id: string;
  /** 変形の出発点にする要素（閉じるときもここへ戻る） */
  from?: Element | null;
}

const COVER_RADIUS = 6;
/** 1 組を見せておく時間 */
const SLIDE_MS = 6000;
const SLIDE_EASE = [0.76, 0, 0.24, 1] as const;

const NAV = [
  { label: 'ドバドバとは', href: '#about' },
  { label: '仲間のこと', href: '#sellers' },
  { label: '材木バンク', href: '#databank' },
];

const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const pad2 = (n: number) => String(n).padStart(2, '0');
const boxOf = (el: Element): Box => {
  const r = el.getBoundingClientRect();
  return { left: r.left, top: r.top, width: r.width, height: r.height };
};

/* ===================== スライドの 1 枚 ===================== */

/** dir = 1 なら下から、-1 なら上から入ってくる。前の写真は、押し出されるように少しだけ逃げる。 */
function Slide({
  slideKey,
  src,
  alt,
  focus,
  dir,
  reduced,
  eager,
}: {
  slideKey: string;
  src: string;
  alt: string;
  focus?: string;
  dir: 1 | -1;
  reduced: boolean;
  eager: boolean;
}) {
  const move = { duration: 1.5, ease: SLIDE_EASE };
  return (
    <AnimatePresence initial={false}>
      <motion.div
        key={slideKey}
        className="hero-slide"
        initial={reduced ? { opacity: 0 } : { y: `${dir * 100}%` }}
        animate={reduced ? { opacity: 1 } : { y: '0%' }}
        exit={reduced ? { opacity: 0 } : { y: `${dir * -24}%` }}
        transition={reduced ? { duration: 0.6 } : move}
      >
        <motion.img
          src={src}
          alt={alt}
          draggable={false}
          decoding="async"
          loading={eager ? 'eager' : 'lazy'}
          style={{ objectPosition: focus }}
          // 枠と逆向きに少し遅らせて、写真がせり上がってくるように見せる
          initial={reduced ? false : { y: `${dir * -42}%`, scale: 1.12 }}
          animate={{ y: '0%', scale: 1 }}
          transition={reduced ? { duration: 0 } : move}
        />
      </motion.div>
    </AnimatePresence>
  );
}

/* ===================== 本体 ===================== */

export function Hero({ cases, befores, news }: Props) {
  const reduced = useReducedMotion() ?? false;
  const afterRef = useRef<HTMLButtonElement>(null);

  const [index, setIndex] = useState(0);
  const [open, setOpen] = useState<OpenState | null>(null);
  const [closing, setClosing] = useState(false);
  const openRef = useRef<OpenState | null>(null);
  const closingRef = useRef(false);

  const count = cases.length;
  const current = cases[index];
  const before = befores[index % Math.max(1, befores.length)];

  /* ---------- スライドを送る ---------- */
  useEffect(() => {
    if (count < 2 || open) return;
    const timer = window.setInterval(() => {
      if (!document.hidden) setIndex((i) => (i + 1) % count);
    }, SLIDE_MS);
    return () => window.clearInterval(timer);
  }, [count, open]);

  // 次の組の写真を先に読んでおく（切り替わりで白く抜けないように）
  useEffect(() => {
    const next = (index + 1) % count;
    for (const src of [cases[next]?.images[0].src, befores[next % Math.max(1, befores.length)]?.src]) {
      if (src) new Image().src = src;
    }
  }, [index, count, cases, befores]);

  /* ---------- 記事 ---------- */
  const slotRef = useRef<HTMLDivElement>(null);
  const flyerRef = useRef<HTMLDivElement>(null);
  const closeBtnRef = useRef<HTMLButtonElement>(null);
  const flight = useRef<{ stop: () => void } | null>(null);

  /** 写真（flyer）を、記事の写真枠を基準にした矩形 a → b へ、ばねで動かす。 */
  const fly = useCallback(
    (a: Box & { r: number }, b: Box & { r: number }, bounce: boolean, done: () => void) => {
      const el = flyerRef.current;
      if (!el) return done();
      const put = (p: number) => {
        el.style.width = `${Math.max(1, lerp(a.width, b.width, p)).toFixed(2)}px`;
        el.style.height = `${Math.max(1, lerp(a.height, b.height, p)).toFixed(2)}px`;
        el.style.transform = `translate3d(${lerp(a.left, b.left, p).toFixed(2)}px, ${lerp(a.top, b.top, p).toFixed(2)}px, 0)`;
        el.style.borderRadius = `${Math.max(0, lerp(a.r, b.r, p)).toFixed(2)}px`;
      };
      flight.current?.stop();
      if (reduced) {
        put(1);
        return done();
      }
      put(0);
      flight.current = animate(0, 1, {
        type: 'spring',
        // 開くときは行き過ぎてから戻る（弾む）。閉じるときはすっと収まる。
        stiffness: bounce ? 165 : 230,
        damping: bounce ? 14.5 : 27,
        mass: 1,
        restDelta: 0.0005,
        onUpdate: put,
        onComplete: done,
      });
    },
    [reduced],
  );

  const radiusOf = (el: Element | null, box: Box) => {
    const r = el ? parseFloat(getComputedStyle(el).borderTopLeftRadius) : NaN;
    return Number.isFinite(r) ? Math.min(r, Math.min(box.width, box.height) / 2) : Math.min(box.width, box.height) / 2;
  };

  const openCase = useCallback((id: string, fromEl?: Element | null) => {
    if (openRef.current) return;
    const el = fromEl ?? null;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const from: Box = el ? boxOf(el) : { left: vw / 2 - 60, top: vh / 2 - 60, width: 120, height: 120 };
    const next: OpenState = { id, from, r: radiusOf(el, from), el };
    openRef.current = next;
    closingRef.current = false;
    setClosing(false);
    setOpen(next);
  }, []);

  // 開いた直後：元の位置から 16:9 の枠へ、写真を広げる
  useLayoutEffect(() => {
    if (!open) return;
    const slot = slotRef.current;
    const el = flyerRef.current;
    if (!slot || !el) return;
    const root = document.documentElement;
    const prevOverflow = root.style.overflow;
    root.style.overflow = 'hidden';

    const s = slot.getBoundingClientRect();
    const f = open.from;
    fly(
      { left: f.left - s.left, top: f.top - s.top, width: f.width, height: f.height, r: open.r },
      { left: 0, top: 0, width: s.width, height: s.height, r: COVER_RADIUS },
      true,
      () => {
        // 以後は枠に追従させる（画面幅が変わっても崩れない）
        el.style.width = '100%';
        el.style.height = '100%';
        el.style.transform = 'none';
        el.style.borderRadius = `${COVER_RADIUS}px`;
      },
    );
    closeBtnRef.current?.focus({ preventScroll: true });
    return () => {
      root.style.overflow = prevOverflow;
      flight.current?.stop();
    };
  }, [open, fly]);

  const close = useCallback(() => {
    const cur = openRef.current;
    if (!cur || closingRef.current) return;
    closingRef.current = true;
    setClosing(true);

    const slot = slotRef.current;
    const finish = () => {
      openRef.current = null;
      closingRef.current = false;
      setOpen(null);
      setClosing(false);
      const back = cur.el?.isConnected ? (cur.el.closest<HTMLElement>('button, a') ?? null) : null;
      back?.focus({ preventScroll: true });
    };
    if (!slot) return finish();

    // 戻る先は、開いたときの要素のいまの位置
    let to = cur.from;
    if (cur.el?.isConnected) {
      const b = boxOf(cur.el);
      if (b.width > 8 && b.height > 8) to = b;
    }
    const s = slot.getBoundingClientRect();
    fly(
      { left: 0, top: 0, width: s.width, height: s.height, r: COVER_RADIUS },
      { left: to.left - s.left, top: to.top - s.top, width: to.width, height: to.height, r: radiusOf(cur.el, to) },
      false,
      finish,
    );
  }, [fly]);

  // 事例一覧（index.astro）など、Hero 以外から記事を開く
  useEffect(() => {
    const onOpen = (e: Event) => {
      const detail = (e as CustomEvent<OpenCaseDetail>).detail;
      if (!detail || !cases.some((c) => c.id === detail.id)) return;
      openCase(detail.id, detail.from);
    };
    window.addEventListener('doba:open-case', onOpen);
    return () => window.removeEventListener('doba:open-case', onOpen);
  }, [cases, openCase]);

  // Esc で閉じる
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open, close]);

  const openItem = open ? cases.find((c) => c.id === open.id) : undefined;
  const openIndex = openItem ? cases.indexOf(openItem) : 0;
  const ease = [0.16, 1, 0.3, 1] as const;

  // 流しつづけても切れ目が出ないよう、同じ並びを 2 回つなぐ（1 回ぶんは画面幅より長くする）
  const lap = news.length ? Array.from({ length: Math.ceil(8 / news.length) }, () => news).flat() : [];

  return (
    <section aria-label="伊那森林素材センター ドバドバ" className="lp-hero hero">
      <div className="hero-top">
        <HeroWeather />
        <h1 className="hero-logo">
          <img src="/images/hero/logo-v.svg" alt="森林素材センター ドバドバ" width="734" height="332" />
        </h1>
        <nav className="hero-nav" aria-label="このページの案内">
          {NAV.map((n) => (
            <a key={n.href} href={n.href}>
              {n.label}
            </a>
          ))}
        </nav>
      </div>

      {/* 材木ニュース：データバンクの新着が右から左へ流れつづける */}
      {lap.length > 0 && (
        <div className="hero-news" role="region" aria-label="材木ニュース（新着の材）">
          <div className="hero-news-track" style={{ animationDuration: `${lap.length * 9}s` }}>
            {[0, 1].map((half) => (
              <ul key={half} aria-hidden={half === 1 ? true : undefined}>
                {lap.map((n, i) => (
                  <li key={`${n.href}-${i}`} aria-hidden={half === 0 && i >= news.length ? true : undefined}>
                    <a href={n.href} tabIndex={half === 0 && i < news.length ? 0 : -1}>
                      <time dateTime={n.iso}>{n.date}</time>
                      <span>{n.name}が入荷しました</span>
                    </a>
                  </li>
                ))}
              </ul>
            ))}
          </div>
        </div>
      )}

      {/* 2 枚 1 組のスライドショー。左＝暮らしに入る前、右＝使われたあと。 */}
      {current && (
        <div className="hero-pair" aria-roledescription="スライドショー">
          <div className="hero-panel hero-panel-before">
            {before && (
              <Slide
                slideKey={`b-${index}`}
                src={before.src}
                alt={before.alt}
                focus={before.focus}
                dir={1}
                reduced={reduced}
                eager={index === 0}
              />
            )}
            <img className="hero-rings" src="/images/hero/rings.svg" alt="" width="328" height="310" aria-hidden="true" />
          </div>
          <button
            ref={afterRef}
            type="button"
            className="hero-panel hero-panel-after"
            onClick={() => openCase(current.id, afterRef.current)}
            data-cursor-ring={current.title}
            aria-haspopup="dialog"
            aria-label={`事例を読む: ${current.title}`}
            tabIndex={open ? -1 : 0}
          >
            <Slide
              slideKey={`a-${index}`}
              src={current.images[0].src}
              alt=""
              focus={current.focus}
              dir={-1}
              reduced={reduced}
              eager={index === 0}
            />
            <img className="hero-rings" src="/images/hero/rings.svg" alt="" width="328" height="310" aria-hidden="true" />
          </button>
        </div>
      )}

      {/* ===== 事例記事（写真が 16:9 に広がり、その下に記事が続く） ===== */}
      {openItem && open && (
        <>
          <motion.div
            aria-hidden="true"
            className="fixed inset-0 z-[60] bg-[var(--lp-paper)]"
            initial={{ opacity: 0 }}
            animate={{ opacity: closing ? 0 : 1 }}
            transition={{ duration: reduced ? 0 : closing ? 0.38 : 0.5, ease }}
          />
          {/* 記事の外側（余白）を押すと Hero に戻る */}
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="case-title"
            data-cursor="とじる"
            onClick={(e) => {
              if (!(e.target as Element).closest('[data-article]')) close();
            }}
            className="lp-scope fixed inset-0 z-[61] overflow-x-hidden overscroll-contain px-4 pb-28 pt-[76px] text-[color:var(--lp-ink)] md:px-20 md:pt-[max(84px,10svh)]"
            style={{ overflowY: closing ? 'hidden' : 'auto', pointerEvents: closing ? 'none' : 'auto' }}
          >
            <div
              data-article
              data-cursor=""
              className="mx-auto cursor-auto"
              style={{ width: 'min(100%, 1080px, max(320px, (100svh - 200px) * 1.7778))' }}
            >
              <div ref={slotRef} className="relative aspect-video w-full">
                <div
                  ref={flyerRef}
                  className="absolute left-0 top-0 h-full w-full overflow-hidden bg-[var(--lp-line)] will-change-transform"
                  style={{ borderRadius: COVER_RADIUS }}
                >
                  <img
                    src={openItem.images[0].src}
                    alt={openItem.images[0].alt}
                    className="h-full w-full object-cover"
                    style={{ objectPosition: openItem.focus }}
                  />
                </div>
              </div>

              <motion.article
                initial={{ opacity: 0, y: reduced ? 0 : 32 }}
                animate={{ opacity: closing ? 0 : 1, y: 0 }}
                transition={
                  reduced ? { duration: 0 } : closing ? { duration: 0.18 } : { duration: 0.8, delay: 0.3, ease }
                }
                className="pt-8 md:pt-12"
              >
                <div className="grid gap-8 md:grid-cols-[5fr_7fr] md:gap-14">
                  <div>
                    <p className="lp-label m-0">
                      Case {pad2(openIndex + 1)}
                      <span className="mx-2 inline-block h-px w-6 bg-current align-middle opacity-50" />
                      {openItem.kind}
                    </p>
                    <h2
                      id="case-title"
                      className="lp-mincho mb-0 mt-5 text-[30px] font-medium leading-[1.4] tracking-[0.02em] md:text-[40px]"
                    >
                      {openItem.title}
                    </h2>
                    <p className="lp-mincho mb-0 mt-4 text-[17px] leading-[1.8] text-[color:var(--lp-aka)] md:text-[19px]">
                      {openItem.lead}
                    </p>
                  </div>
                  <div className="space-y-5 border-t border-[color:var(--lp-line)] pt-8 text-[15px] leading-[2.1] md:border-t-0 md:pt-1">
                    {openItem.body.map((para, i) => (
                      <p key={i} className="m-0">
                        {para}
                      </p>
                    ))}
                  </div>
                </div>

                {openItem.images.length > 1 && (
                  <div className="mt-12 space-y-4 md:mt-16 md:space-y-6">
                    {openItem.images.slice(1).map((im) => (
                      <img
                        key={im.src}
                        src={im.src}
                        alt={im.alt}
                        width={im.w}
                        height={im.h}
                        loading="lazy"
                        decoding="async"
                        className="block h-auto w-full rounded-[6px] bg-[var(--lp-line)]"
                      />
                    ))}
                  </div>
                )}

                <div className="mt-12 flex flex-wrap items-center justify-between gap-6 border-t border-[color:var(--lp-line)] pt-8">
                  <a href="#databank" onClick={close} className="lp-link inline-flex items-center gap-3 text-[14px]">
                    <span>いま手渡せる木を見る</span>
                    <svg width="22" height="10" viewBox="0 0 22 10" fill="none" aria-hidden="true">
                      <path d="M0 5h20M16 1l4 4-4 4" stroke="currentColor" strokeWidth="1.2" />
                    </svg>
                  </a>
                  <button
                    type="button"
                    onClick={close}
                    className="lp-link cursor-pointer border-none bg-transparent p-0 text-[14px] text-[color:var(--lp-ink)]"
                  >
                    とじる
                  </button>
                </div>
              </motion.article>
            </div>
          </div>

          <motion.button
            ref={closeBtnRef}
            type="button"
            onClick={close}
            aria-label="閉じる"
            initial={{ opacity: 0, scale: 0.6 }}
            animate={{ opacity: closing ? 0 : 1, scale: closing ? 0.6 : 1 }}
            transition={{ duration: reduced ? 0 : 0.5, delay: closing || reduced ? 0 : 0.35, ease }}
            className="fixed right-4 top-4 z-[62] flex h-11 w-11 cursor-pointer items-center justify-center rounded-full border border-[color:var(--lp-ink)] bg-[var(--lp-bone)] text-[color:var(--lp-ink)] transition-colors duration-300 hover:bg-[var(--lp-ink)] hover:text-[color:var(--lp-bone)] md:right-6 md:top-6"
          >
            <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true">
              <path d="M1.5 1.5l11 11M12.5 1.5l-11 11" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
            </svg>
          </motion.button>
        </>
      )}
    </section>
  );
}
