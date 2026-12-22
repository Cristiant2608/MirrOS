import React from 'react';
import {
  Smartphone, Minus, X, Maximize2, Volume2, VolumeX, Mouse, Keyboard, Scan,
  ExternalLink, ChevronRight, Download,
} from 'lucide-react';
import {IconButton, Logo, RecordButton, RecordingBadge} from './Controls.jsx';
import {FrameRate} from './FrameRate.jsx';
import {InspectorContent} from './InspectorContent.jsx';
import {resolveBatteryIcon} from '../battery.mjs';
import {SUPPORTED_LANGS, translateBackendText} from '../i18n.js';

const LANG_OPTIONS = Array.isArray(SUPPORTED_LANGS) && SUPPORTED_LANGS.length
  ? SUPPORTED_LANGS
  : [['en', 'EN', 'English'], ['es', 'ES', 'Español']];

export function StudioShell({
  state, connected, live, cameraLive, isDisplaying, statusLabel,
  battery, batteryIcons, sections, tab, setTab, currentSection,
  switchMode, recording, recordingDuration, recordingBytes = 0, toggleRecording,
  lang, toggleLang, bridge, native, videoMode, videoQuality,
  frames, dimensions, keyboard, audioEnabled, preview,
  inspectorProps, modals, notice, t, connectionButton, quality, videoMetrics,
}) {
  const SectionIcon = currentSection[0];
  const currentLang = LANG_OPTIONS.find(([code]) => code === lang) || [lang || 'en', String(lang || 'en').toUpperCase(), lang || 'en'];
  const qualityLabels = {
    excellent: t.shell?.qualityExcellent || 'Excellent',
    good: t.shell?.qualityGood || 'Good',
    fair: t.shell?.qualityFair || 'Fair',
    poor: t.shell?.qualityPoor || 'Poor',
  };
  const qualityTooltip = quality
    ? [
        qualityLabels[quality.tier] || quality.tier,
        videoMetrics?.p95LatencyMs != null ? `p95 ${Math.round(videoMetrics.p95LatencyMs)} ms` : null,
        videoMetrics ? `stalls ${videoMetrics.stalls250ms ?? 0}` : null,
        videoMetrics ? `drops ${videoMetrics.droppedFrames ?? 0}` : null,
      ].filter(Boolean).join(' · ')
    : '';

  function toggleFullscreen() {
    if (bridge) native('fullscreen');
    else if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    else document.documentElement.requestFullscreen().catch(() => {});
  }

  return (
    <div className="studio">
      <aside className="sidebar">
        <div className="sidebar-brand"><Logo/></div>
        <div className="sidebar-label">{t.studio.deviceHeader}</div>
        <div className={`sidebar-device ${connected ? 'connected' : ''}`}>
          <div className="device-avatar"><Smartphone size={20}/></div>
          <div>
            <strong>{state.device?.name || 'iPhone'}</strong>
            {state.device?.model && <small className="device-model-label">{state.device.model}</small>}
            <small><i/>{statusLabel}{connected && battery && battery.capacity !== null ? ` · ${battery.capacity}%` : ''}</small>
          </div>
        </div>
        <div className="sidebar-label">{t.studio.controlsHeader}</div>
        <nav aria-label={t.studio.sectionsAria}>
          {sections.map(([Icon, id, label]) => (
            <button
              key={id}
              className={tab === id ? 'selected' : ''}
              aria-current={tab === id ? 'page' : undefined}
              onClick={() => setTab(id)}
            >
              <Icon size={17}/>
              <span>{label}</span>
              {tab === id && <span className="nav-dot"/>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          {bridge && ['disponible','lista','manual','descargando'].includes(state.update?.phase) &&
            <button className="floating-launch update-launch" title={t.inspector.updatesGroup} aria-label={t.inspector.updatesGroup} onClick={() => setTab('help')}>
              <Download size={16}/><span>{state.update.phase === 'lista' ? t.inspector.restartAndUpdate : t.inspector.updatesGroup}
                {state.update.phase === 'descargando' ? ' · ' + state.update.progress + '%' : ' · ' + state.update.version}
              </span>
            </button>}
          <button className="floating-launch" onClick={() => switchMode('phone')}>
            <ExternalLink size={16}/>
            <span>{t.studio.phoneOnlyBtn}</span>
          </button>
          <div className="sidebar-app-info">
            <span>Mirros</span>
            <span>{state.version || '—'} · {connected ? (state.device?.connection || t.status.connected) : 'USB / Wi-Fi'}</span>
          </div>
        </div>
      </aside>
      <div className="workspace">
        <header className="toolbar">
          <div className="toolbar-title">
            <strong>{state.device?.name || 'iPhone'}</strong>
            {state.device?.model && <span className="device-model-badge">{state.device.model}</span>}
            <ChevronRight size={14}/>
            <span>{currentSection[2]}</span>
          </div>
          {connectionButton}
          {recording && <RecordingBadge duration={recordingDuration} bytes={recordingBytes} onStop={toggleRecording} t={t}/>}
          {connected && battery && battery.capacity !== null && (
            <div
              className={`battery-pill ${battery.charging ? 'is-charging' : ''} ${battery.capacity <= 20 ? 'is-low' : ''}`}
              title={t.preview.batteryTitle(battery.capacity, battery.charging)}
              aria-label={t.preview.batteryAria(battery.capacity, battery.charging)}
            >
              {React.createElement(resolveBatteryIcon(batteryIcons, battery.capacity, battery.charging), {size: 15})}
              <span>{battery.capacity}%</span>
            </div>
          )}
          <div className="window-actions">
            <button
              type="button"
              className="small-button lang-badge"
              title={`${t.controls.switchLang} (${currentLang[2]})`}
              aria-label={`${t.controls.switchLang}: ${currentLang[2]}`}
              onClick={toggleLang}
            >
              {currentLang[1]}
            </button>
            <RecordButton recording={recording} recordingDuration={recordingDuration} recordingBytes={recordingBytes} disabled={!isDisplaying && !recording} onClick={toggleRecording} t={t}/>
            <IconButton icon={Scan} label={t.controls.fullscreen} onClick={toggleFullscreen}/>
            <IconButton icon={Minus} label={t.controls.minimize} onClick={() => native('minimize')}/>
            <IconButton icon={Maximize2} label={t.controls.maximize} onClick={() => native('maximize')}/>
            <IconButton icon={X} label={t.controls.quit} className="close-button" onClick={() => native('close')}/>
          </div>
        </header>
        <div className="workspace-content">
          <section className="viewer" aria-label={t.studio.viewerAria}>
            <div className="viewer-heading">
              <div className="viewer-heading-status">
                <span className={`connection-pill ${connected ? 'connected' : ''}`}>
                  <i/>{connected ? (state.device?.connection === 'USB' ? t.status.usbConnected : state.device?.connection || t.status.connected) : statusLabel}
                </span>
                {connected && quality && (
                  <span className={`quality-pill is-${quality.tier}`} title={qualityTooltip} aria-label={qualityTooltip}>
                    <i/>{qualityLabels[quality.tier] || quality.tier}
                  </span>
                )}
              </div>
              <span className="stream-info">
                {live ? (
                  <>
                    {videoMode && (
                      <span
                        className={`engine-badge ${videoMode}`}
                        title={videoMode === 'software' ? t.studio.softwareDecodeTitle : t.studio.hevcDecodeTitle}
                      >
                        {videoMode === 'software' ? t.studio.compatibleBadge(t.studio.qualityNames[videoQuality] || 'Soft') : 'HEVC'}
                      </span>
                    )}
                    <FrameRate frames={frames}/> · {dimensions.width} × {dimensions.height}
                  </>
                ) : cameraLive ? (
                  <>
                    <span className="engine-badge detail" title={t.studio.cameraBadgeTitle}>{t.studio.cameraBadge}</span> · {t.studio.dvtLive}
                  </>
                ) : t.studio.liveView}
              </span>
            </div>
            {preview}
            <div className="viewer-hints">
              <span><Mouse size={13}/>{t.studio.hintClickDrag}</span>
              <span><Scan size={13}/>{t.studio.hintScroll}</span>
              <span><Keyboard size={13}/>{keyboard ? t.studio.hintKeyboardActive : t.studio.hintClickToType}</span>
            </div>
          </section>
          <aside className="inspector" aria-label={currentSection[2]}>
            <div className="inspector-heading">
              <span className="section-symbol"><SectionIcon size={20}/></span>
              <div>
                <h1>{currentSection[2]}</h1>
                <p>{t.sections[tab][1]}</p>
              </div>
            </div>
            <InspectorContent {...inspectorProps}/>
          </aside>
        </div>
        <footer className="statusbar">
          <span className={state.phase === 'error' ? 'error-text' : ''}>
            <i className={connected ? 'connected' : ''}/>
            {connected ? [state.device?.name || 'iPhone', t.status.connected, state.device?.connection].filter(Boolean).join(' · ') : translateBackendText(state.message, lang)}
          </span>
          <span>
            {audioEnabled ? <Volume2 size={12}/> : <VolumeX size={12}/>}
            {t.status.pcAudio(audioEnabled)}
          </span>
        </footer>
      </div>
      {modals}
      {notice && <div className="toast" role="status">{notice}</div>}
    </div>
  );
}
