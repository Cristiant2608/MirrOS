import React, {useEffect, useRef, useState} from 'react';
import {Cable, ChevronDown, LoaderCircle, RefreshCw, Sun, Wifi, X} from 'lucide-react';
import {IconButton, Toggle} from './Controls.jsx';
import {native} from '../bridge.js';
import {translateBackendText} from '../i18n.js';
import {controlStats} from '../transport.js';
import {formatDuration} from '../recorder.mjs';
import {connectionLabel, connectionStats, manualTarget} from '../connections.mjs';
import './connections.css';

export function ConnectionButton({state, t, onClick, floating}) {
  const active = state.phase === 'conectado';
  const Icon = active && state.device?.connection === 'USB' ? Cable : Wifi;
  return <button className={`connection-pill connection-button ${floating ? 'floating-connection' : ''} ${active ? 'connected' : ''}`}
    onClick={onClick} aria-haspopup="dialog" title={t.connections.title} aria-label={t.connections.title}>
    <Icon size={14}/>{active ? state.device?.connection || t.status.connected : t.connections.title}<ChevronDown size={12}/>
  </button>;
}

function SessionMetrics({frames, started, initialStats, s, live}) {
  const [stats, setStats] = useState(null);
  useEffect(() => {
    let previous = frames.current, time = performance.now();
    const timer = setInterval(() => {
      const now = performance.now();
      const fps = Math.max(0, Math.round(1000 * (frames.current - previous) / Math.max(now - time, 1)));
      previous = frames.current;
      time = now;
      setStats({...connectionStats(initialStats, controlStats()), fps});
    }, 1000);
    return () => clearInterval(timer);
  }, [frames, initialStats]);
  return <dl className="connection-metrics">
    <div><dt>{s.duration}</dt><dd>{started ? formatDuration((Date.now() - started) / 1000) : '—'}</dd></div>
    <div><dt>FPS</dt><dd>{live ? stats?.fps ?? '—' : '—'}</dd></div>
    <div><dt>{s.latency}</dt><dd>{stats?.latency ? `${stats.latency} ms` : '—'}</dd></div>
    <div><dt>{s.failures}</dt><dd>{stats?.failures ?? '—'}</dd></div>
  </dl>;
}

function SwitchOffer({target, recording, run, s}) {
  const [remember, setRemember] = useState(false);
  const usb = target === 'USB';
  return <section className="switch-offer" aria-live="polite">
    <strong>{usb ? s.insert : s.remove}</strong>
    {recording && <p>{s.recording}</p>}
    <label><input type="checkbox" checked={remember} onChange={event => setRemember(event.target.checked)}/>{s.remember}</label>
    <div className="connection-actions">
      <button className="secondary-button" onClick={() => run('switchTransport', {transport: 'stay', remember})}>{usb ? s.keepWifi : s.stayOff}</button>
      <button className="primary-button" disabled={recording} onClick={() => run('switchTransport', {transport: target, remember})}>{usb ? s.useUsb : s.useWifi}</button>
    </div>
  </section>;
}

function ConnectionPreferences({state, run, t, toggleAutoDimOnConnect}) {
  const s = t.connections;
  return <details className="connection-details">
    <summary>{s.settings}</summary>
    <div className="settings-box">
      {['autoConnectUsb', 'autoConnectWifi', 'autoReconnect', 'showConnectionStats'].map(key => {
        const value = state[key] ?? ['autoConnectUsb', 'autoReconnect'].includes(key);
        return <Toggle key={key} label={s[key]} value={value} onClick={() => run('connectionPrefs', {[key]: !value})}/>;
      })}
      {['onUsbInsert', 'onUsbRemove'].map(key => <label className="connection-policy" key={key}>
        {s[key]}
        <select value={state[key] || 'ask'} onChange={event => run('connectionPrefs', {[key]: event.target.value})}>
          <option value="ask">{s.ask}</option>
          <option value="switch">{key === 'onUsbInsert' ? s.useUsb : s.useWifi}</option>
          <option value="stay">{key === 'onUsbInsert' ? s.keepWifi : s.stayOff}</option>
        </select>
      </label>)}
      <Toggle label={t.inspector.autoDimOnConnect} value={!!state.autoDimOnConnect} onClick={toggleAutoDimOnConnect}/>
      <Toggle label={s.restoreOnDisconnect} value={state.restoreOnDisconnect !== false}
        onClick={() => run('connectionPrefs', {restoreOnDisconnect: state.restoreOnDisconnect === false})}/>
    </div>
  </details>;
}

