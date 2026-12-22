import React, {useEffect, useRef, useState} from 'react';
import {Airplay, Check, Cable, ChevronDown, LoaderCircle, RefreshCw, Sun, Wifi, Wrench, X} from 'lucide-react';
import {IconButton, Toggle} from './Controls.jsx';
import {getAirPlayStatus, native, startAirPlay, stopAirPlay} from '../bridge.js';
import {translateBackendText} from '../i18n.js';
import {controlStats} from '../transport.js';
import {formatDuration} from '../recorder.mjs';
import {connectionLabel, connectionStats, manualTarget, setupProgress, connectionAdvice, controlQuality, connectionQuality} from '../connections.mjs';
import './connections.css';

export function ConnectionButton({state, t, onClick, floating}) {
  const active = state.phase === 'conectado';
  const Icon = active && state.device?.connection === 'USB' ? Cable : Wifi;
  return <button className={`connection-pill connection-button ${floating ? 'floating-connection' : ''} ${active ? 'connected' : ''}`}
    onClick={onClick} aria-haspopup="dialog" title={t.connections.title} aria-label={t.connections.title}>
    <Icon size={14}/>{active ? state.device?.connection || t.status.connected : t.connections.title}<ChevronDown size={12}/>
  </button>;
}

function SetupGuide({state, s, onDone}) {
  const completed = setupProgress(state);
  const [wireless, setWireless] = useState(state.device?.connection === 'Wi-Fi');
  return <section className="setup-guide">
    <div className="connection-actions">
      <strong>{s.welcome}</strong>
      <button className="text-action" onClick={onDone}>{s.done}</button>
    </div>
    <div className="segmented">
      <button className={!wireless ? 'selected' : ''} aria-pressed={!wireless} onClick={() => setWireless(false)}><Cable size={14}/>USB</button>
      <button className={wireless ? 'selected' : ''} aria-pressed={wireless} onClick={() => setWireless(true)}><Wifi size={14}/>Wi-Fi</button>
    </div>
    <ol>
      {[s.cable, s.trust, s.developer, ...(wireless ? [s.wirelessSetup] : [])].map((text, i) => {
        const checked = i < completed || (i === 3 && state.phase === 'conectado' && state.device?.connection === 'Wi-Fi');
        return <li key={i} className={checked ? 'done' : ''}>
          <span>{checked ? <Check size={13} aria-label={s.completed}/> : i + 1}</span>{text}
        </li>;
      })}
    </ol>
  </section>;
}

