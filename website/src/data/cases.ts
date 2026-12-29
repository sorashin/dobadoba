// 活用事例（トップの Hero のスライドショー右側と、事例一覧に出る記事）。
//
// ⚠️ 文章は、写真とフォルダ名から書き起こした仮の文です。
//    樹種・時期・関わった人などの事実は入れていません。公開前に取材内容へ差し替えてください。
// ⚠️ visit（見に行ける場所・地図のピン・終了の別）も仮です。
//    ピンの位置は住所を確かめたものではなく、おおよその場所に置いています（approx: true）。
//    公開前に、実際の場所と Google マップの URL に差し替えてください。

export interface CaseImage {
  src: string;
  /** 画像の実寸（縦横比を先に確保してレイアウトのずれを防ぐ） */
  w: number;
  h: number;
  alt: string;
}

export type CaseCategory = 'shop' | 'event' | 'work';

export interface CaseStudy {
  id: string;
  title: string;
  /** 分類の表示名（例: 店舗 / 展示 / 家具） */
  kind: string;
  /** 絵と色を決める種類（お店／展示・イベント／つくったもの） */
  category: CaseCategory;
  /** 一行の要約（見出しの下・一覧に出す） */
  lead: string;
  /** 本文（段落ごと） */
  body: string[];
  /** 1枚目が丸太の木口と記事のメイン写真になる */
  images: CaseImage[];
  /** メイン写真の見せたい位置（CSS の object-position） */
  focus?: string;
  /** 見に行ける場所。無ければ「調整中」として出す。 */
  visit?: CaseVisit;
}

export interface CaseVisit {
  /** 終了した展示・催し（「終了しました」と出す） */
  ended?: boolean;
  /** 場所の名前（例: 店名・会場名） */
  label?: string;
  /** Google マップの URL */
  url?: string;
  /** 地図のピン。無ければ地図には載せない。 */
  pin?: { lat: number; lng: number; approx?: boolean };
}

/** Google マップで場所を検索する URL（正確な URL が分かるまでの仮） */
const gmap = (query: string) => `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`;

const img = (slug: string, n: number, w: number, h: number, alt: string): CaseImage => ({
  src: `/images/cases/${slug}/${n}.webp`,
  w,
  h,
  alt,
});

