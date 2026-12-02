cmake_minimum_required(VERSION 3.22.1)
project(mirros_usbmuxd C)

set(THIRD_PARTY "${CMAKE_CURRENT_SOURCE_DIR}/third_party")
set(LIBUSB_DIR "${THIRD_PARTY}/libusb")
set(LIBPLIST_DIR "${THIRD_PARTY}/libplist")
set(GLUE_DIR "${THIRD_PARTY}/libimobiledevice-glue")
set(USBMUXD_DIR "${THIRD_PARTY}/usbmuxd")

# Vendored sources have no libusb Git metadata or autotools generation step.
# Generate the optional build description in the build tree on every clean build.
file(WRITE "${CMAKE_CURRENT_BINARY_DIR}/version_describe.h"
    "#ifndef LIBUSB_DESCRIBE\n#define LIBUSB_DESCRIBE \"1.0.30-mirros-android\"\n#endif\n")

# ---------------------------------------------------------
# 1. libusb (static, Android usbfs + LIBUSB_OPTION_NO_DEVICE_DISCOVERY)
# ---------------------------------------------------------
add_library(usb10 STATIC
    ${LIBUSB_DIR}/libusb/core.c
    ${LIBUSB_DIR}/libusb/descriptor.c
    ${LIBUSB_DIR}/libusb/hotplug.c
    ${LIBUSB_DIR}/libusb/io.c
    ${LIBUSB_DIR}/libusb/sync.c
    ${LIBUSB_DIR}/libusb/strerror.c
    ${LIBUSB_DIR}/libusb/os/linux_usbfs.c
    ${LIBUSB_DIR}/libusb/os/events_posix.c
    ${LIBUSB_DIR}/libusb/os/threads_posix.c
    ${LIBUSB_DIR}/libusb/os/linux_netlink.c
)
target_include_directories(usb10
    PUBLIC ${LIBUSB_DIR}/libusb
    PRIVATE ${LIBUSB_DIR}/android ${LIBUSB_DIR}/libusb/os ${CMAKE_CURRENT_BINARY_DIR}
)
target_compile_options(usb10 PRIVATE -Wno-unused-parameter -Wno-sign-compare -pthread)

# ---------------------------------------------------------
# 2. libplist (static, pure C XML + Binary plist)
# ---------------------------------------------------------
add_library(plist STATIC
    ${LIBPLIST_DIR}/libcnary/node.c
    ${LIBPLIST_DIR}/libcnary/node_list.c
    ${LIBPLIST_DIR}/src/base64.c
    ${LIBPLIST_DIR}/src/bytearray.c
    ${LIBPLIST_DIR}/src/hashtable.c
    ${LIBPLIST_DIR}/src/ptrarray.c
    ${LIBPLIST_DIR}/src/time64.c
    ${LIBPLIST_DIR}/src/common.c
    ${LIBPLIST_DIR}/src/xplist.c
    ${LIBPLIST_DIR}/src/bplist.c
    ${LIBPLIST_DIR}/src/jsmn.c
    ${LIBPLIST_DIR}/src/jplist.c
    ${LIBPLIST_DIR}/src/oplist.c
    ${LIBPLIST_DIR}/src/out-default.c
    ${LIBPLIST_DIR}/src/out-plutil.c
    ${LIBPLIST_DIR}/src/out-limd.c
    ${LIBPLIST_DIR}/src/plist.c
)
target_include_directories(plist
    PUBLIC ${LIBPLIST_DIR}/include
    PRIVATE ${LIBPLIST_DIR} ${LIBPLIST_DIR}/src ${LIBPLIST_DIR}/libcnary/include ${CMAKE_CURRENT_SOURCE_DIR}/usbmuxd_config
)
target_compile_definitions(plist PRIVATE HAVE_CONFIG_H=1)
target_compile_options(plist PRIVATE -Wno-unused-parameter -Wno-sign-compare -Wno-format)

# ---------------------------------------------------------
# 3. libimobiledevice-glue (static, minimal subset for usbmuxd)
# ---------------------------------------------------------
add_library(imobiledevice_glue STATIC
    ${GLUE_DIR}/src/collection.c
    ${GLUE_DIR}/src/thread.c
    ${GLUE_DIR}/src/utils.c
)
target_include_directories(imobiledevice_glue
    PUBLIC ${GLUE_DIR}/include
    PRIVATE ${GLUE_DIR}/src ${CMAKE_CURRENT_SOURCE_DIR}/usbmuxd_config
)
target_compile_definitions(imobiledevice_glue PRIVATE HAVE_CONFIG_H=1)
target_compile_options(imobiledevice_glue PRIVATE -Wno-unused-parameter -Wno-sign-compare)

# ---------------------------------------------------------
# 4. mirros_usbmuxd (JNI shared library)
# ---------------------------------------------------------
add_library(mirros_usbmuxd SHARED
    ${USBMUXD_DIR}/src/client.c
    ${USBMUXD_DIR}/src/conf.c
    ${USBMUXD_DIR}/src/device.c
    ${USBMUXD_DIR}/src/log.c
    ${USBMUXD_DIR}/src/preflight.c
    ${USBMUXD_DIR}/src/usb.c
    ${USBMUXD_DIR}/src/utils.c
    ${CMAKE_CURRENT_SOURCE_DIR}/android_usbmuxd.c
)
target_include_directories(mirros_usbmuxd
    PRIVATE
        ${USBMUXD_DIR}/src
        ${CMAKE_CURRENT_SOURCE_DIR}/usbmuxd_config
)
target_compile_definitions(mirros_usbmuxd PRIVATE HAVE_CONFIG_H=1)
target_compile_options(mirros_usbmuxd PRIVATE -Wno-unused-parameter -Wno-sign-compare -Wno-format)
target_link_libraries(mirros_usbmuxd
    PRIVATE
        usb10
        plist
        imobiledevice_glue
        log
        m
)
