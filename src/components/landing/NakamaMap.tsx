import { useEffect, useRef, useState } from 'react';
import type { StyleSpecification } from 'maplibre-gl';

import { NAKAMA_COLOR, NAKAMA_ICON, NAKAMA_LABEL, type NakamaKind } from '@/lib/nakamaKinds';

/**
 * 「仲間たち」の地図。材木屋と事例を、種類ごとに違うピンで載せる。
 *
 * - 地図の色はページの紙の色に合わせた独自のスタイル（OpenFreeMap のベクタータイル）。
 * - 下に並ぶサムネイル（`data-pin="<id>"`）と連動する。
 *   サムネイルに触れるとピンが持ち上がり、ピンを押すとそのサムネイルへ移動する。
 */
export interface NakamaPin {
  id: string;
  kind: NakamaKind;
  name: string;
  /** 補足（所在地や「終了しました」など） */
  note?: string;
  lat: number;
  lng: number;
}

interface Props {
  pins: NakamaPin[];
}

const PAPER = '#efeae0';
const FONT = ['Noto Sans Regular'];

const line = (
  id: string,
  layer: string,
  filter: unknown,
  color: string,
  widths: [number, number, number, number],
  extra: Record<string, unknown> = {},
) => ({
  id,
  type: 'line',
  source: 'omt',
  'source-layer': layer,
  filter,
  layout: { 'line-cap': 'round', 'line-join': 'round' },
  paint: {
    'line-color': color,
    'line-width': ['interpolate', ['exponential', 1.5], ['zoom'], widths[0], widths[1], widths[2], widths[3]],
    ...extra,
  },
});

