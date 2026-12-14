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
