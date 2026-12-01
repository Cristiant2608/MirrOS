package com.mirros.android.ui

import android.graphics.Matrix
import android.graphics.SurfaceTexture
import android.view.MotionEvent
import android.view.Surface
import android.view.TextureView
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.*
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.window.Dialog
import com.mirros.android.backend.InstalledIosApp

@Composable
fun MirrosApp(
    vm: MirrosViewModel,
    onWindowModeChanged: (immersive: Boolean, forceLandscape: Boolean) -> Unit
) {
    val state by vm.ui.collectAsState()
    val strings = remember(state.lang) { stringsFor(state.lang) }

    val isFullscreen = state.isFullscreenStage
    val forceLandscape = isFullscreen && state.isPhoneLandscape

    LaunchedEffect(isFullscreen, forceLandscape) {
        onWindowModeChanged(isFullscreen, forceLandscape)
    }

    // Keep a single TextureView instance across Studio <-> Fullscreen transitions so video never blinks or drops frames
    val sharedVideoView = remember(vm) {
        movableContentOf<Int> { rotDeg ->
            AndroidView(
                factory = { ctx ->
                    TextureView(ctx).apply {
                        var activeSurface: Surface? = null
                        addOnLayoutChangeListener { v, l, t, r, b, _, _, _, _ ->
                            val w = (r - l).toFloat()
                            val h = (b - t).toFloat()
                            if (w > 0f && h > 0f) {
                                applyTextureViewTransform(v as TextureView, vm.ui.value.effectiveRotationDegrees, w, h)
                            }
                        }
                        surfaceTextureListener = object : TextureView.SurfaceTextureListener {
                            override fun onSurfaceTextureAvailable(st: SurfaceTexture, width: Int, height: Int) {
                                activeSurface?.release()
                                val s = Surface(st)
                                activeSurface = s
                                applyTextureViewTransform(this@apply, vm.ui.value.effectiveRotationDegrees, width.toFloat(), height.toFloat())
                                vm.attachTextureView(this@apply, s)
                            }

                            override fun onSurfaceTextureSizeChanged(st: SurfaceTexture, width: Int, height: Int) {
                                applyTextureViewTransform(this@apply, vm.ui.value.effectiveRotationDegrees, width.toFloat(), height.toFloat())
                            }

                            override fun onSurfaceTextureDestroyed(st: SurfaceTexture): Boolean {
                                vm.attachTextureView(null, null)
                                activeSurface?.release()
                                activeSurface = null
                                return true
                            }

                            override fun onSurfaceTextureUpdated(st: SurfaceTexture) {}
                        }
                        setOnTouchListener { v, event ->
                            if (!vm.ui.value.isConnected) return@setOnTouchListener false
                            val w = v.width.coerceAtLeast(1).toFloat()
                            val h = v.height.coerceAtLeast(1).toFloat()
                            val nx = (event.x / w).coerceIn(0f, 1f)
                            val ny = (event.y / h).coerceIn(0f, 1f)
                            when (event.actionMasked) {
                                MotionEvent.ACTION_DOWN, MotionEvent.ACTION_MOVE -> {
                                    vm.sendTouch(true, nx, ny)
                                    true
                                }
                                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                                    vm.sendTouch(false, nx, ny)
                                    true
                                }
                                else -> false
                            }
                        }
                    }
                },
                update = { tv ->
                    applyTextureViewTransform(tv, rotDeg, tv.width.toFloat(), tv.height.toFloat())
                },
                modifier = Modifier.fillMaxSize()
            )
        }
    }

    MirrosTheme(themeId = state.theme) {
        val palette = LocalMirrosPalette.current
        val config = LocalConfiguration.current
        val isWideTablet = config.screenWidthDp >= 820

        val rootModifier = if (isFullscreen) {
            Modifier.fillMaxSize().background(Color.Black)
        } else {
            Modifier
                .fillMaxSize()
                .background(palette.bg)
                .statusBarsPadding()
                .navigationBarsPadding()
        }

        Box(modifier = rootModifier) {
            if (isFullscreen) {
                PhoneOnlyStage(
                    state = state,
                    strings = strings,
                    vm = vm,
                    sharedVideoView = sharedVideoView
                )
            } else if (isWideTablet) {
                // Tablet Studio layout matching desktop MirrOS (Sidebar + Live Viewer + Inspector)
                Row(modifier = Modifier.fillMaxSize()) {
                    StudioSidebar(state = state, strings = strings, vm = vm)
                    Column(modifier = Modifier.weight(1f).fillMaxHeight()) {
                        StudioTopBar(state = state, strings = strings, vm = vm)
                        Row(modifier = Modifier.weight(1f).fillMaxWidth()) {
                            ViewerCanvasStage(
                                state = state,
                                strings = strings,
                                vm = vm,
                                sharedVideoView = sharedVideoView,
                                modifier = Modifier.weight(1f).fillMaxHeight()
                            )
                            InspectorPane(
                                state = state,
                                strings = strings,
                                vm = vm,
                                modifier = Modifier
                                    .width(304.dp)
                                    .fillMaxHeight()
                                    .background(palette.surface)
                                    .border(BorderStroke(1.dp, palette.line))
                            )
                        }
                        StudioStatusBar(state = state, strings = strings)
                    }
                }
            } else {
                // Compact / portrait layout: top bar + split or tabbed view + bottom nav
                var showInspectorSheet by remember { mutableStateOf(false) }
                Column(modifier = Modifier.fillMaxSize()) {
                    StudioTopBar(
                        state = state,
                        strings = strings,
                        vm = vm,
                        compactInspectorToggle = { showInspectorSheet = !showInspectorSheet },
                        inspectorOpen = showInspectorSheet
                    )
                    if (showInspectorSheet) {
                        InspectorPane(
                            state = state,
                            strings = strings,
                            vm = vm,
                            modifier = Modifier.weight(1f).fillMaxWidth().background(palette.surface)
                        )
                    } else {
                        ViewerCanvasStage(
                            state = state,
                            strings = strings,
                            vm = vm,
                            sharedVideoView = sharedVideoView,
                            modifier = Modifier.weight(1f).fillMaxWidth()
                        )
                    }
                    CompactBottomNav(
                        state = state,
                        strings = strings,
                        onSelect = { sec ->
                            vm.setSection(sec)
                            showInspectorSheet = true
                        },
                        onShowScreen = { showInspectorSheet = false }
                    )
                }
            }

            // Apps picker modal
            if (state.showAppsModal) {
                AppsPickerDialog(
                    loading = state.appsLoading,
                    apps = state.installedApps,
                    onLaunch = { vm.launchIosApp(it) },
                    onDismiss = { vm.closeAppsModal() }
                )
            }

            // Floating toast notice
            AnimatedVisibility(
                visible = state.notice != null,
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .padding(bottom = 44.dp)
            ) {
                Surface(
                    shape = RoundedCornerShape(12.dp),
                    color = palette.control,
                    border = BorderStroke(1.dp, palette.line),
                    shadowElevation = 6.dp
                ) {
                    Text(
                        text = state.notice ?: "",
                        color = palette.text,
                        fontSize = 12.sp,
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp)
                    )
                }
            }
        }
    }
}

@Composable
private fun MirrosLogoMark() {
    val palette = LocalMirrosPalette.current
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Box(modifier = Modifier.size(width = 24.dp, height = 27.dp)) {
            Box(
                modifier = Modifier
                    .size(width = 15.dp, height = 23.dp)
                    .offset(x = 0.dp, y = 1.dp)
                    .rotate(-10f)
                    .border(1.8.dp, palette.accent.copy(alpha = 0.45f), RoundedCornerShape(4.dp))
            )
            Box(
                modifier = Modifier
                    .size(width = 15.dp, height = 23.dp)
                    .offset(x = 8.dp, y = 4.dp)
                    .background(palette.sidebar, RoundedCornerShape(4.dp))
                    .border(1.8.dp, palette.accent, RoundedCornerShape(4.dp))
            )
        }
        Text(
            text = "Mirros",
            color = palette.text,
            fontSize = 19.sp,
            fontWeight = FontWeight.SemiBold,
            letterSpacing = (-0.6).sp
        )
    }
}

