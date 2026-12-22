import React, {memo, useEffect, useState} from 'react';
import {Bell, Camera, Check, ChevronRight, CircleHelp, Clipboard, Copy, Download, ExternalLink, Home, Layers, LockKeyhole, LogOut, Moon, Mouse, RefreshCw, RotateCw, ScanText, Send, SlidersHorizontal, Smartphone, Sun, Volume1, Volume2, VolumeX} from 'lucide-react';
import {UpdatePanel} from './UpdatePanel.jsx';
import {Toggle} from './Controls.jsx';
import {LocationCard} from './LocationCard.jsx';
import {BluetoothHidCard} from './BluetoothHidCard.jsx';
import {STRINGS, SUPPORTED_LANGS, translateBackendText} from '../i18n.js';

const LANG_OPTIONS = Array.isArray(SUPPORTED_LANGS) && SUPPORTED_LANGS.length
  ? SUPPORTED_LANGS
  : [['en', 'EN', 'English'], ['es', 'ES', 'Español']];
const SHORTCUT_LETTERS = Array.from({length: 26}, (_, i) => String.fromCharCode(65 + i));
const COMPACT_INSPECTOR_KEY = 'mirros.compactInspector';

function loadCompactUi() {
  try {
    return localStorage.getItem(COMPACT_INSPECTOR_KEY) === 'true';
  } catch {
    return false;
  }
}

