import { useState } from 'react';
import { LocationPicker } from '@/components/map/LocationPicker';
import { PLACE_KINDS, PLACE_KIND_LABELS, validatePlaceInput } from '@/lib/places';
import type { Place, PlaceKind } from '@/lib/types';

interface Props {
  places: Place[];
}

/** 編集中のフォームの値。 */
interface Draft {
  id?: string;
  name: string;
  kind: PlaceKind;
  locationLabel: string;
  description: string;
  url: string;
  lat: number | null;
  lng: number | null;
  published: boolean;
}

const EMPTY_DRAFT: Draft = {
  name: '',
  kind: 'shop',
  locationLabel: '',
  description: '',
  url: '',
  lat: null,
  lng: null,
  published: true,
};

function toDraft(place: Place): Draft {
  return {
    id: place.id,
    name: place.name,
    kind: place.kind,
    locationLabel: place.locationLabel ?? '',
    description: place.description ?? '',
    url: place.url ?? '',
    lat: place.lat,
    lng: place.lng,
    published: place.published,
  };
}

const inputClass =
  'w-full box-border h-[52px] rounded-btn border border-border-strong bg-surface px-3.5 text-[16px] text-ink outline-none transition-colors focus:border-ink focus:shadow-[inset_0_0_0_1px_#222222]';
const labelClass = 'mb-1.5 block text-[13px] font-semibold';
const pillClass =
  'inline-flex h-9 items-center rounded-pill border border-border-strong bg-surface px-3.5 text-[13px] font-medium text-ink hover:bg-surface-muted disabled:opacity-50';