@Composable
private fun StudioSidebar(
    state: MirrosUiState,
    strings: MirrosStrings,
    vm: MirrosViewModel
) {
    val palette = LocalMirrosPalette.current
    Column(
        modifier = Modifier
            .width(204.dp)
            .fillMaxHeight()
            .background(
                Brush.linearGradient(listOf(palette.sidebar, palette.bg))
            )
            .border(BorderStroke(1.dp, palette.line))
            .padding(horizontal = 12.dp, vertical = 14.dp)
    ) {
        Box(modifier = Modifier.padding(horizontal = 8.dp, vertical = 10.dp)) {
            MirrosLogoMark()
        }

        Spacer(Modifier.height(10.dp))
        Text(
            text = strings.deviceHeader,
            color = palette.muted,
            fontSize = 10.sp,
            fontWeight = FontWeight.SemiBold,
            letterSpacing = 0.8.sp,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
        )

        // Device card
        Surface(
            shape = RoundedCornerShape(11.dp),
            color = palette.panel,
            border = BorderStroke(1.dp, palette.line),
            modifier = Modifier.fillMaxWidth()
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                modifier = Modifier.padding(10.dp)
            ) {
                Box(
                    contentAlignment = Alignment.Center,
                    modifier = Modifier
                        .size(width = 32.dp, height = 36.dp)
                        .background(palette.accentSoft, RoundedCornerShape(8.dp))
                ) {
                    Icon(
                        imageVector = Icons.Rounded.Smartphone,
                        contentDescription = null,
                        tint = palette.accent,
                        modifier = Modifier.size(19.dp)
                    )
                }
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = state.activeDevice?.name ?: "iPhone",
                        color = palette.text,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.SemiBold,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                    if (!state.activeDevice?.model.isNullOrBlank()) {
                        Text(
                            text = state.activeDevice?.model ?: "",
                            color = palette.muted,
                            fontSize = 9.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(5.dp)
                    ) {
                        Box(
                            modifier = Modifier
                                .size(6.dp)
                                .background(
                                    if (state.isConnected) palette.success else palette.muted,
                                    CircleShape
                                )
                        )
                        val cap = state.battery?.capacity
                        val label = buildString {
                            append(if (state.isConnected) strings.usbConnected else strings.waitingUsb)
                            if (state.isConnected && cap != null) append(" · $cap%")
                        }
                        Text(
                            text = label,
                            color = palette.muted,
                            fontSize = 10.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                }
            }
        }

        Spacer(Modifier.height(18.dp))
        Text(
            text = strings.controlsHeader,
            color = palette.muted,
            fontSize = 10.sp,
            fontWeight = FontWeight.SemiBold,
            letterSpacing = 0.8.sp,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
        )

        val navItems = listOf(
            Triple(MirrosSection.PHONE, Icons.Outlined.Smartphone, strings.secPhone),
            Triple(MirrosSection.AUDIO, Icons.Outlined.VolumeUp, strings.secAudio),
            Triple(MirrosSection.CLIPBOARD, Icons.Outlined.ContentPaste, strings.secClipboard),
            Triple(MirrosSection.APPEARANCE, Icons.Outlined.Palette, strings.secAppearance),
            Triple(MirrosSection.HELP, Icons.Outlined.HelpOutline, strings.secHelp),
        )

        navItems.forEach { (sec, icon, title) ->
            val selected = state.section == sec
            Surface(
                shape = RoundedCornerShape(8.dp),
                color = if (selected) palette.selected else Color.Transparent,
                border = if (selected) BorderStroke(1.dp, palette.line) else null,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 2.dp)
                    .clip(RoundedCornerShape(8.dp))
                    .clickable { vm.setSection(sec) }
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 9.dp)
                ) {
                    Icon(
                        imageVector = icon,
                        contentDescription = title,
                        tint = if (selected) palette.accent else palette.muted,
                        modifier = Modifier.size(17.dp)
                    )
                    Text(
                        text = title,
                        color = if (selected) palette.text else palette.muted,
                        fontSize = 12.sp,
                        fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
                        modifier = Modifier.weight(1f)
                    )
                    if (selected) {
                        Box(
                            modifier = Modifier
                                .size(5.dp)
                                .background(palette.accent, CircleShape)
                        )
                    }
                }
            }
        }

        Spacer(Modifier.weight(1f))

        OutlinedButton(
            onClick = { vm.togglePhoneOnlyMode() },
            shape = RoundedCornerShape(8.dp),
            border = BorderStroke(1.dp, palette.line),
            colors = ButtonDefaults.outlinedButtonColors(
                containerColor = palette.panel,
                contentColor = palette.text
            ),
            modifier = Modifier.fillMaxWidth().height(38.dp)
        ) {
            Icon(Icons.Rounded.Fullscreen, contentDescription = null, modifier = Modifier.size(16.dp))
            Spacer(Modifier.width(8.dp))
            Text(strings.phoneOnlyBtn, fontSize = 11.sp)
        }

        Spacer(Modifier.height(10.dp))
        Row(
            horizontalArrangement = Arrangement.SpaceBetween,
            modifier = Modifier.fillMaxWidth().padding(horizontal = 4.dp)
        ) {
            Text("Mirros", color = palette.muted, fontSize = 10.sp)
            Text("1.4 · USB-C", color = palette.muted, fontSize = 10.sp)
        }
    }
}

@Composable
private fun StudioTopBar(
    state: MirrosUiState,
    strings: MirrosStrings,
    vm: MirrosViewModel,
    compactInspectorToggle: (() -> Unit)? = null,
    inspectorOpen: Boolean = false
) {
    val palette = LocalMirrosPalette.current
    Row(
        verticalAlignment = Alignment.CenterVertically,
        modifier = Modifier
            .fillMaxWidth()
            .height(54.dp)
            .background(palette.surface)
            .border(BorderStroke(1.dp, palette.line))
            .padding(horizontal = 16.dp)
    ) {
        Text(
            text = state.activeDevice?.name ?: "iPhone",
            color = palette.text,
            fontSize = 13.sp,
            fontWeight = FontWeight.SemiBold
        )
        if (!state.activeDevice?.model.isNullOrBlank()) {
            Spacer(Modifier.width(8.dp))
            Surface(
                shape = RoundedCornerShape(6.dp),
                color = palette.panel,
                border = BorderStroke(1.dp, palette.line)
            ) {
                Text(
                    text = state.activeDevice?.model ?: "",
                    color = palette.muted,
                    fontSize = 10.sp,
                    modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp)
                )
            }
        }

        Spacer(Modifier.weight(1f))

        // Live recording badge
        if (state.recording) {
            Surface(
                shape = RoundedCornerShape(100.dp),
                color = palette.danger.copy(alpha = 0.14f),
                border = BorderStroke(1.dp, palette.danger.copy(alpha = 0.45f)),
                modifier = Modifier
                    .padding(end = 8.dp)
                    .clickable { vm.toggleRecording() }
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
                ) {
                    Box(modifier = Modifier.size(7.dp).background(palette.danger, CircleShape))
                    Text(
                        text = "REC ${formatDuration(state.recordingDurationSec)}",
                        color = palette.danger,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.SemiBold
                    )
                }
            }
        }

        // Battery pill
        state.battery?.capacity?.let { cap ->
            if (state.isConnected) {
                val charging = state.battery.charging
                val tint = when {
                    charging -> Color(0xFF10B981)
                    cap <= 20 -> palette.danger
                    else -> palette.text
                }
                Surface(
                    shape = RoundedCornerShape(100.dp),
                    color = tint.copy(alpha = if (charging || cap <= 20) 0.14f else 0.06f),
                    border = BorderStroke(1.dp, tint.copy(alpha = 0.3f)),
                    modifier = Modifier.padding(end = 8.dp)
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(4.dp),
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp)
                    ) {
                        Icon(
                            imageVector = if (charging) Icons.Rounded.BatteryChargingFull else Icons.Rounded.BatteryStd,
                            contentDescription = null,
                            tint = tint,
                            modifier = Modifier.size(14.dp)
                        )
                        Text("$cap%", color = tint, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
                    }
                }
            }
        }

        // Language quick toggle
        Surface(
            shape = RoundedCornerShape(7.dp),
            color = palette.control,
            border = BorderStroke(1.dp, palette.line),
            modifier = Modifier
                .clip(RoundedCornerShape(7.dp))
                .clickable {
                    val all = AppLang.entries
                    val next = all[(all.indexOf(state.lang) + 1) % all.size]
                    vm.setLang(next)
                }
        ) {
            Text(
                text = state.lang.shortLabel,
                color = palette.text,
                fontSize = 11.sp,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
            )
        }

        Spacer(Modifier.width(6.dp))

        IconButton(
            onClick = { vm.toggleRecording() },
            enabled = state.isConnected || state.recording
        ) {
            Icon(
                imageVector = if (state.recording) Icons.Rounded.StopCircle else Icons.Rounded.FiberManualRecord,
                contentDescription = if (state.recording) strings.recordStop else strings.recordStart,
                tint = if (state.recording) palette.danger else palette.muted
            )
        }

        IconButton(onClick = { vm.togglePhoneOnlyMode() }) {
            Icon(
                imageVector = Icons.Rounded.Fullscreen,
                contentDescription = strings.phoneOnlyBtn,
                tint = palette.muted
            )
        }

        if (compactInspectorToggle != null) {
            IconButton(onClick = compactInspectorToggle) {
                Icon(
                    imageVector = if (inspectorOpen) Icons.Rounded.Close else Icons.Rounded.Tune,
                    contentDescription = "Ajustes",
                    tint = if (inspectorOpen) palette.accent else palette.muted
                )
            }
        }
    }
}

