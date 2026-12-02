package com.mirros.android.ui

import android.view.KeyEvent

/**
 * Maps Android hardware KeyEvents and Unicode characters to USB HID Usage Page 0x07 codes
 * expected by MirrOS `/control` and `/key` endpoints.
 */
object HidKeyMapper {
    const val MOD_LCTRL = 224
    const val MOD_LSHIFT = 225
    const val MOD_LALT = 226
    const val MOD_LGUI = 227

    fun mapKeyCode(keyCode: Int): Int? = when (keyCode) {
        in KeyEvent.KEYCODE_A..KeyEvent.KEYCODE_Z -> 4 + (keyCode - KeyEvent.KEYCODE_A)
        in KeyEvent.KEYCODE_1..KeyEvent.KEYCODE_9 -> 30 + (keyCode - KeyEvent.KEYCODE_1)
        KeyEvent.KEYCODE_0 -> 39
        KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER -> 40
        KeyEvent.KEYCODE_ESCAPE -> 41
        KeyEvent.KEYCODE_DEL -> 42 // Backspace
        KeyEvent.KEYCODE_TAB -> 43
        KeyEvent.KEYCODE_SPACE -> 44
        KeyEvent.KEYCODE_MINUS -> 45
        KeyEvent.KEYCODE_EQUALS -> 46
        KeyEvent.KEYCODE_LEFT_BRACKET -> 47
        KeyEvent.KEYCODE_RIGHT_BRACKET -> 48
        KeyEvent.KEYCODE_BACKSLASH -> 49
        KeyEvent.KEYCODE_SEMICOLON -> 51
        KeyEvent.KEYCODE_APOSTROPHE -> 52
        KeyEvent.KEYCODE_GRAVE -> 53
        KeyEvent.KEYCODE_COMMA -> 54
        KeyEvent.KEYCODE_PERIOD -> 55
        KeyEvent.KEYCODE_SLASH -> 56
        KeyEvent.KEYCODE_CAPS_LOCK -> 57
        KeyEvent.KEYCODE_MOVE_HOME -> 74
        KeyEvent.KEYCODE_PAGE_UP -> 75
        KeyEvent.KEYCODE_FORWARD_DEL -> 76
        KeyEvent.KEYCODE_MOVE_END -> 77
        KeyEvent.KEYCODE_PAGE_DOWN -> 78
        KeyEvent.KEYCODE_DPAD_RIGHT -> 79
        KeyEvent.KEYCODE_DPAD_LEFT -> 80
        KeyEvent.KEYCODE_DPAD_DOWN -> 81
        KeyEvent.KEYCODE_DPAD_UP -> 82
        else -> null
    }

    fun mapKeyEventUsages(event: KeyEvent): List<Int>? {
        val base = mapKeyCode(event.keyCode) ?: return null
        val list = ArrayList<Int>(4)
        if (event.isShiftPressed) list.add(MOD_LSHIFT)
        if (event.isCtrlPressed) list.add(MOD_LCTRL)
        if (event.isAltPressed) list.add(MOD_LALT)
        if (event.isMetaPressed) list.add(MOD_LGUI)
        list.add(base)
        return list
    }

    fun mapAsciiChar(ch: Char): List<Int>? = when (ch) {
        in 'a'..'z' -> listOf(4 + (ch - 'a'))
        in 'A'..'Z' -> listOf(MOD_LSHIFT, 4 + (ch - 'A'))
        in '1'..'9' -> listOf(30 + (ch - '1'))
        '0' -> listOf(39)
        '\n', '\r' -> listOf(40)
        '\t' -> listOf(43)
        ' ' -> listOf(44)
        '-' -> listOf(45)
        '_' -> listOf(MOD_LSHIFT, 45)
        '=' -> listOf(46)
        '+' -> listOf(MOD_LSHIFT, 46)
        '[' -> listOf(47)
        '{' -> listOf(MOD_LSHIFT, 47)
        ']' -> listOf(48)
        '}' -> listOf(MOD_LSHIFT, 48)
        '\\' -> listOf(49)
        '|' -> listOf(MOD_LSHIFT, 49)
        ';' -> listOf(51)
        ':' -> listOf(MOD_LSHIFT, 51)
        '\'' -> listOf(52)
        '"' -> listOf(MOD_LSHIFT, 52)
        '`' -> listOf(53)
        '~' -> listOf(MOD_LSHIFT, 53)
        ',' -> listOf(54)
        '<' -> listOf(MOD_LSHIFT, 54)
        '.' -> listOf(55)
        '>' -> listOf(MOD_LSHIFT, 55)
        '/' -> listOf(56)
        '?' -> listOf(MOD_LSHIFT, 56)
        '!' -> listOf(MOD_LSHIFT, 30)
        '@' -> listOf(MOD_LSHIFT, 31)
        '#' -> listOf(MOD_LSHIFT, 32)
        '$' -> listOf(MOD_LSHIFT, 33)
        '%' -> listOf(MOD_LSHIFT, 34)
        '^' -> listOf(MOD_LSHIFT, 35)
        '&' -> listOf(MOD_LSHIFT, 36)
        '*' -> listOf(MOD_LSHIFT, 37)
        '(' -> listOf(MOD_LSHIFT, 38)
        ')' -> listOf(MOD_LSHIFT, 39)
        else -> null
    }
}
