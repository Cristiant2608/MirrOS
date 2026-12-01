package com.mirros.android.ui

import android.app.Application
import android.content.ClipData
import android.content.ClipboardManager
import android.content.ContentValues
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.hardware.usb.UsbDevice
import android.os.Build
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import android.util.Log
import android.view.Surface
import android.view.TextureView
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.mirros.android.backend.BatteryStatus
import com.mirros.android.backend.InspectedIosDevice
import com.mirros.android.backend.InstalledIosApp
import com.mirros.android.backend.MirrosApiClient
import com.mirros.android.backend.MirrosForegroundService
import com.mirros.android.backend.PythonBackend
import com.mirros.android.media.AacEldAudioPlayer
import com.mirros.android.media.HevcVideoPlayer
import com.mirros.android.media.ScreenRecorder
import com.mirros.android.media.VideoStreamMetrics
import com.mirros.android.usb.AppleUsbHostManager
import com.mirros.android.usb.AttachedAppleUsb
import com.mirros.android.usb.NativeUsbmuxd
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

enum class MirrosSection {
    PHONE, AUDIO, CLIPBOARD, APPEARANCE, HELP
}

data class MirrosUiState(
    val theme: MirrosThemeId = MirrosThemeId.OSCURO,
    val lang: AppLang = AppLang.ES,
    val section: MirrosSection = MirrosSection.PHONE,
    val phoneOnlyMode: Boolean = false,
    val controlsRailExpanded: Boolean = true,
    val showKeyboardBar: Boolean = false,
    val usbmuxReady: Boolean = false,
    val pythonReady: Boolean = false,
    val usbDevices: List<AttachedAppleUsb> = emptyList(),
    val inspectedDevices: List<InspectedIosDevice> = emptyList(),
    val activeDevice: InspectedIosDevice? = null,
    val phase: String = "idle", // idle, inspecting, needs_trust, needs_dev_mode, tunnel, ddi, starting, ready, error
    val statusMessage: String = "Esperando iPhone por USB-C",
    val errorDetail: String? = null,
    val streamPort: Int = 0,
    val videoMetrics: VideoStreamMetrics? = null,
    val videoStatus: String = "",
    val manualRotationDegrees: Int? = null, // null = follow iPhone orientation automatically
    val autoLandscapeDismissed: Boolean = false,
    val orientation: String = "portrait",
    val audioEnabled: Boolean = true,
    val audioStatus: String = "Inactivo",
    val audioVolume: Float = 0.85f,
    val battery: BatteryStatus? = null,
    val displayMode: String = "dual",
    val iosStyle: String = "dark",
    val mediaPaused: Boolean = false,
    val mediaPauseReason: String? = null,
    val cameraFrame: Bitmap? = null,
    val accessibility: Map<String, Boolean> = emptyMap(),
    val screenDimActive: Boolean = false,
    val dimShortcut: String = "MirrOS Dim",
    val restoreShortcut: String = "MirrOS Restore",
    val recording: Boolean = false,
    val recordingDurationSec: Long = 0,
    val recordingBytes: Long = 0,
    val showAppsModal: Boolean = false,
    val appsLoading: Boolean = false,
    val installedApps: List<InstalledIosApp> = emptyList(),
    val notice: String? = null,
    val logs: List<String> = emptyList()
) {
    val isConnected: Boolean get() = phase == "ready" && streamPort > 0
    val isLiveVideo: Boolean get() = isConnected && videoMetrics != null && !mediaPaused

    /** Matches MirrOS frontend/src/orientation.js frameRotation(orientation, fw, fh). */
    val effectiveRotationDegrees: Int
        get() {
            manualRotationDegrees?.let { return ((it % 360) + 360) % 360 }
            val autoAngle = when (orientation) {
                "portraitUpsideDown" -> 180
                "landscapeLeft" -> 270 // -90 deg
                "landscapeRight" -> 90
                else -> 0
            }
            val fw = videoMetrics?.width ?: 0
            val fh = videoMetrics?.height ?: 0
            // If iOS already rotated the encoded buffer to landscape, do not double-rotate
            if (fw > fh && (autoAngle == 90 || autoAngle == 270)) return 0
            return autoAngle
        }

    val isPhoneLandscape: Boolean
        get() {
            val rot = effectiveRotationDegrees
            if (rot == 90 || rot == 270) return true
            val fw = videoMetrics?.width ?: 0
            val fh = videoMetrics?.height ?: 0
            return fw > fh
        }

    val isAutoLandscapeFullscreen: Boolean
        get() = isConnected && isPhoneLandscape && !phoneOnlyMode && !autoLandscapeDismissed

    val isFullscreenStage: Boolean
        get() = phoneOnlyMode || isAutoLandscapeFullscreen
}

