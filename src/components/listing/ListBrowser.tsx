import { useEffect, useMemo, useRef, useState } from "react";
import type { ListingCardView } from "@/lib/listingView";
import { usePriceMode } from "@/lib/priceDisplayStore";
import {
  type FilterState,
  EMPTY_FILTER,
  activeFilterCount,
  matchesFilter,
  sizeDomainFromItems,
} from "@/lib/listingFilter";
import { type SortKey, DEFAULT_SORT, sortListings } from "@/lib/listingSort";
import { ListingCard } from "./ListingCard";
import { PriceUnitToggle } from "./PriceUnitToggle";
import { SortMenu } from "./SortMenu";
import { FilterDialog } from "./FilterDialog";

interface Props {
  items: ListingCardView[];
  /** SSR で解決した、お気に入り済み listingId の配列 */
  savedIds?: string[];
  /** ログイン済みか */
  loggedIn?: boolean;
}

export function ListBrowser({ items, savedIds = [], loggedIn = false }: Props) {
  const savedSet = useMemo(() => new Set(savedIds), [savedIds]);
  const priceMode = usePriceMode();
  const [sort, setSort] = useState<SortKey>(DEFAULT_SORT);
  const [filter, setFilter] = useState<FilterState>(EMPTY_FILTER);
  const [filterOpen, setFilterOpen] = useState(false);
  // はじめは 5 行ぶんだけ見せる（列は最大 4）
  const gridRef = useRef<HTMLDivElement>(null);
  const [columns, setColumns] = useState(0);
  const [expanded, setExpanded] = useState(false);

  const filterCount = activeFilterCount(filter);
  // スライダーの端は全出品の実測レンジ。端に達すると「指定なし」になる。
  const sizeDomain = useMemo(() => sizeDomainFromItems(items), [items]);

  const filtered = useMemo(() => {
    const list = items.filter((it) => matchesFilter(it, filter));
    return sortListings(list, sort, priceMode);
  }, [items, sort, filter, priceMode]);
  // 列数が測れるまでは 20 件（4 列×5 行）
  const limit = expanded ? Infinity : columns ? columns * 5 : 20;
  const shown = filtered.slice(0, limit);
  const hiddenCount = filtered.length - shown.length;
  const isEmpty = filtered.length === 0;
  useEffect(() => {
    const grid = gridRef.current;
    if (!grid) return;
    const measure = () =>
      setColumns(getComputedStyle(grid).gridTemplateColumns.split(" ").filter(Boolean).length);
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(grid);
    return () => ro.disconnect();
    // 0 件のときは一覧そのものが描かれないので、出たり消えたりに合わせて付け直す
  }, [isEmpty]);

  // 立米単価⇄1枚あたりを切り替えられる出品が1件でもあれば、一覧上部にトグルを出す。
  const anySwitchable = useMemo(
    () => filtered.some((it) => it.canSwitchUnit),
    [filtered],
  );

  return (
    <div className="mx-auto max-w-[1440px]">
      {/* 検索・フィルター・カードグリッド */}
      <div className="@container min-w-0">
        {/* フィルターチップ + 価格単位トグル */}
        <div className="px-4 pt-4 md:px-6">
          <div className="flex items-center gap-2 py-3">
            {/* 並び替えメニュー。ドロップダウンが overflow-x-auto にクリップされないよう
                  スクロール領域の外（フレックス直下）に置く。 */}
            <SortMenu value={sort} onChange={setSort} />

            <div className="no-scrollbar flex min-w-0 flex-1 gap-2 overflow-x-auto">
              {/* 絞り込みボタン（押下でボトムシートを開く） */}
              <button
                type="button"
                onClick={() => setFilterOpen(true)}
                className="flex items-center gap-1.5 whitespace-nowrap rounded-pill border px-4 py-2.5 text-[14px] font-medium transition-colors"
                style={{
                  background: filterCount > 0 ? "#222222" : "#ffffff",
                  color: filterCount > 0 ? "#ffffff" : "#222222",
                  borderColor:
                    filterCount > 0 ? "#222222" : "var(--color-hairline)",
                }}
              >
                <svg
                  width="14"
                  height="14"
                  viewBox="0 0 14 14"
                  fill="none"
                  aria-hidden="true"
                >
                  <path
                    d="M1.5 3H12.5M3.5 7H10.5M5.5 11H8.5"
                    stroke="currentColor"
                    strokeWidth="1.6"
                    strokeLinecap="round"
                  />
                </svg>
                絞り込み
                {filterCount > 0 && (
                  <span className="ml-0.5 flex h-[18px] min-w-[18px] items-center justify-center rounded-pill bg-white px-1 text-[11px] font-bold leading-none text-ink">
                    {filterCount}
                  </span>
                )}
              </button>
            </div>
            {anySwitchable && <PriceUnitToggle className="flex-shrink-0" />}
          </div>
        </div>

        <FilterDialog
          open={filterOpen}
          value={filter}
          sizeDomain={sizeDomain}
          onApply={(next) => {
            setFilter(next);
            setFilterOpen(false);
          }}
          onClose={() => setFilterOpen(false)}
        />

        {/* カードグリッド */}
        {filtered.length === 0 ? (
          <div className="px-4 py-20 text-center text-[14px] text-ink-sub md:px-6">
            <p className="m-0">条件に合う在庫が見つかりませんでした。</p>
            <a
              href="#request"
              className="mt-3 inline-block font-semibold text-ink underline"
            >
              欲しい材を問い合わせる
            </a>
          </div>
        ) : (
          <>
            <div
              ref={gridRef}
              className="grid grid-cols-2 gap-x-3 gap-y-6 px-4 pt-2 sm:gap-x-5 sm:gap-y-8 md:px-6 @3xl:grid-cols-3 @5xl:grid-cols-4"
            >
              {shown.map((item, i) => (
                <ListingCard
                  key={item.id}
                  item={item}
                  index={i}
                  initialSaved={savedSet.has(item.id)}
                  loggedIn={loggedIn}
                />
              ))}
            </div>
            {hiddenCount > 0 && (
              <div className="px-4 pt-10 text-center md:px-6">
                <button
                  type="button"
                  onClick={() => setExpanded(true)}
                  className="inline-flex h-[50px] items-center justify-center rounded-btn border border-ink bg-surface px-8 text-[15px] font-semibold text-ink transition-colors hover:bg-surface-muted"
                >
                  もっと見る（残り {hiddenCount} 件）
                </button>
              </div>
            )}
            <div className="px-4 pb-28 pt-10 text-center text-[14px] text-ink-sub md:px-6">
              お探しの材が見つからないときは
              <a
                href="#request"
                className="ml-1 font-semibold text-ink underline"
              >
                欲しい材を問い合わせる
              </a>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
