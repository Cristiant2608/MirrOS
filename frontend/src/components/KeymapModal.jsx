import React, {useEffect, useState} from 'react';
import {Gamepad2, Plus, RotateCcw, Trash2, X} from 'lucide-react';
import {IconButton} from './Controls.jsx';
import {STRINGS} from '../i18n.js';
import {DEFAULT_KEYMAP_BINDINGS, normalizeBinding} from '../keymap.mjs';

export function KeymapModal({open, onClose, keymap, onChange, t = STRINGS.en}) {
  const [capturing, setCapturing] = useState(false);
  const [codeInput, setCodeInput] = useState('');
  const [xInput, setXInput] = useState('0.50');
  const [yInput, setYInput] = useState('0.50');

  const current = {
    enabled: Boolean(keymap?.enabled),
    bindings: Array.isArray(keymap?.bindings) ? keymap.bindings : DEFAULT_KEYMAP_BINDINGS,
  };

  useEffect(() => {
    if (!open) {
      setCapturing(false);
      return;
    }
    const onKeyDown = event => {
      if (capturing) {
        event.preventDefault();
        event.stopPropagation();
        if (event.code) {
          setCodeInput(event.code);
        }
        setCapturing(false);
        return;
      }
      if (event.key === 'Escape') {
        onClose?.();
      }
    };
    window.addEventListener('keydown', onKeyDown, true);
    return () => window.removeEventListener('keydown', onKeyDown, true);
  }, [open, capturing, onClose]);

  if (!open) return null;

  const title = t?.shell?.keymap || 'Touch Keymap';
  const activeLabel = t?.shell?.keymapActive || 'Keymap Active';
  const closeLabel = t?.appsModal?.close || 'Close';

  function emit(next) {
    onChange?.({
      enabled: Boolean(next.enabled),
      bindings: next.bindings,
    });
  }

  function handleToggleEnabled() {
    emit({...current, enabled: !current.enabled});
  }

  function handleDelete(code) {
    emit({
      ...current,
      bindings: current.bindings.filter(b => b.code !== code),
    });
  }

  function handleAdd(event) {
    event.preventDefault();
    const binding = normalizeBinding({
      code: codeInput,
      x: parseFloat(xInput),
      y: parseFloat(yInput),
    });
    if (!binding) return;
    const filtered = current.bindings.filter(b => b.code !== binding.code);
    emit({...current, bindings: [...filtered, binding]});
    setCodeInput('');
  }

  function handleReset() {
    emit({
      ...current,
      bindings: DEFAULT_KEYMAP_BINDINGS.map(b => ({...b})),
    });
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <section
        className="device-picker keymap-modal"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={event => event.stopPropagation()}
      >
        <div className="apps-header">
          <h2 style={{display: 'flex', alignItems: 'center', gap: 8}}>
            <Gamepad2 size={16} aria-hidden="true"/>
            <span>{title}</span>
          </h2>
          <div className="apps-header-actions">
            <IconButton icon={X} label={closeLabel} onClick={onClose}/>
          </div>
        </div>

        <label className="keymap-toggle-row" style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 0', cursor: 'pointer'}}>
          <span>{activeLabel}</span>
          <input
            type="checkbox"
            checked={current.enabled}
            onChange={handleToggleEnabled}
            aria-label={activeLabel}
          />
        </label>

        <div className="keymap-list" style={{display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 260, overflowY: 'auto', margin: '8px 0'}}>
          {current.bindings.length === 0 ? (
            <div className="apps-empty">No key bindings configured.</div>
          ) : (
            current.bindings.map(binding => (
              <div
                key={binding.code}
                className="keymap-row"
                style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, padding: '6px 8px', borderRadius: 6}}
              >
                <div className="keymap-row-code" style={{display: 'flex', alignItems: 'center', gap: 8, minWidth: 0}}>
                  <kbd>{binding.code}</kbd>
                  {binding.label && binding.label !== binding.code && (
                    <small style={{opacity: 0.75}}>{binding.label}</small>
                  )}
                </div>
                <div className="keymap-row-coords" style={{display: 'flex', alignItems: 'center', gap: 10}}>
                  <code>X: {Number(binding.x).toFixed(2)}</code>
                  <code>Y: {Number(binding.y).toFixed(2)}</code>
                  <button
                    type="button"
                    className="app-copy"
                    title={`Remove ${binding.code}`}
                    aria-label={`Remove ${binding.code}`}
                    onClick={() => handleDelete(binding.code)}
                  >
                    <Trash2 size={13}/>
                  </button>
                </div>
              </div>
            ))
          )}
        </div>

        <form
          className="keymap-add-row"
          onSubmit={handleAdd}
          style={{display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 6, marginTop: 10}}
        >
          <button
            type="button"
            className="btn-secondary"
            onClick={() => setCapturing(prev => !prev)}
          >
            {capturing ? 'Press a key…' : 'Capture key'}
          </button>
          <input
            type="text"
            className="apps-search"
            style={{flex: '1 1 110px', margin: 0}}
            placeholder="KeyW, Space…"
            aria-label="Key code"
            value={codeInput}
            onChange={event => setCodeInput(event.target.value)}
          />
          <input
            type="number"
            min="0.02"
            max="0.98"
            step="0.01"
            style={{width: 68}}
            aria-label="X coordinate"
            title="X (0.02..0.98)"
            value={xInput}
            onChange={event => setXInput(event.target.value)}
          />
          <input
            type="number"
            min="0.02"
            max="0.98"
            step="0.01"
            style={{width: 68}}
            aria-label="Y coordinate"
            title="Y (0.02..0.98)"
            value={yInput}
            onChange={event => setYInput(event.target.value)}
          />
          <button type="submit" className="btn-primary" disabled={!codeInput.trim()} style={{display: 'inline-flex', alignItems: 'center', gap: 4}}>
            <Plus size={14}/>
            <span>Add</span>
          </button>
        </form>

        <div className="keymap-footer" style={{display: 'flex', justifyContent: 'flex-end', marginTop: 12}}>
          <button type="button" className="btn-secondary" onClick={handleReset} style={{display: 'inline-flex', alignItems: 'center', gap: 6}}>
            <RotateCcw size={13}/>
            <span>Reset defaults</span>
          </button>
        </div>
      </section>
    </div>
  );
}

export default KeymapModal;