/** 紙の色になじむ、線と淡い面だけの地図 */
const STYLE = {
  version: 8,
  glyphs: 'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
  sources: {
    omt: {
      type: 'vector',
      url: 'https://tiles.openfreemap.org/planet',
      attribution:
        '<a href="https://openfreemap.org" target="_blank" rel="noopener">OpenFreeMap</a> © <a href="https://www.openmaptiles.org/" target="_blank" rel="noopener">OpenMapTiles</a> Data from <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>',
    },
  },
  layers: [
    { id: 'paper', type: 'background', paint: { 'background-color': PAPER } },
    {
      id: 'wood',
      type: 'fill',
      source: 'omt',
      'source-layer': 'landcover',
      filter: ['in', ['get', 'class'], ['literal', ['wood', 'forest']]],
      paint: { 'fill-color': '#dfe0c8', 'fill-opacity': ['interpolate', ['linear'], ['zoom'], 6, 0.55, 12, 0.85] },
    },
    {
      id: 'grass',
      type: 'fill',
      source: 'omt',
      'source-layer': 'landcover',
      filter: ['in', ['get', 'class'], ['literal', ['grass', 'farmland']]],
      paint: { 'fill-color': '#e8e4cf', 'fill-opacity': 0.6 },
    },
    {
      id: 'town',
      type: 'fill',
      source: 'omt',
      'source-layer': 'landuse',
      filter: ['in', ['get', 'class'], ['literal', ['residential', 'commercial', 'industrial']]],
      paint: { 'fill-color': '#e6dfd0', 'fill-opacity': 0.9 },
    },
    {
      id: 'water',
      type: 'fill',
      source: 'omt',
      'source-layer': 'water',
      paint: { 'fill-color': '#c9d3cc' },
    },
    line('river', 'waterway', ['in', ['get', 'class'], ['literal', ['river', 'canal']]], '#b9c7c0', [8, 0.8, 14, 4]),
    line('stream', 'waterway', ['==', ['get', 'class'], 'stream'], '#c3cec7', [11, 0.4, 15, 1.6], { 'line-opacity': 0.8 }),
    {
      id: 'building',
      type: 'fill',
      source: 'omt',
      'source-layer': 'building',
      minzoom: 13,
      paint: { 'fill-color': '#dcd4c2', 'fill-opacity': ['interpolate', ['linear'], ['zoom'], 13, 0, 15, 0.9] },
    },
    line('rail', 'transportation', ['==', ['get', 'class'], 'rail'], '#8f887a', [8, 0.5, 15, 1.6], {
      'line-dasharray': [5, 3],
    }),
    line(
      'road-minor',
      'transportation',
      ['in', ['get', 'class'], ['literal', ['minor', 'service', 'tertiary']]],
      '#f8f4ea',
      [11, 0.4, 16, 6],
    ),
    line(
      'road-main',
      'transportation',
      ['in', ['get', 'class'], ['literal', ['primary', 'secondary']]],
      '#fbf8f0',
      [7, 0.5, 16, 10],
    ),
    line('road-trunk-case', 'transportation', ['in', ['get', 'class'], ['literal', ['motorway', 'trunk']]], '#cdbf9f', [
      6, 1.2, 16, 15,
    ]),
    line('road-trunk', 'transportation', ['in', ['get', 'class'], ['literal', ['motorway', 'trunk']]], '#fdfaf3', [
      6, 0.6, 16, 12,
    ]),
    line('boundary', 'boundary', ['all', ['<=', ['get', 'admin_level'], 4], ['!=', ['get', 'maritime'], 1]], '#b3a88f', [
      4, 0.6, 12, 1.6,
    ], { 'line-dasharray': [3, 3] }),
    {
      id: 'peak',
      type: 'symbol',
      source: 'omt',
      'source-layer': 'mountain_peak',
      minzoom: 9,
      layout: {
        'text-field': ['coalesce', ['get', 'name:ja'], ['get', 'name']],
        'text-font': FONT,
        'text-size': 10.5,
        'text-letter-spacing': 0.08,
      },
      paint: { 'text-color': '#7c8462', 'text-halo-color': PAPER, 'text-halo-width': 1.4 },
    },
    {
      id: 'river-name',
      type: 'symbol',
      source: 'omt',
      'source-layer': 'waterway',
      minzoom: 10,
      filter: ['==', ['get', 'class'], 'river'],
      layout: {
        'symbol-placement': 'line',
        'text-field': ['coalesce', ['get', 'name:ja'], ['get', 'name']],
        'text-font': FONT,
        'text-size': 11,
        'text-letter-spacing': 0.2,
      },
      paint: { 'text-color': '#7f928b', 'text-halo-color': PAPER, 'text-halo-width': 1.2 },
    },
    {
      id: 'village',
      type: 'symbol',
      source: 'omt',
      'source-layer': 'place',
      minzoom: 10.5,
      filter: ['in', ['get', 'class'], ['literal', ['village', 'suburb', 'hamlet', 'neighbourhood']]],
      layout: {
        'text-field': ['coalesce', ['get', 'name:ja'], ['get', 'name']],
        'text-font': FONT,
        'text-size': 11,
        'text-letter-spacing': 0.06,
      },
      paint: { 'text-color': '#857f71', 'text-halo-color': PAPER, 'text-halo-width': 1.4 },
    },
    {
      id: 'city',
      type: 'symbol',
      source: 'omt',
      'source-layer': 'place',
      filter: ['in', ['get', 'class'], ['literal', ['city', 'town']]],
      layout: {
        'text-field': ['coalesce', ['get', 'name:ja'], ['get', 'name']],
        'text-font': FONT,
        'text-size': ['interpolate', ['linear'], ['zoom'], 7, 11, 12, 15],
        'text-letter-spacing': 0.12,
      },
      paint: { 'text-color': '#4b473e', 'text-halo-color': PAPER, 'text-halo-width': 1.6 },
    },
  ],
} as unknown as StyleSpecification;

const LEGEND: NakamaKind[] = ['seller', 'shop', 'event', 'work'];

