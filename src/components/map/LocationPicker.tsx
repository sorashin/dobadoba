import { useEffect, useRef, useState } from 'react';

interface Props {
  lat: number | null;
  lng: number | null;
  onChange: (lat: number, lng: number) => void;
}

const MAP_STYLE = 'https://tiles.openfreemap.org/styles/liberty';
const DEFAULT_CENTER: [number, number] = [137.95, 35.72];
const ACCENT = '#FF9F1C';

const round = (n: number) => Math.round(n * 1e6) / 1e6;
const formatCoords = (lat: number | null, lng: number | null) =>
  lat !== null && lng !== null ? `${lat}, ${lng}` : '';

/** 「35.827, 137.9536」形式の文字列を解釈する（地図アプリからの貼り付けを想定）。 */
function parseCoords(text: string): { lat: number; lng: number } | null {
  const m = /^\s*(-?\d+(?:\.\d+)?)\s*[,、\s]\s*(-?\d+(?:\.\d+)?)\s*$/.exec(text);
  if (!m) return null;
  const lat = Number(m[1]);
  const lng = Number(m[2]);
  return Math.abs(lat) <= 90 && Math.abs(lng) <= 180 ? { lat, lng } : null;
}

/** 地図のクリック・ピンのドラッグ・座標の貼り付けで位置を指定する入力欄。 */
export function LocationPicker({ lat, lng, onChange }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<import('maplibre-gl').Map | null>(null);
  const markerRef = useRef<import('maplibre-gl').Marker | null>(null);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  const [coordsText, setCoordsText] = useState(formatCoords(lat, lng));
  const [coordsError, setCoordsError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let map: import('maplibre-gl').Map | null = null;

    async function init() {
      const maplibregl = (await import('maplibre-gl')).default;
      await import('maplibre-gl/dist/maplibre-gl.css');
      if (cancelled || !containerRef.current) return;

      const hasPosition = lat !== null && lng !== null;
      map = new maplibregl.Map({
        container: containerRef.current,
        style: MAP_STYLE,
        center: hasPosition ? [lng, lat] : DEFAULT_CENTER,
        zoom: hasPosition ? 13 : 9,
        attributionControl: { compact: true },
      });
      mapRef.current = map;
      map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');

      const marker = new maplibregl.Marker({ draggable: true, color: ACCENT });
      markerRef.current = marker;
      if (hasPosition) marker.setLngLat([lng, lat]).addTo(map);

      const commit = (nextLat: number, nextLng: number) => {
        const a = round(nextLat);
        const b = round(nextLng);
        setCoordsText(formatCoords(a, b));
        setCoordsError(false);
        onChangeRef.current(a, b);
      };
      marker.on('dragend', () => {
        const p = marker.getLngLat();
        commit(p.lat, p.lng);
      });
      map.on('click', (e) => {
        if (map) marker.setLngLat(e.lngLat).addTo(map);
        commit(e.lngLat.lat, e.lngLat.lng);
      });
    }

    void init();
    return () => {
      cancelled = true;
      if (map) map.remove();
      mapRef.current = null;
      markerRef.current = null;
    };
    // 初期位置はマウント時のみ参照する（以降の移動は marker を直接動かす）。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function onCoordsInput(text: string) {
    setCoordsText(text);
    const parsed = parseCoords(text);
    setCoordsError(text.trim() !== '' && !parsed);
    if (!parsed) return;
    onChange(parsed.lat, parsed.lng);
    const map = mapRef.current;
    if (map && markerRef.current) {
      markerRef.current.setLngLat([parsed.lng, parsed.lat]).addTo(map);
      map.easeTo({ center: [parsed.lng, parsed.lat], zoom: Math.max(map.getZoom(), 13) });
    }
  }

  return (
    <div>
      <div
        ref={containerRef}
        className="h-[260px] w-full overflow-hidden rounded-card border border-hairline"
      />
      <label className="mt-2 block text-[12px] font-medium text-ink-sub" htmlFor="location-coords">
        地図をクリックして位置を指定（ピンはドラッグで調整できます）。緯度,経度の貼り付けもできます。
      </label>
      <input
        id="location-coords"
        type="text"
        inputMode="decimal"
        autoComplete="off"
        value={coordsText}
        onChange={(e) => onCoordsInput(e.target.value)}
        placeholder="35.827, 137.9536"
        aria-invalid={coordsError}
        className="mt-1.5 h-10 w-full rounded-btn border border-border-strong bg-surface px-3 text-[14px] text-ink outline-none focus:border-ink"
      />
      {coordsError && (
        <p className="mt-1 text-[12px] text-danger">「緯度, 経度」の形式で入力してください。</p>
      )}
    </div>
  );
}
