package com.mirros.android.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color

enum class MirrosThemeId(val key: String) {
    SISTEMA("sistema"),
    CLARO("claro"),
    OSCURO("oscuro"),
    LAVANDA("lavanda"),
    OCEANO("oceano")
}

data class MirrosPalette(
    val isDark: Boolean,
    val bg: Color,
    val sidebar: Color,
    val surface: Color,
    val panel: Color,
    val control: Color,
    val line: Color,
    val text: Color,
    val muted: Color,
    val accent: Color,
    val accentSoft: Color,
    val selected: Color,
    val canvas: Color,
    val glow: Color,
    val success: Color,
    val danger: Color
)

val PaletteClaro = MirrosPalette(
    isDark = false,
    bg = Color(0xFFEDF0F5),
    sidebar = Color(0xFFE6E9F1),
    surface = Color(0xFFF8F9FC),
    panel = Color(0xFFFFFFFF),
    control = Color(0xFFFFFFFF),
    line = Color(0x18212C42),
    text = Color(0xFF232C3C),
    muted = Color(0xFF5F6B7C),
    accent = Color(0xFF5269C4),
    accentSoft = Color(0x185269C4),
    selected = Color(0xFFFFFFFF),
    canvas = Color(0xFFE6EAF2),
    glow = Color(0x66BDC7E9),
    success = Color(0xFF247454),
    danger = Color(0xFFDC2626)
)

val PaletteOscuro = MirrosPalette(
    isDark = true,
    bg = Color(0xFF191E28),
    sidebar = Color(0xFF1B202C),
    surface = Color(0xFF232936),
    panel = Color(0xFF2B3241),
    control = Color(0xFF343C4C),
    line = Color(0x1ED5DEF0),
    text = Color(0xFFEEF1F8),
    muted = Color(0xFFA9B3C6),
    accent = Color(0xFFB2BBFF),
    accentSoft = Color(0x24A1ADFF),
    selected = Color(0xFF414B62),
    canvas = Color(0xFF1E2533),
    glow = Color(0x44566695),
    success = Color(0xFF80D2B0),
    danger = Color(0xFFEF4444)
)

val PaletteLavanda = MirrosPalette(
    isDark = false,
    bg = Color(0xFFEEEAF3),
    sidebar = Color(0xFFE8E1F1),
    surface = Color(0xFFF9F6FC),
    panel = Color(0xFFFFFAFF),
    control = Color(0xFFFFFCFF),
    line = Color(0x18402154),
    text = Color(0xFF352941),
    muted = Color(0xFF766080),
    accent = Color(0xFF8753AC),
    accentSoft = Color(0x1A8753AC),
    selected = Color(0xFFFFFFFF),
    canvas = Color(0xFFEAE2F1),
    glow = Color(0x66C8AEDB),
    success = Color(0xFF346E59),
    danger = Color(0xFFDC2626)
)

val PaletteOceano = MirrosPalette(
    isDark = true,
    bg = Color(0xFF142930),
    sidebar = Color(0xFF132A32),
    surface = Color(0xFF1C343E),
    panel = Color(0xFF23434F),
    control = Color(0xFF2C4B58),
    line = Color(0x22B8E0E5),
    text = Color(0xFFE9F4F5),
    muted = Color(0xFFA1BEC5),
    accent = Color(0xFF8ED3DF),
    accentSoft = Color(0x228ED3DF),
    selected = Color(0xFF315969),
    canvas = Color(0xFF17303A),
    glow = Color(0x5027647B),
    success = Color(0xFF85D7B9),
    danger = Color(0xFFEF4444)
)

val LocalMirrosPalette = staticCompositionLocalOf { PaletteOscuro }

@Composable
fun MirrosTheme(
    themeId: MirrosThemeId,
    content: @Composable () -> Unit
) {
    val systemDark = isSystemInDarkTheme()
    val palette = when (themeId) {
        MirrosThemeId.SISTEMA -> if (systemDark) PaletteOscuro else PaletteClaro
        MirrosThemeId.CLARO -> PaletteClaro
        MirrosThemeId.OSCURO -> PaletteOscuro
        MirrosThemeId.LAVANDA -> PaletteLavanda
        MirrosThemeId.OCEANO -> PaletteOceano
    }

    val colorScheme = if (palette.isDark) {
        darkColorScheme(
            primary = palette.accent,
            onPrimary = palette.surface,
            background = palette.bg,
            onBackground = palette.text,
            surface = palette.surface,
            onSurface = palette.text,
            surfaceVariant = palette.panel,
            onSurfaceVariant = palette.muted,
            outline = palette.line,
            error = palette.danger
        )
    } else {
        lightColorScheme(
            primary = palette.accent,
            onPrimary = palette.surface,
            background = palette.bg,
            onBackground = palette.text,
            surface = palette.surface,
            onSurface = palette.text,
            surfaceVariant = palette.panel,
            onSurfaceVariant = palette.muted,
            outline = palette.line,
            error = palette.danger
        )
    }

    CompositionLocalProvider(LocalMirrosPalette provides palette) {
        MaterialTheme(
            colorScheme = colorScheme,
            content = content
        )
    }
}
