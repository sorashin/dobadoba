import { useEffect, useState } from 'react';
import { useCart } from '@/lib/cart/useCart';
import { openCart } from '@/lib/cart/store';

/**
 * トップの右下に常に置く、ふたつ並びのボタン。
 * - 左：軽トラのアイコン。カート（＝軽トラに載せた材）を開く。バッジは載せた材の本数。
 * - 右：「材をリクエスト」。ページ内の問い合わせフォーム（#request）へ。
 * SSR 初回はバッジを出さず、マウント後に localStorage の実数を反映する（ちらつき防止）。
 */
export function RequestDock() {
  const { count, totalQty } = useCart();
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);

  const loaded = mounted && totalQty > 0;
  const truckLabel = loaded ? `軽トラに載せた材を見る（${count}種類・${totalQty}本）` : '軽トラに載せた材を見る（まだ空です）';

  return (
    <div className="lp-dock" role="group" aria-label="材のリクエストとカート">
      <button type="button" onClick={openCart} aria-label={truckLabel} title={truckLabel} className="lp-dock-truck">
        <svg width="42" height="30" viewBox="0 0 34 24" fill="none" aria-hidden="true">
          {/* 荷台 */}
          <path d="M13.5 8.5H32v8.5H13.5" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
          {/* キャビン */}
          <path
            d="M13.5 17V4.5H7.2L2.5 10.4V17h2.2M13.5 17h-3.2M32 17h-2.6M23.8 17h-7.6"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path d="M10.2 7.2H8L5.6 10.4h4.6z" stroke="currentColor" strokeWidth="1.2" strokeLinejoin="round" />
          {/* 車輪 */}
          <circle cx="7.5" cy="17.6" r="2.8" stroke="currentColor" strokeWidth="1.4" />
          <circle cx="26.6" cy="17.6" r="2.8" stroke="currentColor" strokeWidth="1.4" />
          {/* 載せた材（丸太の木口） */}
          {loaded && (
            <g fill="currentColor">
              <circle cx="18.6" cy="5.6" r="2.3" />
              <circle cx="24" cy="5.6" r="2.3" />
              {totalQty > 2 && <circle cx="29.4" cy="5.6" r="2.3" />}
            </g>
          )}
        </svg>
        {loaded && (
          <span key={totalQty} className="lp-dock-badge">
            {totalQty > 99 ? '99+' : totalQty}
          </span>
        )}
      </button>
      <a href="#request" className="lp-dock-request">
        <span>材をリクエスト</span>
        <svg width="20" height="10" viewBox="0 0 22 10" fill="none" aria-hidden="true">
          <path d="M0 5h20M16 1l4 4-4 4" stroke="currentColor" strokeWidth="1.2" />
        </svg>
      </a>
    </div>
  );
}
