import React, {useEffect, useState} from 'react';
import {Bluetooth, BluetoothOff, RefreshCw} from 'lucide-react';
import {STRINGS} from '../i18n.js';

export function BluetoothHidCard({connected, t = STRINGS.en}) {
  const s = t.inspector || STRINGS.en.inspector;
  const [status, setStatus] = useState(null);
  const [devices, setDevices] = useState([]);
  const [selectedId, setSelectedId] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const refresh = async (includeDevices = true) => {
    setBusy(true);
    setError('');
    try {
      const res = await fetch(includeDevices ? '/bluetooth/status?devices=1' : '/bluetooth/status', {
        cache: 'no-store',
      });
      if (!res.ok) throw new Error(s.btLoadError || 'Could not check Bluetooth HID status.');
      const data = await res.json();
      setStatus(data);
      if (Array.isArray(data.pairedDevices)) {
        setDevices(data.pairedDevices);
        if (!selectedId && data.pairedDevices.length > 0) {
          setSelectedId(data.pairedDevices[0].id);
        }
      }
    } catch (err) {
      setError(err?.message || s.btLoadError || 'Could not check Bluetooth HID status.');
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    refresh(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [connected]);

  const handleConnect = async () => {
    const target = devices.find(d => d.id === selectedId) || devices[0];
    if (!target || busy) return;
    setBusy(true);
    setError('');
    try {
      const res = await fetch('/bluetooth/connect', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          deviceId: target.id,
          deviceName: target.name,
          assistiveTouchCalibrated: Boolean(status?.assistiveTouchCalibrated),
        }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok || data?.status === 'error') {
        throw new Error(data?.message || s.btConnectError || 'Could not connect Bluetooth HID.');
      }
      setStatus(prev => ({...prev, ...data}));
    } catch (err) {
      setError(err?.message || s.btConnectError || 'Could not connect Bluetooth HID.');
    } finally {
      setBusy(false);
    }
  };

  const handleDisconnect = async () => {
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      const res = await fetch('/bluetooth/disconnect', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({forget: false}),
      });
      const data = await res.json().catch(() => null);
      if (res.ok && data) {
        setStatus(prev => ({...prev, ...data}));
      }
    } catch {}
    finally {
      setBusy(false);
    }
  };

  const handleCalibrate = async () => {
    if (busy || !status) return;
    const next = !status.assistiveTouchCalibrated;
    setBusy(true);
    setError('');
    try {
      const res = await fetch('/bluetooth/calibrate', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({calibrated: next}),
      });
      const data = await res.json().catch(() => null);
      if (res.ok && data) {
        setStatus(prev => ({...prev, ...data}));
      }
    } catch {}
    finally {
      setBusy(false);
    }
  };

  const isBtActive = Boolean(status?.connected);
  const backendLabel = status?.backend === 'bluez'
    ? 'BlueZ (Linux)'
    : status?.backend === 'winrt-ble'
      ? 'WinRT BLE (Windows)'
      : (s.btUnavailable || 'Unavailable');

  return (
    <details className="settings-group inspector-collapsible">
      <summary>
        <span>{s.btTitle || 'Bluetooth HID (Optional Fallback)'}</span>
        {isBtActive && <span className="gps-status-badge">{s.btActiveBadge || 'Active'}</span>}
      </summary>
      <div className="settings-box">
        <div className="info-row">
          <span>{s.btBackendLabel || 'Backend'}</span>
          <strong>{backendLabel}</strong>
        </div>
        <div className="info-row">
          <span>{s.btModeLabel || 'Control mode'}</span>
          <strong>{isBtActive ? 'Bluetooth HID' : 'CoreDevice (USB / Wi-Fi)'}</strong>
        </div>
        <p className="group-description">
          {s.btFallbackNote || 'Primary control uses Apple CoreDevice over USB/Wi-Fi. Enable Bluetooth HID only as a fallback (e.g. AirPlay-only viewing) with iOS AssistiveTouch turned on.'}
        </p>
        {devices.length > 0 && !isBtActive && (
          <label className="info-row">
            <span>{s.btDeviceLabel || 'Paired device'}</span>
            <select
              className="inspector-select"
              value={selectedId}
              disabled={busy}
              onChange={event => setSelectedId(event.target.value)}
            >
              {devices.map(d => (
                <option key={d.id} value={d.id}>{d.name}</option>
              ))}
            </select>
          </label>
        )}
        <div className="gps-actions">
          {!isBtActive ? (
            <button
              type="button"
              className="primary-button"
              disabled={busy || !status?.available || devices.length === 0}
              onClick={handleConnect}
            >
              <Bluetooth size={14}/>{s.btConnectBtn || 'Connect BT HID'}
            </button>
          ) : (
            <button
              type="button"
              className="secondary-button"
              disabled={busy}
              onClick={handleDisconnect}
            >
              <BluetoothOff size={14}/>{s.btDisconnectBtn || 'Disconnect'}
            </button>
          )}
          <button
            type="button"
            className="small-button"
            disabled={busy}
            onClick={() => refresh(true)}
          >
            <RefreshCw size={13} className={busy ? 'spin' : ''}/>{s.btRefreshBtn || 'Refresh'}
          </button>
        </div>
        <label className="inspector-compact-toggle">
          <input
            type="checkbox"
            checked={Boolean(status?.assistiveTouchCalibrated)}
            disabled={busy || !status?.available}
            onChange={handleCalibrate}
          />
          <span>{s.btCalibratedLabel || 'AssistiveTouch pointer calibrated'}</span>
        </label>
        {error && <p className="doctor-error" role="alert">{error}</p>}
      </div>
    </details>
  );
}