@Composable
private fun ViewerCanvasStage(
    state: MirrosUiState,
    strings: MirrosStrings,
    vm: MirrosViewModel,
    sharedVideoView: @Composable (Int) -> Unit,
    modifier: Modifier = Modifier
) {
    val palette = LocalMirrosPalette.current
    Column(
        modifier = modifier
            .background(
                Brush.radialGradient(
                    colors = listOf(palette.glow, palette.canvas)
                )
            )
    ) {
        // Heading bar inside viewer
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
            modifier = Modifier
                .fillMaxWidth()
                .height(44.dp)
                .padding(horizontal = 16.dp)
        ) {
            Surface(
                shape = RoundedCornerShape(100.dp),
                color = palette.panel,
                border = BorderStroke(1.dp, palette.line)
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
                ) {
                    Box(
                        modifier = Modifier
                            .size(6.dp)
                            .background(
                                if (state.isConnected) palette.success else palette.muted,
                                CircleShape
                            )
                    )
                    Text(
                        text = if (state.isConnected) strings.usbConnected else state.statusMessage,
                        color = palette.muted,
                        fontSize = 10.sp,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }
            }

            state.videoMetrics?.let { m ->
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Surface(
                        shape = RoundedCornerShape(6.dp),
                        color = palette.accentSoft
                    ) {
                        Text(
                            text = if (m.isHardware) "HEVC HW" else "HEVC",
                            color = palette.accent,
                            fontSize = 9.sp,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier.padding(horizontal = 7.dp, vertical = 2.dp)
                        )
                    }
                    Text(
                        text = "${m.fps} FPS · ${m.width} × ${m.height}",
                        color = palette.muted,
                        fontSize = 10.sp,
                        fontFamily = FontFamily.Monospace
                    )
                }
            }
        }

        // Main stage: iPhone bezel + collapsible quick-controls rail
        Row(
            horizontalArrangement = Arrangement.Center,
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth()
                .padding(horizontal = 10.dp, vertical = 4.dp)
        ) {
            PhoneBezelStage(
                state = state,
                strings = strings,
                vm = vm,
                sharedVideoView = sharedVideoView,
                edgeToEdge = false,
                modifier = Modifier.weight(1f).fillMaxHeight()
            )
            Spacer(Modifier.width(4.dp))
            QuickControlsRail(state = state, strings = strings, vm = vm)
        }

        // Optional on-screen keyboard bar for typing directly into iPhone over HID
        AnimatedVisibility(visible = state.showKeyboardBar && state.isConnected) {
            HidKeyboardInputBar(vm = vm, onClose = { vm.toggleKeyboardBar() })
        }
    }
}

@Composable
private fun PhoneOnlyStage(
    state: MirrosUiState,
    strings: MirrosStrings,
    vm: MirrosViewModel,
    sharedVideoView: @Composable (Int) -> Unit
) {
    val palette = LocalMirrosPalette.current
    val edgeToEdge = state.isPhoneLandscape
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(Color.Black)
    ) {
        PhoneBezelStage(
            state = state,
            strings = strings,
            vm = vm,
            sharedVideoView = sharedVideoView,
            edgeToEdge = edgeToEdge,
            modifier = Modifier
                .fillMaxSize()
                .padding(if (edgeToEdge) 0.dp else 6.dp)
        )

        // Floating quick-controls rail overlaid on the right edge so 16:9 landscape fills 100% of screen width
        Box(
            modifier = Modifier
                .align(Alignment.CenterEnd)
                .padding(end = 2.dp)
        ) {
            QuickControlsRail(state = state, strings = strings, vm = vm, showExitFullscreen = true)
        }

        AnimatedVisibility(
            visible = state.showKeyboardBar && state.isConnected,
            modifier = Modifier.align(Alignment.BottomCenter)
        ) {
            HidKeyboardInputBar(vm = vm, onClose = { vm.toggleKeyboardBar() })
        }

        // Subtle pill to return to Studio mode if rail collapsed
        if (!state.controlsRailExpanded) {
            Surface(
                shape = RoundedCornerShape(100.dp),
                color = palette.surface.copy(alpha = 0.65f),
                border = BorderStroke(1.dp, palette.line.copy(alpha = 0.6f)),
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(10.dp)
                    .clickable { vm.togglePhoneOnlyMode() }
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp)
                ) {
                    Icon(Icons.Rounded.FullscreenExit, contentDescription = null, tint = palette.text, modifier = Modifier.size(14.dp))
                    Text(strings.studioBtn, color = palette.text, fontSize = 10.sp)
                }
            }
        }
    }
}

/**
 * Applies a zero-copy GPU transform matrix on TextureView so 90/270 deg landscape
 * fills 100% of the rotated widescreen frame without squishing or cropping.
 */
private fun applyTextureViewTransform(tv: TextureView, degrees: Int, viewW: Float, viewH: Float) {
    if (viewW <= 0f || viewH <= 0f) return
    val cx = viewW / 2f
    val cy = viewH / 2f
    val matrix = Matrix()
    val normDeg = ((degrees % 360) + 360) % 360
    if (normDeg == 90 || normDeg == 270) {
        matrix.postScale(viewH / viewW, viewW / viewH, cx, cy)
        matrix.postRotate(normDeg.toFloat(), cx, cy)
    } else if (normDeg == 180) {
        matrix.postRotate(180f, cx, cy)
    }
    tv.setTransform(matrix)
}

