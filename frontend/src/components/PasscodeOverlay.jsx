import React, {useEffect} from 'react';
import {X} from 'lucide-react';

const KEYPAD_CELLS = ['1', '2', '3', '4', '5', '6', '7', '8', '9', null, '0', 'backspace'];

export function PasscodeOverlay({open, onClose, onDigit, onBackspace, t}) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = event => {
      if (event.key === 'Escape') {
        event.preventDefault();
        onClose?.();
      } else if (/^[0-9]$/.test(event.key) && !event.ctrlKey && !event.metaKey && !event.altKey) {
        event.preventDefault();
        onDigit?.(event.key);
      } else if (event.key === 'Backspace') {
        event.preventDefault();
        onBackspace?.();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose, onDigit, onBackspace]);

  if (!open) return null;

  const title = t?.shell?.passcodeKeypad || 'Passcode keypad';
  const hint = t?.shell?.passcodeHint || 'Enter iPhone passcode via keyboard';
  const closeLabel = t?.appsModal?.close || 'Close';

  return (
    <div
      className="passcode-overlay"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={() => onClose?.()}
    >
      <div className="passcode-card" onClick={event => event.stopPropagation()}>
        <div className="passcode-header">
          <span className="passcode-title">{title}</span>
          <button
            type="button"
            className="passcode-close"
            onClick={() => onClose?.()}
            aria-label={closeLabel}
            title={closeLabel}
          >
            <X size={14}/>
          </button>
        </div>
        <p className="passcode-hint">{hint}</p>
        <div className="passcode-grid">
          {KEYPAD_CELLS.map((cell, index) => {
            if (cell === null) {
              return <span key={`empty-${index}`} className="passcode-spacer" aria-hidden="true"/>;
            }
            if (cell === 'backspace') {
              return (
                <button
                  key="backspace"
                  type="button"
                  className="passcode-key passcode-key-backspace"
                  onClick={() => onBackspace?.()}
                  aria-label="Backspace"
                  title="Backspace"
                >
                  ⌫
                </button>
              );
            }
            return (
              <button
                key={cell}
                type="button"
                className="passcode-key"
                onClick={() => onDigit?.(String(cell))}
              >
                {cell}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}

export default PasscodeOverlay;
