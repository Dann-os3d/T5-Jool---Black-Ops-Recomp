#pragma once
// nx_gl_platform.h -- what the OpenGL backend (nx_d3d9_null.cpp) takes from libnx, for the Android build.
//
// T5Jool builds the backend on Android as the "OpenGL ES" renderer, next to DXVK. The Switch build keeps
// including <switch.h> and desktop GL; with T5_GL_ANDROID this header gives the same names on top of
// POSIX, the NDK's ANativeWindow, EGL and OpenGL ES 3.2.
#ifdef T5_GL_ANDROID

#include <stdint.h>
#include <time.h>
#include <mutex>

#include <android/native_window.h>

#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl32.h>
#include <GLES2/gl2ext.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef int32_t s32;
typedef int64_t s64;
typedef uint32_t Result;
#ifndef R_FAILED
#define R_FAILED(rc) ((rc) != 0)
#endif

// libnx's Mutex is a zero-initialised POD; std::mutex has a constexpr constructor, so statics stay safe.
struct Mutex
{
    std::mutex m;
};
static inline void mutexLock(Mutex *m) { m->m.lock(); }
static inline void mutexUnlock(Mutex *m) { m->m.unlock(); }

// Ticks are nanoseconds here.
static inline u64 armGetSystemTick(void)
{
    timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (u64)ts.tv_sec * 1000000000ull + (u64)ts.tv_nsec;
}
static inline u64 armTicksToNs(u64 ticks) { return ticks; }
static inline u64 armNsToTicks(u64 ns) { return ns; }
static inline void svcSleepThread(s64 ns)
{
    timespec ts = { (time_t)(ns / 1000000000), (long)(ns % 1000000000) };
    nanosleep(&ts, nullptr);
}

// The window: the game's SDL window, as the NDK sees it (t5_user32.cpp creates it).
typedef ANativeWindow NWindow;
// t5_main.cpp already has a nwindowGetDefault for DXVK (the SDL window): this one is the ANativeWindow
NWindow *t5gl_NativeWindow(void);
#define nwindowGetDefault t5gl_NativeWindow
static inline bool nwindowIsValid(NWindow *win) { return win != nullptr; }
static inline Result nwindowGetDimensions(NWindow *win, u32 *w, u32 *h)
{
    if (!win)
        return 1;
    *w = (u32)ANativeWindow_getWidth(win);
    *h = (u32)ANativeWindow_getHeight(win);
    return 0;
}
// Android scales the window's buffers to the screen in the compositor; the backend blits its back buffer
// to whatever size the surface has, so the window keeps the screen size.
static inline Result nwindowSetDimensions(NWindow *, u32, u32) { return 0; }

// The Switch's frame-time overlay.
static inline void NX_SaltyNXFrame(unsigned, unsigned) {}

// Desktop GL names the backend uses that OpenGL ES spells differently or lacks.
static inline void glClearDepth(double depth) { glClearDepthf((float)depth); }
static inline void glDrawBuffer(GLenum buf) { glDrawBuffers(1, &buf); }
#ifndef GL_FILL
#define GL_FILL 0x1B02
#endif
#ifndef GL_LINE
#define GL_LINE 0x1B01
#endif
static inline void glPolygonMode(GLenum, GLenum) {}   // wireframe debug only
#ifndef GL_POINT
#define GL_POINT 0x1B00
#endif

// Extensions under their core names (EXT_buffer_storage, EXT_disjoint_timer_query, EXT_texture_norm16).
#define GL_MAP_PERSISTENT_BIT GL_MAP_PERSISTENT_BIT_EXT
#define GL_MAP_COHERENT_BIT GL_MAP_COHERENT_BIT_EXT
#define GL_CLIENT_STORAGE_BIT GL_CLIENT_STORAGE_BIT_EXT
#define GL_TIME_ELAPSED GL_TIME_ELAPSED_EXT
#define GL_TIMESTAMP GL_TIMESTAMP_EXT
typedef PFNGLBUFFERSTORAGEEXTPROC PFNGLBUFFERSTORAGEPROC;
typedef PFNGLQUERYCOUNTEREXTPROC PFNGLQUERYCOUNTERPROC;
typedef PFNGLGETQUERYOBJECTUI64VEXTPROC PFNGLGETQUERYOBJECTUI64VPROC;
#ifndef GL_R16
#define GL_R16 0x822A      // GL_R16_EXT
#define GL_RG16 0x822C     // GL_RG16_EXT
#define GL_RGBA16 0x805B   // GL_RGBA16_EXT
#endif

// Desktop-only names left in code that OpenGL ES never reaches (nxFormatToGl answers first): they only
// have to compile.
#ifndef GL_BGRA
#define GL_BGRA 0x80E1
#endif
#define GL_UNSIGNED_INT_8_8_8_8_REV 0x8367
#define GL_UNSIGNED_SHORT_4_4_4_4_REV 0x8365
#define GL_UNSIGNED_SHORT_1_5_5_5_REV 0x8366
#define GL_RGB4 0x804F
#define GL_RGB5 0x8050
#define GL_TEXTURE_LOD_BIAS 0x8501

#endif // T5_GL_ANDROID