function SessionMetrics({frames, started, initialStats, s, shell, live, details, videoMetrics, transport}) {
  const [stats, setStats] = useState(null);
  useEffect(() => {
    let previous = frames.current, time = performance.now();
    let baseline = initialStats, lastEvent = null;
    function measure(fps) {
      const current = controlStats();
      const now = performance.now();
      if (current.acknowledged !== baseline.acknowledged || current.failures !== baseline.failures || current.httpFallbacks !== baseline.httpFallbacks) {
        lastEvent = {time:now, quality:controlQuality(baseline, current)};
        baseline = current;
      }
      const quality = lastEvent && now - lastEvent.time < 15000 ? lastEvent.quality : 'unmeasured';
      setStats({...connectionStats(initialStats, current), fps, quality});
    }
    measure(null);
    const timer = setInterval(() => {
      const now = performance.now();
      const fps = Math.max(0, Math.round(1000 * (frames.current - previous) / Math.max(now - time, 1)));
      previous = frames.current;
      time = now;
      measure(fps);
    }, 1000);
    return () => clearInterval(timer);
  }, [frames, initialStats]);
  const quality = stats?.quality || 'unmeasured';
  const linkQuality = connectionQuality({
    latency: stats?.latency ?? videoMetrics?.p95LatencyMs ?? null,
    failures: stats?.failures ?? 0,
    stalls250ms: videoMetrics?.stalls250ms ?? 0,
    transport: transport || 'USB',
  });
  const tierLabels = {
    excellent: shell?.qualityExcellent || 'Excellent',
    good: shell?.qualityGood || 'Good',
    fair: shell?.qualityFair || 'Fair',
    poor: shell?.qualityPoor || 'Poor',
  };
  return <>
    <div className="control-quality" data-quality={quality}>
      <span>{s.response}</span>
      <strong>{s[quality]}{['fast','moderate','slow'].includes(quality) && ` · ${stats.latency} ms`}</strong>
      <span className={`quality-badge quality-${linkQuality.tier}`} data-tier={linkQuality.tier}>
        {tierLabels[linkQuality.tier]} · {linkQuality.score}
      </span>
    </div>
    {details && <dl className="connection-metrics">
    <div><dt>{s.duration}</dt><dd>{started ? formatDuration((Date.now() - started) / 1000) : '—'}</dd></div>
    <div><dt>FPS</dt><dd>{live ? stats?.fps ?? '—' : '—'}</dd></div>
    <div><dt>{s.latency}</dt><dd>{!['unmeasured','interrupted'].includes(quality) && stats?.latency ? `${stats.latency} ms` : '—'}</dd></div>
    <div><dt>{s.failures}</dt><dd>{stats?.failures ?? '—'}</dd></div>
    <div><dt>{s.p95Latency}</dt><dd>{videoMetrics?.p95LatencyMs != null ? `${videoMetrics.p95LatencyMs} ms` : '—'}</dd></div>
    <div><dt>{s.stalls}</dt><dd>{videoMetrics?.stalls250ms != null ? videoMetrics.stalls250ms : '—'}</dd></div>
    <div><dt>{s.droppedFrames}</dt><dd>{videoMetrics?.droppedFrames != null ? videoMetrics.droppedFrames : '—'}</dd></div>
  </dl>}</>;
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

function ConnectionPreferences({state, run, t, toggleAutoDimOnConnect, videoQuality, setVideoQuality, audioEnabled, toggleAudio, recording}) {
  const s = t.connections;
  return <details className="connection-details">
    <summary>{s.settings}</summary>
    <p className="profile-scope">{state.device?.udid ? <>{s.profile} · <strong>{state.device.name || 'iPhone'}</strong></> : s.defaults}</p>
    <div className="settings-box">
      {state.device?.udid && state.phase === 'conectado' && <>
        {toggleAudio && <Toggle label={t.inspector.playAudioOnPc} value={audioEnabled} onClick={toggleAudio}/>}
        {setVideoQuality && <label className="connection-policy">
          {t.inspector.compatibleQuality}
          <select disabled={recording} value={videoQuality} onChange={event => setVideoQuality(event.target.value)}>
            {['economy','balanced','detail'].map(key => <option key={key} value={key}>{t.studio.qualityNames[key]}</option>)}
          </select>
        </label>}
      </>}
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

export function ConnectionCenter({state, open, onClose, t, lang, recording, frames, live, toggleAutoDimOnConnect, videoQuality, setVideoQuality, audioEnabled, toggleAudio, videoMetrics = null, onOpenDoctor}) {
  const s = t.connections, device = state.device, connected = state.phase === 'conectado';
  const dialog = useRef(null);
  const [guide, setGuide] = useState(false);
  const [welcome, setWelcome] = useState(false);
  const visible = open || welcome;
  useEffect(() => {
    if (state.setupComplete === false && state.mode !== 'phone') {
      setGuide(true);
      setWelcome(true);
    }
  }, [state.setupComplete, state.mode]);
  function finishSetup() {
    setGuide(false);
    setWelcome(false);
    if (state.setupComplete === false) native('setupComplete', true);
  }
  function closeCenter() {
    finishSetup();
    onClose();
  }
  const [ip, setIp] = useState(''), [port, setPort] = useState('');
  const [feedback, setFeedback] = useState(''), [confirm, setConfirm] = useState(false);
  const [initialStats, setInitialStats] = useState(controlStats);
  useEffect(() => { setInitialStats(controlStats()); }, [state.connectedAt, device?.udid]);
  useEffect(() => { setConfirm(false); setFeedback(''); }, [visible, device?.udid]);
  useEffect(() => {
    if (visible) dialog.current.showModal();
    else dialog.current.close();
  }, [visible]);
  const busy = ['cerrando', 'preparando', 'conectando'].includes(state.phase);
  const devices = state.devices || [];
  const advice = connectionAdvice(state, s);
  const [doctorBusy, setDoctorBusy] = useState(false);
  const [inlineDoctor, setInlineDoctor] = useState(null);
  const [airplay, setAirplay] = useState(null);
  const [airplayBusy, setAirplayBusy] = useState(false);
  useEffect(() => { setInlineDoctor(null); }, [visible]);
  useEffect(() => {
    if (!visible) return;
    let cancelled = false;
    Promise.resolve(getAirPlayStatus())
      .then(status => {
        if (!cancelled && status && typeof status === 'object') {
          setAirplay(status);
        }
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [visible]);
  async function handleToggleAirPlay() {
    if (airplayBusy || !airplay) return;
    setAirplayBusy(true);
    try {
      const next = airplay.running ? await stopAirPlay() : await startAirPlay();
      if (next && typeof next === 'object') setAirplay(next);
    } catch {}
    finally {
      setAirplayBusy(false);
    }
  }
  async function handleRunDoctor() {
    if (onOpenDoctor) {
      onOpenDoctor();
      return;
    }
    if (doctorBusy) return;
    setDoctorBusy(true);
    try {
      const res = await fetch('/diagnostics', {cache: 'no-store'});
      if (!res.ok) throw new Error(t.notices.diagnosticsFailed);
      const data = await res.json();
      setInlineDoctor(Array.isArray(data?.doctor) ? data.doctor : []);
    } catch {
      setFeedback(t.notices.diagnosticsFailed);
    } finally {
      setDoctorBusy(false);
    }
  }
  const wifiUdids = new Set(devices.filter(d => d.connection === 'Wi-Fi').map(d => d.udid));
  const availableDevices = devices
    .filter(d => !connected || d.udid !== device?.udid)
    .sort((a, b) => (a.connection === 'USB' ? 0 : 1) - (b.connection === 'USB' ? 0 : 1));
  const deviceOptions = availableDevices.map(d => {
    const recommended = d.connection === 'USB' && (wifiUdids.has(d.udid) || availableDevices.length > 1 || !connected);
    return <button key={d.udid + d.connection} className="secondary-button connection-device"
      disabled={recording || state.searching} onClick={() => run('device', d.udid)}>
      {d.connection === 'Wi-Fi' ? <Wifi size={16}/> : <Cable size={16}/>}
      <span>{d.name || d.model || 'iPhone'} · {d.connection}{d.hostname && ` · ${d.hostname}`}</span>
      {recommended && <span className="recommended-badge">{s.recommended}</span>}
      {s.connect}
    </button>;
  });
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
    {!visible && (prompt || recovery || dimOffer) && <div className="connection-banner">{prompt}{recovery}{dimOffer}{feedback && <p role="alert">{feedback}</p>}</div>}
    <dialog className="connection-center" ref={dialog} aria-labelledby="connection-heading" onClose={closeCenter}>
      <header><h2 id="connection-heading">{s.title}</h2><IconButton icon={X} label={t.appsModal.close} onClick={closeCenter}/></header>
      {visible && <div className="connection-body">
        <div className="connection-state" role="status">
          <div className="section-symbol">{busy || state.searching || state.reconnecting || state.phase === 'buscando' ? <LoaderCircle size={19} className="spin"/> : device?.connection === 'USB' ? <Cable size={19}/> : <Wifi size={19}/>}</div>
          <div><strong>{device?.name || 'iPhone'}</strong>
            <p>{connectionLabel(state, t)}{(connected || busy) && device?.connection && ` · ${device.connection}`}</p>
            {connected && device?.hostname && <p>{device.hostname}</p>}
          </div>
          {connected && <button className="small-button" disabled={recording} onClick={() => run('disconnect')}>{t.controls.safeDisconnect}</button>}
          {!connected && (state.searching || state.phase !== 'pausado') && state.phase !== 'cerrando' && <button className="small-button" onClick={() => run('disconnect')}>{s.cancel}</button>}
        </div>
        {guide && !prompt && <SetupGuide state={state} s={s} onDone={finishSetup}/>}
        {connected && <SessionMetrics key={state.connectedAt} details={state.showConnectionStats} frames={frames} started={state.connectedAt} initialStats={initialStats} s={s} shell={t.shell} live={live} videoMetrics={videoMetrics} transport={device?.connection}/>}
        {prompt}{recovery}
        {recording && !prompt && <p>{s.recording}</p>}
        {feedback && <p role="status">{feedback}</p>}
        {cableAvailable && !prompt && <button className="secondary-button" disabled={recording} onClick={() => run('device', device.udid)}><Cable size={15}/>{s.useUsb}<span className="recommended-badge">{s.recommended}</span></button>}
        {connected && device?.connection === 'USB' && <button className="secondary-button" disabled={wifiBusy} onClick={() => run('enableWifi')}><Wifi size={15}/>{wifiBusy ? t.inspector.enablingWifi : t.inspector.enableWifi}</button>}
        {connected && deviceOptions.length > 0 && <><strong>{s.available}</strong>{deviceOptions}</>}
        {!connected && <>
          {!busy && !prompt && <>
            {state.phase === 'error' && <p role="alert">{translateBackendText(state.message, lang)}</p>}
            {advice && (!guide || ![s.cable, s.trust, s.developer].includes(advice)) && <p className="connection-advice" role="status">{advice}</p>}
            {(state.phase === 'error' || advice) && (
              <div className="connection-actions">
                <button type="button" className="small-button" disabled={doctorBusy} onClick={handleRunDoctor}>
                  <Wrench size={13}/>{doctorBusy ? t.inspector.doctorRunning : s.runDoctor}
                </button>
              </div>
            )}
            {inlineDoctor && inlineDoctor.length > 0 && (
              <ul className="doctor-list">
                {inlineDoctor.map((item, idx) => (
                  <li key={item.id || idx} className={`doctor-item doctor-${item.status || 'ok'}`} data-status={item.status || 'ok'}>
                    <strong>{(item.status || 'ok').toUpperCase()}</strong> · {item.summary}
                    {item.fix && <code>{item.fix}</code>}
                  </li>
                ))}
              </ul>
            )}
            {!advice && !guide && state.phase !== 'error' && <p>{s.hint}</p>}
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
        {!guide && !prompt && <button className="text-action" onClick={() => setGuide(true)}>{s.guide}</button>}
        <ConnectionPreferences videoQuality={videoQuality} setVideoQuality={setVideoQuality} audioEnabled={audioEnabled} toggleAudio={toggleAudio} recording={recording} state={state} run={run} t={t} toggleAutoDimOnConnect={toggleAutoDimOnConnect}/>
        {airplay && (
          <section className="airplay-card" aria-label={s.airplayTitle}>
            <div className="airplay-head">
              <div className="airplay-title">
                <Airplay size={14}/>
                <strong>{s.airplayTitle}</strong>
                <span className="airplay-badge">{s.airplayViewOnly}</span>
              </div>
              <button
                type="button"
                className="small-button"
                disabled={airplayBusy || (!airplay.available && !airplay.running)}
                onClick={handleToggleAirPlay}
              >
                {airplay.running ? s.airplayStop : s.airplayStart}
              </button>
            </div>
            <p className="airplay-hint">
              {airplay.available
                ? (airplay.running
                  ? `${airplay.name || 'MirrOS AirPlay'} · uxplay`
                  : 'uxplay detected')
                : (airplay.error || 'Install uxplay (e.g. sudo apt install uxplay / brew install uxplay) for View-Only AirPlay.')}
            </p>
          </section>
        )}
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
