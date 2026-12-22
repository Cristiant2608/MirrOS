import {useEffect, useRef, useState} from 'react';
import {startVideo} from '../video.js';
import {followOrientation} from '../orientation.js';
import {native} from '../bridge.js';
export function usePhoneVideo(canvas, connected, floating, quality = 'balanced', forceSoftware = false, state = {}) {
  const wireless = state.device?.connection === 'Wi-Fi';
  const minimized = useRef(false);
  const savePower = !!state.minimized && !state.recordingActive;
  const [videoMode, setVideoMode] = useState(null);
  const [videoMetrics, setVideoMetrics] = useState(null);
  const [dimensions, setDimensions] = useState({width: 1264, height: 2752}), [live, setLive] = useState(false), [videoStatus, setVideoStatus] = useState('Connecting…'), [rotation, setRotation] = useState(0);
  const video = useRef(null), frames = useRef(0), lastFrameAt = useRef(0), lastMetricsAt = useRef(-Infinity);
  useEffect(() => {
    minimized.current = savePower;
    if (!savePower) video.current?.flushPending();
  }, [savePower]);
  useEffect(() => {
    if (!connected || !canvas.current) { setLive(false); setVideoMetrics(null); lastMetricsAt.current = -Infinity; return; }
    setLive(false); frames.current = 0; lastFrameAt.current = 0; lastMetricsAt.current = -Infinity;
    setVideoMode(null);
    setVideoMetrics(null);
    let seenFrame = false;
    const stop = startVideo(canvas.current, {onFrame: value => { frames.current = value; lastFrameAt.current = performance.now(); if (!seenFrame) { seenFrame = true; setLive(true); } }, onStatus: setVideoStatus,
      onDimensions: value => { setDimensions(value); native('dimensions', value); }, onRotation: setRotation, onMode: setVideoMode,
      onMetrics: metrics => {
        const now = performance.now();
        if (now - lastMetricsAt.current < 1000) return;
        lastMetricsAt.current = now;
        setVideoMetrics(metrics);
      },
      quality, forceSoftware, wireless, isMinimized: () => minimized.current});
    video.current = stop;
    const unfollow = followOrientation(value => stop.setOrientation(value));
    const interval = setInterval(() => { if (lastFrameAt.current && performance.now() - lastFrameAt.current > 4000) { setVideoStatus('Screen in standby · Control active'); } }, 1000);
    return () => { unfollow(); stop(); video.current = null; clearInterval(interval); setVideoMetrics(null); lastMetricsAt.current = -Infinity; };
  }, [connected, floating, quality, forceSoftware, wireless]);
  return {dimensions, frames, live, videoStatus, rotation, video, videoMode, videoMetrics};
}
