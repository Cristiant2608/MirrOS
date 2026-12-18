import React from 'react';
import {ChevronRight, Download, ExternalLink, RefreshCw} from 'lucide-react';
import {translateBackendText} from '../i18n.js';

export function UpdatePanel({state, recording, native, lang, t}) {
  const s = t.inspector;
  const {phase, version, progress, managed, message} = state.update || {};
  const downloading = phase === 'descargando';
  const ready = phase === 'lista';
  const manual = phase === 'manual' || phase === 'pendiente';
  const busy = downloading || phase === 'comprobando' || phase === 'instalando';
  const description = ready ? (recording ? s.updateRecording : s.updateReady)
    : manual ? s.updateManual : phase === 'instalando' ? s.restartAndUpdate
    : translateBackendText(message || 'Automatically checks for releases published on GitHub.', lang);
  return <section className="settings-group">
    <h2>{s.updatesGroup}</h2>
    <div className="settings-box">
      <div className="info-row"><span>{s.installedVersion}</span><strong>{state.version || '—'}</strong></div>
      {phase === 'disponible' && <button className="row-button" onClick={() => native('updatesDownload')}>
        <Download size={15}/>{s.downloadVersion(version)}<ChevronRight size={14}/>
      </button>}
      {ready && <button className="row-button" disabled={recording} onClick={() => native('updatesInstall')}>
        <RefreshCw size={15}/>{s.restartAndUpdate} · {version}<ChevronRight size={14}/>
      </button>}
      {!ready && phase !== 'disponible' && !busy && <button className="row-button" onClick={() => native('updatesCheck')}>
        <RefreshCw size={15}/>{s.checkUpdates}<ChevronRight size={14}/>
      </button>}
      {(manual || phase === 'error') && <button className="row-button" onClick={() => native('updatesReleases')}>
        <ExternalLink size={15}/>{s.updateReleases}<ChevronRight size={14}/>
      </button>}
    </div>
    {downloading && <progress style={{width:'100%'}} aria-label={s.updatesGroup} value={progress} max="100"/>}
    <p className="group-description" role="status">{description}{downloading && ' ' + progress + '%'}</p>
    {managed && <p className="group-description">{s.updateManaged}</p>}
  </section>;
}