/** 地図に載せる場所（地域材を使った店舗など）の一覧・追加・編集・削除。 */
export function PlaceManager({ places: initialPlaces }: Props) {
  const [places, setPlaces] = useState(initialPlaces);
  // null=一覧表示 / それ以外=フォーム表示（id が無ければ新規）
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const patchDraft = (patch: Partial<Draft>) => setDraft((d) => (d ? { ...d, ...patch } : d));

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!draft || saving) return;
    const check = validatePlaceInput({ ...draft });
    if (!check.input) {
      setError(check.error ?? '入力内容を確認してください。');
      return;
    }

    setSaving(true);
    setError('');
    try {
      const res = await fetch('/api/places', {
        method: draft.id ? 'PATCH' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...draft }),
      });
      const j = (await res.json()) as { ok?: boolean; place?: Place; message?: string };
      if (!res.ok || !j.ok || !j.place) throw new Error(j.message || '保存に失敗しました。');
      const saved = j.place;
      setPlaces((list) =>
        draft.id ? list.map((p) => (p.id === saved.id ? saved : p)) : [saved, ...list]
      );
      setDraft(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : '保存に失敗しました。');
    } finally {
      setSaving(false);
    }
  }

  async function remove(id: string) {
    setSaving(true);
    setError('');
    try {
      const res = await fetch('/api/places', {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id }),
      });
      if (!res.ok) throw new Error();
      setPlaces((list) => list.filter((p) => p.id !== id));
      setConfirmDeleteId(null);
    } catch {
      setError('削除に失敗しました。');
    } finally {
      setSaving(false);
    }
  }

  if (draft) {
    return (
      <form onSubmit={save} noValidate className="flex flex-col gap-5">
        <h2 className="m-0 text-[18px] font-semibold">{draft.id ? '場所を編集' : '場所を追加'}</h2>
        <div>
          <label className={labelClass} htmlFor="place-name">名前</label>
          <input
            id="place-name"
            type="text"
            maxLength={80}
            value={draft.name}
            onChange={(e) => patchDraft({ name: e.target.value })}
            placeholder="例：〇〇カフェ"
            className={inputClass}
          />
        </div>
        <div>
          <label className={labelClass} htmlFor="place-kind">種類</label>
          <select
            id="place-kind"
            value={draft.kind}
            onChange={(e) => patchDraft({ kind: e.target.value as PlaceKind })}
            className={`${inputClass} px-2.5`}
          >
            {PLACE_KINDS.map((k) => (
              <option key={k} value={k}>
                {PLACE_KIND_LABELS[k]}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className={labelClass} htmlFor="place-location">所在地（任意）</label>
          <input
            id="place-location"
            type="text"
            value={draft.locationLabel}
            onChange={(e) => patchDraft({ locationLabel: e.target.value })}
            placeholder="例：長野県伊那市"
            className={inputClass}
          />
        </div>
        <div>
          <span className={labelClass}>地図上の位置</span>
          <LocationPicker
            key={draft.id ?? 'new'}
            lat={draft.lat}
            lng={draft.lng}
            onChange={(lat, lng) => patchDraft({ lat, lng })}
          />
        </div>
        <div>
          <label className={labelClass} htmlFor="place-description">説明（任意）</label>
          <textarea
            id="place-description"
            maxLength={500}
            rows={3}
            value={draft.description}
            onChange={(e) => patchDraft({ description: e.target.value })}
            placeholder="どこに、どの地域材が使われているか"
            className="w-full box-border resize-y rounded-btn border border-border-strong bg-surface px-3.5 py-3 text-[15px] text-ink outline-none transition-colors focus:border-ink focus:shadow-[inset_0_0_0_1px_#222222]"
          />
        </div>
        <div>
          <label className={labelClass} htmlFor="place-url">Webサイト（任意）</label>
          <input
            id="place-url"
            type="url"
            value={draft.url}
            onChange={(e) => patchDraft({ url: e.target.value })}
            placeholder="https://example.com/"
            className={inputClass}
          />
        </div>
        <label className="flex items-center gap-2 text-[14px] font-medium">
          <input
            type="checkbox"
            checked={draft.published}
            onChange={(e) => patchDraft({ published: e.target.checked })}
            className="h-4 w-4"
          />
          地図に公開する
        </label>
        <p className="m-0 text-[12px] leading-relaxed text-ink-faint">
          店舗や建物を載せるときは、先方の掲載許可を取ってから公開してください。
        </p>

        {error && <p className="m-0 text-[13px] font-medium text-danger">{error}</p>}

        <div className="flex gap-2.5">
          <button
            type="button"
            onClick={() => {
              setDraft(null);
              setError('');
            }}
            disabled={saving}
            className="h-[50px] flex-1 rounded-btn border border-ink bg-surface text-[15px] font-semibold text-ink transition-colors hover:bg-surface-muted disabled:opacity-60"
          >
            キャンセル
          </button>
          <button
            type="submit"
            disabled={saving}
            className="h-[50px] flex-1 rounded-btn bg-primary text-[15px] font-bold text-ink transition-colors hover:bg-primary-active disabled:opacity-60"
          >
            {saving ? '保存中…' : '保存する'}
          </button>
        </div>
      </form>
    );
  }

  return (
    <div>
      <div className="flex items-center justify-between">
        <p className="m-0 text-[13px] text-ink-sub">{places.length}件の場所</p>
        <button
          type="button"
          onClick={() => {
            setDraft(EMPTY_DRAFT);
            setError('');
          }}
          className="inline-flex h-10 items-center rounded-pill bg-primary px-4 text-[14px] font-bold text-ink transition-colors hover:bg-primary-active"
        >
          ＋ 場所を追加
        </button>
      </div>

      {error && <p className="mt-3 text-[13px] font-medium text-danger">{error}</p>}

      {places.length === 0 ? (
        <p className="mt-5 rounded-card border border-hairline bg-surface p-8 text-center text-[14px] text-ink-sub">
          まだ場所が登録されていません。
        </p>
      ) : (
        <div className="mt-5 flex flex-col gap-3">
          {places.map((p) => (
            <div key={p.id} className="rounded-card border border-hairline bg-surface p-3 shadow-card">
              <div className="flex items-center gap-2">
                <span className="min-w-0 flex-1 truncate text-[15px] font-semibold">{p.name}</span>
                <span className="flex-shrink-0 rounded-pill bg-surface-muted px-2 py-0.5 text-[11px] font-semibold text-ink-sub">
                  {p.published ? PLACE_KIND_LABELS[p.kind] : '非公開'}
                </span>
              </div>
              {p.locationLabel && (
                <p className="m-0 mt-0.5 truncate text-[12px] text-ink-sub">{p.locationLabel}</p>
              )}
              <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-hairline pt-3">
                <button
                  type="button"
                  onClick={() => {
                    setDraft(toDraft(p));
                    setError('');
                  }}
                  className={pillClass}
                >
                  編集
                </button>
                {confirmDeleteId === p.id ? (
                  <>
                    <span className="ml-auto text-[12px] text-ink-sub">削除しますか？</span>
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteId(null)}
                      disabled={saving}
                      className={pillClass}
                    >
                      やめる
                    </button>
                    <button
                      type="button"
                      onClick={() => void remove(p.id)}
                      disabled={saving}
                      className="inline-flex h-9 items-center rounded-pill bg-danger px-3.5 text-[13px] font-bold text-white hover:opacity-90 disabled:opacity-50"
                    >
                      削除する
                    </button>
                  </>
                ) : (
                  <button
                    type="button"
                    onClick={() => setConfirmDeleteId(p.id)}
                    disabled={saving}
                    className={`${pillClass} ml-auto text-danger`}
                  >
                    削除
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
