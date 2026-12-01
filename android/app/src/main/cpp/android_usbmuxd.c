/*
 * Embedded Android usbmuxd JNI server for MirrOS-Android.
 *
 * Bridges Android UsbManager/UsbDeviceConnection file descriptors directly
 * into libusb + usbmuxd without root, exposing a local TCP usbmuxd server
 * on 127.0.0.1:<port> (default 27015) for pymobiledevice3.
 */

#include <jni.h>
#include <android/log.h>

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <unistd.h>

#include "utils.h"
#include "client.h"
#include "conf.h"
#include "device.h"
#include "log.h"
#include "usb.h"

#define LOG_TAG "MirrOS-UsbmuxdJNI"
#define ALOGI(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#define ALOGW(...) __android_log_print(ANDROID_LOG_WARN, LOG_TAG, __VA_ARGS__)
#define ALOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

/* Required by usbmuxd/src/preflight.c */
int no_preflight = 1;

enum {
    CMD_STOP = 1,
    CMD_ATTACH = 2,
    CMD_DETACH = 3,
};

struct usbmux_cmd {
    int type;
    int fd;
};

static pthread_mutex_t g_state_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_t g_thread;
static int g_running = 0;
static int g_listen_fd = -1;
static int g_cmd_pipe[2] = {-1, -1};
static int g_port = 27015;

static int create_tcp_listener(int port) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) {
        ALOGE("socket() failed: %s", strerror(errno));
        return -1;
    }

    int opt = 1;
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_port = htons((uint16_t)port);
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);

    if (bind(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        ALOGE("bind(127.0.0.1:%d) failed: %s", port, strerror(errno));
        close(fd);
        return -1;
    }

    int flags = fcntl(fd, F_GETFL, 0);
    if (flags >= 0) {
        fcntl(fd, F_SETFL, flags | O_NONBLOCK);
    }

    if (listen(fd, 64) < 0) {
        ALOGE("listen() failed: %s", strerror(errno));
        close(fd);
        return -1;
    }

    ALOGI("Embedded usbmuxd listening on 127.0.0.1:%d (fd=%d)", port, fd);
    return fd;
}

static void *usbmuxd_thread_main(void *arg) {
    (void)arg;
    signal(SIGPIPE, SIG_IGN);
    setpriority(PRIO_PROCESS, 0, -10);

    log_level = LL_WARNING;

    client_init();
    device_init();
    if (usb_init() < 0) {
        ALOGE("usb_init() failed");
        goto cleanup;
    }

    struct fdlist pollfds;
    fdlist_create(&pollfds);

    int should_stop = 0;
    while (!should_stop) {
        int to = usb_get_timeout();
        int dto = device_get_timeout();
        if (dto < to) to = dto;
        if (to > 250 || to < 0) to = 250;

        fdlist_reset(&pollfds);
        fdlist_add(&pollfds, FD_LISTEN, g_listen_fd, POLLIN);
        fdlist_add(&pollfds, FD_LISTEN, g_cmd_pipe[0], POLLIN);
        usb_get_fds(&pollfds);
        client_get_fds(&pollfds);

        int cnt = poll(pollfds.fds, (nfds_t)pollfds.count, to);
        if (cnt < 0) {
            if (errno == EINTR) continue;
            ALOGE("poll() error: %s", strerror(errno));
            break;
        } else if (cnt == 0) {
            if (usb_process() < 0) {
                ALOGE("usb_process() failed on timeout");
            }
            device_check_timeouts();
            continue;
        }

        int done_usb = 0;
        for (int i = 0; i < pollfds.count; i++) {
            short revents = pollfds.fds[i].revents;
            if (!revents) continue;

            int cur_fd = pollfds.fds[i].fd;
            if (cur_fd == g_cmd_pipe[0]) {
                struct usbmux_cmd cmd;
                while (read(g_cmd_pipe[0], &cmd, sizeof(cmd)) == (ssize_t)sizeof(cmd)) {
                    if (cmd.type == CMD_STOP) {
                        ALOGI("usbmuxd stop requested");
                        should_stop = 1;
                    } else if (cmd.type == CMD_ATTACH) {
                        ALOGI("usbmuxd attaching USB fd=%d", cmd.fd);
                        int res = usb_android_attach_fd(cmd.fd);
                        ALOGI("usb_android_attach_fd(fd=%d) => %d", cmd.fd, res);
                    } else if (cmd.type == CMD_DETACH) {
                        ALOGI("usbmuxd detaching USB fd=%d", cmd.fd);
                        usb_android_detach_fd(cmd.fd);
                    }
                }
                continue;
            }

            if (!done_usb && pollfds.owners[i] == FD_USB) {
                if (usb_process() < 0) {
                    ALOGE("usb_process() failed");
                }
                done_usb = 1;
            } else if (cur_fd == g_listen_fd) {
                if (client_accept(g_listen_fd) < 0) {
                    ALOGW("client_accept() failed");
                }
            } else if (pollfds.owners[i] == FD_CLIENT) {
                client_process(cur_fd, revents);
            }
        }
        device_check_timeouts();
    }

    fdlist_free(&pollfds);
    device_kill_connections();
    usb_process_timeout(200);
    usb_shutdown();

cleanup:
    device_shutdown();
    client_shutdown();

    pthread_mutex_lock(&g_state_lock);
    if (g_listen_fd >= 0) {
        close(g_listen_fd);
        g_listen_fd = -1;
    }
    if (g_cmd_pipe[0] >= 0) {
        close(g_cmd_pipe[0]);
        g_cmd_pipe[0] = -1;
    }
    if (g_cmd_pipe[1] >= 0) {
        close(g_cmd_pipe[1]);
        g_cmd_pipe[1] = -1;
    }
    g_running = 0;
    pthread_mutex_unlock(&g_state_lock);

    ALOGI("Embedded usbmuxd thread exited cleanly");
    return NULL;
}