@Composable
private fun PhoneBezelStage(
    state: MirrosUiState,
    strings: MirrosStrings,
    vm: MirrosViewModel,
    sharedVideoView: @Composable (Int) -> Unit,
    edgeToEdge: Boolean = false,
    modifier: Modifier = Modifier
) {
    val palette = LocalMirrosPalette.current
    val vw = state.videoMetrics?.width ?: 1170
    val vh = state.videoMetrics?.height ?: 2532
    val rotDeg = state.effectiveRotationDegrees
    val sideways = (rotDeg % 180) != 0
    val aspectRatio = remember(vw, vh, sideways) {
        val w = if (sideways) vh else vw
        val h = if (sideways) vw else vh
        (w.toFloat() / h.coerceAtLeast(1).toFloat()).coerceIn(0.35f, 2.6f)
    }

    BoxWithConstraints(
        contentAlignment = Alignment.Center,
        modifier = modifier
    ) {
        // Fit the rotated aspect ratio as large as possible inside available stage space
        // (fills full width in 16:9 / 16:10 landscape, fills full height in portrait!)
        val maxW = maxWidth
        val maxH = maxHeight
        val containerAspect = (maxW.value / maxH.value.coerceAtLeast(1f))
        val targetW = if (containerAspect > aspectRatio) maxH * aspectRatio else maxW
        val targetH = if (containerAspect > aspectRatio) maxH else maxW / aspectRatio

        val outerCorner = when {
            edgeToEdge -> 0.dp
            state.isFullscreenStage -> 14.dp
            else -> 24.dp
        }
        val innerCorner = when {
            edgeToEdge -> 0.dp
            state.isFullscreenStage -> 12.dp
            else -> 20.dp
        }
        val bezelPadding = when {
            edgeToEdge -> 0.dp
            state.isFullscreenStage -> 2.dp
            else -> 5.dp
        }

        Box(
            contentAlignment = Alignment.Center,
            modifier = Modifier
                .size(width = targetW, height = targetH)
                .then(
                    if (edgeToEdge) {
                        Modifier.background(Color.Black)
                    } else {
                        Modifier
                            .clip(RoundedCornerShape(outerCorner))
                            .background(Color(0xFF0A0E14))
                            .border(
                                width = if (state.isFullscreenStage) 1.dp else 1.5.dp,
                                color = Color(0xFF566276),
                                shape = RoundedCornerShape(outerCorner)
                            )
                            .padding(bezelPadding)
                    }
                )
        ) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .clip(RoundedCornerShape(innerCorner))
                    .background(if (edgeToEdge) Color.Black else Color(0xFF0F1923))
            ) {
                // Zero-copy hardware HEVC TextureView with live GPU matrix auto-rotation
                sharedVideoView(rotDeg)

            // Live DVT Camera viewfinder overlay when iOS Camera pauses DisplayService
            if (state.mediaPaused && state.cameraFrame != null) {
                Image(
                    bitmap = state.cameraFrame.asImageBitmap(),
                    contentDescription = "Visor de cámara",
                    contentScale = ContentScale.Fit,
                    modifier = Modifier.fillMaxSize().background(Color.Black)
                )
                Surface(
                    shape = RoundedCornerShape(20.dp),
                    color = Color.Black.copy(alpha = 0.78f),
                    border = BorderStroke(1.dp, Color.White.copy(alpha = 0.2f)),
                    modifier = Modifier.align(Alignment.TopCenter).padding(top = 12.dp)
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
                    ) {
                        Box(modifier = Modifier.size(7.dp).background(Color(0xFF34C759), CircleShape))
                        Text("Cámara en vivo (DVT)", color = Color.White, fontSize = 10.sp)
                    }
                }
                FilledTonalButton(
                    onClick = { vm.triggerCameraShutter() },
                    modifier = Modifier.align(Alignment.BottomCenter).padding(bottom = 16.dp)
                ) {
                    Icon(Icons.Rounded.Camera, contentDescription = null, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text("Disparar")
                }
            }

            // AOD Standby live badge
            if (state.isConnected && state.displayMode == "aod") {
                Surface(
                    shape = RoundedCornerShape(20.dp),
                    color = Color(0xE60F172A),
                    border = BorderStroke(1.dp, Color(0x4D94A3B8)),
                    modifier = Modifier.align(Alignment.TopCenter).padding(top = 12.dp)
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
                    ) {
                        Icon(Icons.Rounded.Bedtime, contentDescription = null, tint = Color(0xFF38BDF8), modifier = Modifier.size(13.dp))
                        Text("Modo reposo (AOD)", color = Color(0xFFCBD5E1), fontSize = 10.sp)
                        Text(
                            text = strings.wakeBtn,
                            color = Color(0xFF38BDF8),
                            fontSize = 10.sp,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier.clickable { vm.triggerWake() }
                        )
                    }
                }
            }

            // Placeholder overlay when not displaying video yet
            if (!state.isLiveVideo && !(state.mediaPaused && state.cameraFrame != null)) {
                Box(
                    contentAlignment = Alignment.Center,
                    modifier = Modifier
                        .fillMaxSize()
                        .background(
                            Brush.linearGradient(
                                listOf(Color(0xFF182535), Color(0xFF0E1721))
                            )
                        )
                        .padding(20.dp)
                ) {
                    Column(
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Box(
                            contentAlignment = Alignment.Center,
                            modifier = Modifier
                                .size(54.dp)
                                .background(Color(0x14C9D8F0), RoundedCornerShape(16.dp))
                                .border(1.dp, Color(0x26C9D8F0), RoundedCornerShape(16.dp))
                        ) {
                            if (state.phase in setOf("inspecting", "tunnel", "ddi", "starting")) {
                                CircularProgressIndicator(
                                    color = palette.accent,
                                    strokeWidth = 2.5.dp,
                                    modifier = Modifier.size(26.dp)
                                )
                            } else {
                                Icon(
                                    imageVector = when (state.phase) {
                                        "needs_trust" -> Icons.Rounded.VerifiedUser
                                        "needs_dev_mode" -> Icons.Rounded.DeveloperMode
                                        "error" -> Icons.Rounded.ErrorOutline
                                        else -> Icons.Rounded.Usb
                                    },
                                    contentDescription = null,
                                    tint = Color(0xFFC5D2E8),
                                    modifier = Modifier.size(26.dp)
                                )
                            }
                        }

                        Text(
                            text = when (state.phase) {
                                "idle" -> strings.connectPromptTitle
                                else -> state.statusMessage
                            },
                            color = Color(0xFFF0F3FA),
                            fontSize = 13.sp,
                            fontWeight = FontWeight.Medium,
                            textAlign = TextAlign.Center
                        )

                        Text(
                            text = when (state.phase) {
                                "idle" -> strings.connectPromptSub
                                "needs_trust" -> "Desbloquea el iPhone, pulsa «Confiar» e introduce el código."
                                "needs_dev_mode" -> "Ajustes > Privacidad y seguridad > Modo desarrollador > Activar y reiniciar."
                                "ddi" -> "La primera vez se descarga y personaliza la Developer Disk Image."
                                else -> state.errorDetail?.lines()?.lastOrNull()?.take(140) ?: "Cable USB-C directo · Sin PC ni Wi-Fi"
                            },
                            color = Color(0xFFB3C0D2),
                            fontSize = 11.sp,
                            lineHeight = 16.sp,
                            textAlign = TextAlign.Center
                        )

                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            if (state.phase == "needs_trust") {
                                Button(
                                    onClick = { vm.requestTrustOnActiveDevice() },
                                    colors = ButtonDefaults.buttonColors(containerColor = palette.accent)
                                ) {
                                    Text(strings.trustBtn, fontSize = 11.sp, color = palette.surface)
                                }
                            }
                            OutlinedButton(
                                onClick = { vm.scanAndReconnect() },
                                border = BorderStroke(1.dp, Color(0x40C9D8F0))
                            ) {
                                Icon(Icons.Rounded.Refresh, contentDescription = null, tint = Color(0xFFF0F3FA), modifier = Modifier.size(15.dp))
                                Spacer(Modifier.width(6.dp))
                                Text(strings.retryBtn, fontSize = 11.sp, color = Color(0xFFF0F3FA))
                            }
                        }
                    }
                }
            }
        }
    }
}
}