export function ConnectionCenter({state, open, onClose, t, lang, recording, frames, live, toggleAutoDimOnConnect}) {
  const s = t.connections, device = state.device, connected = state.phase === 'conectado';
  const dialog = useRef(null);
  const [ip, setIp] = useState(''), [port, setPort] = useState('');
  const [feedback, setFeedback] = useState(''), [confirm, setConfirm] = useState(false);
  const [initialStats, setInitialStats] = useState(controlStats);
  useEffect(() => { setInitialStats(controlStats()); }, [state.connectedAt, device?.udid]);
  useEffect(() => { setConfirm(false); setFeedback(''); }, [open, device?.udid]);
  useEffect(() => {
    if (open) dialog.current.showModal();
    else dialog.current.close();
  }, [open]);
  const busy = ['cerrando', 'preparando', 'conectando'].includes(state.phase);
  const devices = state.devices || [];
  const deviceOptions = devices.filter(d => !connected || d.udid !== device?.udid).map(d =>
    <button key={d.udid + d.connection} className="secondary-button connection-device"
      disabled={recording || state.searching} onClick={() => run('device', d.udid)}>
      {d.connection === 'Wi-Fi' ? <Wifi size={16}/> : <Cable size={16}/>}
      <span>{d.name || d.model || 'iPhone'} · {d.connection}{d.hostname && ` · ${d.hostname}`}</span>
      {s.connect}
    </button>);
  const cableAvailable = connected && device?.connection === 'Wi-Fi' && devices.some(d =>
    d.udid === device.udid && d.connection === 'USB' && d.paired && d.developer_mode !== false);
  const [wifiBusy, setWifiBusy] = useState(false);
  const dimPromptKey = device?.udid ? `mirros-dim-prompted-${device.udid}` : '';
  const [dimDismissed, setDimDismissed] = useState(false);
  useEffect(() => {
    if (!dimPromptKey) { setDimDismissed(false); return; }
    try { setDimDismissed(localStorage.getItem(dimPromptKey) === '1'); }
    catch { setDimDismissed(false); }
  }, [dimPromptKey]);
  function dismissDimPrompt(enable) {
    setDimDismissed(true);
    if (dimPromptKey) {
      try { localStorage.setItem(dimPromptKey, '1'); } catch {}
    }
    if (enable) toggleAutoDimOnConnect?.(true);
  }
  async function run(action, value) {
    setFeedback('');
    if (action === 'enableWifi') setWifiBusy(true);
    try {
      const result = await native(action, value);
      if (result?.ok === false) setFeedback(action === 'enableWifi' ? t.inspector.wifiFailed : s.failed);
      else if (action === 'enableWifi') setFeedback(result?.reachable === true ? t.inspector.wifiReady : t.inspector.wifiPaired);
      else if (action === 'forget') setConfirm(false);
    } catch { setFeedback(action === 'enableWifi' ? t.inspector.wifiFailed : s.failed); }
    finally { if (action === 'enableWifi') setWifiBusy(false); }
  }
  const prompt = state.transportPrompt && <SwitchOffer key={state.transportPrompt} target={state.transportPrompt} recording={recording} run={run} s={s}/>;
  const recovery = (state.brightnessPending || state.brightnessRecovering) && <p role="status" className="connection-recovery">
    <Sun size={14}/><span>{state.brightnessRecovering ? s.recovering : <>{s.pending} · <strong>{state.restoreShortcutName || 'MirrOS Restore'}</strong></>}</span>
  </p>;
  const dimOffer = connected && device?.udid && !state.autoDimOnConnect && !dimDismissed && !prompt && !recovery && (
    <div className="connection-prompt" role="status">
      <strong><Sun size={15}/>{s.dimPromptTitle}</strong>
      <p>{s.dimPromptBody}</p>
      <details className="connection-details">
        <summary>{s.dimPromptGuideToggle}</summary>
        <p>{s.dimPromptGuideStep1}</p>
        <p>{s.dimPromptGuideStep2}</p>
        <p><small>{s.dimPromptGuideNote}</small></p>
      </details>
      <div className="connection-actions">
        <button className="secondary-button" onClick={() => dismissDimPrompt(false)}>{s.dimPromptLater}</button>
        <button className="primary-button" onClick={() => dismissDimPrompt(true)}>{s.dimPromptEnable}</button>
      </div>
    </div>
  );
  return <>
    {!open && (prompt || recovery || dimOffer) && <div className="connection-banner">{prompt}{recovery}{dimOffer}{feedback && <p role="alert">{feedback}</p>}</div>}
    <dialog className="connection-center" ref={dialog} aria-labelledby="connection-heading" onClose={onClose}>
      <header><h2 id="connection-heading">{s.title}</h2><IconButton icon={X} label={t.appsModal.close} onClick={onClose}/></header>
      {open && <div className="connection-body">
        <div className="connection-state" role="status">
          <div className="section-symbol">{busy || state.searching || state.reconnecting || state.phase === 'buscando' ? <LoaderCircle size={19} className="spin"/> : device?.connection === 'USB' ? <Cable size={19}/> : <Wifi size={19}/>}</div>
          <div><strong>{device?.name || 'iPhone'}</strong>
            <p>{connectionLabel(state, t)}{(connected || busy) && device?.connection && ` · ${device.connection}`}</p>
            {connected && device?.hostname && <p>{device.hostname}</p>}
          </div>
          {connected && <button className="small-button" disabled={recording} onClick={() => run('disconnect')}>{t.controls.safeDisconnect}</button>}
          {!connected && (state.searching || state.phase !== 'pausado') && state.phase !== 'cerrando' && <button className="small-button" onClick={() => run('disconnect')}>{s.cancel}</button>}
        </div>
        {connected && state.showConnectionStats && <SessionMetrics frames={frames} started={state.connectedAt} initialStats={initialStats} s={s} live={live}/>}
        {prompt}{recovery}
        {recording && !prompt && <p>{s.recording}</p>}
        {feedback && <p role="status">{feedback}</p>}
        {cableAvailable && !prompt && <button className="secondary-button" disabled={recording} onClick={() => run('device', device.udid)}><Cable size={15}/>{s.useUsb}</button>}
        {connected && device?.connection === 'USB' && <button className="secondary-button" disabled={wifiBusy} onClick={() => run('enableWifi')}><Wifi size={15}/>{wifiBusy ? t.inspector.enablingWifi : t.inspector.enableWifi}</button>}
        {connected && deviceOptions.length > 0 && <><strong>{s.available}</strong>{deviceOptions}</>}
        {!connected && <>
          {!busy && !prompt && <p role={state.phase === 'error' ? 'alert' : undefined}>
            {state.phase === 'error' || device?.paired === false || device?.developer_mode === false
              ? translateBackendText(state.message, lang) : s.hint}
          </p>}
          {!busy && !prompt && <>
            <div className="connection-actions">
              <strong>{s.available}</strong>
              <button className="small-button" disabled={state.searching} onClick={() => run('search')}><RefreshCw size={13}/>{s.search}</button>
            </div>
            {deviceOptions}
            {['pausado', 'error'].includes(state.phase) && <button className="secondary-button" disabled={state.searching} onClick={() => run('retry')}>{t.preview.retry}</button>}
            <details className="connection-details">
              <summary>{s.manual}</summary>
              <form onSubmit={event => { event.preventDefault(); run('connectIp', manualTarget(ip, port, device?.udid)); }}>
                <label>{s.ip}<input required maxLength={64} placeholder="192.168.1.25" value={ip} onChange={event => setIp(event.target.value)}/></label>
                <label>{s.port}<input type="number" min="1" max="65535" placeholder="49152" value={port} onChange={event => setPort(event.target.value)}/></label>
                <button className="primary-button" disabled={state.searching || !ip.trim()}>{s.connect}</button>
              </form>
            </details>
          </>}
        </>}
        <ConnectionPreferences state={state} run={run} t={t} toggleAutoDimOnConnect={toggleAutoDimOnConnect}/>
        {device?.udid && !busy && (confirm ? <>
          <p>{s.confirm}</p>
          <div className="connection-actions">
            <button className="secondary-button" onClick={() => setConfirm(false)}>{s.cancel}</button>
            <button className="primary-button" disabled={recording} onClick={() => run('forget', device.udid)}>{s.forget}</button>
          </div>
        </> : <button className="text-action" disabled={recording} onClick={() => setConfirm(true)}>{s.forget}</button>)}
      </div>}
    </dialog>
  </>;
}
