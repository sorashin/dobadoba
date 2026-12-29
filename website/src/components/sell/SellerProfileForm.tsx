import { useState } from 'react';
import { LocationPicker } from '@/components/map/LocationPicker';
import { DEFAULT_AVATAR_COLOR, SELLER_LIMITS, validateSellerInput } from '@/lib/sellerInput';

export interface SellerProfileFormInitial {
  id: string;
  companyName: string;
  shortLabel: string;
  avatarColor: string;
  locationLabel: string;
  lat: number;
  lng: number;
  bio?: string;
  catchCopy?: string;
  trade?: string;
  localWood?: string;
  businessHours?: string;
  websiteUrl?: string;
  instagramUrl?: string;
  facebookUrl?: string;
  contactEmail: string;
}

interface Props {
  /** create=運営が事業者を追加 / edit=既存のプロフィールを編集 */
  mode: 'create' | 'edit';
  initial?: SellerProfileFormInitial;
  /** 戻り先（一覧など） */
  backHref: string;
  /** 代理出品への導線を出すか（運営の画面のみ） */
  showProxyLink?: boolean;
}

const inputClass =
  'w-full box-border h-[52px] rounded-btn border border-border-strong bg-surface px-3.5 text-[16px] text-ink outline-none transition-colors focus:border-ink focus:shadow-[inset_0_0_0_1px_#222222]';
const labelClass = 'mb-1.5 block text-[13px] font-semibold';
const textareaClass =
  'w-full box-border resize-y rounded-btn border border-border-strong bg-surface px-3.5 py-3 text-[15px] text-ink outline-none transition-colors focus:border-ink focus:shadow-[inset_0_0_0_1px_#222222]';

