import React, {Suspense, lazy, useEffect, useRef, useState} from 'react';
import {Smartphone, Pin, Minus, X, Maximize2, Home, LockKeyhole, Volume2, VolumeX, Camera, CameraOff, Play, ArrowLeft, ArrowRight, Palette, Clipboard, ExternalLink, ChevronRight, Cable, Wifi, CircleHelp, GripHorizontal, Monitor, LoaderCircle, RotateCw, ChevronLeft, LogOut, Moon, Sun, Layers, Battery, BatteryCharging, BatteryLow, BatteryMedium, BatteryFull, SlidersHorizontal, Bell, Languages, Keyboard, MoreHorizontal, Scan, Gauge, Headphones, PanelLeft, ScanText, FolderOpen, Gamepad2, Eye, EyeOff} from 'lucide-react';
import {post} from './transport.js';
import {bridge, native, setWindowOpacity} from './bridge.js';
import {keyUsages} from './input.js';
import {resolveBatteryIcon} from './battery.mjs';
import {devicePoint, rotateDevice} from './orientation.js';
import {useLanguage, translateBackendText} from './i18n.js';
import {fileToPngBytes} from './clipboardImage.js';
import {useVideoPreferences} from './hooks/useVideoPreferences.js';
import {useConnection} from './hooks/useConnection.js';
import {useAudio} from './hooks/useAudio.js';
import {usePhoneVideo} from './hooks/usePhoneVideo.js';
import {usePhoneInput} from './hooks/usePhoneInput.js';
import {useRecording} from './hooks/useRecording.js';
import {useDeviceSync} from './hooks/useDeviceSync.js';
import {IconButton, RecordButton, RecordingBadge} from './components/Controls.jsx';
import {FloatingShell} from './components/FloatingShell.jsx';
import {StudioShell} from './components/StudioShell.jsx';
import PasscodeOverlay from './components/PasscodeOverlay.jsx';
import './style.css';
import {ConnectionButton, ConnectionCenter} from './components/ConnectionCenter.jsx';
import {connectionLabel, connectionQuality} from './connections.mjs';
import {loadKeymapState, saveKeymapState, findKeyBinding, resolveProfileForApp} from './keymap.mjs';
import {bezelCornerRadius} from './bezel.mjs';

const AppsModal = lazy(() => import('./components/AppsModal.jsx').then(m => ({default: m.AppsModal})));
const KeymapModal = lazy(() => import('./components/KeymapModal.jsx'));
const FilesModal = lazy(() => import('./components/FilesModal.jsx'));

const BATTERY_ICONS = {Battery, BatteryCharging, BatteryLow, BatteryMedium, BatteryFull};
const SECTION_DEFS = [[Smartphone, 'phone'], [Volume2, 'audio'], [Clipboard, 'clipboard'], [Palette, 'appearance'], [CircleHelp, 'help']];
const DROP_IMAGE_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp']);
const stripIpcError = err => (err?.message || '').replace(/^Error invoking remote method '[^']+': Error: /, '');

