import {memo, useEffect, useState} from 'react';
import {controlStats} from '../transport.js';
// Only the counter renders once per second; the surrounding controls stay untouched.
export const FrameRate = memo(function FrameRate({frames}) {
  const [fps, setFps] = useState(0);
  const [control, setControl] = useState(null);
  useEffect(() => {
    let previous = frames.current, time = performance.now();
    let acknowledgements = controlStats().acknowledged;
    setControl(null);
    const timer = setInterval(() => {
      const current = frames.current;
      const now = performance.now();
      setFps(Math.max(0, Math.round(1000 * (current - previous) / Math.max(now - time, 1))));
      previous = current;
      time = now;
      const stats = controlStats();
      if (stats.acknowledged === acknowledgements) return;
      acknowledgements = stats.acknowledged;
      setControl(stats.lastRoundTripMs != null ? `${stats.mode === 'websocket' ? 'WS' : 'HTTP'} ${Math.max(1, Math.round(stats.lastRoundTripMs))} ms` : null);
    }, 1000);
    return () => clearInterval(timer);
  }, [frames]);
  return <>{fps} fps{control ? ` · ${control}` : ''}</>;
});