@Composable
private fun QuickControlsRail(
    state: MirrosUiState,
    strings: MirrosStrings,
    vm: MirrosViewModel,
    showExitFullscreen: Boolean = false
) {
    val palette = LocalMirrosPalette.current
    Row(verticalAlignment = Alignment.CenterVertically) {
        // Collapsible handle tab (matches MirrOS `.controls-tab`)
        Surface(
            shape = RoundedCornerShape(topEnd = 8.dp, bottomEnd = 8.dp),
            color = palette.control,
            border = BorderStroke(1.dp, palette.line),
            modifier = Modifier
                .width(18.dp)
                .height(58.dp)
                .clickable { vm.toggleControlsRail() }
        ) {
            Box(contentAlignment = Alignment.Center) {
                Icon(
                    imageVector = if (state.controlsRailExpanded) Icons.Rounded.ChevronLeft else Icons.Rounded.ChevronRight,
                    contentDescription = "Controles",
                    tint = palette.muted,
                    modifier = Modifier.size(14.dp)
                )
            }
        }

        AnimatedVisibility(visible = state.controlsRailExpanded) {
            Surface(
                shape = RoundedCornerShape(12.dp),
                color = palette.surface,
                border = BorderStroke(1.dp, palette.line),
                shadowElevation = 4.dp,
                modifier = Modifier
                    .padding(start = 4.dp)
                    .width(42.dp)
            ) {
                Column(
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(2.dp),
                    modifier = Modifier
                        .verticalScroll(rememberScrollState())
                        .padding(vertical = 6.dp)
                ) {
                    RailIconBtn(Icons.Rounded.Home, strings.homeBtn, state.isConnected) { vm.sendButton("home") }
                    RailIconBtn(Icons.Rounded.Layers, strings.switcherBtn, state.isConnected) { vm.triggerAppSwitcher() }
                    RailIconBtn(Icons.Rounded.Lock, strings.lockBtn, state.isConnected) { vm.sendButton("lock") }
                    HorizontalDivider(color = palette.line, modifier = Modifier.width(22.dp).padding(vertical = 2.dp))
                    RailIconBtn(Icons.Rounded.Tune, strings.controlCenterBtn, state.isConnected) { vm.triggerControlCenter() }
                    RailIconBtn(Icons.Rounded.Notifications, strings.notificationsBtn, state.isConnected) { vm.triggerNotifications() }
                    RailIconBtn(Icons.Rounded.Apps, strings.appsBtn, state.isConnected) { vm.openAppsModal() }
                    RailIconBtn(
                        Icons.Rounded.Keyboard,
                        strings.keyboardBtn,
                        state.isConnected,
                        active = state.showKeyboardBar
                    ) { vm.toggleKeyboardBar() }
                    HorizontalDivider(color = palette.line, modifier = Modifier.width(22.dp).padding(vertical = 2.dp))
                    RailIconBtn(Icons.Rounded.VolumeUp, strings.volUp, state.isConnected) { vm.sendButton("volume-up") }
                    RailIconBtn(Icons.Rounded.VolumeDown, strings.volDown, state.isConnected) { vm.sendButton("volume-down") }
                    RailIconBtn(
                        if (state.audioEnabled) Icons.Rounded.Hearing else Icons.Rounded.VolumeOff,
                        strings.audioOnAndroid,
                        true,
                        active = state.audioEnabled
                    ) { vm.toggleAudio() }
                    HorizontalDivider(color = palette.line, modifier = Modifier.width(22.dp).padding(vertical = 2.dp))
                    RailIconBtn(Icons.Rounded.Rotate90DegreesCw, strings.rotateBtn, state.isConnected) { vm.rotateView90() }
                    RailIconBtn(Icons.Rounded.PhotoCamera, strings.captureBtn, state.isLiveVideo) { vm.captureScreenshot() }
                    RailIconBtn(
                        if (state.recording) Icons.Rounded.Stop else Icons.Rounded.Videocam,
                        if (state.recording) strings.recordStop else strings.recordStart,
                        state.isConnected || state.recording,
                        tintOverride = if (state.recording) palette.danger else null
                    ) { vm.toggleRecording() }
                    if (showExitFullscreen) {
                        HorizontalDivider(color = palette.line, modifier = Modifier.width(22.dp).padding(vertical = 2.dp))
                        RailIconBtn(Icons.Rounded.FullscreenExit, strings.studioBtn, true) { vm.togglePhoneOnlyMode() }
                    }
                }
            }
        }
    }
}

@Composable
private fun RailIconBtn(
    icon: ImageVector,
    label: String,
    enabled: Boolean,
    active: Boolean = false,
    tintOverride: Color? = null,
    onClick: () -> Unit
) {
    val palette = LocalMirrosPalette.current
    val tint = tintOverride ?: when {
        !enabled -> palette.muted.copy(alpha = 0.35f)
        active -> palette.accent
        else -> palette.muted
    }
    IconButton(
        onClick = onClick,
        enabled = enabled,
        modifier = Modifier
            .size(34.dp)
            .clip(RoundedCornerShape(8.dp))
            .background(if (active) palette.accentSoft else Color.Transparent)
    ) {
        Icon(icon, contentDescription = label, tint = tint, modifier = Modifier.size(18.dp))
    }
}

@Composable
private fun HidKeyboardInputBar(vm: MirrosViewModel, onClose: () -> Unit) {
    val palette = LocalMirrosPalette.current
    var inputText by remember { mutableStateOf("") }
    Surface(
        color = palette.surface,
        border = BorderStroke(1.dp, palette.line),
        modifier = Modifier.fillMaxWidth()
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp)
        ) {
            OutlinedTextField(
                value = inputText,
                onValueChange = { inputText = it },
                placeholder = { Text("Escribir en el iPhone (HID)…", fontSize = 12.sp) },
                singleLine = true,
                modifier = Modifier.weight(1f)
            )
            Button(
                onClick = {
                    if (inputText.isNotEmpty()) {
                        vm.typeTextOverHid(inputText)
                        inputText = ""
                    }
                }
            ) {
                Text("Enviar", fontSize = 12.sp)
            }
            IconButton(onClick = { vm.sendHidUsages(listOf(42)) }) {
                Icon(Icons.Rounded.Backspace, contentDescription = "Borrar", tint = palette.text)
            }
            IconButton(onClick = { vm.sendHidUsages(listOf(40)) }) {
                Icon(Icons.Rounded.KeyboardReturn, contentDescription = "Intro", tint = palette.text)
            }
            IconButton(onClick = onClose) {
                Icon(Icons.Rounded.Close, contentDescription = "Cerrar", tint = palette.muted)
            }
        }
    }
}

@Composable
private fun InspectorPane(
    state: MirrosUiState,
    strings: MirrosStrings,
    vm: MirrosViewModel,
    modifier: Modifier = Modifier
) {
    val palette = LocalMirrosPalette.current
    val (secIcon, secTitle, secSub) = when (state.section) {
        MirrosSection.PHONE -> Triple(Icons.Outlined.Smartphone, strings.secPhone, strings.secPhoneSub)
        MirrosSection.AUDIO -> Triple(Icons.Outlined.VolumeUp, strings.secAudio, strings.secAudioSub)
        MirrosSection.CLIPBOARD -> Triple(Icons.Outlined.ContentPaste, strings.secClipboard, strings.secClipboardSub)
        MirrosSection.APPEARANCE -> Triple(Icons.Outlined.Palette, strings.secAppearance, strings.secAppearanceSub)
        MirrosSection.HELP -> Triple(Icons.Outlined.HelpOutline, strings.secHelp, strings.secHelpSub)
    }

    Column(modifier = modifier) {
        // Section header
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            modifier = Modifier.padding(horizontal = 20.dp, vertical = 18.dp)
        ) {
            Box(
                contentAlignment = Alignment.Center,
                modifier = Modifier
                    .size(38.dp)
                    .background(palette.accentSoft, RoundedCornerShape(11.dp))
                    .border(1.dp, palette.line, RoundedCornerShape(11.dp))
            ) {
                Icon(secIcon, contentDescription = null, tint = palette.accent, modifier = Modifier.size(20.dp))
            }
            Column {
                Text(secTitle, color = palette.text, fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
                Text(secSub, color = palette.muted, fontSize = 10.sp)
            }
        }

        Column(
            verticalArrangement = Arrangement.spacedBy(16.dp),
            modifier = Modifier
                .weight(1f)
                .verticalScroll(rememberScrollState())
                .padding(start = 18.dp, end = 18.dp, bottom = 20.dp)
        ) {
            when (state.section) {
                MirrosSection.PHONE -> PhoneInspectorSection(state, strings, vm)
                MirrosSection.AUDIO -> AudioInspectorSection(state, strings, vm)
                MirrosSection.CLIPBOARD -> ClipboardInspectorSection(state, strings, vm)
                MirrosSection.APPEARANCE -> AppearanceInspectorSection(state, strings, vm)
                MirrosSection.HELP -> HelpInspectorSection(state, strings, vm)
            }
        }
    }
}

