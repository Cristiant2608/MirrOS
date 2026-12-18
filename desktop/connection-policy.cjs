// Policy only: the session owns workers, timers and the selected device.
function normalize(device) {
  const wireless = device.connection === 'Wi-Fi' || device.connection_type === 'Network';
  return {...device, connection: wireless ? 'Wi-Fi' : 'USB'};
}

function reconnectDelay(attempt) {
  return Math.min(30000, 2000 * 2 ** Math.min(attempt, 4));
}

function canAutoConnect(device, settings, forgotten) {
  if (forgotten.has(device.udid)) return false;
  return device.connection === 'Wi-Fi' ? settings.autoConnectWifi === true : settings.autoConnectUsb !== false;
}

function transportPolicy(target, settings, recording) {
  if (recording) return 'ask';
  return (target === 'USB' ? settings.onUsbInsert : settings.onUsbRemove) ?? 'ask';
}

function recoveryAction({device, recordingActive}, candidate, settings, waiting) {
  const reconnect = settings.autoReconnect !== false;
  if (reconnect && device.connection === 'Wi-Fi' && waiting) return 'wait';
  if (candidate && candidate.connection !== device.connection) {
    const policy = transportPolicy(candidate.connection, settings, recordingActive);
    if (policy === 'stay') return 'disconnect';
    return policy === 'switch' ? 'switch' : 'ask';
  }
  if (!reconnect) return 'disconnect';
  return candidate ? 'reconnect' : 'discover';
}

// One local HTTP timeout or video stall does not prove the device disappeared.
function healthFailure(reason, failures) {
  if (reason === 'transport_closed' || reason === 'input_unresponsive') {
    return {reason, transient:false};
  }
  return {reason: reason === 'video_stalled' ? reason : 'health_unavailable', transient:failures < 3};
}

module.exports = {normalize, reconnectDelay, canAutoConnect, transportPolicy, recoveryAction, healthFailure};
