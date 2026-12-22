import React, {useCallback, useEffect, useRef, useState} from 'react';
import {ArrowUp, Download, File, Folder, LoaderCircle, RefreshCw, Upload, X} from 'lucide-react';
import {IconButton} from './Controls.jsx';
import {STRINGS} from '../i18n.js';

const ROOT_TABS = ['/Downloads', '/DCIM'];

function formatSize(bytes) {
  const num = Number(bytes);
  if (!Number.isFinite(num) || num < 0) return '';
  if (num < 1024) return `${num} B`;
  if (num < 1024 * 1024) return `${(num / 1024).toFixed(1)} KB`;
  if (num < 1024 * 1024 * 1024) return `${(num / (1024 * 1024)).toFixed(1)} MB`;
  return `${(num / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

function getParentPath(currentPath) {
  const cleaned = String(currentPath || '/').replace(/\/+$/, '');
  const idx = cleaned.lastIndexOf('/');
  if (idx <= 0) return '/';
  return cleaned.slice(0, idx);
}

function normalizeEntries(data, currentPath) {
  const raw = Array.isArray(data?.entries)
    ? data.entries
    : Array.isArray(data?.items)
      ? data.items
      : Array.isArray(data?.files)
        ? data.files
        : Array.isArray(data)
          ? data
          : [];
  const base = String(currentPath || '/').replace(/\/+$/, '');
  return raw
    .filter(Boolean)
    .map(item => {
      const name = String(item.name || item.path?.split('/').filter(Boolean).pop() || '');
      const fullPath = item.path || `${base}/${name}`;
      const isDir = Boolean(item.is_dir ?? item.isDir ?? (item.type === 'dir' || item.type === 'directory'));
      return {
        name,
        path: fullPath,
        isDir,
        size: item.size,
      };
    })
    .filter(item => item.name)
    .sort((a, b) => {
      if (a.isDir !== b.isDir) return a.isDir ? -1 : 1;
      return a.name.localeCompare(b.name, undefined, {sensitivity: 'base'});
    });
}

export function FilesModal({open, onClose, connected = false, t = STRINGS.en}) {
  const [path, setPath] = useState('/Downloads');
  const [entries, setEntries] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [uploading, setUploading] = useState(false);
  const [uploadStatus, setUploadStatus] = useState('');
  const fileInputRef = useRef(null);

  const loadFiles = useCallback(async targetPath => {
    if (!connected) {
      setEntries([]);
      setError('');
      return;
    }
    setLoading(true);
    setError('');
    try {
      const res = await fetch(`/files?path=${encodeURIComponent(targetPath)}`);
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data?.ok === false) {
        throw new Error(data?.error || data?.detail || `HTTP ${res.status}`);
      }
      setEntries(normalizeEntries(data, targetPath));
    } catch (err) {
      setEntries([]);
      setError(err?.message || 'Could not load files.');
    } finally {
      setLoading(false);
    }
  }, [connected]);

  useEffect(() => {
    if (!open) return;
    const onKey = event => {
      if (event.key === 'Escape') onClose?.();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  useEffect(() => {
    if (open && connected) {
      loadFiles(path);
    }
  }, [open, connected, path, loadFiles]);

  if (!open) return null;

  const title = t?.shell?.filesTitle || 'iPhone Files';
  const closeLabel = t?.appsModal?.close || 'Close';
  const canGoUp = !ROOT_TABS.includes(path) && path !== '/';

  async function handleUploadChange(event) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file || !connected) return;
    setUploading(true);
    setUploadStatus(`Uploading ${file.name}…`);
    setError('');
    try {
      const bytes = await file.arrayBuffer();
      const res = await fetch(`/files/upload?name=${encodeURIComponent(file.name)}`, {
        method: 'POST',
        headers: {'Content-Type': 'application/octet-stream'},
        body: bytes,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data?.ok === false) {
        throw new Error(data?.error || data?.detail || `HTTP ${res.status}`);
      }
      setUploadStatus(`Uploaded ${file.name} to /Downloads`);
      if (path === '/Downloads') {
        await loadFiles('/Downloads');
      } else {
        setPath('/Downloads');
      }
    } catch (err) {
      setUploadStatus('');
      setError(err?.message || 'Upload failed.');
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <section
        className="device-picker files-modal"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={event => event.stopPropagation()}
      >
        <div className="apps-header">
          <h2 style={{display: 'flex', alignItems: 'center', gap: 8}}>
            <Folder size={16} aria-hidden="true"/>
            <span>{title}</span>
          </h2>
          <div className="apps-header-actions">
            <IconButton
              icon={RefreshCw}
              label="Refresh"
              disabled={loading || !connected}
              onClick={() => loadFiles(path)}
            />
            <IconButton icon={X} label={closeLabel} onClick={onClose}/>
          </div>
        </div>

        <div className="files-toolbar" style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap', marginBottom: 8}}>
          <div className="files-tabs" style={{display: 'flex', alignItems: 'center', gap: 6}}>
            {ROOT_TABS.map(tab => {
              const active = path === tab || path.startsWith(`${tab}/`);
              return (
                <button
                  key={tab}
                  type="button"
                  className={active ? 'btn-primary' : 'btn-secondary'}
                  disabled={!connected}
                  onClick={() => setPath(tab)}
                >
                  {tab}
                </button>
              );
            })}
            {canGoUp && (
              <button
                type="button"
                className="btn-secondary"
                disabled={!connected}
                onClick={() => setPath(getParentPath(path))}
                title="Parent folder"
                aria-label="Parent folder"
                style={{display: 'inline-flex', alignItems: 'center', gap: 4}}
              >
                <ArrowUp size={13}/>
                <span>Up</span>
              </button>
            )}
          </div>

          <div className="files-upload">
            <input
              ref={fileInputRef}
              type="file"
              style={{display: 'none'}}
              onChange={handleUploadChange}
              disabled={!connected || uploading}
            />
            <button
              type="button"
              className="btn-secondary"
              disabled={!connected || uploading}
              onClick={() => fileInputRef.current?.click()}
              style={{display: 'inline-flex', alignItems: 'center', gap: 6}}
            >
              {uploading ? <LoaderCircle size={13} className="spin"/> : <Upload size={13}/>}
              <span>Upload</span>
            </button>
          </div>
        </div>

        <div className="files-path" style={{fontSize: 12, opacity: 0.75, marginBottom: 6}}>
          <code>{path}</code>
        </div>

        {uploadStatus && (
          <div className="files-status" role="status" style={{fontSize: 12, marginBottom: 6}}>
            {uploadStatus}
          </div>
        )}
        {error && (
          <div className="files-error" role="alert" style={{fontSize: 12, color: 'var(--danger, #e5534b)', marginBottom: 6}}>
            {error}
          </div>
        )}

        <div className="apps-list files-list">
          {!connected ? (
            <div className="apps-empty">{t?.inspector?.notConnected || 'Not connected'}</div>
          ) : loading ? (
            <div className="apps-empty" style={{display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6}}>
              <LoaderCircle size={14} className="spin"/>
              <span>Loading…</span>
            </div>
          ) : entries.length === 0 ? (
            <div className="apps-empty">Empty folder</div>
          ) : (
            entries.map(entry => (
              <div key={entry.path} className="app-row files-row">
                {entry.isDir ? (
                  <button
                    type="button"
                    className="app-item"
                    onClick={() => setPath(entry.path)}
                    title={entry.path}
                  >
                    <Folder size={15} aria-hidden="true"/>
                    <div className="app-meta">
                      <strong>{entry.name}</strong>
                    </div>
                  </button>
                ) : (
                  <>
                    <div className="app-item" style={{cursor: 'default'}}>
                      <File size={15} aria-hidden="true"/>
                      <div className="app-meta">
                        <strong>{entry.name}</strong>
                        {entry.size != null && <small>{formatSize(entry.size)}</small>}
                      </div>
                    </div>
                    <a
                      className="app-copy"
                      href={`/files/download?path=${encodeURIComponent(entry.path)}`}
                      download={entry.name}
                      title={`Download ${entry.name}`}
                      aria-label={`Download ${entry.name}`}
                    >
                      <Download size={13}/>
                    </a>
                  </>
                )}
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  );
}

export default FilesModal;