class MirrosViewModel(application: Application) : AndroidViewModel(application) {
    companion object {
        private const val TAG = "MirrosViewModel"
        private const val PREFS_NAME = "mirros_prefs"
    }

    private val appContext = application.applicationContext
    private val prefs = appContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    private val _ui = MutableStateFlow(loadInitialUiState())
    val ui: StateFlow<MirrosUiState> = _ui.asStateFlow()

    private val screenRecorder = ScreenRecorder(appContext)
    private var usbHostManager: AppleUsbHostManager? = null
    private var apiClient: MirrosApiClient? = null
    private var videoPlayer: HevcVideoPlayer? = null
    private var audioPlayer: AacEldAudioPlayer? = null

    @Volatile
    private var currentSurface: Surface? = null
    @Volatile
    private var currentTextureView: TextureView? = null
    @Volatile
    private var userManuallyDisconnected = false

    private var discoveryJob: Job? = null
    private var telemetryJob: Job? = null
    private var cameraLoopJob: Job? = null
    private var noticeJob: Job? = null

    init {
        bootstrapEngine()
    }

    private fun loadInitialUiState(): MirrosUiState {
        val themeKey = prefs.getString("theme", MirrosThemeId.OSCURO.key)
        val theme = MirrosThemeId.entries.firstOrNull { it.key == themeKey } ?: MirrosThemeId.OSCURO
        val langCode = prefs.getString("lang", AppLang.ES.code)
        val lang = AppLang.entries.firstOrNull { it.code == langCode } ?: AppLang.ES
        return MirrosUiState(
            theme = theme,
            lang = lang,
            audioEnabled = prefs.getBoolean("audio_enabled", true),
            audioVolume = prefs.getFloat("audio_volume", 0.85f),
            dimShortcut = prefs.getString("dim_shortcut", "MirrOS Dim") ?: "MirrOS Dim",
            restoreShortcut = prefs.getString("restore_shortcut", "MirrOS Restore") ?: "MirrOS Restore"
        )
    }

    private fun appendLog(msg: String) {
        Log.i(TAG, msg)
        val ts = SimpleDateFormat("HH:mm:ss", Locale.US).format(Date())
        _ui.update { state ->
            state.copy(logs = (state.logs + "[$ts] $msg").takeLast(60))
        }
    }

    fun showNotice(msg: String) {
        _ui.update { it.copy(notice = msg) }
        noticeJob?.cancel()
        noticeJob = viewModelScope.launch {
            delay(3200)
            _ui.update { if (it.notice == msg) it.copy(notice = null) else it }
        }
    }

    private fun bootstrapEngine() {
        viewModelScope.launch(Dispatchers.IO) {
            appendLog("Iniciando usbmuxd nativo (libusb + libplist) en 127.0.0.1:${PythonBackend.USBMUX_PORT}…")
            val lockdownDir = File(appContext.filesDir, "lockdown").apply { mkdirs() }.absolutePath
            val muxOk = NativeUsbmuxd.startServer(lockdownDir, PythonBackend.USBMUX_PORT)
            _ui.update { it.copy(usbmuxReady = muxOk) }
            if (!muxOk) {
                appendLog("ERROR: no se pudo iniciar el servicio usbmuxd nativo")
                _ui.update {
                    it.copy(
                        phase = "error",
                        statusMessage = "Error iniciando usbmuxd nativo"
                    )
                }
                return@launch
            }
            appendLog("usbmuxd nativo escuchando en 127.0.0.1:${PythonBackend.USBMUX_PORT}")

            appendLog("Inicializando backend MirrOS + pymobiledevice3 11.32.0…")
            val pyOk = PythonBackend.init(appContext)
            _ui.update { it.copy(pythonReady = pyOk) }
            if (!pyOk) {
                appendLog("ERROR: no se pudo inicializar el entorno Python")
                _ui.update {
                    it.copy(
                        phase = "error",
                        statusMessage = "Error inicializando entorno Python"
                    )
                }
                return@launch
            }
            appendLog("Backend Python listo")
            val selfTest = PythonBackend.runSelfTest()
            appendLog("Self-test: $selfTest")

            withContext(Dispatchers.Main) {
                startUsbHostMonitoring()
            }
            startDiscoveryLoop()
        }
    }

