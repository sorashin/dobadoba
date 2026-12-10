import { useEffect, useState } from 'react';

/**
 * Hero 左上の、伊那市のいまの天気・気温・湿度。
 * Open-Meteo（鍵不要）から、伊那市役所あたりの現在値を読む。送るのは緯度経度だけ。
 * 取れなかったときは何も出さない。
 */
const INA = { lat: 35.8275, lon: 137.954 };
const ENDPOINT =
  `https://api.open-meteo.com/v1/forecast?latitude=${INA.lat}&longitude=${INA.lon}` +
  '&current=temperature_2m,relative_humidity_2m,weather_code,is_day&timezone=Asia%2FTokyo';
/** 開いたままのページでも古くならないよう、ときどき読みなおす */
const REFRESH_MS = 15 * 60 * 1000;

type Sky = 'sun' | 'moon' | 'cloud' | 'fog' | 'rain' | 'snow' | 'thunder';

interface Now {
  sky: Sky;
  temp: number;
  humidity: number;
}

const SKY_LABEL: Record<Sky, string> = {
  sun: 'SUN',
  moon: 'CLEAR',
  cloud: 'CLOUD',
  fog: 'FOG',
  rain: 'RAIN',
  snow: 'SNOW',
  thunder: 'THUNDER',
};
const SKY_JA: Record<Sky, string> = {
  sun: '晴れ',
  moon: '晴れ（夜）',
  cloud: 'くもり',
  fog: '霧',
  rain: '雨',
  snow: '雪',
  thunder: '雷雨',
};

/** WMO の天気コードを、出し分ける空の種類へまとめる */
function skyOf(code: number, isDay: boolean): Sky {
  if (code <= 1) return isDay ? 'sun' : 'moon';
  if (code <= 3) return 'cloud';
  if (code === 45 || code === 48) return 'fog';
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return 'snow';
  if (code >= 95) return 'thunder';
  return 'rain';
}

const CLOUD = 'M9.5 23.5h13a5.5 5.5 0 0 0 .7-10.95A7.5 7.5 0 0 0 8.6 14.1 4.75 4.75 0 0 0 9.5 23.5Z';

function SkyIcon({ sky }: { sky: Sky }) {
  const common = {
    width: 32,
    height: 32,
    viewBox: '0 0 32 32',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 3,
    strokeLinecap: 'butt' as const,
    strokeLinejoin: 'round' as const,
    'aria-hidden': true,
  };
  if (sky === 'sun') {
    // Figma の太陽（円＋8本の光）と同じ寸法
    return (
      <svg {...common}>
        <circle cx="16" cy="16" r="8.73" />
        <path d="M16 0v4.36M16 27.64V32M0 16h4.36M27.64 16H32M4.69 4.7l3.09 3.09M24.24 24.23l3.09 3.09M4.69 27.31l3.09-3.08M24.24 7.76l3.09-3.08" />
      </svg>
    );
  }
  if (sky === 'moon') {
    return (
      <svg {...common}>
        <path d="M26.5 19.2A11.5 11.5 0 0 1 12.8 5.5a11.5 11.5 0 1 0 13.7 13.7Z" />
      </svg>
    );
  }
  if (sky === 'cloud') {
    return (
      <svg {...common}>
        <path d={CLOUD} transform="translate(0 1.5)" />
      </svg>
    );
  }
  if (sky === 'fog') {
    return (
      <svg {...common}>
        <path d="M4 9h24M4 16h24M4 23h24" />
      </svg>
    );
  }
  return (
    <svg {...common}>
      <path d={CLOUD} transform="translate(0 -4)" />
      {sky === 'rain' && <path d="M11 24.5l-1.6 5M17 24.5l-1.6 5M23 24.5l-1.6 5" />}
      {sky === 'snow' && <path d="M9.5 27h3M15 27h3M20.5 27h3" />}
      {sky === 'thunder' && <path d="M17.5 22.5l-3.5 4.5h4.5L15.5 31.5" strokeWidth="2.4" />}
    </svg>
  );
}

export function HeroWeather() {
  const [now, setNow] = useState<Now | null>(null);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const res = await fetch(ENDPOINT);
        if (!res.ok) return;
        const c = (await res.json())?.current;
        if (!alive || typeof c?.temperature_2m !== 'number' || typeof c?.relative_humidity_2m !== 'number') return;
        setNow({
          sky: skyOf(Number(c.weather_code ?? 0), c.is_day !== 0),
          temp: Math.round(c.temperature_2m),
          humidity: Math.round(c.relative_humidity_2m),
        });
      } catch {
        // 取れないときは出さない
      }
    };
    void load();
    const timer = window.setInterval(() => {
      if (!document.hidden) void load();
    }, REFRESH_MS);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, []);

  return (
    <div
      className="hero-weather"
      role="img"
      aria-label={
        now ? `伊那市のいまの天気: ${SKY_JA[now.sky]}、気温 ${now.temp} 度、湿度 ${now.humidity} パーセント` : undefined
      }
      aria-hidden={now ? undefined : true}
      data-ready={now ? '' : undefined}
    >
      {now && (
        <>
          <div className="hero-weather-sky">
            <SkyIcon sky={now.sky} />
            <span>{SKY_LABEL[now.sky]}</span>
          </div>
          <div className="hero-weather-nums">
            <img src="/images/hero/thermometer.svg" alt="" width="24" height="24" />
            <span>{now.temp}°</span>
            <img src="/images/hero/droplets.svg" alt="" width="24" height="24" />
            <span>
              {now.humidity}
              <small>%</small>
            </span>
          </div>
        </>
      )}
    </div>
  );
}