export const caseStudies: CaseStudy[] = [
  {
    id: 'pac',
    visit: {
      label: '韓国居酒屋 pac',
      url: gmap('韓国居酒屋 pac 伊那市'),
      pin: { lat: 35.8386, lng: 137.9566, approx: true },
    },
    title: '韓国居酒屋 pac',
    kind: '店舗',
    category: 'shop',
    lead: '耳を残した一枚板のカウンター。',
    body: [
      'カウンターには、耳（樹皮側のかたち）を残した一枚板を使いました。まっすぐに落とさなかった縁が、席ごとに少しずつ違う手ざわりをつくっています。',
      '入口の格子の建具とあわせて、店に入った人が最初に目にし、最初に手をふれる場所を木でつくりました。',
    ],
    focus: '42% 50%',
    images: [
      img('pac', 1, 1800, 1200, '耳を残した一枚板のカウンターと椅子'),
      img('pac', 2, 1200, 1800, '奥へ伸びる一枚板のカウンター'),
      img('pac', 3, 1800, 1200, '壁の看板を手で仕上げているところ'),
      img('pac', 4, 1800, 1200, '格子の建具ごしに見える店内'),
      img('pac', 5, 1800, 1200, '夕暮れの店の入口'),
      img('pac', 6, 1800, 1200, 'カウンターの小口と腰壁'),
    ],
  },
  {
    id: 'akamatsu-tokyo',
    visit: { ended: true, label: '東京での展示' },
    title: '赤松之森 東京',
    kind: '展示・インスタレーション',
    category: 'event',
    lead: '街のなかに、アカマツの森を立てる。',
    body: [
      'アカマツの丸太を室内に立て、苔の起伏のあいだを歩ける森をつくった展示です。見上げると枝葉があり、足もとには土と苔の匂いがあります。',
      '搬入した丸太は、一本ずつ太さも曲がりも違います。その違いをそのまま、木立の並びに生かしました。',
    ],
    images: [
      img('akamatsu-tokyo', 1, 1800, 1200, '室内に立てたアカマツの木立と苔の起伏'),
      img('akamatsu-tokyo', 2, 1800, 1200, '上から見たアカマツの木立'),
      img('akamatsu-tokyo', 3, 1800, 1200, '苔のあいだを歩く来場者'),
      img('akamatsu-tokyo', 4, 1800, 1200, '「赤松之森」と刻んだ板の看板'),
      img('akamatsu-tokyo', 5, 1800, 1200, '搬入したアカマツの丸太と制作の様子'),
      img('akamatsu-tokyo', 6, 1800, 1200, '積まれたアカマツの丸太の木口'),
      img('akamatsu-tokyo', 7, 1800, 1200, '樹皮をむいたアカマツの幹'),
    ],
  },
  {
    id: 'akamatsu-kusanone',
    visit: { ended: true, label: '草の音（伊那市）', pin: { lat: 35.8352, lng: 137.9521, approx: true } },
    title: '赤松之森 伊那・草の音',
    kind: '展示',
    category: 'event',
    lead: '木口に手をあてて、年輪を確かめる。',
    body: [
      '梁の見える空間に、アカマツでつくった家具や道具、大きな輪切りを並べた展示です。',
      '訪れた人は輪切りの前でしゃがみ、木口に手をあてて、年輪を指でたどっていきました。',
    ],
    focus: '40% 55%',
    images: [
      img('akamatsu-kusanone', 1, 1479, 1109, '大きな輪切りの木口に手をあてる来場者'),
      img('akamatsu-kusanone', 2, 1013, 1800, '梁の見える展示空間'),
      img('akamatsu-kusanone', 3, 1479, 1109, 'アカマツの家具と道具の展示'),
      img('akamatsu-kusanone', 4, 1109, 1479, '展示空間に立つアカマツ'),
      img('akamatsu-kusanone', 5, 1109, 1479, '輪切りの前でしゃがむ来場者'),
    ],
  },
  {
    id: 'akamatsu-marche',
    visit: { ended: true, label: '市民の森（伊那市）', pin: { lat: 35.8478, lng: 137.9052, approx: true } },
    title: '赤松之森 市民の森マルシェ',
    kind: 'イベント',
    category: 'event',
    lead: '雪の森を、そのまま会場に。',
    body: [
      '雪の残る森のなかで開いたマルシェです。丸太を脚にした什器、薪割り、焚き火。建物を借りずに、森そのものを会場にしました。',
      '木立のあいだには写真のパネルを立て、歩きながら森と木の話にふれられるようにしています。',
    ],
    images: [
      img('akamatsu-marche', 1, 1109, 1479, '雪の上の切り株に打ち込まれた斧'),
      img('akamatsu-marche', 2, 1479, 1109, '丸太を脚にした什器と森のマルシェ'),
      img('akamatsu-marche', 3, 1109, 1479, '雪の上の焚き火'),
      img('akamatsu-marche', 4, 1109, 1479, '雪の上に落ちたアカマツの葉'),
      img('akamatsu-marche', 5, 1479, 1109, '森のなかで火を囲む人たち'),
      img('akamatsu-marche', 6, 1479, 1109, '木立のあいだから差す日の光'),
      img('akamatsu-marche', 7, 1109, 1479, '雪の上に積まれた枝'),
    ],
  },
  {
    id: 'dogcage',
    title: '犬のケージ',
    kind: '家具',
    category: 'work',
    lead: '風と気配が抜ける、犬の居場所。',
    body: [
      '細い材を水平に重ねてつくったケージです。すき間から風と視線が抜けるので、犬も人も、互いの気配を感じていられます。',
    ],
    images: [
      img('dogcage', 1, 1800, 1800, '木のケージから出てくる犬'),
      img('dogcage', 2, 1800, 1800, '縁側に置いた木のケージ'),
      img('dogcage', 3, 1800, 1800, 'ケージのそばで人の膝に前足をかける犬'),
      img('dogcage', 4, 1800, 1800, '水平に重ねた材の角の納まり'),
    ],
  },
  {
    id: 'bonfire',
    title: '焚き火のモニュメント',
    kind: '彫刻',
    category: 'work',
    lead: '一本の丸太から、炎を彫り出す。',
    body: [
      '樹皮のついた丸太から、炎のかたちを彫り出しました。削るたびに、丸太が少しずつ火に変わっていきます。',
    ],
    images: [
      img('bonfire', 1, 1800, 1200, '丸太から彫り出した炎のモニュメント'),
      img('bonfire', 2, 1800, 1200, '彫る前の樹皮のついた丸太'),
      img('bonfire', 3, 1800, 1200, '荒く削りはじめた丸太と木くず'),
      img('bonfire', 4, 1800, 1200, '炎のかたちが見えてきた途中の姿'),
      img('bonfire', 5, 1800, 1200, '上から見た炎のモニュメント'),
    ],
  },
  {
    id: 'planter',
    title: '丸太のプランターカバー',
    kind: 'プロダクト',
    category: 'work',
    lead: '割った丸太を、束ねて包む。',
    body: ['割った丸太を束ねたカバーです。鉢を包むほか、台にも、背をあずける場所にもなります。'],
    images: [
      img('planter', 1, 1800, 1800, '丸太の台にのせた青いポット'),
      img('planter', 2, 1800, 1793, '割った丸太を束ねたカバーにもたれて座る人'),
    ],
  },
];

/** Hero の左のパネルに出す、木が暮らしに入る前の写真。 */
export interface HeroBefore {
  src: string;
  alt: string;
  /** 見せたい位置（CSS の object-position） */
  focus?: string;
}

const before = (slug: string, n: number, alt: string, focus?: string): HeroBefore => ({
  src: `/images/cases/${slug}/${n}.webp`,
  alt,
  focus,
});

/**
 * Hero のスライドショーで、caseStudies と同じ並びで組になる「前」の写真。
 * いまある事例の写真から、森・林・丸太のものを選んでいる（その事例の木の出どころとは限らない）。
 */
export const heroBefores: HeroBefore[] = [
  before('akamatsu-marche', 6, '木立のあいだから差す日の光'),
  before('akamatsu-marche', 5, '森のなかで火を囲む人たち'),
  before('akamatsu-tokyo', 7, '樹皮をむいたアカマツの幹'),
  before('akamatsu-marche', 4, '雪の上に落ちたアカマツの葉'),
  before('akamatsu-tokyo', 6, '積まれたアカマツの丸太の木口'),
  before('akamatsu-marche', 7, '雪の上に積まれた枝'),
  before('akamatsu-marche', 2, '丸太を脚にした什器と森のマルシェ'),
];
