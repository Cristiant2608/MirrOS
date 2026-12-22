import React from 'react';
import {ResizeHandles} from './Controls.jsx';
import {SUPPORTED_LANGS} from '../i18n.js';

const LANG_OPTIONS = Array.isArray(SUPPORTED_LANGS) && SUPPORTED_LANGS.length
  ? SUPPORTED_LANGS
  : [['en', 'EN', 'English'], ['es', 'ES', 'Español']];

export function FloatingShell({connectionButton, connectionCenter, appsModal, audioStatus, preview, bridge, notice, lang = 'en', toggleLang, quality, videoMetrics, cleanFeed, t}) {
  const currentLang = LANG_OPTIONS.find(([code]) => code === lang) || [lang, String(lang || 'en').toUpperCase(), lang];
  const qualityLabels = {
    excellent: t?.shell?.qualityExcellent || 'Excellent',
    good: t?.shell?.qualityGood || 'Good',
    fair: t?.shell?.qualityFair || 'Fair',
    poor: t?.shell?.qualityPoor || 'Poor',
  };
  const qualityTooltip = quality
    ? [
        qualityLabels[quality.tier] || quality.tier,
        videoMetrics?.p95LatencyMs != null ? `p95 ${Math.round(videoMetrics.p95LatencyMs)} ms` : null,
        videoMetrics ? `stalls ${videoMetrics.stalls250ms ?? 0}` : null,
        videoMetrics ? `drops ${videoMetrics.droppedFrames ?? 0}` : null,
      ].filter(Boolean).join(' · ')
    : '';
  return (
    <div className={`floating-app ${cleanFeed ? 'is-clean-feed' : ''}`} data-audio-status={audioStatus}>
      {preview}
      {!cleanFeed && (connectionButton || toggleLang) && (
        <div className="floating-top-bar">
          {connectionButton && (
            <span className={`floating-connection-wrap ${quality ? `has-quality is-${quality.tier}` : ''}`} title={qualityTooltip || undefined}>
              {connectionButton}
              {quality && (
                <span
                  className={`floating-quality-dot is-${quality.tier}`}
                  title={qualityTooltip}
                  aria-label={qualityTooltip}
                  onClick={connectionButton?.props?.onClick}
                />
              )}
            </span>
          )}
          {toggleLang && (
            <button
              type="button"
              className="floating-lang-badge"
              title={`${t?.controls?.switchLang || 'Switch language'} (${currentLang[2]})`}
              aria-label={`${t?.controls?.switchLang || 'Switch language'}: ${currentLang[2]}`}
              onClick={toggleLang}
            >
              {currentLang[1]}
            </button>
          )}
        </div>
      )}
      {connectionCenter}
      {appsModal}
      {bridge && <ResizeHandles t={t}/>}
      {notice && <div className="floating-notice" role="status">{notice}</div>}
    </div>
  );
}
