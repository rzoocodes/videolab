import React, {useMemo} from 'react';
import {AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {geoContains, geoNaturalEarth1, geoPath} from 'd3-geo';
import {feature} from 'topojson-client';
import world from 'world-atlas/countries-50m.json';
import {sans, serif} from '../fonts';

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const countries = (feature(world as any, (world as any).objects.countries) as any).features as any[];

/**
 * Documentary map: starts on a wide view, flies in to the place, highlights the country that contains
 * it, drops a pulsing pin and writes the place name.
 */
export const MapScene: React.FC<{place: string; lat: number; lon: number; zoom: number; lang: string; accent: string; duration: number}> = ({
  place,
  lat,
  lon,
  zoom,
  lang,
  accent,
  duration,
}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  const u = Math.min(width, height) / 100;

  const target = useMemo(() => countries.find((c) => geoContains(c, [lon, lat])), [lat, lon]);

  const fly = interpolate(frame, [0, Math.min(70, duration * 0.55)], [0, 1], {
    extrapolateRight: 'clamp',
    easing: Easing.inOut(Easing.cubic),
  });
  const z0 = 1;
  const z1 = Math.max(1.5, Math.min(zoom || 4, 40));
  const k = z0 * Math.pow(z1 / z0, fly); // exponential zoom feels like a camera move
  const startLon = lon - 25;
  const startLat = Math.max(-50, Math.min(50, lat - 10));
  const cLon = startLon + (lon - startLon) * fly;
  const cLat = startLat + (lat - startLat) * fly;
  const drift = interpolate(frame, [0, duration], [0, 0.06], {extrapolateRight: 'clamp'});

  const base = Math.max(width, height) / 6.2;
  const projection = geoNaturalEarth1()
    .rotate([-cLon, 0])
    .center([0, cLat])
    .scale(base * k * (1 + drift))
    .translate([width / 2, height / 2]);
  const path = geoPath(projection);
  const pin = projection([lon, lat]) ?? [width / 2, height / 2];

  const hl = interpolate(frame, [Math.min(55, duration * 0.45), Math.min(80, duration * 0.65)], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const pinIn = spring({frame: frame - Math.min(65, duration * 0.5), fps, config: {damping: 12}});
  const pulse = (frame % 45) / 45;
  const labelIn = spring({frame: frame - Math.min(75, duration * 0.58), fps, config: {damping: 200}});

  return (
    <AbsoluteFill style={{background: 'radial-gradient(ellipse at center, #13202e 0%, #090d13 80%)'}}>
      <svg width={width} height={height}>
        <defs>
          <filter id="glow" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="6" result="b" />
            <feMerge>
              <feMergeNode in="b" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>
        {countries.map((c, i) => (
          <path
            key={i}
            d={path(c) ?? ''}
            fill={c === target ? `rgba(214,170,90,${0.25 + 0.55 * hl})` : '#2a323d'}
            stroke={c === target ? accent : '#4a5563'}
            strokeWidth={c === target ? 1.5 + hl : 0.6}
            filter={c === target && hl > 0 ? 'url(#glow)' : undefined}
          />
        ))}
        <g transform={`translate(${pin[0]}, ${pin[1]})`} opacity={pinIn}>
          <circle r={(1.2 + 3.5 * pulse) * u} fill="none" stroke={accent} strokeWidth={2} opacity={1 - pulse} />
          <circle r={0.9 * u * pinIn} fill={accent} stroke="#fff" strokeWidth={2} />
        </g>
      </svg>
      <div
        style={{
          position: 'absolute',
          left: pin[0] + 2.2 * u,
          top: pin[1] - 3.2 * u,
          opacity: labelIn,
          transform: `translateX(${(1 - labelIn) * -20}px)`,
          fontFamily: serif(lang),
          fontWeight: 800,
          fontSize: 4.2 * u,
          color: '#f4efe6',
          textShadow: '0 0 4px #000, 0 0 12px #000, 0 2px 18px rgba(0,0,0,0.9)',
          whiteSpace: 'nowrap',
        }}
      >
        {place}
        <div style={{fontFamily: sans(lang), fontWeight: 600, fontSize: 1.8 * u, color: '#f1e6cf', letterSpacing: '0.2em', marginTop: 0.4 * u}}>
          {Math.abs(lat).toFixed(2)}°{lat >= 0 ? 'N' : 'S'} {Math.abs(lon).toFixed(2)}°{lon >= 0 ? 'E' : 'W'}
        </div>
      </div>
    </AbsoluteFill>
  );
};
