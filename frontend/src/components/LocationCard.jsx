import React, {useEffect, useState} from 'react';
import {MapPin, RotateCcw} from 'lucide-react';
import {STRINGS} from '../i18n.js';

const PRESETS = [
  {id: 'sf', label: 'San Francisco', lat: 37.7749, lon: -122.4194},
  {id: 'tokyo', label: 'Tokyo', lat: 35.6762, lon: 139.6503},
  {id: 'london', label: 'London', lat: 51.5074, lon: -0.1278},
];

export function LocationCard({connected, t = STRINGS.en}) {
  const s = t.inspector || STRINGS.en.inspector;
  const [latInput, setLatInput] = useState('37.7749');
  const [lonInput, setLonInput] = useState('-122.4194');
  const [active, setActive] = useState(false);
  const [activeCoords, setActiveCoords] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    if (!connected) {
      setActive(false);
      setActiveCoords(null);
      setError('');
      return () => { cancelled = true; };
    }
    fetch('/location', {cache: 'no-store'})
      .then(res => (res.ok ? res.json() : null))
      .then(data => {
        if (cancelled || !data) return;
        const isActive = Boolean(data.active);
        setActive(isActive);
        if (isActive && typeof data.latitude === 'number' && typeof data.longitude === 'number') {
          setActiveCoords({lat: data.latitude, lon: data.longitude});
          setLatInput(String(data.latitude));
          setLonInput(String(data.longitude));
        } else {
          setActiveCoords(null);
        }
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [connected]);

  const applyLocation = async (nextLat, nextLon) => {
    if (!connected || busy) return;
    const lat = Number(nextLat);
    const lon = Number(nextLon);
    if (!Number.isFinite(lat) || !Number.isFinite(lon) || lat < -90 || lat > 90 || lon < -180 || lon > 180) {
      setError('Invalid coordinates (-90..90, -180..180).');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const res = await fetch('/location', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({latitude: lat, longitude: lon}),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok || data?.status === 'error') {
        throw new Error(data?.message || 'Failed to apply GPS location.');
      }
      setActive(true);
      setActiveCoords({lat, lon});
    } catch (err) {
      setError(err?.message || 'Failed to apply GPS location.');
    } finally {
      setBusy(false);
    }
  };

  const resetLocation = async () => {
    if (!connected || busy) return;
    setBusy(true);
    setError('');
    try {
      const res = await fetch('/location', {method: 'DELETE'});
      const data = await res.json().catch(() => null);
      if (!res.ok || data?.status === 'error') {
        throw new Error(data?.message || 'Failed to restore real GPS.');
      }
      setActive(false);
      setActiveCoords(null);
    } catch (err) {
      setError(err?.message || 'Failed to restore real GPS.');
    } finally {
      setBusy(false);
    }
  };

  const selectPreset = preset => {
    setLatInput(String(preset.lat));
    setLonInput(String(preset.lon));
    setError('');
  };

  return (
    <details className="settings-group inspector-collapsible gps-card">
      <summary>
        <span>{s.gpsTitle || 'GPS Simulation'}</span>
        {active && <span className="gps-status-badge">{s.gpsActive || 'Simulated GPS active'}</span>}
      </summary>
      <div className="settings-box">
        <div className="gps-presets" role="group" aria-label={s.gpsTitle || 'GPS Simulation'}>
          {PRESETS.map(preset => (
            <button
              key={preset.id}
              type="button"
              className="small-button"
              disabled={!connected || busy}
              onClick={() => selectPreset(preset)}
            >
              {preset.label}
            </button>
          ))}
        </div>
        <div className="gps-grid">
          <label>
            <span>Lat</span>
            <input
              type="number"
              step="any"
              min="-90"
              max="90"
              value={latInput}
              disabled={!connected || busy}
              onChange={event => setLatInput(event.target.value)}
            />
          </label>
          <label>
            <span>Lon</span>
            <input
              type="number"
              step="any"
              min="-180"
              max="180"
              value={lonInput}
              disabled={!connected || busy}
              onChange={event => setLonInput(event.target.value)}
            />
          </label>
        </div>
        <div className="gps-actions">
          <button
            type="button"
            className="primary-button"
            disabled={!connected || busy}
            onClick={() => applyLocation(latInput, lonInput)}
          >
            <MapPin size={14}/>{s.gpsApply || 'Apply GPS'}
          </button>
          <button
            type="button"
            className="secondary-button"
            disabled={!connected || busy}
            onClick={resetLocation}
          >
            <RotateCcw size={14}/>{s.gpsReset || 'Restore Real GPS'}
          </button>
        </div>
        {active && activeCoords && (
          <div className="gps-live-status" role="status">
            <span className="gps-live-dot" aria-hidden="true"/>
            <span>{s.gpsActive || 'Simulated GPS active'} · {activeCoords.lat.toFixed(4)}, {activeCoords.lon.toFixed(4)}</span>
          </div>
        )}
        {error && <p className="doctor-error" role="alert">{error}</p>}
      </div>
    </details>
  );
}