@Composable
private fun SettingsGroupBox(title: String, content: @Composable ColumnScope.() -> Unit) {
    val palette = LocalMirrosPalette.current
    Column(verticalArrangement = Arrangement.spacedBy(7.dp)) {
        Text(
            text = title,
            color = palette.muted,
            fontSize = 11.sp,
            fontWeight = FontWeight.SemiBold,
            modifier = Modifier.padding(start = 2.dp)
        )
        Surface(
            shape = RoundedCornerShape(11.dp),
            color = palette.panel,
            border = BorderStroke(1.dp, palette.line),
            modifier = Modifier.fillMaxWidth()
        ) {
            Column(content = content)
        }
    }
}

@Composable
private fun InfoRowItem(label: String, value: String) {
    val palette = LocalMirrosPalette.current
    Row(
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
        modifier = Modifier.fillMaxWidth().padding(horizontal = 13.dp, vertical = 11.dp)
    ) {
        Text(label, color = palette.muted, fontSize = 11.sp)
        Text(value, color = palette.text, fontSize = 11.sp, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun ActionRowButton(
    icon: ImageVector,
    label: String,
    enabled: Boolean = true,
    onClick: () -> Unit
) {
    val palette = LocalMirrosPalette.current
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(9.dp),
        modifier = Modifier
            .fillMaxWidth()
            .clickable(enabled = enabled, onClick = onClick)
            .padding(horizontal = 13.dp, vertical = 11.dp)
    ) {
        Icon(
            icon,
            contentDescription = null,
            tint = if (enabled) palette.accent else palette.muted.copy(alpha = 0.4f),
            modifier = Modifier.size(16.dp)
        )
        Text(
            label,
            color = if (enabled) palette.accent else palette.muted.copy(alpha = 0.4f),
            fontSize = 11.sp,
            modifier = Modifier.weight(1f)
        )
        Icon(
            Icons.Rounded.ChevronRight,
            contentDescription = null,
            tint = palette.muted.copy(alpha = if (enabled) 0.7f else 0.3f),
            modifier = Modifier.size(15.dp)
        )
    }
}

@Composable
private fun ToggleRowItem(
    label: String,
    detail: String? = null,
    checked: Boolean,
    enabled: Boolean = true,
    onCheckedChange: (Boolean) -> Unit
) {
    val palette = LocalMirrosPalette.current
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween,
        modifier = Modifier
            .fillMaxWidth()
            .clickable(enabled = enabled) { onCheckedChange(!checked) }
            .padding(horizontal = 13.dp, vertical = 10.dp)
    ) {
        Column(modifier = Modifier.weight(1f).padding(end = 8.dp)) {
            Text(label, color = palette.text, fontSize = 11.sp, fontWeight = FontWeight.Medium)
            if (!detail.isNullOrBlank()) {
                Text(detail, color = palette.muted, fontSize = 10.sp, lineHeight = 14.sp)
            }
        }
        Switch(
            checked = checked,
            onCheckedChange = if (enabled) onCheckedChange else null,
            enabled = enabled
        )
    }
}

@Composable
private fun PhoneInspectorSection(
    state: MirrosUiState,
    strings: MirrosStrings,
    vm: MirrosViewModel
) {
    val palette = LocalMirrosPalette.current

    SettingsGroupBox("Dispositivo") {
        InfoRowItem("Nombre", state.activeDevice?.name ?: "iPhone")
        HorizontalDivider(color = palette.line)
        InfoRowItem("Conexión", if (state.isConnected) "USB-C directo" else "Sin conexión")
        if (!state.activeDevice?.version.isNullOrBlank()) {
            HorizontalDivider(color = palette.line)
            InfoRowItem("Versión", "iOS ${state.activeDevice?.version}")
        }
        HorizontalDivider(color = palette.line)
        ActionRowButton(Icons.Rounded.Layers, strings.switcherBtn, state.isConnected) { vm.triggerAppSwitcher() }
        HorizontalDivider(color = palette.line)
        ActionRowButton(Icons.Rounded.Tune, strings.controlCenterBtn, state.isConnected) { vm.triggerControlCenter() }
        HorizontalDivider(color = palette.line)
        ActionRowButton(Icons.Rounded.Notifications, strings.notificationsBtn, state.isConnected) { vm.triggerNotifications() }
        HorizontalDivider(color = palette.line)
        ActionRowButton(Icons.Rounded.Apps, strings.appsBtn, state.isConnected) { vm.openAppsModal() }
        HorizontalDivider(color = palette.line)
        ActionRowButton(Icons.Rounded.Refresh, strings.retryBtn, true) { vm.scanAndReconnect() }
    }

    SettingsGroupBox(strings.displayModeGroup) {
        Row(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            modifier = Modifier.fillMaxWidth().padding(10.dp)
        ) {
            SegmentedChip(strings.dualScreen, state.displayMode != "aod", state.isConnected, Modifier.weight(1f)) {
                vm.setDisplayMode("dual")
            }
            SegmentedChip(strings.aodStandby, state.displayMode == "aod", state.isConnected, Modifier.weight(1f)) {
                vm.setDisplayMode("aod")
            }
        }
        HorizontalDivider(color = palette.line)
        Row(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            modifier = Modifier.fillMaxWidth().padding(10.dp)
        ) {
            SegmentedChip(strings.lightStyle, state.iosStyle == "light", state.isConnected, Modifier.weight(1f)) {
                vm.setIosStyle("light")
            }
            SegmentedChip(strings.darkStyle, state.iosStyle == "dark", state.isConnected, Modifier.weight(1f)) {
                vm.setIosStyle("dark")
            }
        }
        HorizontalDivider(color = palette.line)
        ActionRowButton(Icons.Rounded.Bedtime, strings.lockBtn, state.isConnected) { vm.sendButton("lock") }
        HorizontalDivider(color = palette.line)
        ActionRowButton(Icons.Rounded.WbSunny, strings.wakeBtn, state.isConnected) { vm.triggerWake() }
    }

    SettingsGroupBox(strings.camMicGroup) {
        ToggleRowItem(
            label = strings.releaseCamMic,
            detail = if (state.mediaPaused) "Cámara libre · Visor DVT activo" else "Pausa automática al abrir Cámara",
            checked = state.mediaPaused,
            enabled = state.isConnected
        ) { vm.toggleMediaPause(it) }
        if (state.mediaPaused) {
            HorizontalDivider(color = palette.line)
            ActionRowButton(Icons.Rounded.Home, strings.exitCamResume, state.isConnected) {
                vm.toggleMediaPause(false, exitApp = true)
            }
        }
    }

    SettingsGroupBox(strings.iosPerfGroup) {
        ToggleRowItem(
            label = strings.reduceMotion,
            checked = state.accessibility["reduce_motion"] == true,
            enabled = state.isConnected
        ) { vm.toggleAccessibility("reduce_motion", it) }
        HorizontalDivider(color = palette.line)
        ToggleRowItem(
            label = strings.reduceTransparency,
            checked = state.accessibility["reduce_transparency"] == true,
            enabled = state.isConnected
        ) { vm.toggleAccessibility("reduce_transparency", it) }
        HorizontalDivider(color = palette.line)
        ToggleRowItem(
            label = strings.increaseContrast,
            checked = state.accessibility["increase_contrast"] == true,
            enabled = state.isConnected
        ) { vm.toggleAccessibility("increase_contrast", it) }
    }

    SettingsGroupBox(strings.oledDimGroup) {
        ActionRowButton(Icons.Rounded.DarkMode, strings.dimNow, state.isConnected) { vm.triggerScreenDim("dim") }
        HorizontalDivider(color = palette.line)
        ActionRowButton(Icons.Rounded.BrightnessHigh, strings.restoreBrightness, state.isConnected) { vm.triggerScreenDim("restore") }
    }

    SettingsGroupBox("Acciones rápidas") {
        ActionRowButton(Icons.Rounded.Rotate90DegreesCw, strings.rotateBtn, state.isConnected) { vm.rotateView90() }
        HorizontalDivider(color = palette.line)
        ActionRowButton(Icons.Rounded.PhotoCamera, strings.captureBtn, state.isLiveVideo) { vm.captureScreenshot() }
        HorizontalDivider(color = palette.line)
        ActionRowButton(
            if (state.recording) Icons.Rounded.Stop else Icons.Rounded.Videocam,
            if (state.recording) strings.recordStop else strings.recordStart,
            state.isConnected || state.recording
        ) { vm.toggleRecording() }
        HorizontalDivider(color = palette.line)
        ActionRowButton(Icons.Rounded.Logout, strings.disconnectBtn, state.isConnected) { vm.safeDisconnect() }
    }
}

@Composable
private fun AudioInspectorSection(
    state: MirrosUiState,
    strings: MirrosStrings,
    vm: MirrosViewModel
) {
    val palette = LocalMirrosPalette.current
    SettingsGroupBox("Audio en la tablet") {
        ToggleRowItem(
            label = strings.audioOnAndroid,
            detail = state.audioStatus,
            checked = state.audioEnabled
        ) { vm.toggleAudio() }
        HorizontalDivider(color = palette.line)
        Column(modifier = Modifier.padding(13.dp)) {
            Row(
                horizontalArrangement = Arrangement.SpaceBetween,
                modifier = Modifier.fillMaxWidth()
            ) {
                Text(strings.audioVolume, color = palette.muted, fontSize = 11.sp)
                Text("${(state.audioVolume * 100).toInt()} %", color = palette.text, fontSize = 11.sp)
            }
            Slider(
                value = state.audioVolume,
                onValueChange = { vm.setAudioVolume(it) },
                enabled = state.audioEnabled
            )
        }
    }

    SettingsGroupBox(strings.iphoneVolume) {
        Row(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.fillMaxWidth().padding(10.dp)
        ) {
            OutlinedButton(
                onClick = { vm.sendButton("volume-down") },
                enabled = state.isConnected,
                modifier = Modifier.weight(1f)
            ) {
                Icon(Icons.Rounded.VolumeDown, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(4.dp))
                Text(strings.volDown, fontSize = 11.sp)
            }
            OutlinedButton(
                onClick = { vm.sendButton("volume-up") },
                enabled = state.isConnected,
                modifier = Modifier.weight(1f)
            ) {
                Icon(Icons.Rounded.VolumeUp, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(4.dp))
                Text(strings.volUp, fontSize = 11.sp)
            }
        }
        HorizontalDivider(color = palette.line)
        ActionRowButton(Icons.Rounded.VolumeOff, strings.muteToggle, state.isConnected) {
            vm.sendButton("mute")
        }
    }
}

@Composable
private fun ClipboardInspectorSection(
    state: MirrosUiState,
    strings: MirrosStrings,
    vm: MirrosViewModel
) {
    val palette = LocalMirrosPalette.current
    var textDraft by remember { mutableStateOf("") }

    SettingsGroupBox("Sincronización") {
        ActionRowButton(Icons.Rounded.Send, strings.sendClipboardToPhone, state.isConnected) {
            vm.sendAndroidClipboardToPhone()
        }
        HorizontalDivider(color = palette.line)
        ActionRowButton(Icons.Rounded.Download, strings.pullClipboardFromPhone, state.isConnected) {
            vm.pullPhoneClipboardToAndroid()
        }
    }

    SettingsGroupBox(strings.sendTextLabel) {
        Column(
            verticalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.padding(12.dp)
        ) {
            OutlinedTextField(
                value = textDraft,
                onValueChange = { textDraft = it },
                placeholder = { Text(strings.sendTextPlaceholder, fontSize = 11.sp) },
                minLines = 3,
                maxLines = 6,
                modifier = Modifier.fillMaxWidth()
            )
            Button(
                onClick = {
                    vm.sendTextToPhoneClipboard(textDraft)
                    textDraft = ""
                },
                enabled = state.isConnected && textDraft.isNotBlank(),
                modifier = Modifier.fillMaxWidth()
            ) {
                Icon(Icons.Rounded.Send, contentDescription = null, modifier = Modifier.size(15.dp))
                Spacer(Modifier.width(6.dp))
                Text(strings.sendTextBtn, fontSize = 12.sp)
            }
        }
    }
}

@Composable
private fun AppearanceInspectorSection(
    state: MirrosUiState,
    strings: MirrosStrings,
    vm: MirrosViewModel
) {
    val palette = LocalMirrosPalette.current
    SettingsGroupBox(strings.themeGroup) {
        Column(
            verticalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.padding(12.dp)
        ) {
            val themes = listOf(
                Triple(MirrosThemeId.CLARO, "Claro", Color(0xFFEDF0F5)),
                Triple(MirrosThemeId.OSCURO, "Oscuro", Color(0xFF191E28)),
                Triple(MirrosThemeId.LAVANDA, "Lavanda", Color(0xFFEEEAF3)),
                Triple(MirrosThemeId.OCEANO, "Océano", Color(0xFF142930))
            )
            themes.chunked(2).forEach { row ->
                Row(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    row.forEach { (id, label, previewColor) ->
                        val chosen = state.theme == id
                        Surface(
                            shape = RoundedCornerShape(9.dp),
                            color = previewColor,
                            border = BorderStroke(if (chosen) 2.dp else 1.dp, if (chosen) palette.accent else palette.line),
                            modifier = Modifier
                                .weight(1f)
                                .height(54.dp)
                                .clickable { vm.setTheme(id) }
                        ) {
                            Box(contentAlignment = Alignment.Center) {
                                Text(
                                    text = label,
                                    color = if (id == MirrosThemeId.CLARO || id == MirrosThemeId.LAVANDA) Color(0xFF232C3C) else Color(0xFFEEF1F8),
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.SemiBold
                                )
                            }
                        }
                    }
                }
            }
        }
        HorizontalDivider(color = palette.line)
        ToggleRowItem(
            label = strings.useSystemTheme,
            checked = state.theme == MirrosThemeId.SISTEMA
        ) { useSys ->
            vm.setTheme(if (useSys) MirrosThemeId.SISTEMA else MirrosThemeId.OSCURO)
        }
    }

    SettingsGroupBox(strings.languageGroup) {
        Row(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            modifier = Modifier.fillMaxWidth().padding(10.dp)
        ) {
            AppLang.entries.forEach { lang ->
                SegmentedChip(lang.shortLabel, state.lang == lang, true, Modifier.weight(1f)) {
                    vm.setLang(lang)
                }
            }
        }
    }
}

@Composable
private fun HelpInspectorSection(
    state: MirrosUiState,
    strings: MirrosStrings,
    vm: MirrosViewModel
) {
    val palette = LocalMirrosPalette.current
    SettingsGroupBox(strings.connectStepsTitle) {
        Column(
            verticalArrangement = Arrangement.spacedBy(10.dp),
            modifier = Modifier.padding(13.dp)
        ) {
            listOf(strings.step1, strings.step2, strings.step3).forEachIndexed { idx, step ->
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Box(
                        contentAlignment = Alignment.Center,
                        modifier = Modifier
                            .size(22.dp)
                            .background(palette.accentSoft, RoundedCornerShape(6.dp))
                    ) {
                        Text("${idx + 1}", color = palette.accent, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                    }
                    Text(step, color = palette.text, fontSize = 11.sp, lineHeight = 16.sp, modifier = Modifier.weight(1f))
                }
            }
        }
    }

    SettingsGroupBox("Estado interno") {
        InfoRowItem("usbmuxd nativo", if (state.usbmuxReady) "Activo (:27015)" else "Detenido")
        HorizontalDivider(color = palette.line)
        InfoRowItem("Motor Python", if (state.pythonReady) "pymobiledevice3 11.32.0" else "Iniciando")
        HorizontalDivider(color = palette.line)
        InfoRowItem("USB Apple", "${state.usbDevices.size} conectado(s)")
        HorizontalDivider(color = palette.line)
        ActionRowButton(Icons.Rounded.ContentCopy, strings.diagnosticsBtn, true) {
            vm.copyDiagnosticsToClipboard()
        }
    }

    if (state.logs.isNotEmpty()) {
        SettingsGroupBox("Registro reciente") {
            Column(modifier = Modifier.padding(10.dp)) {
                state.logs.takeLast(12).forEach { line ->
                    Text(
                        text = line,
                        color = palette.muted,
                        fontSize = 9.sp,
                        fontFamily = FontFamily.Monospace,
                        lineHeight = 13.sp
                    )
                }
            }
        }
    }

    Text(
        text = strings.licensesNote,
        color = palette.muted,
        fontSize = 10.sp,
        lineHeight = 15.sp,
        modifier = Modifier.padding(horizontal = 4.dp)
    )
}

@Composable
private fun SegmentedChip(
    label: String,
    selected: Boolean,
    enabled: Boolean,
    modifier: Modifier = Modifier,
    onClick: () -> Unit
) {
    val palette = LocalMirrosPalette.current
    Surface(
        shape = RoundedCornerShape(7.dp),
        color = if (selected) palette.accentSoft else palette.control,
        border = BorderStroke(1.dp, if (selected) palette.accent else palette.line),
        modifier = modifier
            .clip(RoundedCornerShape(7.dp))
            .clickable(enabled = enabled, onClick = onClick)
    ) {
        Box(contentAlignment = Alignment.Center, modifier = Modifier.padding(vertical = 7.dp, horizontal = 4.dp)) {
            Text(
                text = label,
                color = if (selected) palette.accent else palette.muted,
                fontSize = 10.sp,
                fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
                maxLines = 1
            )
        }
    }
}

@Composable
private fun StudioStatusBar(state: MirrosUiState, strings: MirrosStrings) {
    val palette = LocalMirrosPalette.current
    Row(
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
        modifier = Modifier
            .fillMaxWidth()
            .height(28.dp)
            .background(palette.surface)
            .border(BorderStroke(1.dp, palette.line))
            .padding(horizontal = 16.dp)
    ) {
        Text(
            text = if (state.isConnected) "Conectado por USB-C a ${state.activeDevice?.name ?: "iPhone"}" else state.statusMessage,
            color = if (state.phase == "error") palette.danger else palette.muted,
            fontSize = 10.sp,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
        )
        Text(
            text = if (state.audioEnabled) "Audio: ${state.audioStatus}" else "Audio: silenciado",
            color = palette.muted,
            fontSize = 10.sp
        )
    }
}

@Composable
private fun CompactBottomNav(
    state: MirrosUiState,
    strings: MirrosStrings,
    onSelect: (MirrosSection) -> Unit,
    onShowScreen: () -> Unit
) {
    val palette = LocalMirrosPalette.current
    NavigationBar(containerColor = palette.surface) {
        NavigationBarItem(
            selected = false,
            onClick = onShowScreen,
            icon = { Icon(Icons.Rounded.PhoneIphone, contentDescription = strings.secPhone) },
            label = { Text("iPhone", fontSize = 10.sp) }
        )
        NavigationBarItem(
            selected = state.section == MirrosSection.PHONE,
            onClick = { onSelect(MirrosSection.PHONE) },
            icon = { Icon(Icons.Outlined.Tune, contentDescription = strings.secPhone) },
            label = { Text(strings.secPhone, fontSize = 10.sp) }
        )
        NavigationBarItem(
            selected = state.section == MirrosSection.AUDIO,
            onClick = { onSelect(MirrosSection.AUDIO) },
            icon = { Icon(Icons.Outlined.VolumeUp, contentDescription = strings.secAudio) },
            label = { Text(strings.secAudio, fontSize = 10.sp) }
        )
        NavigationBarItem(
            selected = state.section == MirrosSection.CLIPBOARD,
            onClick = { onSelect(MirrosSection.CLIPBOARD) },
            icon = { Icon(Icons.Outlined.ContentPaste, contentDescription = strings.secClipboard) },
            label = { Text("Clip", fontSize = 10.sp) }
        )
        NavigationBarItem(
            selected = state.section == MirrosSection.HELP,
            onClick = { onSelect(MirrosSection.HELP) },
            icon = { Icon(Icons.Outlined.HelpOutline, contentDescription = strings.secHelp) },
            label = { Text(strings.secHelp, fontSize = 10.sp) }
        )
    }
}

@Composable
private fun AppsPickerDialog(
    loading: Boolean,
    apps: List<InstalledIosApp>,
    onLaunch: (String) -> Unit,
    onDismiss: () -> Unit
) {
    val palette = LocalMirrosPalette.current
    var query by remember { mutableStateOf("") }
    val filtered = remember(apps, query) {
        if (query.isBlank()) apps
        else apps.filter {
            it.name.contains(query, ignoreCase = true) || it.bundleId.contains(query, ignoreCase = true)
        }
    }

    Dialog(onDismissRequest = onDismiss) {
        Surface(
            shape = RoundedCornerShape(16.dp),
            color = palette.surface,
            border = BorderStroke(1.dp, palette.line),
            modifier = Modifier.fillMaxWidth().heightIn(max = 520.dp)
        ) {
            Column(modifier = Modifier.padding(18.dp)) {
                Row(
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text("Apps del iPhone", color = palette.text, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                    IconButton(onClick = onDismiss) {
                        Icon(Icons.Rounded.Close, contentDescription = "Cerrar", tint = palette.muted)
                    }
                }
                OutlinedTextField(
                    value = query,
                    onValueChange = { query = it },
                    placeholder = { Text("Buscar app…", fontSize = 12.sp) },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp)
                )
                if (loading) {
                    Box(
                        contentAlignment = Alignment.Center,
                        modifier = Modifier.fillMaxWidth().height(160.dp)
                    ) {
                        CircularProgressIndicator(color = palette.accent)
                    }
                } else if (filtered.isEmpty()) {
                    Box(
                        contentAlignment = Alignment.Center,
                        modifier = Modifier.fillMaxWidth().height(120.dp)
                    ) {
                        Text("No se encontraron apps", color = palette.muted, fontSize = 12.sp)
                    }
                } else {
                    LazyColumn(
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                        modifier = Modifier.weight(1f, fill = false)
                    ) {
                        items(filtered, key = { it.bundleId }) { app ->
                            Surface(
                                shape = RoundedCornerShape(9.dp),
                                color = palette.control,
                                border = BorderStroke(1.dp, palette.line),
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable { onLaunch(app.bundleId) }
                            ) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp)
                                ) {
                                    Column(modifier = Modifier.weight(1f)) {
                                        Text(app.name, color = palette.text, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                        Text(app.bundleId, color = palette.muted, fontSize = 10.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    }
                                    if (app.version.isNotBlank()) {
                                        Text(app.version, color = palette.muted, fontSize = 10.sp)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

private fun formatDuration(totalSec: Long): String {
    val m = totalSec / 60
    val s = totalSec % 60
    return "%02d:%02d".format(m, s)
}
