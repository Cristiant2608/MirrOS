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

const CONNECTION_METHOD_RANK = [
  'coredevice-usb',
  'coredevice-wifi',
  'airplay-bluetooth',
  'usb-quicktime-bluetooth',
  'airplay-view',
  'usb-quicktime-view',
];

const VIEW_ONLY_METHODS = new Set(['airplay-view', 'usb-quicktime-view']);

function recoveryAction({device, recordingActive}, candidate, settings, waiting) {
  const reconnect = settings.autoReconnect !== false;
  if (candidate && candidate.connection !== device.connection) {
    const policy = transportPolicy(candidate.connection, settings, recordingActive);
    if (policy === 'stay') return 'disconnect';
    return policy === 'switch' ? 'switch' : 'ask';
  }
  if (reconnect && device.connection === 'Wi-Fi' && waiting) return 'wait';
  if (!reconnect) return 'disconnect';
  return candidate ? 'reconnect' : 'discover';
}

function recommendConnectionMethod(availableMethods, {intent = 'control', currentMethod = null, recordingActive = false} = {}) {
  const available = new Set(Array.isArray(availableMethods) ? availableMethods : Array.from(availableMethods || []));
  const ranked = CONNECTION_METHOD_RANK.filter(method => available.has(method));
  if (!ranked.length) {
    return {
      recommended: null,
      alternatives: [],
      requiresConfirmation: false,
      reason: 'no_available_methods',
    };
  }
  const [recommended, ...alternatives] = ranked;
  const switching = Boolean(currentMethod && currentMethod !== recommended);
  const downgraded = VIEW_ONLY_METHODS.has(recommended) && (
    intent === 'control' || (Boolean(currentMethod) && !VIEW_ONLY_METHODS.has(currentMethod))
  );
  const recording = Boolean(recordingActive);
  const requiresConfirmation = recording || switching || downgraded;
  let reason = 'best_available';
  if (recording) reason = 'recording_active';
  else if (downgraded) reason = 'downgrade_to_view_only';
  else if (switching) reason = 'switch_method';
  else if (currentMethod === recommended) reason = 'stay_current_method';
  return {recommended, alternatives, requiresConfirmation, reason};
}

// One local HTTP timeout or video stall does not prove the device disappeared.
function healthFailure(reason, failures) {
  if (reason === 'transport_closed' || reason === 'input_unresponsive') {
    return {reason, transient:false};
  }
  return {reason: reason === 'video_stalled' ? reason : 'health_unavailable', transient:failures < 3};
}

module.exports = {
  CONNECTION_METHOD_RANK,
  normalize,
  reconnectDelay,
  canAutoConnect,
  transportPolicy,
  recoveryAction,
  healthFailure,
  recommendConnectionMethod,
};