export function NakamaMap({ pins }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let map: import('maplibre-gl').Map | null = null;
    const cleanups: (() => void)[] = [];

    async function init() {
      const maplibregl = (await import('maplibre-gl')).default;
      await import('maplibre-gl/dist/maplibre-gl.css');
      if (cancelled || !containerRef.current) return;

      const bounds = new maplibregl.LngLatBounds();
      pins.forEach((p) => bounds.extend([p.lng, p.lat]));

      map = new maplibregl.Map({
        container: containerRef.current,
        style: STYLE,
        bounds: pins.length ? bounds : undefined,
        center: pins.length ? undefined : [137.954, 35.8275],
        zoom: pins.length ? undefined : 10,
        fitBoundsOptions: { padding: { top: 120, bottom: 80, left: 80, right: 80 }, maxZoom: 12.5 },
        attributionControl: { compact: true },
        // ページをスクロールしている途中で地図に引っかからないようにする（Ctrl/⌘＋スクロール、2本指で動かす）
        cooperativeGestures: true,
        dragRotate: false,
        pitchWithRotate: false,
        maxZoom: 16,
        minZoom: 6,
      });
      map.touchZoomRotate.disableRotation();
      map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'bottom-right');
      map.on('error', (e) => {
        // タイルが取れないときは、地図のかわりに案内を出す
        if (import.meta.env.DEV) console.warn('[NakamaMap]', e.error?.message ?? e);
        if (!map?.isStyleLoaded()) setFailed(true);
      });

      const els = new Map<string, HTMLElement>();
      for (const p of pins) {
        const el = document.createElement('button');
        el.type = 'button';
        el.className = 'nakama-pin';
        el.dataset.kind = p.kind;
        el.setAttribute('aria-label', `${NAKAMA_LABEL[p.kind]}: ${p.name}${p.note ? `（${p.note}）` : ''}`);
        el.innerHTML = `<span class="nakama-pin-dot" style="background:${NAKAMA_COLOR[p.kind]}">${NAKAMA_ICON[p.kind]}</span><span class="nakama-pin-name"></span>`;
        (el.querySelector('.nakama-pin-name') as HTMLElement).textContent = p.name;
        el.addEventListener('click', () => {
          const card = document.querySelector<HTMLElement>(`[data-pin="${CSS.escape(p.id)}"]`);
          if (!card) return;
          card.scrollIntoView({ behavior: 'smooth', block: 'center' });
          card.classList.remove('is-pinged');
          // 同じカードを続けて押しても、もう一度光らせる
          void card.offsetWidth;
          card.classList.add('is-pinged');
        });
        new maplibregl.Marker({ element: el, anchor: 'bottom', offset: [0, 4] }).setLngLat([p.lng, p.lat]).addTo(map);
        els.set(p.id, el);
      }

      // サムネイルに触れているあいだ、そのピンを持ち上げる
      const setActive = (id: string | null) => {
        els.forEach((el, key) => {
          el.classList.toggle('is-active', key === id);
          (el.parentElement ?? el).style.zIndex = key === id ? '5' : '';
        });
      };
      const cards = Array.from(document.querySelectorAll<HTMLElement>('[data-pin]'));
      for (const card of cards) {
        const id = card.dataset.pin ?? '';
        if (!els.has(id)) continue;
        const on = () => setActive(id);
        const off = () => setActive(null);
        card.addEventListener('pointerenter', on);
        card.addEventListener('pointerleave', off);
        card.addEventListener('focusin', on);
        card.addEventListener('focusout', off);
        cleanups.push(() => {
          card.removeEventListener('pointerenter', on);
          card.removeEventListener('pointerleave', off);
          card.removeEventListener('focusin', on);
          card.removeEventListener('focusout', off);
        });
      }
    }

    init().catch(() => setFailed(true));
    return () => {
      cancelled = true;
      cleanups.forEach((fn) => fn());
      map?.remove();
    };
    // ピンは SSR で確定。マウント時のみ初期化。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="nakama-map">
      <div ref={containerRef} className="nakama-map-canvas" role="region" aria-label="材木屋と事例の地図" />
      <ul className="nakama-map-legend" aria-label="ピンの種類">
        {LEGEND.filter((k) => pins.some((p) => p.kind === k)).map((k) => (
          <li key={k}>
            <span style={{ background: NAKAMA_COLOR[k] }} dangerouslySetInnerHTML={{ __html: NAKAMA_ICON[k] }} />
            {NAKAMA_LABEL[k]}
          </li>
        ))}
      </ul>
      {failed && <p className="nakama-map-fail">地図を読み込めませんでした。下の一覧からご覧ください。</p>}
    </div>
  );
}