export const InspectorContent = memo(function InspectorContent({
  tab, state, connected, live, bridge, native, switchMode, disconnectSession,
  videoMode, videoQuality, setVideoQuality, forceSoftware, setForceSoftware,
  recording = false, recordingFormat = 'auto', setRecordingFormat,
  recordingQuality = 'standard', setRecordingQuality,
  recordingIncludeAudio = true, setRecordingIncludeAudio,
  mediaPaused, mediaPauseReason, mediaBusy, toggleMediaPause, iosStyle, changeIosStyle,
  accessibility = {}, accessibilityBusy = false, toggleAccessibility,
  autoDimOnConnect = false, toggleAutoDimOnConnect,
  screenDimActive = false, screenDimBusy = false, triggerScreenDim,
  dimShortcutName = 'MirrOS Dim', restoreShortcutName = 'MirrOS Restore', updateDimShortcuts,
  loadingApps, loadDeviceApps, appSwitcher, controlCenterSwipe, notificationsSwipe, setDisplayMode, wakePhone, rotatePhone, rotating,
  button, capture, audioEnabled, audioStatus, volume, setVolume, toggleAudio, phoneAudioButton,
  platformLabel, clipboardBusy, shareClipboard, onRunOcr, text, setText, sendText, sendingText,
  setTheme, sensitivity, setSensitivity, pointer, updatePointer, exportDiagnostics,
  lang = 'en', setLang, t = STRINGS.en,
}) {
  const s = t.inspector;
  const qNames = t.studio.qualityNames;
  const shortcuts = {text: 'T', record: 'R', dim: 'D', ...state.shortcuts};
  const updateShortcut = (field, nextKey) => {
    const next = {...shortcuts};
    const conflict = Object.keys(next).find(k => k !== field && next[k] === nextKey);
    if (conflict) next[conflict] = next[field];
    next[field] = nextKey;
    if (bridge) native('shortcuts', next);
  };
  const [dimNameInput, setDimNameInput] = useState(dimShortcutName);
  const [restoreNameInput, setRestoreNameInput] = useState(restoreShortcutName);
  const [wifiBusy, setWifiBusy] = useState(false);
  const [wifiNote, setWifiNote] = useState('');
  const [doctorChecks, setDoctorChecks] = useState(null);
  const [doctorLoading, setDoctorLoading] = useState(false);
  const [doctorError, setDoctorError] = useState('');
  const [copiedFixId, setCopiedFixId] = useState(null);
  const [compactText, setCompactText] = useState(false);
  const [textSizeBusy, setTextSizeBusy] = useState(false);
  const [compactUi, setCompactUi] = useState(loadCompactUi);
  const toggleCompactUi = () => {
    setCompactUi(prev => {
      const next = !prev;
      try {
        localStorage.setItem(COMPACT_INSPECTOR_KEY, String(next));
      } catch {}
      return next;
    });
  };
  useEffect(() => { setDimNameInput(dimShortcutName); }, [dimShortcutName]);
  useEffect(() => { setRestoreNameInput(restoreShortcutName); }, [restoreShortcutName]);
  useEffect(() => {
    let cancelled = false;
    if (!connected) {
      setCompactText(false);
      return () => { cancelled = true; };
    }
    fetch('/text-size', {cache: 'no-store'})
      .then(res => (res.ok ? res.json() : null))
      .then(data => {
        if (!cancelled && data?.size) {
          setCompactText(data.size === 'extraSmall');
        }
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [connected]);
  const toggleCompactText = async () => {
    if (!connected || textSizeBusy) return;
    const nextSize = compactText ? 'large' : 'extraSmall';
    setTextSizeBusy(true);
    try {
      const res = await fetch('/text-size', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({size: nextSize}),
      });
      const data = await res.json().catch(() => null);
      if (res.ok && data?.status !== 'error') {
        setCompactText((data?.size || nextSize) === 'extraSmall');
      }
    } catch {}
    finally {
      setTextSizeBusy(false);
    }
  };
  const runDoctor = async () => {
    if (doctorLoading) return;
    setDoctorLoading(true);
    setDoctorError('');
    try {
      const res = await fetch('/diagnostics', {cache: 'no-store'});
      if (!res.ok) throw new Error(t.notices.diagnosticsFailed);
      const data = await res.json();
      setDoctorChecks(Array.isArray(data?.doctor) ? data.doctor : []);
    } catch {
      setDoctorError(t.notices.diagnosticsFailed);
    } finally {
      setDoctorLoading(false);
    }
  };
  const copyFix = async (id, fixText) => {
    if (!fixText) return;
    try {
      await navigator.clipboard?.writeText(fixText);
      setCopiedFixId(id);
      setTimeout(() => setCopiedFixId(prev => (prev === id ? null : prev)), 1800);
    } catch {}
  };
  const handleEnableWifi = async () => {
    if (wifiBusy || !window.mirros?.action) return;
    setWifiBusy(true);
    setWifiNote('');
    try {
      const res = await window.mirros.action('enableWifi');
      setWifiNote(res?.ok ? (res.reachable === true ? s.wifiReady : s.wifiPaired) : s.wifiFailed);
    } catch {
      setWifiNote(s.wifiFailed);
    } finally {
      setWifiBusy(false);
    }
  };
  return (
    <div className="inspector-content" key={tab}>
      <div className="inspector-compact-bar">
        <label className="inspector-compact-toggle">
          <input
            type="checkbox"
            checked={compactUi}
            onChange={toggleCompactUi}
          />
          <span>{s.compactUi || 'Compact mode (hide descriptions)'}</span>
        </label>
      </div>
      <div className={compactUi ? 'inspector-body is-compact' : 'inspector-body'}>
      {tab === 'phone' && <>
        <section className="settings-group"><h2>{s.deviceGroup}</h2>
          <div className="settings-box">
            <div className="info-row"><span>{s.name}</span><strong>{state.device?.name || 'iPhone'}</strong></div>
            <div className="info-row"><span>{s.connection}</span><strong>{connected ? (state.device?.connection || 'USB') : s.notConnected}</strong></div>
            {state.device?.version && <div className="info-row"><span>{s.version}</span><strong>iOS {state.device.version}</strong></div>}
            {connected && (state.device?.connection || 'USB') === 'USB' && typeof window !== 'undefined' && window.mirros?.action && (
              <div className="info-row" style={{flexDirection:'column',alignItems:'stretch',gap:'6px'}}>
                <button type="button" className="text-action" disabled={wifiBusy} onClick={handleEnableWifi}>
                  {wifiBusy ? s.enablingWifi : s.enableWifi}
                </button>
                {wifiNote && <small className="setting-note">{wifiNote}</small>}
              </div>
            )}
            {Array.isArray(state.devices) && state.devices.length > 1 && (
              <div className="device-switcher" role="group" aria-label={s.connectedIphones}>
                <span className="device-switcher-label">{s.connectedIphones} ({state.devices.length})</span>
                <div className="device-switcher-list">
                  {state.devices.map(d => {
                    const isActive = state.device?.udid === d.udid;
                    return (
                      <button
                        key={d.udid}
                        type="button"
                        className={`device-option ${isActive ? 'is-active' : ''}`}
                        disabled={recording && !isActive} title={recording ? t.connections.recording : undefined}
                        aria-pressed={isActive}
                        aria-label={s.switchDeviceAria(d.name || 'iPhone')}
                        onClick={() => { if (!isActive) native('device', d.udid); }}
                      >
                        <span className="device-option-icon"><Smartphone size={14}/></span>
                        <span className="device-option-meta">
                          <strong>{d.name || 'iPhone'}</strong>
                          <small>{[d.model, d.version ? `iOS ${d.version}` : ''].filter(Boolean).join(' · ') || 'USB'}</small>
                        </span>
                        {isActive
                          ? <span className="device-active-badge"><Check size={11}/>{s.activeDevice}</span>
                          : <ChevronRight size={14} className="device-option-chevron"/>}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
            {bridge && connected && state.device?.udid && (
              <>
                <div className="info-row">
                  <span>{s.devicePresetLabel}</span>
                  <span className={`device-preset-badge ${state.hasDevicePreset ? 'is-custom' : ''}`}>
                    {state.hasDevicePreset ? s.devicePresetActive : s.devicePresetDefault}
                  </span>
                </div>
                {state.hasDevicePreset && (
                  <button type="button" className="row-button" onClick={() => native('resetDevicePreset')}>
                    <RefreshCw size={15}/>{s.resetDevicePreset}<ChevronRight size={14}/>
                  </button>
                )}
              </>
            )}
            <button className="row-button" disabled={!connected} onClick={appSwitcher}><Layers size={15}/>{s.openAppSwitcher}<ChevronRight size={14}/></button>
            <button className="row-button" disabled={!connected} onClick={controlCenterSwipe}><SlidersHorizontal size={15}/>{s.openControlCenter}<ChevronRight size={14}/></button>
            <button className="row-button" disabled={!connected} onClick={notificationsSwipe}><Bell size={15}/>{s.openNotifications}<ChevronRight size={14}/></button>
            <button className="row-button" disabled={!connected || loadingApps} onClick={loadDeviceApps}><Smartphone size={15}/>{loadingApps ? s.loadingApps : s.viewInstalledApps}<ChevronRight size={14}/></button>
            <button className="row-button" disabled={recording} title={recording ? t.connections.recording : undefined} onClick={() => native('retry')}><RefreshCw size={15}/>{s.reconnect}<ChevronRight size={14}/></button>
          </div>
        </section>
        <details className="settings-group inspector-collapsible"><summary>{s.videoGroup}</summary>
          <div className="settings-box">
            <Toggle label={s.forceCompatibleVideo} detail={videoMode === 'software' ? s.softwareActive : videoMode === 'native' ? s.nativeActive : s.detectOnConnect} value={forceSoftware} onClick={() => setForceSoftware(value => !value)}/>
            <div className="stacked-row"><span>{s.compatibleQuality}</span>
              <div className="segmented" role="group" aria-label={s.compatibleQuality}>
                {[['economy', qNames.economy], ['balanced', qNames.balanced], ['detail', qNames.detail]].map(([value, label]) => <button key={value} className={videoQuality === value ? 'selected' : ''} aria-pressed={videoQuality === value} onClick={() => setVideoQuality(value)}>{label}</button>)}
              </div>
            </div>
          </div>
          <p className="group-description">{s.qualityDesc[videoQuality]} {s.videoGroupNote}</p>
          {videoMode === 'software' && videoQuality === 'detail' && <div className="note" style={{marginTop: 8}}><CircleHelp size={13}/><span>{s.cpuWarning}</span></div>}
        </details>
        <details className="settings-group inspector-collapsible"><summary>{s.iosPerfGroup}</summary>
          <div className="settings-box">
            <Toggle
              label={s.reduceMotion}
              detail={s.reduceMotionDetail}
              value={Boolean(accessibility.reduce_motion)}
              disabled={!connected || accessibilityBusy}
              onClick={() => toggleAccessibility?.('reduce_motion', !accessibility.reduce_motion)}
            />
            <Toggle
              label={s.reduceTransparency}
              detail={s.reduceTransparencyDetail}
              value={Boolean(accessibility.reduce_transparency)}
              disabled={!connected || accessibilityBusy}
              onClick={() => toggleAccessibility?.('reduce_transparency', !accessibility.reduce_transparency)}
            />
            <Toggle
              label={s.increaseContrast}
              detail={s.increaseContrastDetail}
              value={Boolean(accessibility.increase_contrast)}
              disabled={!connected || accessibilityBusy}
              onClick={() => toggleAccessibility?.('increase_contrast', !accessibility.increase_contrast)}
            />
            <Toggle
              label={s.compactText}
              detail={compactText ? 'extraSmall' : 'large'}
              value={compactText}
              disabled={!connected || textSizeBusy}
              onClick={toggleCompactText}
            />
          </div>
          <p className="group-description">{s.iosPerfNote}</p>
        </details>
        <LocationCard connected={connected} t={t}/>
        <BluetoothHidCard connected={connected} t={t}/>
        <details className="settings-group inspector-collapsible"><summary>{s.camMicGroup}</summary>
          <div className="settings-box">
            <Toggle
              label={s.releaseCamMic}
              detail={mediaPaused ? (mediaPauseReason === 'manual' ? s.camMicManualPaused : s.camMicAutoPaused) : s.camMicAutoDetail}
              value={mediaPaused}
              disabled={!connected || mediaBusy}
              onClick={() => toggleMediaPause(!mediaPaused)}
            />
            {mediaPaused && mediaPauseReason !== 'auto_mic' && <button className="row-button" disabled={!connected || mediaBusy} onClick={() => toggleMediaPause(false, {exitApp: true})}>
              <Home size={15}/>{s.exitCamAndResume}<ChevronRight size={14}/>
            </button>}
          </div>
          <p className="group-description">{s.camMicNote}</p>
        </details>
        <details className="settings-group inspector-collapsible"><summary>{s.physicalDisplayGroup}</summary>
          <div className="settings-box">
            <div className="stacked-row">
              <span>{s.modeLabel}</span>
              <div className="segmented" role="group" aria-label={s.physicalDisplayGroup}>
                <button className={state.displayMode !== 'aod' ? 'selected' : ''} aria-pressed={state.displayMode !== 'aod'} onClick={() => setDisplayMode('dual')}>{s.dualScreen}</button>
                <button className={state.displayMode === 'aod' ? 'selected' : ''} aria-pressed={state.displayMode === 'aod'} onClick={() => setDisplayMode('aod')}>{s.aodStandby}</button>
              </div>
            </div>
            <div className="stacked-row">
              <span>{s.iosAppearance}</span>
              <div className="segmented" role="group" aria-label={s.iosAppearance}>
                <button className={iosStyle === 'light' ? 'selected' : ''} disabled={!connected} aria-pressed={iosStyle === 'light'} onClick={() => changeIosStyle('light')}>{s.light}</button>
                <button className={iosStyle === 'dark' ? 'selected' : ''} disabled={!connected} aria-pressed={iosStyle === 'dark'} onClick={() => changeIosStyle('dark')}>{s.dark}</button>
              </div>
            </div>
            <button className="row-button" disabled={!connected} onClick={() => button('lock')}>
              <Moon size={15}/>{s.requestSleep}<ChevronRight size={14}/>
            </button>
            <button className="row-button" disabled={!connected} onClick={wakePhone}>
              <Sun size={15}/>{s.wakeDisplay}<ChevronRight size={14}/>
            </button>
            <Toggle
              label={s.autoDimOnConnect}
              detail={s.autoDimOnConnectDetail}
              value={Boolean(autoDimOnConnect)}
              onClick={toggleAutoDimOnConnect}
            />
            <button className="row-button" disabled={!connected || screenDimBusy} onClick={() => triggerScreenDim?.('dim')}>
              <Moon size={15}/>{s.dimNow}<ChevronRight size={14}/>
            </button>
            <button className="row-button" disabled={!connected || screenDimBusy} onClick={() => triggerScreenDim?.('restore')}>
              <Sun size={15}/>{s.restoreBrightnessNow}<ChevronRight size={14}/>
            </button>
          </div>
          <details className="dim-guide">
            <summary>{s.dimGuideSummary}</summary>
            <p>{s.dimGuideIntro}</p>
            <div className="dim-guide-steps">
              <div><strong>{s.dimGuideStep1Title}</strong><p>{s.dimGuideStep1Body}</p></div>
              <div><strong>{s.dimGuideStep2Title}</strong><p>{s.dimGuideStep2Body}</p></div>
              <div><strong>{s.dimGuideStep3Title}</strong><p>{s.dimGuideStep3Body}</p></div>
            </div>
            <form
              className="dim-shortcuts-form"
              onSubmit={event => {
                event.preventDefault();
                updateDimShortcuts?.(dimNameInput, restoreNameInput);
              }}
            >
              <label>
                <span>{s.dimShortcutLabel || 'Dim shortcut name'}</span>
                <input
                  type="text"
                  name="dimShortcutName"
                  value={dimNameInput}
                  onChange={event => setDimNameInput(event.target.value)}
                  placeholder="MirrOS Dim"
                />
              </label>
              <label>
                <span>{s.restoreShortcutLabel || 'Restore shortcut name'}</span>
                <input
                  type="text"
                  name="restoreShortcutName"
                  value={restoreNameInput}
                  onChange={event => setRestoreNameInput(event.target.value)}
                  placeholder="MirrOS Restore"
                />
              </label>
              <button type="submit" className="small-button">
                {s.saveShortcutsBtn || 'Save shortcuts'}
              </button>
            </form>
          </details>
          <p className="group-description">
            {state.displayMode === 'aod' ? s.aodDesc : s.dualDesc}
          </p>
        </details>
        <section className="settings-group"><h2>{s.windowGroup}</h2><div className="settings-box">{bridge && <Toggle label={s.alwaysOnTop} detail={s.alwaysOnTopDetail} value={state.alwaysOnTop} onClick={() => native('pin', !state.alwaysOnTop)}/>}<button className="row-button" onClick={() => switchMode ? switchMode('phone') : native('mode', 'phone')}><ExternalLink size={15}/>{s.switchToPhoneView}<ChevronRight size={14}/></button></div></section>
        <section className="settings-group"><h2>{s.sessionGroup}</h2><div className="settings-box"><button className="row-button" disabled={!connected} onClick={() => disconnectSession ? disconnectSession() : native('disconnect')}><LogOut size={16}/>{s.safeDisconnect}<ChevronRight size={14}/></button></div><p className="group-description">{s.sessionNote}</p></section>
        <section className="settings-group"><h2>{s.orientationGroup}</h2><div className="settings-box"><button className="row-button" disabled={!connected || rotating} onClick={rotatePhone}><RotateCw size={16}/>{s.rotate90}<ChevronRight size={14}/></button></div><p className="group-description">{s.orientationNote}</p></section>
        <section className="settings-group"><h2>{s.actionsGroup}</h2><div className="action-grid">{[[Home, s.homeAction, 'home'], [LockKeyhole, s.lockAction, 'lock'], [Camera, s.captureAction, 'capture']].map(([Icon, label, command]) => <button key={command} disabled={command === 'capture' ? !live : !connected} onClick={() => command === 'capture' ? capture() : button(command)}><Icon size={20}/><span>{label}</span></button>)}</div><p className="group-description">{s.actionsNote}</p></section>
        <div className="note"><Mouse size={16}/><p>{s.mouseHint}</p></div>
      </>}
      {tab === 'audio' && <>
        <section className="settings-group"><h2>{s.thisPcGroup}</h2><div className="settings-box"><Toggle label={s.playAudioOnPc} detail={translateBackendText(audioStatus, lang)} value={audioEnabled} onClick={toggleAudio}/><label className="slider-row"><span>{s.volumeLabel} <output>{Math.round(volume * 100)} %</output></span><div><Volume1 size={15}/><input aria-label={s.pcVolumeAria} type="range" min="0" max="1" step="0.05" value={volume} disabled={!audioEnabled} onChange={event => setVolume(Number(event.target.value))}/><Volume2 size={16}/></div></label></div><p className="group-description">{s.audioOutputNote(platformLabel)}</p></section>
        <section className="settings-group"><h2>{s.iphoneAudioGroup}</h2><div className="settings-box"><div className="volume-buttons"><button disabled={!connected} aria-label={s.volDownAria} onClick={() => phoneAudioButton('volume-down')}><Volume1 size={18}/>{s.volDown}</button><button disabled={!connected} aria-label={s.volUpAria} onClick={() => phoneAudioButton('volume-up')}><Volume2 size={18}/>{s.volUp}</button></div><button className="row-button" disabled={!connected} onClick={() => phoneAudioButton('mute')}><VolumeX size={16}/>{s.toggleMute}<ChevronRight size={14}/></button></div><p className="group-description">{s.iphoneAudioNote}</p></section>
        <section className="settings-group"><h2>{s.recordingGroup || 'Recording'}</h2>
          <div className="settings-box">
            <div className="stacked-row"><span>{s.recordingFormat || 'Format'}</span>
              <div className="segmented" role="group" aria-label={s.recordingFormat || 'Format'}>
                {[['auto', s.recordingFormatAuto || 'Auto'], ['webm', 'WebM'], ['mp4', 'MP4']].map(([value, label]) => (
                  <button key={value} type="button" className={recordingFormat === value ? 'selected' : ''} aria-pressed={recordingFormat === value} disabled={recording} onClick={() => setRecordingFormat?.(value)}>{label}</button>
                ))}
              </div>
            </div>
            <div className="stacked-row"><span>{s.recordingBitrate || 'Quality / Bitrate'}</span>
              <div className="segmented" role="group" aria-label={s.recordingBitrate || 'Quality / Bitrate'}>
                {[['standard', s.recordingStandard || 'Standard (4 Mbps)'], ['high', s.recordingHigh || 'High (8 Mbps)']].map(([value, label]) => (
                  <button key={value} type="button" className={recordingQuality === value ? 'selected' : ''} aria-pressed={recordingQuality === value} disabled={recording} onClick={() => setRecordingQuality?.(value)}>{label}</button>
                ))}
              </div>
            </div>
            <Toggle
              label={s.recordingIncludeAudio || 'Include iPhone audio'}
              detail={s.recordingIncludeAudioDetail || 'Mix live iPhone audio into saved recordings when PC audio is active'}
              value={Boolean(recordingIncludeAudio)}
              disabled={recording}
              onClick={() => setRecordingIncludeAudio?.(value => !value)}
            />
          </div>
          <p className="group-description">{s.recordingNote || 'Direct hardware or YUV software capture at up to 60 FPS with adaptive audio drift correction.'}</p>
        </section>
        <div className="note"><Volume2 size={17}/><p>{s.audioTip}</p></div>
      </>}
      {tab === 'clipboard' && <>
        {onRunOcr && (
          <section className="settings-group">
            <h2>{t.shell?.ocrCopy || 'Copy Screen Text (OCR)'}</h2>
            <div className="settings-box">
              <button type="button" className="row-button" disabled={!connected} onClick={onRunOcr}>
                <ScanText size={15}/>{t.shell?.ocrCopy || 'Copy Screen Text (OCR)'}<ChevronRight size={14}/>
              </button>
            </div>
          </section>
        )}
        <section className="settings-group"><h2>{s.clipboardShortcutsGroup}</h2><div className="settings-box"><div className="info-row"><span>{s.selectAllIos}</span><kbd>Ctrl + A</kbd></div><div className="info-row"><span>{s.copyToPc}</span><kbd>Ctrl + C</kbd></div><div className="info-row"><span>{s.cutInIos}</span><kbd>Ctrl + X</kbd></div><div className="info-row"><span>{s.pasteToIphone}</span><kbd>Ctrl + V</kbd></div><div className="info-row"><span>{s.undoInIos}</span><kbd>Ctrl + Z</kbd></div></div><p className="group-description">{s.clipboardShortcutsNote}</p>{clipboardBusy && <p className="group-description" role="status">{s.clipboardBusyStatus}</p>}</section>
        <details className="settings-group"><summary>{s.manualTransferSummary}</summary>
        <section className="settings-group"><h2>{s.shareClipboardGroup}</h2><div className="transfer-stack"><button disabled={!bridge || !connected || clipboardBusy} onClick={() => shareClipboard('toPhone')}><span className="transfer-icon"><Send size={20}/></span><span><strong>PC → iPhone</strong><small>{s.pcToIphoneSub}</small></span><ChevronRight size={16}/></button><button disabled={!bridge || !connected || clipboardBusy} onClick={() => shareClipboard('toPC')}><span className="transfer-icon"><Download size={20}/></span><span><strong>iPhone → PC</strong><small>{s.iphoneToPcSub}</small></span><ChevronRight size={16}/></button></div><p className="group-description">{clipboardBusy ? s.transferringNote : s.transferReadyNote}</p></section>
        <section className="settings-group"><h2>{s.sendTextGroup}</h2><form className="text-form" onSubmit={sendText}><textarea value={text} onChange={event => setText(event.target.value)} placeholder={s.sendTextPlaceholder} aria-label={s.sendTextAria} disabled={sendingText}/><button className="primary-button" disabled={!connected || !text.trim() || sendingText}><Send size={15}/>{s.pasteOnIphoneBtn}</button></form><p className="group-description">{s.sendTextNote}</p></section>
        </details>
        <div className="note"><Clipboard size={16}/><p>{s.clipboardPrivacyNote}</p></div>
      </>}
      {tab === 'appearance' && <>
        <section className="settings-group"><h2>{s.languageGroup}</h2>
          <div className="settings-box">
            <div className="stacked-row">
              <span>Language / Idioma</span>
              <div className="lang-grid" role="group" aria-label={s.languageGroup}>
                {LANG_OPTIONS.map(([code, short, label]) => (
                  <button
                    key={code}
                    type="button"
                    className={lang === code ? 'selected' : ''}
                    aria-pressed={lang === code}
                    title={label}
                    onClick={() => setLang?.(code)}
                  >
                    <strong>{short}</strong>
                    <small>{label}</small>
                  </button>
                ))}
              </div>
            </div>
          </div>
        </section>
        <section className="settings-group"><h2>{s.themeGroup}</h2><div className="theme-grid" role="group" aria-label={s.themeGroup}>{s.themes.map(([id, label]) => <button key={id} aria-pressed={state.theme === id} onClick={() => setTheme(id)} className={state.theme === id ? 'chosen' : ''}><span className={`theme-preview theme-${id}`}><i/><b/><em/>{state.theme === id && <span><Check size={12}/></span>}</span><strong>{label}</strong></button>)}</div><div className="settings-box"><Toggle label={s.useSystemTheme} value={state.theme === 'sistema'} onClick={() => setTheme(state.theme === 'sistema' ? 'claro' : 'sistema')}/></div></section>
        <section className="settings-group"><h2>{s.floatingPhoneGroup}</h2><div className="settings-box"><div className="stacked-row"><span>{s.sizeLabel}</span><div className="segmented" role="group" aria-label={s.sizeLabel}>{s.sizes.map(([size, label]) => <button key={size} aria-pressed={state.size === size} className={state.size === size ? 'selected' : ''} onClick={() => native('size', size)}>{label}</button>)}</div></div><Toggle label={s.alwaysOnTop} value={state.alwaysOnTop} onClick={() => native('pin', !state.alwaysOnTop)} disabled={!bridge}/></div></section>
        <section className="settings-group"><h2>{s.desktopShortcutsGroup}</h2>
          <div className="settings-box">
            <Toggle
              label={s.startAtLogin}
              detail={state.startupSupported ? s.startAtLoginDetail : s.startAtLoginUnsupported}
              value={Boolean(state.startAtLogin)}
              disabled={!bridge || !state.startupSupported}
              onClick={() => native('startAtLogin', !state.startAtLogin)}
            />
            {[['text', s.shortcutText], ['record', s.shortcutRecord], ['dim', s.shortcutDim]].map(([field, label]) => (
              <label className="info-row" key={field}>
                <span>{label}</span>
                <span style={{display: 'inline-flex', alignItems: 'center', gap: 6}}>
                  <kbd>Ctrl + Shift +</kbd>
                  <select
                    aria-label={label}
                    className="inspector-select"
                    value={shortcuts[field]}
                    disabled={!bridge}
                    onChange={event => updateShortcut(field, event.target.value)}
                  >
                    {SHORTCUT_LETTERS.map(letter => <option key={letter} value={letter}>{letter}</option>)}
                  </select>
                </span>
              </label>
            ))}
          </div>
          <p className="group-description">{s.desktopShortcutsNote}</p>
        </section>
        <section className="settings-group"><h2>{s.mouseGroup}</h2><div className="settings-box"><label className="slider-row"><span>{s.wheelSensitivity} <output>{sensitivity.toFixed(1)}×</output></span><div><Mouse size={15}/><input aria-label={s.wheelSensitivity} type="range" min="0.5" max="2" step="0.1" value={sensitivity} onChange={event => {const value = Number(event.target.value); setSensitivity(value); localStorage.setItem('sensibilidad',value);}}/></div></label><div className="stacked-row"><span>{s.pointerInside}</span><div className="segmented" role="group" aria-label={s.pointerInside}>{s.pointerShapes.map(([id, label]) => <button key={id} aria-pressed={pointer.shape === id} className={pointer.shape === id ? 'selected' : ''} onClick={() => updatePointer('shape', id)}>{label}</button>)}</div></div><label className="slider-row"><span>{s.pointerSize} <output>{pointer.size} %</output></span><div><span className="pointer-swatch" style={{background: pointer.color}}/><input aria-label={s.pointerSize} type="range" min="50" max="200" step="10" value={pointer.size} onChange={event => updatePointer('size', Number(event.target.value))}/></div></label><label className="color-row"><span>{s.pointerColor}</span><input aria-label={s.pointerColor} type="color" value={pointer.color} onChange={event => updatePointer('color', event.target.value)}/></label></div><p className="group-description">{s.pointerNote}</p></section>
      </>}
      {tab === 'help' && <>
        {bridge && <UpdatePanel state={state} recording={recording} native={native} lang={lang} t={t}/>}
        <section className="settings-group"><h2>{s.connectStepsGroup}</h2><ol className="steps"><li><span>1</span><p>{s.step1}</p></li><li><span>2</span><p>{s.step2}</p></li><li><span>3</span><p>{s.step3}</p></li></ol></section>
        <section className="settings-group"><h2>{s.controlsHelpGroup}</h2><div className="settings-box">{s.controlsHelpRows.map(([a, b]) => <div className="info-row" key={a}><span>{a}</span><strong>{b}</strong></div>)}</div></section>
        <section className="settings-group"><h2>{s.shortcutsHelpGroup}</h2><div className="settings-box">{s.shortcutsHelpRows.map(([a, b]) => <div className="info-row" key={a}><span>{a}</span><kbd>{b}</kbd></div>)}</div></section>
        <section className="settings-group system-doctor">
          <div className="doctor-header">
            <h2>{s.doctorTitle}</h2>
            <button type="button" className="small-button" disabled={doctorLoading} onClick={runDoctor}>
              <RefreshCw size={13} className={doctorLoading ? 'spin' : ''}/>
              {doctorLoading ? s.doctorRunning : (doctorChecks ? s.doctorRerun : t.connections.runDoctor)}
            </button>
          </div>
          <div className="settings-box">
            {doctorError && <p className="doctor-error" role="alert">{doctorError}</p>}
            {doctorChecks && doctorChecks.length > 0 && (
              <ul className="doctor-list">
                {doctorChecks.map((item, idx) => {
                  const key = item.id || String(idx);
                  const status = item.status || 'ok';
                  return (
                    <li key={key} className={`doctor-item doctor-${status}`} data-status={status}>
                      <div className="doctor-item-head">
                        <span className={`doctor-badge doctor-badge-${status}`}>{status.toUpperCase()}</span>
                        <span className="doctor-summary">{item.summary}</span>
                      </div>
                      {item.fix && (
                        <div className="doctor-fix">
                          <code>{item.fix}</code>
                          <button
                            type="button"
                            className="small-button doctor-copy"
                            onClick={() => copyFix(key, item.fix)}
                          >
                            {copiedFixId === key ? <Check size={12}/> : <Copy size={12}/>}
                            {copiedFixId === key ? s.copied : s.copyFix}
                          </button>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </section>
        <section className="settings-group"><h2>{s.diagnosticsGroup}</h2><div className="settings-box"><button className="row-button" onClick={exportDiagnostics}><Download size={15}/>{s.exportDiagnostics}<ChevronRight size={14}/></button>{bridge && <button className="row-button" onClick={() => native('logs')}><ExternalLink size={15}/>{s.openLogs}<ChevronRight size={14}/></button>}</div><p className="group-description">{s.diagnosticsNote}</p></section>
      </>}
      </div>
    </div>
  );
});