/** 事業者プロフィールの入力フォーム（本人の編集・運営の追加/編集で共通）。 */
export function SellerProfileForm({ mode, initial, backHref, showProxyLink = false }: Props) {
  const [companyName, setCompanyName] = useState(initial?.companyName ?? '');
  const [shortLabel, setShortLabel] = useState(initial?.shortLabel ?? '');
  const [avatarColor, setAvatarColor] = useState(initial?.avatarColor ?? DEFAULT_AVATAR_COLOR);
  const [locationLabel, setLocationLabel] = useState(initial?.locationLabel ?? '');
  const [lat, setLat] = useState<number | null>(initial ? initial.lat : null);
  const [lng, setLng] = useState<number | null>(initial ? initial.lng : null);
  const [bio, setBio] = useState(initial?.bio ?? '');
  const [catchCopy, setCatchCopy] = useState(initial?.catchCopy ?? '');
  const [trade, setTrade] = useState(initial?.trade ?? '');
  const [localWood, setLocalWood] = useState(initial?.localWood ?? '');
  const [businessHours, setBusinessHours] = useState(initial?.businessHours ?? '');
  const [websiteUrl, setWebsiteUrl] = useState(initial?.websiteUrl ?? '');
  const [instagramUrl, setInstagramUrl] = useState(initial?.instagramUrl ?? '');
  const [facebookUrl, setFacebookUrl] = useState(initial?.facebookUrl ?? '');
  const [contactEmail, setContactEmail] = useState(initial?.contactEmail ?? '');

  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [savedId, setSavedId] = useState<string | null>(null);

  const iconLabel = shortLabel.trim() || companyName.trim().slice(0, 2) || '屋号';

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (saving) return;
    const payload = {
      companyName,
      shortLabel,
      avatarColor,
      locationLabel,
      lat,
      lng,
      bio,
      catchCopy,
      trade,
      localWood,
      businessHours,
      websiteUrl,
      instagramUrl,
      facebookUrl,
      contactEmail,
    };
    const check = validateSellerInput(payload);
    if (!check.input) {
      setError(check.error ?? '入力内容を確認してください。');
      return;
    }

    setSaving(true);
    setError('');
    setSavedId(null);
    try {
      const res = await fetch('/api/sellers', {
        method: mode === 'create' ? 'POST' : 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(mode === 'create' ? payload : { id: initial!.id, ...payload }),
      });
      const j = (await res.json()) as { ok?: boolean; id?: string; message?: string };
      if (!res.ok || !j.ok || !j.id) throw new Error(j.message || '保存に失敗しました。');
      setSavedId(j.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : '保存に失敗しました。');
    } finally {
      setSaving(false);
    }
  }

  // 追加の完了画面。続けて代理出品できるようにする。
  if (mode === 'create' && savedId) {
    return (
      <div className="rounded-card border border-hairline bg-surface p-6 text-center">
        <p className="m-0 text-[18px] font-semibold">事業者を追加しました</p>
        <p className="mt-2 text-[14px] text-ink-sub">{companyName}</p>
        <a
          href={`/sell?seller=${savedId}`}
          className="mt-5 flex h-[50px] items-center justify-center rounded-btn bg-primary text-[16px] font-bold text-ink no-underline transition-colors hover:bg-primary-active"
        >
          この事業者で出品する
        </a>
        <a
          href={backHref}
          className="mt-2.5 flex h-[50px] items-center justify-center rounded-btn border border-ink bg-surface text-[16px] font-semibold text-ink no-underline transition-colors hover:bg-surface-muted"
        >
          事業者一覧へ戻る
        </a>
      </div>
    );
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-5">
      <div>
        <label className={labelClass} htmlFor="seller-company">屋号</label>
        <input
          id="seller-company"
          type="text"
          value={companyName}
          maxLength={SELLER_LIMITS.companyName}
          onChange={(e) => setCompanyName(e.target.value)}
          placeholder="例：〇〇製材所"
          className={inputClass}
        />
      </div>

      <div className="flex items-end gap-3">
        <span
          aria-hidden="true"
          className="flex h-[52px] w-[52px] flex-shrink-0 items-center justify-center rounded-pill text-[12px] font-bold text-white"
          style={{ background: avatarColor }}
        >
          {iconLabel}
        </span>
        <div className="min-w-0 flex-1">
          <label className={labelClass} htmlFor="seller-short">アイコンの文字</label>
          <input
            id="seller-short"
            type="text"
            value={shortLabel}
            maxLength={SELLER_LIMITS.shortLabel}
            onChange={(e) => setShortLabel(e.target.value)}
            placeholder="2文字程度"
            className={inputClass}
          />
        </div>
        <div className="flex-shrink-0">
          <label className={labelClass} htmlFor="seller-color">色</label>
          <input
            id="seller-color"
            type="color"
            value={avatarColor}
            onChange={(e) => setAvatarColor(e.target.value)}
            className="block h-[52px] w-[60px] cursor-pointer rounded-btn border border-border-strong bg-surface p-1"
          />
        </div>
      </div>

      <div>
        <label className={labelClass} htmlFor="seller-location">所在地</label>
        <input
          id="seller-location"
          type="text"
          value={locationLabel}
          maxLength={SELLER_LIMITS.locationLabel}
          onChange={(e) => setLocationLabel(e.target.value)}
          placeholder="例：長野県伊那市"
          className={inputClass}
        />
        <p className="mt-1 text-[12px] text-ink-faint">一覧や詳細ページに表示されます。市町村までで十分です。</p>
      </div>

      <div>
        <span className={labelClass}>地図上の位置</span>
        <LocationPicker
          lat={lat}
          lng={lng}
          onChange={(a, b) => {
            setLat(a);
            setLng(b);
          }}
        />
        <p className="mt-1 text-[12px] text-ink-faint">
          一覧の地図のピンにこの位置を使います。自宅などの場合は、おおよその位置で構いません。
        </p>
      </div>

      <div>
        <label className={labelClass} htmlFor="seller-bio">事業紹介（任意）</label>
        <textarea
          id="seller-bio"
          value={bio}
          maxLength={SELLER_LIMITS.bio}
          onChange={(e) => setBio(e.target.value)}
          rows={4}
          placeholder="どのような事業者か、扱う材の特徴など"
          className={textareaClass}
        />
        <p className="mt-1 text-[12px] text-ink-faint">材木屋さんのページと、商品の詳細ページの出品者欄に表示されます。</p>
      </div>

      <div className="grid gap-3 sm:grid-cols-[1fr_180px]">
        <div>
          <label className={labelClass} htmlFor="seller-catch">キャッチコピー（任意）</label>
          <textarea
            id="seller-catch"
            value={catchCopy}
            maxLength={SELLER_LIMITS.catchCopy}
            onChange={(e) => setCatchCopy(e.target.value)}
            rows={2}
            placeholder={'例：豊かな森を育み、\nつないでいく。'}
            className={textareaClass}
          />
          <p className="mt-1 text-[12px] text-ink-faint">
            トップの「仲間たち」の写真に縦書きで載ります。改行したところで行が分かれます（2行まで）。
          </p>
        </div>
        <div>
          <label className={labelClass} htmlFor="seller-trade">業種（任意）</label>
          <input
            id="seller-trade"
            type="text"
            value={trade}
            maxLength={SELLER_LIMITS.trade}
            onChange={(e) => setTrade(e.target.value)}
            placeholder="例：製材"
            className={inputClass}
          />
        </div>
      </div>

      <div>
        <label className={labelClass} htmlFor="seller-localwood">地域材への思い（任意）</label>
        <textarea
          id="seller-localwood"
          value={localWood}
          maxLength={SELLER_LIMITS.localWood}
          onChange={(e) => setLocalWood(e.target.value)}
          rows={4}
          placeholder="地域の木を扱う理由や、大切にしていること"
          className={textareaClass}
        />
      </div>

      <div>
        <label className={labelClass} htmlFor="seller-hours">営業時間（任意）</label>
        <input
          id="seller-hours"
          type="text"
          value={businessHours}
          maxLength={SELLER_LIMITS.businessHours}
          onChange={(e) => setBusinessHours(e.target.value)}
          placeholder="例：平日 8:00–17:00（土日祝は休み）"
          className={inputClass}
        />
      </div>

      <fieldset className="m-0 flex flex-col gap-3 border-none p-0">
        <legend className={labelClass}>Web・SNS（任意）</legend>
        {(
          [
            ['seller-web', 'Web サイト', websiteUrl, setWebsiteUrl, 'https://example.com'],
            ['seller-instagram', 'Instagram', instagramUrl, setInstagramUrl, 'https://www.instagram.com/…'],
            ['seller-facebook', 'Facebook', facebookUrl, setFacebookUrl, 'https://www.facebook.com/…'],
          ] as const
        ).map(([id, label, value, set, placeholder]) => (
          <div key={id} className="flex items-center gap-3">
            <label htmlFor={id} className="w-[84px] flex-shrink-0 text-[13px] text-ink-sub">
              {label}
            </label>
            <input
              id={id}
              type="url"
              inputMode="url"
              value={value}
              maxLength={SELLER_LIMITS.url}
              onChange={(e) => set(e.target.value)}
              placeholder={placeholder}
              className={inputClass}
            />
          </div>
        ))}
      </fieldset>

      <div>
        <label className={labelClass} htmlFor="seller-email">
          {mode === 'create' ? 'メールアドレス（ログインと連絡先）' : '連絡先メールアドレス'}
        </label>
        <input
          id="seller-email"
          type="email"
          value={contactEmail}
          onChange={(e) => setContactEmail(e.target.value)}
          placeholder="you@example.com"
          className={inputClass}
        />
        <p className="mt-1 text-[12px] text-ink-faint">
          {mode === 'create'
            ? '追加してもメールは送られません。本人がログインしない場合は、運営が受け取れるアドレスを入力してください。'
            : 'サイトには公開されません。'}
        </p>
      </div>

      {error && <p className="m-0 text-[13px] font-medium text-danger">{error}</p>}
      {mode === 'edit' && savedId && (
        <p role="status" className="m-0 text-[13px] font-medium text-ink">保存しました。</p>
      )}

      <button
        type="submit"
        disabled={saving}
        className="h-[52px] w-full rounded-btn bg-primary text-[16px] font-bold text-ink transition-colors hover:bg-primary-active disabled:opacity-60"
      >
        {saving ? '保存中…' : mode === 'create' ? '事業者を追加する' : '保存する'}
      </button>
      <div className="flex flex-wrap items-center justify-center gap-4 text-[14px]">
        <a href={backHref} className="font-semibold text-ink underline">戻る</a>
        {showProxyLink && initial && (
          <a href={`/sell?seller=${initial.id}`} className="font-semibold text-ink underline">
            この事業者で出品する
          </a>
        )}
      </div>
    </form>
  );
}