    private fun startUsbHostMonitoring() {
        val manager = AppleUsbHostManager(
            context = appContext,
            onDevicesChanged = { list ->
                _ui.update { it.copy(usbDevices = list) }
                if (list.isEmpty()) {
                    userManuallyDisconnected = false
                    stopMediaAndSession(resetManual = false)
                }
            },
            onPermissionNeeded = { dev ->
                showNotice("Acepta el permiso USB para ${dev.productName ?: "iPhone"}")
            },
            onLog = { appendLog(it) }
        )
        usbHostManager = manager
        manager.start()
    }

    fun onUsbDeviceAttachedIntent(device: UsbDevice) {
        userManuallyDisconnected = false
        usbHostManager?.handleIncomingDevice(device)
    }

    fun scanAndReconnect() {
        userManuallyDisconnected = false
        appendLog("Escaneando puertos USB-C…")
        usbHostManager?.scanConnectedDevices()
        viewModelScope.launch(Dispatchers.IO) {
            val state = _ui.value
            if (state.phase == "error" || state.phase == "needs_trust" || state.phase == "needs_dev_mode") {
                PythonBackend.stopSession()
                _ui.update { it.copy(phase = "idle", errorDetail = null) }
            }
        }
    }

    fun requestTrustOnActiveDevice() {
        val udid = _ui.value.activeDevice?.udid ?: _ui.value.inspectedDevices.firstOrNull()?.udid ?: return
        viewModelScope.launch(Dispatchers.IO) {
            appendLog("Enviando solicitud de confianza (Pair) a $udid…")
            val paired = PythonBackend.triggerPair(udid)
            if (paired) {
                showNotice("iPhone emparejado correctamente")
                scanAndReconnect()
            } else {
                showNotice("Desbloquea el iPhone y pulsa «Confiar»")
            }
        }
    }

