#ifndef MIRROS_ANDROID_CONFIG_H
#define MIRROS_ANDROID_CONFIG_H

#define PACKAGE_VERSION "1.1.1-android"
#define PACKAGE_NAME "usbmuxd"
#define PACKAGE_STRING "usbmuxd 1.1.1-android"
#define LIBPLIST_VERSION "2.6.0"

#define HAVE_SYS_TYPES_H 1
#define HAVE_STDINT_H 1
#define HAVE_INTTYPES_H 1
#define HAVE_STDLIB_H 1
#define HAVE_STRING_H 1
#define HAVE_UNISTD_H 1
#define HAVE_LOCALTIME_R 1
#define HAVE_PPOLL 1
#define HAVE_CLOCK_GETTIME 1
#define HAVE_STRNDUP 1
#define HAVE_STRNLEN 1
#define HAVE_VASPRINTF 1
#define HAVE_ASPRINTF 1
#define HAVE_TM_GMTOFF 1
#define HAVE_TIMEGM 1
#define HAVE_PTHREAD 1
#define HAVE_GETIFADDRS 1
#define HAVE_STPCPY 1
#define HAVE_MEMMEM 1

/* We do not link libimobiledevice C library; pymobiledevice3 handles pairing & lockdown directly */
#undef HAVE_LIBIMOBILEDEVICE

#define _GNU_SOURCE 1

#endif
