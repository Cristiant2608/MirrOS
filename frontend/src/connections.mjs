export function connectionLabel(state, t) {
  if (state.searching) return t.connections.searching;
  if (state.reconnecting) return t.connections.retrying;
  switch (state.phase) {
    case 'conectado': return t.status.connected;
    case 'buscando': return t.connections.searching;
    case 'seleccion': return t.studio.selectIphone;
    case 'preparando': return t.status.preparing;
    case 'conectando': return t.connections.connecting;
    case 'cerrando': return t.connections.closing;
    case 'pausado': return t.status.paused;
    case 'error': return t.status.error;
    default: return t.status.disconnected;
  }
}

export function connectionStats(initial, current) {
  // The transport object spans sessions. Don't reuse latency from an earlier iPhone.
  const measured = current.acknowledged > initial.acknowledged && current.lastRoundTripMs != null;
  return {
    latency: measured ? Math.max(1, Math.round(current.lastRoundTripMs)) : null,
    failures: Math.max(0, current.failures - initial.failures),
  };
}

export function manualTarget(ip, port, udid) {
  return {ip: ip.trim(), ...(port ? {port: Number(port)} : {}), ...(udid ? {udid} : {})};
}

// Only mark a step complete if the current device confirms it. A paused
// session may still retain the last selected phone.
export function setupProgress({phase, device, devices = []}) {
  if (phase === 'conectado') return 3;
  const candidate = devices.find(item => item.udid === device?.udid);
  if (!candidate) return 0;
  if (!candidate.paired) return 1;
  return candidate.developer_mode === true ? 3 : 2;
}

export function connectionAdvice(state, s) {
  if (state.phase === 'pausado' || state.searching) return '';
  if (state.message?.includes('usbmuxd')) return s.linuxService;
  if (state.message?.includes('Apple Mobile Device Service')) return s.windowsService;
  if (state.device?.paired === false) return s.trust;
  if (state.device?.developer_mode === false) return s.developer;
  if (state.device?.connection === 'Wi-Fi' && (state.phase === 'error' || state.reconnecting)) return s.network;
  if (state.phase === 'buscando' && !state.devices?.length) return s.cable;
  return '';
}

// This measures the control path only. A static screen or an idle user
// provides no evidence of a slow network.
export function controlQuality(initial, current) {
  if (current.failures > initial.failures) return 'interrupted';
  if (current.httpFallbacks > initial.httpFallbacks) return 'unmeasured';
  const {latency} = connectionStats(initial, current);
  if (!Number.isFinite(latency)) return 'unmeasured';
  return latency < 80 ? 'fast' : latency < 180 ? 'moderate' : 'slow';
}

export function connectionQuality({latency = null, failures = 0, stalls250ms = 0, transport = 'USB'} = {}) {
  const wireless = String(transport || 'USB').toLowerCase().includes('wi');
  let score = 100;
  if (Number.isFinite(latency) && latency >= 0) {
    const baseline = wireless ? 35 : 15;
    const span = wireless ? 265 : 185;
    if (latency > baseline) {
      score -= Math.min(65, ((latency - baseline) / span) * 65);
    }
  }
  const safeFailures = Number.isFinite(failures) ? Math.max(0, failures) : 0;
  const safeStalls = Number.isFinite(stalls250ms) ? Math.max(0, stalls250ms) : 0;
  score -= Math.min(60, safeFailures * 20);
  score -= Math.min(45, safeStalls * 10);
  const clamped = Math.max(0, Math.min(100, Math.round(score)));
  const tier = clamped >= 85 ? 'excellent' : clamped >= 65 ? 'good' : clamped >= 40 ? 'fair' : 'poor';
  return {tier, score: clamped};
}