    private fun startDiscoveryLoop() {
        discoveryJob?.cancel()
        discoveryJob = viewModelScope.launch(Dispatchers.IO) {
            var lastAutoStartUdid: String? = null
            while (isActive) {
                val pyState = PythonBackend.getState()
                val currentPhase = pyState.phase

                if (currentPhase in setOf("inspecting", "tunnel", "ddi", "starting", "ready")) {
                    _ui.update { s ->
                        s.copy(
                            phase = pyState.phase,
                            statusMessage = pyState.message,
                            activeDevice = pyState.device ?: s.activeDevice,
                            streamPort = pyState.port,
                            errorDetail = pyState.error
                        )
                    }
                    if (currentPhase == "ready" && pyState.port > 0 && videoPlayer == null) {
                        onBackendStreamReady(pyState.port, pyState.device)
                    }
                    delay(500)
                    continue
                }

                if (currentPhase in setOf("needs_trust", "needs_dev_mode", "error")) {
                    _ui.update { s ->
                        s.copy(
                            phase = pyState.phase,
                            statusMessage = pyState.message,
                            activeDevice = pyState.device ?: s.activeDevice,
                            errorDetail = pyState.error
                        )
                    }
                    // If waiting for Trust or Dev Mode, re-inspect every 2.5s so it connects automatically once enabled!
                    if (currentPhase == "needs_trust" || currentPhase == "needs_dev_mode") {
                        delay(2500)
                        val (devices, _) = PythonBackend.inspectDevices()
                        val match = devices.firstOrNull { it.udid == pyState.udid } ?: devices.firstOrNull()
                        if (match != null && match.paired && match.developerMode && !userManuallyDisconnected) {
                            appendLog("iPhone autorizado (${match.name}); iniciando sesión…")
                            PythonBackend.startSession(match.udid, PythonBackend.STREAM_HTTP_PORT)
                        }
                        continue
                    }
                    delay(2000)
                    continue
                }

                // Idle: inspect usbmuxd devices if any USB iPhone is attached
                val attachedCount = NativeUsbmuxd.getDeviceCount()
                if (attachedCount > 0 || _ui.value.usbDevices.isNotEmpty()) {
                    val (devices, err) = PythonBackend.inspectDevices()
                    if (err != null) {
                        appendLog("Inspección USB: $err")
                    }
                    _ui.update { it.copy(inspectedDevices = devices) }
                    val target = devices.firstOrNull()
                    if (target != null) {
                        _ui.update { it.copy(activeDevice = target) }
                        if (!userManuallyDisconnected && target.udid != lastAutoStartUdid) {
                            if (!target.paired) {
                                PythonBackend.triggerPair(target.udid)
                                _ui.update {
                                    it.copy(
                                        phase = "needs_trust",
                                        statusMessage = "Desbloquea el iPhone y pulsa «Confiar»."
                                    )
                                }
                            } else if (!target.developerMode) {
                                _ui.update {
                                    it.copy(
                                        phase = "needs_dev_mode",
                                        statusMessage = "Activa el Modo desarrollador en el iPhone (Ajustes > Privacidad y seguridad)."
                                    )
                                }
                            } else {
                                lastAutoStartUdid = target.udid
                                appendLog("iPhone listo: ${target.name} (${target.model}, iOS ${target.version})")
                                MirrosForegroundService.start(appContext, "Conectando con ${target.name} por USB")
                                PythonBackend.startSession(target.udid, PythonBackend.STREAM_HTTP_PORT)
                            }
                        }
                    } else {
                        lastAutoStartUdid = null
                    }
                } else {
                    lastAutoStartUdid = null
                    if (_ui.value.phase != "idle") {
                        _ui.update {
                            it.copy(
                                phase = "idle",
                                statusMessage = "Esperando iPhone por USB-C",
                                activeDevice = null,
                                inspectedDevices = emptyList(),
                                videoMetrics = null,
                                battery = null
                            )
                        }
                    }
                }
                delay(1200)
            }
        }
    }

    private fun onBackendStreamReady(port: Int, device: InspectedIosDevice?) {
        appendLog("Servidor MirrOS listo en 127.0.0.1:$port")
        MirrosForegroundService.start(appContext, "Duplicando ${device?.name ?: "iPhone"} por USB")

        val client = MirrosApiClient(port)
        client.connectControlWebSocket()
        apiClient = client

        val vPlayer = HevcVideoPlayer(
            port = port,
            screenRecorder = screenRecorder,
            onMetrics = { m ->
                _ui.update { it.copy(videoMetrics = m) }
            },
            onStatus = { st ->
                _ui.update { it.copy(videoStatus = st) }
            }
        )
        currentSurface?.let { vPlayer.setSurface(it) }
        vPlayer.start()
        videoPlayer = vPlayer

        if (_ui.value.audioEnabled) {
            startAudioPlayer(port)
        }

        startTelemetryLoop(client)
    }

    private fun startAudioPlayer(port: Int) {
        audioPlayer?.stop()
        val aPlayer = AacEldAudioPlayer(
            port = port,
            onStatus = { st -> _ui.update { it.copy(audioStatus = st) } }
        )
        aPlayer.setVolume(_ui.value.audioVolume)
        aPlayer.start()
        audioPlayer = aPlayer
    }

