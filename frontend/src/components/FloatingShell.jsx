import React from 'react';
import {ResizeHandles} from './Controls.jsx';
import {SUPPORTED_LANGS} from '../i18n.js';

const LANG_OPTIONS = Array.isArray(SUPPORTED_LANGS) && SUPPORTED_LANGS.length
  ? SUPPORTED_LANGS
  : [['en', 'EN', 'English'], ['es', 'ES', 'Español']];

export function FloatingShell({connectionCenter, appsModal, audioStatus, preview, bridge, notice, lang = 'en', toggleLang, cleanFeed, t}) {
  const currentLang = LANG_OPTIONS.find(([code]) => code === lang) || [lang, String(lang || 'en').toUpperCase(), lang];
  return (
    <div className={`floating-app ${cleanFeed ? 'is-clean-feed' : ''}`} data-audio-status={audioStatus} data-lang={currentLang[0]} data-has-lang-toggle={Boolean(toggleLang)}>
      {preview}
      {connectionCenter}
      {appsModal}
      {bridge && <ResizeHandles t={t}/>}
      {notice && <div className="floating-notice" role="status">{notice}</div>}
    </div>
  );
}
