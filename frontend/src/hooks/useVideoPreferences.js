import {useEffect, useState} from 'react';

function readInitialQuality() {
  const q = typeof window !== 'undefined' ? new URLSearchParams(window.location.search).get('quality') : null;
  const pick = q || localStorage.getItem('videoQuality');
  return ['economy', 'balanced', 'detail'].includes(pick) ? pick : 'balanced';
}
function readInitialSoftware() {
  const p = typeof window !== 'undefined' ? new URLSearchParams(window.location.search) : null;
  return p?.has('software') ? ['1', 'true'].includes(p.get('software')) : localStorage.getItem('forceSoftware') === 'true';
}

export function useVideoPreferences() {
  const [videoQuality, setVideoQuality] = useState(readInitialQuality), [forceSoftware, setForceSoftware] = useState(readInitialSoftware);
  useEffect(() => { localStorage.setItem('videoQuality', videoQuality); }, [videoQuality]);
  useEffect(() => { localStorage.setItem('forceSoftware', String(forceSoftware)); }, [forceSoftware]);
  return {videoQuality, setVideoQuality, forceSoftware, setForceSoftware};
}