    private fun startTelemetryLoop(client: MirrosApiClient) {
        telemetryJob?.cancel()
        telemetryJob = viewModelScope.launch(Dispatchers.IO) {
            // Initial queries
            runCatching { client.getIosStyle() }.getOrNull()?.let { style ->
                _ui.update { it.copy(iosStyle = style) }
            }
            runCatching { client.getAccessibility() }.getOrNull()?.let { acc ->
                _ui.update { it.copy(accessibility = acc) }
            }
            runCatching { client.getDisplayMode() }.getOrNull()?.let { mode ->
                _ui.update { it.copy(displayMode = mode) }
            }

            var tick = 0
            while (isActive && _ui.value.isConnected) {
                if (tick % 30 == 0) {
                    runCatching { client.getBattery() }.getOrNull()?.let { bat ->
                        if (_ui.value.battery != bat) {
                            _ui.update { it.copy(battery = bat) }
                        }
                    }
                }
                // Snappy orientation follow (~800ms, persistent SpringBoardServices connection)
                runCatching { client.getOrientation() }.getOrNull()?.let { ori ->
                    if (_ui.value.orientation != ori) {
                        val enteringLandscape = (ori == "landscapeLeft" || ori == "landscapeRight")
                        _ui.update {
                            it.copy(
                                orientation = ori,
                                manualRotationDegrees = null,
                                autoLandscapeDismissed = false,
                                controlsRailExpanded = if (enteringLandscape) false else it.controlsRailExpanded
                            )
                        }
                    }
                }
                if (tick % 6 == 2) {
                    val media = runCatching { client.getMediaState() }.getOrNull()
                    if (media != null) {
                        val wasPaused = _ui.value.mediaPaused
                        if (wasPaused != media.paused || _ui.value.mediaPauseReason != media.reason) {
                            _ui.update {
                                it.copy(mediaPaused = media.paused, mediaPauseReason = media.reason)
                            }
                        }
                        if (media.paused && !wasPaused) {
                            startCameraViewfinderLoop(client)
                        } else if (!media.paused && wasPaused) {
                            stopCameraViewfinderLoop()
                        }
                    }
                }
                if (screenRecorder.isRecording) {
                    _ui.update {
                        it.copy(
                            recording = true,
                            recordingDurationSec = screenRecorder.getDurationSeconds(),
                            recordingBytes = screenRecorder.getBytesWritten()
                        )
                    }
                }
                tick++
                delay(800)
            }
        }
    }

    private fun startCameraViewfinderLoop(client: MirrosApiClient) {
        cameraLoopJob?.cancel()
        cameraLoopJob = viewModelScope.launch(Dispatchers.IO) {
            while (isActive && _ui.value.mediaPaused && _ui.value.isConnected) {
                val bytes = client.fetchCameraFrame()
                if (bytes != null && bytes.isNotEmpty()) {
                    val bmp = BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
                    if (bmp != null) {
                        _ui.update { it.copy(cameraFrame = bmp) }
                    }
                }
                delay(180)
            }
        }
    }

    private fun stopCameraViewfinderLoop() {
        cameraLoopJob?.cancel()
        cameraLoopJob = null
        _ui.update { it.copy(cameraFrame = null) }
    }

    fun attachTextureView(tv: TextureView?, surface: Surface?) {
        currentTextureView = tv
        currentSurface = surface
        videoPlayer?.setSurface(surface)
    }

    fun safeDisconnect() {
        userManuallyDisconnected = true
        stopMediaAndSession(resetManual = false)
        showNotice("Sesión desconectada de forma segura")
    }

    private fun stopMediaAndSession(resetManual: Boolean) {
        if (resetManual) userManuallyDisconnected = false
        telemetryJob?.cancel()
        stopCameraViewfinderLoop()
        if (screenRecorder.isRecording) {
            screenRecorder.stop()
        }
        videoPlayer?.stop()
        videoPlayer = null
        audioPlayer?.stop()
        audioPlayer = null

        val client = apiClient
        apiClient = null
        viewModelScope.launch(Dispatchers.IO) {
            client?.endSession()
            PythonBackend.stopSession()
        }
        MirrosForegroundService.stop(appContext)
        _ui.update {
            it.copy(
                phase = "idle",
                statusMessage = "Esperando iPhone por USB-C",
                streamPort = 0,
                videoMetrics = null,
                audioStatus = "Inactivo",
                recording = false,
                mediaPaused = false,
                cameraFrame = null
            )
        }
    }