static void send_cmd(int type, int fd) {
    pthread_mutex_lock(&g_state_lock);
    int wfd = g_cmd_pipe[1];
    int running = g_running;
    pthread_mutex_unlock(&g_state_lock);

    if (!running || wfd < 0) return;
    struct usbmux_cmd cmd = { .type = type, .fd = fd };
    ssize_t n = write(wfd, &cmd, sizeof(cmd));
    if (n != (ssize_t)sizeof(cmd)) {
        ALOGW("Failed writing cmd=%d to usbmuxd pipe: %s", type, strerror(errno));
    }
}

JNIEXPORT jboolean JNICALL
Java_com_mirros_android_usb_NativeUsbmuxd_nativeStartServer(
    JNIEnv *env, jobject thiz, jstring configDir, jint port
) {
    (void)thiz;
    pthread_mutex_lock(&g_state_lock);
    if (g_running) {
        pthread_mutex_unlock(&g_state_lock);
        ALOGI("Embedded usbmuxd already running on port %d", g_port);
        return JNI_TRUE;
    }

    const char *dir = (*env)->GetStringUTFChars(env, configDir, NULL);
    if (dir) {
        config_set_config_dir(dir);
        (*env)->ReleaseStringUTFChars(env, configDir, dir);
    }

    if (pipe(g_cmd_pipe) < 0) {
        ALOGE("pipe() failed: %s", strerror(errno));
        pthread_mutex_unlock(&g_state_lock);
        return JNI_FALSE;
    }
    fcntl(g_cmd_pipe[0], F_SETFL, fcntl(g_cmd_pipe[0], F_GETFL, 0) | O_NONBLOCK);

    g_port = (port > 0 && port <= 65535) ? (int)port : 27015;
    g_listen_fd = create_tcp_listener(g_port);
    if (g_listen_fd < 0) {
        close(g_cmd_pipe[0]);
        close(g_cmd_pipe[1]);
        g_cmd_pipe[0] = g_cmd_pipe[1] = -1;
        pthread_mutex_unlock(&g_state_lock);
        return JNI_FALSE;
    }

    g_running = 1;
    if (pthread_create(&g_thread, NULL, usbmuxd_thread_main, NULL) != 0) {
        ALOGE("pthread_create() failed");
        close(g_listen_fd);
        close(g_cmd_pipe[0]);
        close(g_cmd_pipe[1]);
        g_listen_fd = g_cmd_pipe[0] = g_cmd_pipe[1] = -1;
        g_running = 0;
        pthread_mutex_unlock(&g_state_lock);
        return JNI_FALSE;
    }

    pthread_mutex_unlock(&g_state_lock);
    return JNI_TRUE;
}

JNIEXPORT void JNICALL
Java_com_mirros_android_usb_NativeUsbmuxd_nativeAttachUsbDevice(
    JNIEnv *env, jobject thiz, jint fd
) {
    (void)env;
    (void)thiz;
    send_cmd(CMD_ATTACH, (int)fd);
}

JNIEXPORT void JNICALL
Java_com_mirros_android_usb_NativeUsbmuxd_nativeDetachUsbDevice(
    JNIEnv *env, jobject thiz, jint fd
) {
    (void)env;
    (void)thiz;
    send_cmd(CMD_DETACH, (int)fd);
}

JNIEXPORT void JNICALL
Java_com_mirros_android_usb_NativeUsbmuxd_nativeStopServer(
    JNIEnv *env, jobject thiz
) {
    (void)env;
    (void)thiz;
    pthread_mutex_lock(&g_state_lock);
    int running = g_running;
    pthread_t th = g_thread;
    pthread_mutex_unlock(&g_state_lock);

    if (!running) return;
    send_cmd(CMD_STOP, -1);
    pthread_join(th, NULL);
}

JNIEXPORT jint JNICALL
Java_com_mirros_android_usb_NativeUsbmuxd_nativeGetDeviceCount(
    JNIEnv *env, jobject thiz
) {
    (void)env;
    (void)thiz;
    pthread_mutex_lock(&g_state_lock);
    int running = g_running;
    pthread_mutex_unlock(&g_state_lock);
    if (!running) return 0;
    return (jint)device_get_count(0);
}
