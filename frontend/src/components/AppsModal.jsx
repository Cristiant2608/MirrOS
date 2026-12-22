import React, {useEffect, useRef, useState} from 'react';
import {Check, Copy, ExternalLink, LoaderCircle, RefreshCw, Star, X} from 'lucide-react';
import {IconButton} from './Controls.jsx';
import {STRINGS} from '../i18n.js';

const FAVORITES_KEY = 'mirros.favoriteApps';

function loadFavorites() {
  try {
    const raw = localStorage.getItem(FAVORITES_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter(id => typeof id === 'string') : [];
  } catch {
    return [];
  }
}

function AppIcon({bundleId, name}) {
  const [failed, setFailed] = useState(false);
  const initial = String(name || bundleId || '?').trim().charAt(0).toUpperCase() || '?';
  if (failed || !bundleId) {
    return <span className="app-icon app-icon-fallback" aria-hidden="true">{initial}</span>;
  }
  return (
    <span className="app-icon" aria-hidden="true">
      <img
        className="app-icon-img"
        src={`/apps/icon?bundle_id=${encodeURIComponent(bundleId)}`}
        alt=""
        loading="lazy"
        decoding="async"
        onError={() => setFailed(true)}
      />
    </span>
  );
}

export function AppsModal({apps, loadingApps, launchingApp, onLaunch, onRefresh, onClose, open = true, t = STRINGS.en}) {
  const [filter, setFilter] = useState('');
  const [copiedId, setCopiedId] = useState(null);
  const [favorites, setFavorites] = useState(loadFavorites);
  const searchRef = useRef(null);
  const s = t.appsModal;
  useEffect(() => {
    const onKey = event => { if (event.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  useEffect(() => {
    if (open) {
      searchRef.current?.focus();
    }
  }, [open]);

  function toggleFavorite(event, bundleId) {
    event.stopPropagation();
    setFavorites(prev => {
      const next = prev.includes(bundleId)
        ? prev.filter(id => id !== bundleId)
        : [...prev, bundleId];
      try {
        localStorage.setItem(FAVORITES_KEY, JSON.stringify(next));
      } catch {}
      return next;
    });
  }

  async function copyBundleId(event, bundleId) {
    event.stopPropagation();
    try {
      await navigator.clipboard?.writeText(bundleId);
      setCopiedId(bundleId);
      setTimeout(() => setCopiedId(prev => prev === bundleId ? null : prev), 1500);
    } catch {}
  }

  const query = filter.trim().toLowerCase();
  const favoriteSet = new Set(favorites);
  const filtered = apps
    .filter(app => !query || app.name.toLowerCase().includes(query) || app.bundle_id.toLowerCase().includes(query))
    .sort((a, b) => {
      const aFav = favoriteSet.has(a.bundle_id) ? 0 : 1;
      const bFav = favoriteSet.has(b.bundle_id) ? 0 : 1;
      if (aFav !== bFav) return aFav - bFav;
      return String(a.name || a.bundle_id || '').localeCompare(String(b.name || b.bundle_id || ''), undefined, {sensitivity: 'base'});
    });

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <section className="device-picker apps-modal" role="dialog" aria-modal="true" aria-label={s.aria} onClick={event => event.stopPropagation()}>
        <div className="apps-header">
          <h2>{s.title(apps.length)}</h2>
          <div className="apps-header-actions">
            {onRefresh && <IconButton icon={RefreshCw} label={s.refresh} disabled={loadingApps} onClick={onRefresh}/>}
            <IconButton icon={X} label={s.close} onClick={onClose}/>
          </div>
        </div>
        <input
          ref={searchRef}
          type="search"
          className="apps-search"
          placeholder={s.searchPlaceholder}
          aria-label={s.searchAria}
          value={filter}
          onChange={event => setFilter(event.target.value)}
          autoFocus
        />
        <div className="apps-list">
          {filtered.length === 0 ? (
            <div className="apps-empty">{s.empty}</div>
          ) : (
            filtered.map(app => {
              const busy = launchingApp === app.bundle_id;
              const copied = copiedId === app.bundle_id;
              const isFavorite = favoriteSet.has(app.bundle_id);
              const favLabel = isFavorite ? (s.unfavorite || 'Unpin favorite') : (s.favorite || 'Pin to top');
              return (
                <div key={app.bundle_id} className={`app-row ${isFavorite ? 'is-favorite' : ''}`}>
                  <button
                    type="button"
                    className={`app-favorite ${isFavorite ? 'is-favorite' : ''}`}
                    title={favLabel}
                    aria-label={favLabel}
                    aria-pressed={isFavorite}
                    onClick={event => toggleFavorite(event, app.bundle_id)}
                  >
                    <Star size={13} fill={isFavorite ? 'currentColor' : 'none'}/>
                  </button>
                  <button
                    type="button"
                    className="app-item"
                    disabled={Boolean(launchingApp)}
                    onClick={() => onLaunch(app)}
                    title={s.openOnIphone(app.name)}
                  >
                    <AppIcon bundleId={app.bundle_id} name={app.name}/>
                    <div className="app-meta">
                      <strong>{app.name}</strong>
                      <small>{app.bundle_id}</small>
                    </div>
                    {app.version && <span className="app-version">v{app.version}</span>}
                    {busy ? <LoaderCircle size={14} className="spin"/> : <ExternalLink size={14}/>}
                  </button>
                  <button
                    type="button"
                    className="app-copy"
                    title={copied ? s.copied : s.copyId(app.bundle_id)}
                    aria-label={s.copyAria(app.name)}
                    onClick={event => copyBundleId(event, app.bundle_id)}
                  >
                    {copied ? <Check size={13}/> : <Copy size={13}/>}
                  </button>
                </div>
              );
            })
          )}
        </div>
      </section>
    </div>
  );
}