    // --- Touch & Gestures ---
    fun sendTouch(contact: Boolean, normX: Float, normY: Float) {
        val client = apiClient ?: return
        // Exact match with MirrOS frontend/src/orientation.js devicePoint(point, rotation)
        val rot = _ui.value.effectiveRotationDegrees
        val (tx, ty) = when (rot) {
            90 -> normY to (1f - normX)
            180 -> (1f - normX) to (1f - normY)
            270 -> (1f - normY) to normX
            else -> normX to normY
        }
        // Snap near-edge starts to 0 or 65535 so iOS system edge gestures (Home/Control Center) trigger reliably
        val x = snapEdge((tx * 65535f).toInt())
        val y = snapEdge((ty * 65535f).toInt())
        client.sendTouch(contact, x, y)
    }

    private fun snapEdge(v: Int): Int = when {
        v <= 1400 -> 0
        v >= 64135 -> 65535
        else -> v.coerceIn(0, 65535)
    }

    fun sendButton(name: String) {
        viewModelScope.launch {
            apiClient?.sendButton(name)
        }
    }

    fun triggerAppSwitcher() {
        viewModelScope.launch { apiClient?.triggerAppSwitcher() }
    }

    fun triggerControlCenter() {
        viewModelScope.launch {
            apiClient?.performSwipe(60000, 0, 60000, 29500, steps = 10, durationMs = 180)
        }
    }

    fun triggerNotifications() {
        viewModelScope.launch {
            apiClient?.performSwipe(32768, 0, 32768, 36000, steps = 10, durationMs = 180)
        }
    }

    fun triggerWake() {
        viewModelScope.launch {
            val ok = apiClient?.wakeDevice() == true
            if (ok) _ui.update { it.copy(displayMode = "dual") }
        }
    }

    fun setDisplayMode(mode: String) {
        viewModelScope.launch {
            val ok = apiClient?.setDisplayMode(mode) == true
            if (ok) _ui.update { it.copy(displayMode = mode) }
            else showNotice("No se pudo cambiar el modo de pantalla")
        }
    }

    fun setIosStyle(style: String) {
        viewModelScope.launch {
            val ok = apiClient?.setIosStyle(style) == true
            if (ok) _ui.update { it.copy(iosStyle = style) }
        }
    }

    fun toggleMediaPause(paused: Boolean, exitApp: Boolean = false) {
        viewModelScope.launch {
            val (ok, msg) = apiClient?.setMediaPaused(paused, exitApp) ?: (false to "Sin conexión")
            if (ok) {
                _ui.update { it.copy(mediaPaused = paused, mediaPauseReason = if (paused) "manual" else null) }
                val client = apiClient
                if (paused && client != null) startCameraViewfinderLoop(client) else stopCameraViewfinderLoop()
            } else if (msg != null) {
                showNotice(msg)
            }
        }
    }

    fun triggerCameraShutter() {
        viewModelScope.launch {
            if (apiClient?.triggerCameraShutter() == true) {
                showNotice("Disparador enviado")
            }
        }
    }

    fun toggleAccessibility(key: String, value: Boolean) {
        viewModelScope.launch {
            if (apiClient?.setAccessibility(key, value) == true) {
                _ui.update { it.copy(accessibility = it.accessibility + (key to value)) }
            }
        }
    }

    fun triggerScreenDim(action: String) {
        val state = _ui.value
        viewModelScope.launch {
            val res = apiClient?.triggerScreenDim(action, state.dimShortcut, state.restoreShortcut)
            if (res != null) {
                _ui.update { it.copy(screenDimActive = res.active) }
            } else {
                showNotice("No se pudo ejecutar el atajo de atenuación")
            }
        }
    }

    fun updateDimShortcuts(dimName: String, restoreName: String) {
        val cleanDim = dimName.trim().ifEmpty { "MirrOS Dim" }
        val cleanRestore = restoreName.trim().ifEmpty { "MirrOS Restore" }
        prefs.edit()
            .putString("dim_shortcut", cleanDim)
            .putString("restore_shortcut", cleanRestore)
            .apply()
        _ui.update { it.copy(dimShortcut = cleanDim, restoreShortcut = cleanRestore) }
        showNotice("Atajos guardados")
    }

    fun rotateView90() {
        _ui.update { it.copy(manualRotationDegrees = (it.effectiveRotationDegrees + 90) % 360) }
    }

    // --- Keyboard HID ---
    fun sendHidUsages(usages: List<Int>) {
        val client = apiClient ?: return
        viewModelScope.launch(Dispatchers.IO) {
            client.sendKeyUsages(usages)
            delay(25)
            client.sendKeyUsages(emptyList())
        }
    }

