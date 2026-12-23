import React, {useState} from 'react';
import {Check, ChevronRight, Copy, Download, ExternalLink, RefreshCw} from 'lucide-react';
import {UpdatePanel} from './UpdatePanel.jsx';

export function InspectorHelpTab({bridge, state, recording, native, exportDiagnostics, lang, t, s}) {
  const [doctorChecks, setDoctorChecks] = useState(null);
  const [doctorLoading, setDoctorLoading] = useState(false);
  const [doctorError, setDoctorError] = useState('');
  const [copiedFixId, setCopiedFixId] = useState(null);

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

  return (
    <>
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
    </>
  );
}