export default function App() {
  const {lang, setLang, toggleLang, t} = useLanguage();
  const platformLabel = navigator.userAgent.includes('Windows') ? 'Windows' : navigator.userAgent.includes('Linux') ? 'Linux' : t.yourSystem;
  const sections = SECTION_DEFS.map(([Icon, id]) => [Icon, id, t.sections[id][0]]);
  const [state, setState] = useConnection();
  const [connectionsOpen, setConnectionsOpen] = useState(false);
  const openConnections = () => setConnectionsOpen(true);
  useEffect(() => { if ((state.phase === 'seleccion' && !state.transportPrompt) || state.connectionsRequest) setConnectionsOpen(true); }, [state.phase, state.transportPrompt, state.connectionsRequest]);
  const [tab, setTab] = useState('phone'), [notice, setNotice] = useState('');
  const [keyboard, setKeyboard] = useState(false), [text, setText] = useState('');
  const [sendingText, setSendingText] = useState(false), [textError, setTextError] = useState('');
  const textDialog = useRef(null), textSendLock = useRef(false), composingText = useRef(false);
  const [sensitivity, setSensitivity] = useState(() => Number(localStorage.getItem('sensibilidad') || 1));
  const [pointer, setPointer] = useState(() => ({shape: localStorage.getItem('puntero-forma') || 'flecha', color: localStorage.getItem('puntero-color') || '#ffffff', size: Number(localStorage.getItem('puntero-tamano') || 100)}));
  const pointerNode = useRef(null), canvasRectRef = useRef(null), pointerRaf = useRef(null), pointerPending = useRef(null);
  const canvas = useRef(null), stage = useRef(null), clipboardLock = useRef(false);
  const [phoneSize, setPhoneSize] = useState({width: 280, height: 610});
  const [rotating, setRotating] = useState(false), [clipboardBusy, setClipboardBusy] = useState(false), [dropActive, setDropActive] = useState(false);
  const {videoQuality, setVideoQuality, forceSoftware, setForceSoftware} = useVideoPreferences();
  const [showApps, setShowApps] = useState(false), [deviceApps, setDeviceApps] = useState([]);
  const [loadingApps, setLoadingApps] = useState(false), [launchingApp, setLaunchingApp] = useState(null), [activeAppId, setActiveAppId] = useState('');
  const [moreOpen, setMoreOpen] = useState(false), [passcodeOpen, setPasscodeOpen] = useState(false), [filesOpen, setFilesOpen] = useState(false), [keymapOpen, setKeymapOpen] = useState(false), [cleanFeed, setCleanFeed] = useState(false);
  const [keymap, setKeymap] = useState(loadKeymapState);
  const updateKeymap = next => setKeymap(prev => { const val = typeof next === 'function' ? next(prev) : next; saveKeymapState(val); return val; });
  const [floatingOpacity, setFloatingOpacity] = useState(() => { const v = Number(localStorage.getItem('mirros.floatingOpacity')); return Number.isFinite(v) && v >= 0.35 && v <= 1 ? v : 1; });
  const [dockPosition, setDockPosition] = useState(() => { const v = localStorage.getItem('mirros.dockPosition'); return ['right', 'left', 'bottom'].includes(v) ? v : 'right'; });
  const cycleDockPosition = () => setDockPosition(prev => { const next = {right: 'left', left: 'bottom', bottom: 'right'}[prev] || 'right'; localStorage.setItem('mirros.dockPosition', next); return next; });
  const moreRef = useRef(null);

  const floating = state.mode === 'phone', connected = state.phase === 'conectado', controlsVisible = state.controlsVisible !== false;
  useEffect(() => { if (!connected) setDropActive(false); }, [connected]);
  useEffect(() => { localStorage.setItem('mirros.floatingOpacity', String(floatingOpacity)); setWindowOpacity(floating ? floatingOpacity : 1); }, [floating, floatingOpacity]);

  const sync = useDeviceSync({connected, canvas, state, videoQuality, bridge, native, setNotice, t});
  const {battery, lockState, mediaPaused, mediaPauseReason, mediaBusy, toggleMediaPause, screenDimActive, triggerScreenDim, cameraLive} = sync;
  useEffect(() => { if (!connected || !lockState?.lockScreenVisible) setPasscodeOpen(false); }, [connected, lockState?.lockScreenVisible]);
  const {audioEnabled, audioStatus, volume, setVolume, toggleAudio, getAudioStream} = useAudio(connected && !mediaPaused);
  const {dimensions, frames, live, videoStatus, rotation, video, videoMode, videoMetrics} = usePhoneVideo(canvas, connected && !mediaPaused, floating, videoQuality, forceSoftware, state);
  const {recording, recordingDuration, recordingBytes, recordingFormat, setRecordingFormat, recordingQuality, setRecordingQuality, recordingIncludeAudio, setRecordingIncludeAudio, toggleRecording} = useRecording({canvas, connected, live, cameraLive, getAudioStream, bridge, native, setNotice, t});

  useEffect(() => { if (bridge) Promise.resolve(native('recordingActive', recording)).catch(() => {}); }, [recording]);
  const toggleFullscreen = () => (bridge ? native('fullscreen') : document.fullscreenElement ? document.exitFullscreen().catch(() => {}) : document.documentElement.requestFullscreen().catch(() => {}));
  const shortcutRef = useRef({});
  function openTextDialog() { if (connected && textDialog.current && !textDialog.current.open) { setTextError(''); textDialog.current.showModal(); } }
  const shortcuts = {text: 'T', record: 'R', dim: 'D', ...state.shortcuts};
  shortcutRef.current = {connected, cleanFeed, screenDimActive, triggerScreenDim, toggleRecording, openTextDialog, loadDeviceApps, hasApps: deviceApps.length > 0, shortcuts};
  useEffect(() => {
    const handleKeyDown = event => {
      if (event.key === 'F11') { event.preventDefault(); toggleFullscreen(); return; }
      if (event.key === 'Escape' && shortcutRef.current.cleanFeed) { event.preventDefault(); setCleanFeed(false); return; }
      if (event.isComposing) return;
      const tag = event.target?.tagName?.toLowerCase();
      if (tag === 'input' || tag === 'textarea' || event.target?.isContentEditable || !(event.ctrlKey || event.metaKey)) return;
      const key = event.key?.toLowerCase(), sc = shortcutRef.current.shortcuts;
      if (!event.shiftKey) {
        if ((key === 'k' || event.code === 'KeyK') && shortcutRef.current.connected) { event.preventDefault(); setShowApps(true); if (!shortcutRef.current.hasApps) shortcutRef.current.loadDeviceApps(); }
        return;
      }
      const match = letter => key === letter.toLowerCase() || event.code === `Key${letter}`;
      if (match(sc.text) && shortcutRef.current.connected) { event.preventDefault(); shortcutRef.current.openTextDialog(); }
      else if (match(sc.record)) { event.preventDefault(); shortcutRef.current.toggleRecording(); }
      else if ((match(sc.dim) || (sc.dim === 'D' && event.code === 'KeyD')) && shortcutRef.current.connected) { event.preventDefault(); shortcutRef.current.triggerScreenDim(shortcutRef.current.screenDimActive ? 'restore' : 'dim'); }
      else if (match('C')) { event.preventDefault(); setCleanFeed(v => !v); }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  async function runGesture(kind, noticeText, fallbackPath) {
    if (!connected) return;
    try {
      if (input.current?.swipe) await input.current.swipe(kind);
      else if (fallbackPath) await post(fallbackPath, {});
      setNotice(noticeText);
    } catch (error) { setNotice(error.message); }
  }
  const appSwitcher = () => runGesture('switcher', t.notices.appSwitcher, '/app-switcher');
  const controlCenterSwipe = () => runGesture('controlCenter', t.notices.controlCenter);
  const notificationsSwipe = () => runGesture('notifications', t.notices.notifications);

  async function loadDeviceApps() {
    if (!connected || loadingApps) return;
    setLoadingApps(true);
    try {
      const res = await fetch('/apps'); if (!res.ok) throw new Error(t.notices.appsLoadFailed);
      const data = await res.json(); setDeviceApps(Array.isArray(data) ? data : []); setShowApps(true);
    } catch (err) { setNotice(err.message); } finally { setLoadingApps(false); }
  }
  async function launchDeviceApp(app) {
    if (!connected || launchingApp) return;
    setLaunchingApp(app.bundle_id);
    try { await post('/apps/launch', {bundle_id: app.bundle_id}); setActiveAppId(app.bundle_id); setShowApps(false); setNotice(t.notices.launchingApp(app.name)); }
    catch (err) { setNotice(err.message); } finally { setLaunchingApp(null); }
  }
  async function exportDiagnostics() {
    try {
      if (bridge) { const msg = await native('diagnostics'); if (msg) setNotice(translateBackendText(msg, lang)); return; }
      const res = await fetch('/diagnostics'); if (!res.ok) throw new Error(t.notices.diagnosticsFailed);
      const url = URL.createObjectURL(new Blob([JSON.stringify(await res.json(), null, 2) + '\n'], {type: 'application/json'}));
      Object.assign(document.createElement('a'), {download: 'mirros-diagnostics.json', href: url}).click();
      setTimeout(() => URL.revokeObjectURL(url), 1000); setNotice(t.notices.diagnosticsExported);
    } catch (error) { setNotice(stripIpcError(error)); }
  }
  async function rotatePhone() {
    if (!connected || rotating) return;
    setRotating(true); video.current?.rotateView();
    try { const r = await rotateDevice(); if (r.currentDeviceOrientation === 'portrait') setNotice(t.notices.rotatedPortraitKept); }
    catch { setNotice(t.notices.rotatedDeclined); } finally { setRotating(false); }
  }
  async function shareClipboard(direction) {
    setClipboardBusy(true);
    try { setNotice(translateBackendText(await native('clipboard', direction), lang)); }
    catch (error) { setNotice(stripIpcError(error)); }
    finally { setClipboardBusy(false); }
  }
  async function runClipboardShortcut(action) {
    if (clipboardLock.current || !connected || !bridge) return;
    clipboardLock.current = true; setClipboardBusy(true);
    try { setNotice(translateBackendText(await native('clipboardShortcut', action), lang)); }
    catch (error) { setNotice(stripIpcError(error)); }
    finally { clipboardLock.current = false; setClipboardBusy(false); }
  }
  function toggleControls() { bridge ? native('controls', !controlsVisible) : setState(v => ({...v, controlsVisible: !controlsVisible})); }
  function switchMode(nextMode) {
    if (bridge) { native('mode', nextMode); return; }
    setState(v => ({...v, mode: nextMode}));
    try { window.resizeTo?.(nextMode === 'studio' ? 1120 : 410, nextMode === 'studio' ? 800 : 860); } catch {}
  }
  async function disconnectSession() {
    if (recording) { setNotice(t.connections.recording); return; }
    if (bridge) { native('disconnect'); return; }
    try { await post('/session/end', {}); } catch {}
    setState(v => ({...v, phase: 'pausado', message: t.status.paused}));
    try { window.close(); } catch {}
  }
  const closeApp = () => (bridge ? native('close') : disconnectSession());
  async function setDisplayMode(mode) {
    try {
      if (bridge) await native('displayMode', mode);
      else { await post('/display-mode', {mode}); setState(v => ({...v, displayMode: mode})); }
      setNotice(connected ? (mode === 'aod' ? t.notices.displayModeAod : t.notices.displayModeDual) : t.notices.displayModeSaved);
    } catch (err) { setNotice(err.message); }
  }
  async function wakePhone() {
    if (!connected) return;
    try {
      if (mediaPaused && !(await toggleMediaPause(false))) return;
      if (bridge) await native('wake');
      else { await post('/wake', {}); if (state.displayMode === 'aod') setState(v => ({...v, displayMode: 'dual'})); }
      setNotice(t.notices.wakingPhone);
    } catch (err) { setNotice(err.message); }
  }
  function button(name) { if (connected) post('/button', {name, state: 'press'}).catch(error => setNotice(error.message)); }
  async function phoneAudioButton(name) {
    if (!connected) return;
    try { await post('/button', {name, state: 'press'}); setNotice(name === 'mute' ? t.notices.muteSent : t.notices.volumeAdjusted); }
    catch (error) { setNotice(error.message); }
  }
  async function sendHidKey(code) {
    const usage = keyUsages[code];
    if (!connected || !usage) return;
    try { await post('/key', {usages: [usage]}); } finally { await post('/key', {usages: []}).catch(() => {}); }
  }
  async function enablePcOnlyAudio() {
    if (!connected) return;
    try { const res = await fetch('/pc-only-audio', {method: 'POST'}); if (!res.ok) throw new Error(t.shell?.pcOnlyAudio || 'PC-Only Sound'); setNotice(t.shell?.pcOnlyAudio || 'PC-Only Sound'); }
    catch (error) { setNotice(error.message); }
  }
  async function runScreenOcr() {
    if (!connected) return;
    try {
      const res = await fetch('/ocr', {method: 'POST'}), data = await res.json().catch(() => ({}));
      if (data.reason === 'tesseract_missing') { setNotice(t.shell?.ocrUnavailable || 'OCR unavailable (install tesseract)'); return; }
      if (!res.ok || data.status === 'error') throw new Error(data.message || t.shell?.ocrUnavailable || 'OCR failed');
      const extracted = (data.text || '').trim();
      if (!extracted) { setNotice(t.shell?.ocrEmpty || 'No text detected on screen'); return; }
      await navigator.clipboard?.writeText(extracted).catch(() => {});
      setNotice(t.shell?.ocrCopied || 'Screen text copied to clipboard');
    } catch (error) { setNotice(error.message || t.shell?.ocrUnavailable || 'OCR failed'); }
  }
  async function capture() {
    if ((!live && !cameraLive) || !canvas.current) return;
    try {
      const image = await new Promise((resolve, reject) => canvas.current.toBlob(b => b ? resolve(b) : reject(new Error(t.notices.captureFailed)), 'image/png'));
      if (bridge) { if (await native('saveCapture', new Uint8Array(await image.arrayBuffer()))) setNotice(t.notices.captureSaved); }
      else {
        const url = URL.createObjectURL(image);
        Object.assign(document.createElement('a'), {download: 'MirrOS.png', href: url}).click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
    } catch (error) { setNotice(error.message); }
  }
  async function sendText(event) {
    event.preventDefault();
    if (!connected || !text.trim() || composingText.current || textSendLock.current) return;
    textSendLock.current = true; setSendingText(true); setTextError('');
    try {
      await post('/clipboard', {text});
      try { await post('/key', {usages: [227, 25]}); } finally { await post('/key', {usages: []}); }
      setText(''); textDialog.current?.close(); setNotice(t.notices.textSent);
    } catch (error) { setTextError(error.message); setNotice(error.message); }
    finally { textSendLock.current = false; setSendingText(false); }
  }
  function handleDragOver(e) { if (!connected) return; e.preventDefault(); if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy'; if (!dropActive) setDropActive(true); }
  function handleDragLeave(e) { if (!e.currentTarget.contains(e.relatedTarget)) setDropActive(false); }
  async function handleDrop(event) {
    event.preventDefault(); setDropActive(false);
    if (!connected || !event.dataTransfer) return;
    const unsupported = t.notices?.dropUnsupported || 'Drop a PNG, JPEG, WebP image or text/URL.';
    const imageFile = Array.from(event.dataTransfer.files || []).find(file => DROP_IMAGE_TYPES.has(file.type));
    const droppedText = !imageFile && (event.dataTransfer.getData('text/plain') || event.dataTransfer.getData('text/uri-list'));
    if (!imageFile && !droppedText?.trim()) { setNotice(unsupported); return; }
    try {
      const headers = {'Content-Type': imageFile ? 'image/png' : 'text/plain; charset=utf-8'};
      const res = await fetch('/clipboard', {method: 'POST', headers, body: imageFile ? await fileToPngBytes(imageFile) : droppedText});
      if (!res.ok) throw new Error(unsupported);
      setNotice(imageFile ? (t.notices?.dropImageSent || 'Image sent to iPhone clipboard.') : (t.notices?.dropTextSent || 'Text sent to iPhone clipboard.'));
    } catch (err) { setNotice(err.message || unsupported); }
  }

  useEffect(() => { document.body.classList.toggle('floating', floating); document.body.classList.toggle('is-browser', !bridge); }, [floating]);
  useEffect(() => {
    const media = matchMedia('(prefers-color-scheme: dark)');
    const update = () => { document.documentElement.dataset.theme = state.theme === 'sistema' ? (media.matches ? 'oscuro' : 'claro') : state.theme || 'claro'; };
    update(); media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, [state.theme]);
  useEffect(() => { if (!notice) return; const id = setTimeout(() => setNotice(''), 4500); return () => clearTimeout(id); }, [notice]);

  const setTheme = theme => (bridge ? native('theme', theme) : setState(v => ({...v, theme})));
  const updatePointer = (key, value) => setPointer(prev => { localStorage.setItem(`puntero-${key === 'shape' ? 'forma' : key === 'color' ? 'color' : 'tamano'}`, String(value)); return {...prev, [key]: value}; });
  function hidePointer() { pointerPending.current = null; if (pointerRaf.current != null) { cancelAnimationFrame(pointerRaf.current); pointerRaf.current = null; } if (pointerNode.current && pointerNode.current.style.opacity !== '0') pointerNode.current.style.opacity = '0'; }
  function trackPointer(event) {
    if (!pointerNode.current) return;
    const rect = canvasRectRef.current || (canvasRectRef.current = event.currentTarget.getBoundingClientRect());
    if (event.clientX <= rect.left || event.clientX >= rect.right || event.clientY <= rect.top || event.clientY >= rect.bottom) { hidePointer(); return; }
    pointerPending.current = {x: event.clientX - rect.left + 5, y: event.clientY - rect.top + 5};
    if (pointerRaf.current != null) return;
    pointerRaf.current = requestAnimationFrame(() => {
      pointerRaf.current = null;
      const pos = pointerPending.current, target = pointerNode.current;
      if (!pos || !target) return;
      target.style.transform = `translate3d(${pos.x}px, ${pos.y}px, 0)`;
      if (target.style.opacity !== '1') target.style.opacity = '1';
    });
  }

  useEffect(() => {
    const node = stage.current;
    if (!node) return;
    let fitRaf = null;
    const fit = () => {
      canvasRectRef.current = null;
      const {width, height} = node.getBoundingClientRect();
      const ratio = dimensions.width / dimensions.height;
      const availH = Math.max(100, height - (floating ? 28 : 24) - (dockPosition === 'bottom' && controlsVisible ? 56 : 0));
      const availW = Math.max(80, width - (dockPosition === 'bottom' ? (floating ? 28 : 24) : (controlsVisible ? (floating ? 78 : 74) : (floating ? 42 : 38))));
      const h = Math.min(availH, availW / ratio);
      const nextW = Math.round(h * ratio), nextH = Math.round(h);
      setPhoneSize(prev => prev.width === nextW && prev.height === nextH ? prev : {width: nextW, height: nextH});
    };
    const scheduleFit = () => { canvasRectRef.current = null; if (fitRaf == null) fitRaf = requestAnimationFrame(() => { fitRaf = null; fit(); }); };
    const observer = new ResizeObserver(scheduleFit);
    observer.observe(node); window.addEventListener('resize', scheduleFit); fit();
    return () => { observer.disconnect(); window.removeEventListener('resize', scheduleFit); if (fitRaf != null) cancelAnimationFrame(fitRaf); };
  }, [dimensions, floating, tab, controlsVisible, dockPosition]);

  useEffect(() => {
    if (!connected || !keymap?.enabled || keymapOpen || filesOpen || showApps || connectionsOpen) return;
    const toCoord = v => Math.max(0, Math.min(65535, Math.round(v * 65535)));
    const handle = type => e => {
      if ((type === 'contact' && (e.repeat || e.ctrlKey || e.metaKey || e.altKey)) || e.isComposing || textDialog.current?.open) return;
      const tag = e.target?.tagName?.toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select' || e.target?.isContentEditable) return;
      const activeBindings = resolveProfileForApp(keymap, activeAppId)?.bindings || keymap.bindings;
      const b = findKeyBinding(activeBindings, e.code);
      if (!b) return;
      const pt = devicePoint({x: toCoord(b.x), y: toCoord(b.y)}, rotation);
      e.preventDefault(); post('/touch', {type, ...pt}).catch(() => {});
    };
    const down = handle('contact'), up = handle('release');
    window.addEventListener('keydown', down); window.addEventListener('keyup', up);
    return () => { window.removeEventListener('keydown', down); window.removeEventListener('keyup', up); };
  }, [connected, keymap, activeAppId, keymapOpen, filesOpen, showApps, connectionsOpen, rotation]);

  useEffect(() => { if (!controlsVisible) setMoreOpen(false); }, [controlsVisible]);
  useEffect(() => {
    if (!moreOpen) return;
    const onPointerDown = e => { if (moreRef.current && !moreRef.current.contains(e.target)) setMoreOpen(false); };
    const onKey = e => { if (e.key === 'Escape') setMoreOpen(false); };
    window.addEventListener('pointerdown', onPointerDown); window.addEventListener('keydown', onKey);
    return () => { window.removeEventListener('pointerdown', onPointerDown); window.removeEventListener('keydown', onKey); };
  }, [moreOpen]);

  const onPinch = p => { const pt = devicePoint({x: Math.round(p.x * 65535), y: Math.round(p.y * 65535)}, rotation); fetch('/pinch', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({x: pt.x / 65535, y: pt.y / 65535, scale: p.scale})}).catch(() => {}); };
  const phoneInput = usePhoneInput({canvas, connected, sensitivity, rotation, floating, onError: setNotice, onPinch, button, capture, setKeyboard, clipboardShortcut: runClipboardShortcut, wake: wakePhone, appSwitcher, toggleRecording});
  const input = phoneInput?.input ?? phoneInput, scrollSpeed = phoneInput?.scrollSpeed || 'normal', cycleScrollSpeed = phoneInput?.cycleScrollSpeed;
  const scrollLabel = {slow: t.shell?.scrollSlow || 'Scroll: Slow', normal: t.shell?.scrollNormal || 'Scroll: Normal', fast: t.shell?.scrollFast || 'Scroll: Fast'}[scrollSpeed] || 'Scroll: Normal';
  const dockLabel = `${t.shell?.dockPosition || 'Dock'}: ${({right: t.shell?.dockRight || 'Right', left: t.shell?.dockLeft || 'Left', bottom: t.shell?.dockBottom || 'Bottom'})[dockPosition]}`;
  const isDisplaying = live || cameraLive;
  const microphonePaused = mediaPaused && mediaPauseReason === 'auto_mic';
  const statusLabel = connectionLabel(state, t);
  const quality = connected ? connectionQuality({latency: videoMetrics?.p95LatencyMs ?? null, stalls250ms: videoMetrics?.stalls250ms ?? 0, transport: state.device?.connection || 'USB'}) : null;
  const cornerRadius = bezelCornerRadius(state.device?.model || state.device?.product_type || '', phoneSize.width);
  const cycleTheme = () => { const themes = ['claro', 'oscuro', 'lavanda', 'oceano']; setTheme(themes[(themes.indexOf(state.theme || 'claro') + 1) % themes.length]); };
  const moreActions = [
    [LockKeyhole, t.controls.lockShortcut, () => button('lock'), !connected],
    [screenDimActive ? Sun : Moon, `${screenDimActive ? t.inspector.restoreScreenBtn : t.inspector.dimScreenBtn} (Ctrl+Shift+${shortcuts.dim})`, () => triggerScreenDim(screenDimActive ? 'restore' : 'dim'), !connected, screenDimActive],
    [Sun, t.controls.wakeShortcut, wakePhone, !connected],
    [state.displayMode === 'aod' ? Sun : Moon, state.displayMode === 'aod' ? t.controls.aodCurrent : t.controls.aodEnable, () => setDisplayMode(state.displayMode === 'aod' ? 'dual' : 'aod'), !connected, state.displayMode === 'aod'],
    [ArrowLeft, t.controls.swipeLeft, () => input.current?.swipe('left'), !connected],
    [ArrowRight, t.controls.swipeRight, () => input.current?.swipe('right'), !connected],
    [SlidersHorizontal, t.controls.controlCenter, controlCenterSwipe, !connected],
    [Bell, t.controls.notifications, notificationsSwipe, !connected],
    [Gauge, scrollLabel, () => cycleScrollSpeed?.(), false, scrollSpeed !== 'normal', true],
    [PanelLeft, dockLabel, cycleDockPosition, false, dockPosition !== 'right', true],
    [Headphones, t.shell?.pcOnlyAudio || 'PC-Only Sound', enablePcOnlyAudio, !connected],
    [ScanText, t.shell?.ocrCopy || 'Copy Screen Text (OCR)', runScreenOcr, !connected],
    [FolderOpen, t.shell?.filesTitle || 'iPhone Files', () => setFilesOpen(true), !connected],
    [Gamepad2, keymap?.enabled ? (t.shell?.keymapActive || 'Touch Keymap (On)') : (t.shell?.keymap || 'Touch Keymap'), () => setKeymapOpen(true), false, Boolean(keymap?.enabled)],
    [Keyboard, t.shell?.toggleIosKeyboard || 'iOS Keyboard', openTextDialog, !connected],
    [cleanFeed ? Eye : EyeOff, `${t.shell?.cleanFeed || 'Clean Feed'} (Ctrl+Shift+C)`, () => setCleanFeed(v => !v), false, cleanFeed],
    [VolumeX, t.controls.toggleIphoneMute, () => phoneAudioButton('mute'), !connected],
    [mediaPaused ? Play : CameraOff, mediaPaused ? t.controls.resumeIphoneScreen : t.controls.releaseCamMic, () => toggleMediaPause(!mediaPaused), !connected || mediaBusy, mediaPaused],
    ...(bridge ? [
      [Clipboard, t.inspector.sendClipboardBtn || 'Paste to iPhone', () => shareClipboard('to-iphone'), !connected || clipboardBusy],
      [Clipboard, t.inspector.readClipboardBtn || 'Copy from iPhone', () => shareClipboard('from-iphone'), !connected || clipboardBusy],
    ] : []),
    [Palette, t.sections?.appearance?.[0] || 'Theme', cycleTheme, false],
    [Languages, t.controls.switchLang, toggleLang, false, lang !== 'en'],
    ...(bridge ? [[Maximize2, t.controls.fitHeight, () => native('fitHeight'), false]] : []),
    [Scan, t.controls.fullscreen, toggleFullscreen, false],
    ...(bridge ? [[Minus, t.controls.minimize, () => native('minimize'), false]] : []),
    [LogOut, t.controls.safeDisconnect, disconnectSession, !connected],
    [X, t.controls.quit, closeApp, false],
  ];
  const connectionButton = bridge && <ConnectionButton state={state} t={t} onClick={openConnections} floating={floating}/>;
  const connectionCenter = bridge && <ConnectionCenter state={state} open={connectionsOpen} onClose={() => setConnectionsOpen(false)}
    t={t} lang={lang} recording={recording} frames={cameraLive ? sync.cameraFrames : frames} live={isDisplaying} toggleAutoDimOnConnect={sync.toggleAutoDimOnConnect}
    videoMetrics={videoMetrics} videoQuality={videoQuality} setVideoQuality={setVideoQuality} audioEnabled={audioEnabled} toggleAudio={toggleAudio}/>;
  const currentSection = sections.find(([, id]) => id === tab);

  const preview = (
    <div className={`preview-stage ${floating ? 'is-floating' : ''} ${dockPosition !== 'right' ? `controls-dock-${dockPosition}` : ''} ${cleanFeed ? 'is-clean-feed' : ''}`} ref={stage}>
      <div className={`phone-shell ${isDisplaying ? 'is-live' : ''} ${dropActive && connected ? 'drop-active' : ''} ${cleanFeed ? 'is-clean-feed' : ''}`} onDragOver={handleDragOver} onDragLeave={handleDragLeave} onDrop={handleDrop} style={{width: phoneSize.width + 12, height: phoneSize.height + 12, '--phone-radius': `${cornerRadius}px`}}>
        {cleanFeed && <button type="button" className="clean-feed-exit" onClick={() => setCleanFeed(false)} title={t.shell?.cleanFeedExit || 'Exit Clean Feed'}>{t.shell?.cleanFeedExit || 'Exit Clean Feed'}</button>}
        {connected && <>
          <button type="button" className="bezel-btn bezel-btn-vol-up" onClick={() => button('volume_up')} title={t.shell?.sideVolumeUp || 'Volume Up'} aria-label={t.shell?.sideVolumeUp || 'Volume Up'}/>
          <button type="button" className="bezel-btn bezel-btn-vol-down" onClick={() => button('volume_down')} title={t.shell?.sideVolumeDown || 'Volume Down'} aria-label={t.shell?.sideVolumeDown || 'Volume Down'}/>
          <button type="button" className="bezel-btn bezel-btn-power" onClick={() => button('lock')} title={t.shell?.sidePower || 'Lock / Power'} aria-label={t.shell?.sidePower || 'Lock / Power'}/>
        </>}
        <canvas ref={canvas} tabIndex={0} onPointerEnter={event => { canvasRectRef.current = event.currentTarget.getBoundingClientRect(); trackPointer(event); }} onPointerMove={trackPointer} onPointerLeave={hidePointer} onPointerCancel={hidePointer} onLostPointerCapture={hidePointer} aria-label={t.preview.canvasAria} style={{width: phoneSize.width, height: phoneSize.height}}/>
        <span ref={pointerNode} className="phone-pointer-layer" aria-hidden="true" style={{opacity: 0, '--pointer-color': pointer.color, '--pointer-scale': pointer.size / 100}}><span className={`phone-pointer pointer-${pointer.shape}`}/></span>
        {dropActive && connected && <div className="phone-drop-overlay" aria-hidden="true"><span>{t.preview?.dropHint || 'Drop image or text to copy to iPhone'}</span></div>}
        {(cameraLive || (connected && state.displayMode === 'aod' && isDisplaying) || (floating && recording)) && (
          <div className="phone-top-overlays">
            {cameraLive && <div className="camera-live-overlay-top"><span className="camera-dot"/><span>{t.preview.liveCamera}</span></div>}
            {connected && state.displayMode === 'aod' && isDisplaying && (
              <div className="aod-live-badge" title={t.preview.aodTitle}>
                <Moon size={12}/><span>{t.preview.aodActive}</span>
                <button type="button" className="aod-badge-btn" onClick={wakePhone} title={t.preview.wakeTitle}>{t.preview.wakeBtn}</button>
              </div>
            )}
            {floating && recording && <RecordingBadge duration={recordingDuration} bytes={recordingBytes} onStop={toggleRecording} className="phone-overlay-recording" t={t}/>}
          </div>
        )}
        {connected && lockState?.lockScreenVisible === true && (
          <div className={`lock-state-banner ${lockState.standByVisible ? 'is-aod' : ''}`} role="status" aria-live="polite">
            {lockState.standByVisible ? <Moon size={12}/> : <LockKeyhole size={12}/>}
            <span>{lockState.standByVisible ? t.preview.lockStateAod : t.preview.lockStateLocked}</span>
            <button type="button" className="lock-passcode-btn" onClick={() => setPasscodeOpen(true)} title={t.shell?.passcodeKeypad || 'Passcode Keypad'}><Keyboard size={11}/><span>{t.shell?.passcodeKeypad || 'Keypad'}</span></button>
          </div>
        )}
        {connected && <button type="button" className="phone-home-bar" onClick={() => button('home')} onDoubleClick={appSwitcher} onContextMenu={e => { e.preventDefault(); appSwitcher(); }} title={t.shell?.homeBarTooltip || 'Click: Home · Right-click: App Switcher'} aria-label={t.shell?.homeBarTooltip || 'Click: Home · Right-click: App Switcher'}/>}
        <PasscodeOverlay open={passcodeOpen} onClose={() => setPasscodeOpen(false)} onDigit={d => sendHidKey(`Digit${d}`)} onBackspace={() => sendHidKey('Backspace')} t={t}/>
        {!isDisplaying && (
          <div className="phone-placeholder">
            <div className="placeholder-symbol">{connected && mediaPaused ? <CameraOff size={26}/> : connected && state.displayMode === 'aod' ? <Moon size={26}/> : connected || state.searching || state.reconnecting || ['preparando', 'conectando', 'cerrando'].includes(state.phase) ? <LoaderCircle size={26} className="spin"/> : <Cable size={28}/>}</div>
            <strong>{bridge && !connected ? statusLabel : state.phase === 'pausado' ? t.preview.placeholderTitle.paused : state.phase === 'error' ? t.preview.placeholderTitle.error : state.phase === 'preparando' ? t.preview.placeholderTitle.preparing : connected && microphonePaused ? t.inspector.camMicAutoPaused : connected && mediaPaused ? t.preview.placeholderTitle.mediaPaused : connected && state.displayMode === 'aod' ? t.preview.placeholderTitle.aod : connected ? t.preview.placeholderTitle.loading : t.preview.placeholderTitle.disconnected}</strong>
            <span>{bridge && !connected ? (state.phase === 'error' || state.device?.paired === false || state.device?.developer_mode === false ? translateBackendText(state.message, lang) : state.phase === 'pausado' ? t.preview.placeholderSub.paused : state.phase === 'buscando' || state.phase === 'seleccion' ? t.connections.hint : state.device?.connection) : state.phase === 'pausado' ? t.preview.placeholderSub.paused : connected && microphonePaused ? t.notices.microphoneActive : connected && mediaPaused ? t.preview.placeholderSub.mediaPaused : connected && state.displayMode === 'aod' ? t.preview.placeholderSub.aod : connected ? translateBackendText(videoStatus, lang) : state.phase === 'preparando' ? t.preview.placeholderSub.preparing : t.preview.placeholderSub.disconnected}</span>
            {bridge && !connected && <div className="placeholder-actions">{state.device?.udid && <button className="small-button" onClick={() => native('retry')}>{t.shell?.reconnect || 'Reconnect'}</button>}<button className="small-button" onClick={openConnections}>{t.connections.title}</button></div>}
            {!bridge && ['error', 'pausado'].includes(state.phase) && <button className="small-button" onClick={() => native('retry')}>{t.preview.retry}</button>}
            {connected && mediaPaused && <div className="placeholder-actions">{!microphonePaused && <button className="small-button" disabled={mediaBusy} onClick={() => toggleMediaPause(false, {exitApp: true})}>{t.preview.exitCameraResume}</button>}<button className="small-button" disabled={mediaBusy} onClick={() => toggleMediaPause(false)}>{t.preview.resumeScreen}</button></div>}
            {connected && !mediaPaused && state.displayMode === 'aod' && <button className="small-button" onClick={wakePhone}>{t.preview.wakeIphone}</button>}
            <span className="placeholder-line"/>
          </div>
        )}
      </div>
      <div className={`controls-panel ${controlsVisible ? 'expanded' : 'collapsed'}`} style={dockPosition === 'bottom' ? {width: phoneSize.width + 12} : {height: phoneSize.height + 12}}>
        <button className="controls-tab" aria-label={controlsVisible ? t.controls.collapse : t.controls.expand} aria-expanded={controlsVisible} title={controlsVisible ? t.controls.collapse : t.controls.expand} onClick={toggleControls}>{controlsVisible ? <ChevronLeft size={13}/> : <ChevronRight size={13}/>}</button>
        <div className="controls-drawer" ref={moreRef} inert={!controlsVisible} aria-hidden={!controlsVisible}>
          <div className="phone-controls" role="toolbar" aria-label={t.controls.toolbarAria} aria-orientation={dockPosition === 'bottom' ? 'horizontal' : 'vertical'}>
            {floating && (bridge || toggleLang) && (
              <>
                {bridge && <button type="button" className={`icon-button connection-button controls-conn-btn ${connected ? 'is-connected' : ''} ${quality ? `is-${quality.tier}` : ''}`} aria-haspopup="dialog" title={`${connected ? (state.device?.connection || t.status.connected) : t.connections.title}${quality ? ` · ${quality.tier}` : ''}`} aria-label={t.connections.title} onClick={openConnections}>{connected && state.device?.connection === 'USB' ? <Cable size={15}/> : <Wifi size={15}/>}{quality && <span className={`controls-conn-dot is-${quality.tier}`} aria-hidden="true"/>}</button>}
                {toggleLang && <button type="button" className="controls-lang-btn" title={`${t.controls.switchLang} (${String(lang || 'en').toUpperCase()})`} aria-label={t.controls.switchLang} onClick={toggleLang}>{String(lang || 'en').toUpperCase()}</button>}
                <span className="control-separator"/>
              </>
            )}
            {floating && connected && battery && battery.capacity !== null && (
              <>
                <div className={`controls-battery ${battery.charging ? 'is-charging' : ''} ${battery.capacity <= 20 ? 'is-low' : ''}`} title={t.preview.batteryTitle(battery.capacity, battery.charging)} aria-label={t.preview.batteryAria(battery.capacity, battery.charging)}>
                  {React.createElement(resolveBatteryIcon(BATTERY_ICONS, battery.capacity, battery.charging), {size: 13})}
                  <span>{battery.capacity}%</span>
                </div>
                <span className="control-separator"/>
              </>
            )}
            <IconButton icon={Home} label={t.controls.home} disabled={!connected} onClick={() => button('home')}/>
            <IconButton icon={Layers} label={t.controls.appSwitcher} disabled={!connected} onClick={appSwitcher}/>
            <IconButton icon={RotateCw} label={t.controls.rotate} disabled={!connected || rotating} onClick={rotatePhone}/>
            <span className="control-separator"/>
            <IconButton icon={audioEnabled ? Volume2 : VolumeX} label={audioEnabled ? t.controls.mutePc : t.controls.unmutePc} active={audioEnabled} onClick={toggleAudio}/>
            <IconButton icon={Camera} label={t.controls.screenshot} disabled={!isDisplaying} onClick={capture}/>
            <RecordButton recording={recording} recordingDuration={recordingDuration} recordingBytes={recordingBytes} disabled={!isDisplaying && !recording} onClick={toggleRecording} t={t}/>
            <IconButton icon={Keyboard} label={`${t.inspector.sendTextGroup} (Ctrl+Shift+${shortcuts.text})`} disabled={!connected} onClick={openTextDialog}/>
            <span className="control-separator"/>
            <IconButton icon={floating ? Monitor : ExternalLink} label={floating ? t.controls.openStudio : t.controls.phoneOnlyView} onClick={() => switchMode(floating ? 'studio' : 'phone')}/>
            {bridge && <IconButton icon={Pin} label={t.controls.alwaysOnTop} active={state.alwaysOnTop} onClick={() => native('pin', !state.alwaysOnTop)}/>}
            <IconButton icon={MoreHorizontal} label={t.shell?.moreActions || 'More'} active={moreOpen} onClick={() => setMoreOpen(v => !v)}/>
          </div>
          {floating && bridge && <span className="control-drag" title={t.controls.dragWindow}><GripHorizontal size={16}/></span>}
          {moreOpen && (
            <div className="controls-more-popover" role="menu" aria-label={t.shell?.moreActions || 'More'}>
              {moreActions.map(([Icon, label, action, disabled, active, keepOpen], i) => (
                <button key={i} type="button" role="menuitem" className={active ? 'is-active' : ''} disabled={disabled} onClick={() => { if (!keepOpen) setMoreOpen(false); action(); }}>
                  <Icon size={14}/><span>{label}</span>
                </button>
              ))}
              {floating && bridge && (
                <label className="controls-opacity-row"><span>{t.shell?.opacity || 'Opacity'}</span><input type="range" min={35} max={100} step={1} value={Math.round(floatingOpacity * 100)} onChange={e => setFloatingOpacity(Number(e.target.value) / 100)}/><output>{Math.round(floatingOpacity * 100)}%</output></label>
              )}
            </div>
          )}
        </div>
      </div>
      <dialog ref={textDialog} className="quick-text-dialog" aria-labelledby="quick-text-title" onClose={() => { composingText.current = false; }}>
        <header><h2 id="quick-text-title">{t.inspector.sendTextGroup}</h2><IconButton icon={X} label={t.appsModal.close} onClick={() => textDialog.current?.close()}/></header>
        <p className="group-description">{t.inspector.sendTextNote}</p>
        <form className="text-form" onSubmit={sendText}>
          <textarea autoFocus value={text} onChange={event => setText(event.target.value)} onCompositionStart={() => { composingText.current = true; }} onCompositionEnd={() => { composingText.current = false; }} placeholder={t.inspector.sendTextPlaceholder} aria-label={t.inspector.sendTextAria} disabled={sendingText}/>
          {textError && <p role="alert">{textError}</p>}
          <button className="primary-button" disabled={!connected || !text.trim() || sendingText}>{t.inspector.pasteOnIphoneBtn}</button>
        </form>
      </dialog>
    </div>
  );

  const appsModal = <Suspense fallback={null}>{showApps && <AppsModal apps={deviceApps} loadingApps={loadingApps} launchingApp={launchingApp} onLaunch={launchDeviceApp} onRefresh={loadDeviceApps} onClose={() => setShowApps(false)} t={t}/>}{filesOpen && <FilesModal open={filesOpen} onClose={() => setFilesOpen(false)} connected={connected} t={t}/>}{keymapOpen && <KeymapModal open={keymapOpen} onClose={() => setKeymapOpen(false)} keymap={keymap} onChange={updateKeymap} t={t}/>}</Suspense>;
  if (floating) return <FloatingShell connectionButton={connectionButton} connectionCenter={connectionCenter} appsModal={appsModal} audioStatus={audioStatus} preview={preview} bridge={bridge} notice={notice} lang={lang} toggleLang={toggleLang} quality={quality} videoMetrics={videoMetrics} cleanFeed={cleanFeed} t={t}/>;

  const inspectorProps = {...sync, tab, state, connected, live, bridge, native, switchMode, disconnectSession, videoMode, videoQuality, setVideoQuality, forceSoftware, setForceSoftware, recording, recordingFormat, setRecordingFormat, recordingQuality, setRecordingQuality, recordingIncludeAudio, setRecordingIncludeAudio, loadingApps, loadDeviceApps, appSwitcher, controlCenterSwipe, notificationsSwipe, setDisplayMode, wakePhone, rotatePhone, rotating, button, capture, audioEnabled, audioStatus, volume, setVolume, toggleAudio, phoneAudioButton, platformLabel, clipboardBusy, shareClipboard, onRunOcr: runScreenOcr, text, setText, sendText, sendingText, setTheme, sensitivity, setSensitivity, pointer, updatePointer, exportDiagnostics, lang, setLang, t};
  const modals = <>{connectionCenter}{appsModal}</>;
  return <StudioShell connectionButton={connectionButton} quality={quality} videoMetrics={videoMetrics} state={state} connected={connected} live={live} cameraLive={cameraLive} isDisplaying={isDisplaying} statusLabel={statusLabel} battery={battery} batteryIcons={BATTERY_ICONS} sections={sections} tab={tab} setTab={setTab} currentSection={currentSection} switchMode={switchMode} recording={recording} recordingDuration={recordingDuration} recordingBytes={recordingBytes} toggleRecording={toggleRecording} lang={lang} toggleLang={toggleLang} bridge={bridge} native={native} videoMode={videoMode} videoQuality={videoQuality} frames={frames} dimensions={dimensions} keyboard={keyboard} audioEnabled={audioEnabled} preview={preview} inspectorProps={inspectorProps} modals={modals} notice={notice} t={t}/>;
}