    fun typeTextOverHid(text: String) {
        val client = apiClient ?: return
        viewModelScope.launch(Dispatchers.IO) {
            for (ch in text) {
                val usages = HidKeyMapper.mapAsciiChar(ch)
                if (usages != null) {
                    client.sendKeyUsages(usages)
                    delay(20)
                    client.sendKeyUsages(emptyList())
                    delay(18)
                }
            }
        }
    }

    // --- Audio ---
    fun toggleAudio() {
        val next = !_ui.value.audioEnabled
        prefs.edit().putBoolean("audio_enabled", next).apply()
        _ui.update { it.copy(audioEnabled = next) }
        if (next && _ui.value.isConnected) {
            startAudioPlayer(_ui.value.streamPort)
        } else {
            audioPlayer?.stop()
            audioPlayer = null
            _ui.update { it.copy(audioStatus = "Desactivado") }
        }
    }

    fun setAudioVolume(volume: Float) {
        val clamped = volume.coerceIn(0f, 1f)
        prefs.edit().putFloat("audio_volume", clamped).apply()
        _ui.update { it.copy(audioVolume = clamped) }
        audioPlayer?.setVolume(clamped)
    }

    // --- Apps ---
    fun openAppsModal() {
        _ui.update { it.copy(showAppsModal = true, appsLoading = true) }
        viewModelScope.launch {
            val apps = apiClient?.listApps().orEmpty()
            _ui.update { it.copy(appsLoading = false, installedApps = apps) }
        }
    }

    fun closeAppsModal() {
        _ui.update { it.copy(showAppsModal = false) }
    }

    fun launchIosApp(bundleId: String) {
        viewModelScope.launch {
            val ok = apiClient?.launchApp(bundleId) == true
            if (ok) {
                _ui.update { it.copy(showAppsModal = false) }
                showNotice("Abriendo app en el iPhone")
            } else {
                showNotice("No se pudo abrir la aplicación")
            }
        }
    }

    // --- Clipboard ---
    fun sendAndroidClipboardToPhone() {
        val cm = appContext.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        val text = cm.primaryClip?.getItemAt(0)?.coerceToText(appContext)?.toString()
        if (text.isNullOrEmpty()) {
            showNotice("El portapapeles de Android está vacío")
            return
        }
        sendTextToPhoneClipboard(text)
    }

    fun sendTextToPhoneClipboard(text: String) {
        if (text.isEmpty()) return
        viewModelScope.launch {
            val ok = apiClient?.writeIosClipboardText(text) == true
            showNotice(if (ok) "Texto copiado al portapapeles del iPhone" else "No se pudo enviar al iPhone")
        }
    }

    fun pullPhoneClipboardToAndroid() {
        viewModelScope.launch {
            val text = apiClient?.readIosClipboardText()
            if (text.isNullOrEmpty()) {
                showNotice("Sin texto en el portapapeles del iPhone")
            } else {
                val cm = appContext.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                cm.setPrimaryClip(ClipData.newPlainText("MirrOS", text))
                showNotice("Portapapeles del iPhone copiado a Android")
            }
        }
    }

    // --- Screenshot (TextureView GPU readback) & Recording (MediaMuxer) ---
    fun captureScreenshot() {
        val tv = currentTextureView
        if (tv == null || !tv.isAvailable || tv.width <= 0 || tv.height <= 0) {
            showNotice("No hay fotograma activo para capturar")
            return
        }
        val bitmap = tv.bitmap
        if (bitmap == null) {
            showNotice("No se pudo capturar la vista")
            return
        }
        viewModelScope.launch(Dispatchers.IO) {
            val saved = saveBitmapToGallery(bitmap)
            bitmap.recycle()
            showNotice(if (saved) "Captura guardada en Pictures/MirrOS" else "Error guardando captura")
        }
    }

    private fun saveBitmapToGallery(bitmap: Bitmap): Boolean {
        val stamp = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date())
        val name = "MirrOS-$stamp.png"
        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                val values = ContentValues().apply {
                    put(MediaStore.Images.Media.DISPLAY_NAME, name)
                    put(MediaStore.Images.Media.MIME_TYPE, "image/png")
                    put(MediaStore.Images.Media.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/MirrOS")
                }
                val uri = appContext.contentResolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values)
                    ?: return false
                appContext.contentResolver.openOutputStream(uri)?.use { out ->
                    bitmap.compress(Bitmap.CompressFormat.PNG, 100, out)
                }
                true
            } else {
                val dir = File(
                    Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_PICTURES),
                    "MirrOS"
                ).apply { mkdirs() }
                FileOutputStream(File(dir, name)).use { out ->
                    bitmap.compress(Bitmap.CompressFormat.PNG, 100, out)
                }
                true
            }
        } catch (t: Throwable) {
            Log.e(TAG, "saveBitmapToGallery failed", t)
            false
        }
    }

    fun toggleRecording() {
        if (screenRecorder.isRecording) {
            val path = screenRecorder.stop()
            _ui.update { it.copy(recording = false, recordingDurationSec = 0, recordingBytes = 0) }
            showNotice(if (path != null) "Grabación guardada en Movies/MirrOS" else "Grabación detenida")
            return
        }
        val cfg = videoPlayer?.getCurrentConfig()
        if (cfg == null) {
            showNotice("Espera a que inicie el video HEVC para grabar")
            return
        }
        val ok = screenRecorder.start(cfg.codedWidth, cfg.codedHeight, cfg.annexBCsd)
        if (ok) {
            _ui.update { it.copy(recording = true, recordingDurationSec = 0, recordingBytes = 0) }
            viewModelScope.launch { apiClient?.requestPli() }
            showNotice("Grabando video HEVC en MP4…")
        } else {
            showNotice("No se pudo iniciar la grabación")
        }
    }

    // --- UI Preferences ---
    fun setSection(section: MirrosSection) {
        _ui.update { it.copy(section = section) }
    }

    fun setTheme(theme: MirrosThemeId) {
        prefs.edit().putString("theme", theme.key).apply()
        _ui.update { it.copy(theme = theme) }
    }

    fun setLang(lang: AppLang) {
        prefs.edit().putString("lang", lang.code).apply()
        _ui.update { it.copy(lang = lang) }
    }

    fun togglePhoneOnlyMode() {
        _ui.update { s ->
            if (s.isAutoLandscapeFullscreen) {
                s.copy(autoLandscapeDismissed = true)
            } else {
                s.copy(phoneOnlyMode = !s.phoneOnlyMode, autoLandscapeDismissed = false)
            }
        }
    }

    fun toggleControlsRail() {
        _ui.update { it.copy(controlsRailExpanded = !it.controlsRailExpanded) }
    }

    fun toggleKeyboardBar() {
        _ui.update { it.copy(showKeyboardBar = !it.showKeyboardBar) }
    }

    fun copyDiagnosticsToClipboard() {
        viewModelScope.launch {
            val backendDiag = apiClient?.getDiagnostics() ?: "{}"
            val st = _ui.value
            val summary = buildString {
                appendLine("MirrOS-Android 1.4.0-android")
                appendLine("Android ${Build.VERSION.RELEASE} (SDK ${Build.VERSION.SDK_INT}) · ${Build.MODEL}")
                appendLine("usbmuxd=${st.usbmuxReady} python=${st.pythonReady} phase=${st.phase}")
                appendLine("USB attached=${st.usbDevices.size} inspected=${st.inspectedDevices.size}")
                st.videoMetrics?.let {
                    appendLine("Video=${it.width}x${it.height} @ ${it.fps}fps decoder=${it.decoderName} hw=${it.isHardware}")
                }
                appendLine("Backend diagnostics: $backendDiag")
                appendLine("--- Logs ---")
                st.logs.takeLast(20).forEach { appendLine(it) }
            }
            val cm = appContext.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            cm.setPrimaryClip(ClipData.newPlainText("MirrOS Diagnostics", summary))
            showNotice("Diagnóstico copiado al portapapeles")
        }
    }

    override fun onCleared() {
        super.onCleared()
        discoveryJob?.cancel()
        stopMediaAndSession(resetManual = false)
        usbHostManager?.stop()
        NativeUsbmuxd.stopServer()
    }
}
