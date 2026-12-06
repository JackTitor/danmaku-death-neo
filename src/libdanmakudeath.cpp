// libdanmakudeath.so -- faithful reimplementation of the original armeabi-v7a
// native renderer for arm64-v8a (and other ABIs).
//
// The original library is a small GLES1 immediate-mode sprite renderer that
// consumes 40-byte records out of a direct ByteBuffer filled by the Java side.
// All game logic lives in classes.dex; only the drawing backend is native.

#include <jni.h>
#include <GLES/gl.h>
#define GL_GLEXT_PROTOTYPES
#include <GLES/glext.h>
#include <math.h>
#include <stdint.h>
#include <string.h>

#ifdef DD_TRACE
#include <android/log.h>
#define LOG_TAG "danmaku"
#define TRACE(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#else
#define TRACE(...) ((void)0)
#endif

// DD_STATS builds a measurement-only library: once a second it logs how many
// frames were presented and how many of those carried a *different* draw list
// (i.e. how many simulation ticks the Java side produced). It also honours the
// `debug.dd.slowpresent` system property (milliseconds) to simulate a GPU that
// cannot keep up, which is how the coupled/decoupled difference is measured.
#ifdef DD_STATS
#include <android/log.h>
#include <stdlib.h>
#include <sys/system_properties.h>
#include <time.h>
#include <unistd.h>
#define STAT(...) __android_log_print(ANDROID_LOG_INFO, "danmaku-stats", __VA_ARGS__)
#else
#define STAT(...) ((void)0)
#endif

// ---------------------------------------------------------------------------
// Generated atan/sin/texcoord data
// ---------------------------------------------------------------------------

struct TexCoordEntry {
    int32_t id;
    float uv[8];
};
extern const TexCoordEntry gTexCoordTable[];
extern const int gTexCoordCount;

// ---------------------------------------------------------------------------
// Globals (mirrors the original .data/.bss layout)
// ---------------------------------------------------------------------------

static const int kMaxIndex = 1500;   // loop processes 0..1500 inclusive
static const int kRecordSize = 40;

static uint8_t* pDrawBuffer = 0;

static float sinTable[513];
static float atanTable[513];

static float surfaceW, surfaceH;      // actual surface size
static float virtualW, virtualH;      // virtual (480x640) size
static int   texWidth, texHeight;     // next power of two of virtual size

static float fboTexCoord[8];          // texcoords used to blit the FBO
static GLuint fbTexture = 0;
static GLuint fbObject = 0;
static bool   useFbo = false;         // set when the OES FBO really works

static int      currentIndex;
static int      currentDrawType;
static int      currentBlendMode;
static bool     currentBlendEnabled;
static uint32_t currentColor;
static int      currentTextureId;
static int      currentTexCoordId;

static GLfloat vertex8[8];
static GLfloat colorVertex[16];

// ---------------------------------------------------------------------------
// Math helpers (bit-for-bit port of the originals)
// ---------------------------------------------------------------------------

static float sinCore(float deg)
{
    double v = (double)deg * 3.141592653589793;
    v = v / 180.0;
    float f = (float)v;
    f = f * 512.0f;
    double w = (double)f / 1.5707963267948966;
    int idx = (int)(float)w & 0x7ff;

    if (idx < 0x200)
        return sinTable[idx];
    if (idx < 0x400)
        return sinTable[0x400 - idx];
    if (idx < 0x600)
        return -sinTable[idx - 0x400];
    return -sinTable[0x800 - idx];
}

static float mySin(float deg) { return sinCore(deg); }

static float myCos(float deg) { return sinCore(deg + 90.0f); }

static float atanLookup(float ratio)
{
    return atanTable[(int)(ratio * 512.0f)];
}

static float myAtan(float x, float y)
{
    if (y > 0.0f) {
        if (x > 0.0f) {
            if (x > y)
                return atanLookup(y / x);
            if (y > x)
                return 90.0f - atanLookup(x / y);
            return 45.0f;
        }
        if (x == 0.0f)
            return 90.0f;
        float nx = -x;
        if (nx > y)
            return 180.0f - atanLookup(y / nx);
        if (y > nx)
            return 90.0f + atanLookup(nx / y);
        return 135.0f;
    }
    if (y == 0.0f) {
        if (x > 0.0f)
            return 0.0f;
        if (x == 0.0f)
            return 270.0f;
        return 180.0f;
    }
    if (x > 0.0f) {
        float ny = -y;
        if (x > ny)
            return 360.0f - atanLookup(ny / x);
        if (ny > x)
            return 270.0f + atanLookup(x / ny);
        return 315.0f;
    }
    if (x == 0.0f)
        return 270.0f;
    float nx = -x;
    float ny = -y;
    if (nx > ny)
        return 180.0f + atanLookup(ny / nx);
    if (ny > nx)
        return 270.0f - atanLookup(nx / ny);
    return 225.0f;
}

static float calcAngle(float x1, float y1, float x2, float y2)
{
    return myAtan(x2 - x1, y1 - y2);
}

// Builds the quad for a rotated rectangle.
// out = { TLx,TLy, TRx,TRy, BLx,BLy, BRx,BRy }
static void rotateVertex(float x, float y, float w, float h, float angle, float* out)
{
    x += 0.5f;
    y += 0.5f;

    if (angle == 0.0f) {
        float hw = w * 0.5f;
        float hh = h * 0.5f;
        float x0 = x - hw;
        float y0 = y - hh;
        float x1 = x + hw;
        float y1 = y + hh;
        out[0] = x0; out[1] = y0;
        out[2] = x1; out[3] = y0;
        out[4] = x0; out[5] = y1;
        out[6] = x1; out[7] = y1;
        return;
    }

    float radius = sqrtf(w * w + h * h) * 0.5f;

    if (w == h) {
        float a = angle + 135.0f;
        float c = myCos(a) * radius;
        float s = mySin(a) * radius;
        float ns = -s;
        out[0] = x + c;
        out[1] = y + ns;
        out[2] = x - ns;
        out[3] = y + c;
        out[4] = x + ns;
        out[5] = y - c;
        out[6] = x - c;
        out[7] = y - ns;
        return;
    }

    float cx = x - w * 0.5f;
    float cy = y - h * 0.5f;
    float base = calcAngle(x, y, cx, cy);

    {
        float a = base + angle;
        float c = myCos(a) * radius;
        float s = mySin(a);
        float ns = -(s * radius);
        out[0] = x + c;
        out[1] = y + ns;
        out[6] = x - c;
        out[7] = y - ns;
    }
    {
        float a = (180.0f - base) + angle;
        float c = myCos(a) * radius;
        float s = mySin(a);
        float ns = -(s * radius);
        out[2] = x + c;
        out[3] = y + ns;
        out[4] = x - c;
        out[5] = y - ns;
    }
}

static int calcTextureSize(int n)
{
    int i = 1;
    while (i < n)
        i <<= 1;
    return i;
}

static const float* getTexCoord(int id)
{
    int lo = 0, hi = gTexCoordCount - 1;
    while (lo <= hi) {
        int mid = (lo + hi) >> 1;
        if (gTexCoordTable[mid].id == id)
            return gTexCoordTable[mid].uv;
        if (gTexCoordTable[mid].id < id)
            lo = mid + 1;
        else
            hi = mid - 1;
    }
    // The original indexes a std::map that always contains the id. A miss can
    // only mean the table here is wrong, and returning NULL would hand
    // glTexCoordPointer() an invalid client pointer (GL_INVALID_OPERATION, or
    // a fault on real drivers that dereference it). Fall back to the id-0
    // entry, which is a full [0,1] quad: wrong artwork at worst, never a
    // broken draw call.
#ifdef DD_STATS
    {
        static int reported[32];
        static int nReported = 0;
        bool seen = false;
        for (int i = 0; i < nReported; ++i)
            if (reported[i] == id)
                seen = true;
        if (!seen && nReported < 32) {
            reported[nReported++] = id;
            STAT("MISSING texcoord id=%d (table=%d entries)", id,
                 gTexCoordCount);
        }
    }
#endif
    return gTexCoordTable[0].uv;
}

// ---------------------------------------------------------------------------
// GL state helpers
// ---------------------------------------------------------------------------

static void setDrawType(int type)
{
    if (type == currentDrawType)
        return;

    if (type == 0 || type == 1) {
        if (currentDrawType != 0) {
            glEnable(GL_TEXTURE_2D);
            glEnableClientState(GL_TEXTURE_COORD_ARRAY);
            // 8448.0f -> 0x2100 == GL_MODULATE when converted to GLint
            glTexEnvf(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, 8448.0f);
        }
    } else if (type >= 2 && type <= 5) {
        if ((unsigned)(currentDrawType - 2) > 3u) {
            glDisable(GL_TEXTURE_2D);
            glDisableClientState(GL_TEXTURE_COORD_ARRAY);
            currentTextureId = -1;
            currentTexCoordId = -1;
        }
    }
    currentDrawType = type;
}

static void setBlendMode(int mode)
{
    if (mode == currentBlendMode)
        return;
    currentBlendMode = mode;
    if (mode == 0)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    else if (mode == 1)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE);
}

static void setBlendEnabled(bool enabled)
{
    if (enabled == currentBlendEnabled)
        return;
    currentBlendEnabled = enabled;
    if (enabled)
        glEnable(GL_BLEND);
    else
        glDisable(GL_BLEND);
}

static void setColor(uint32_t color)
{
    if (color == currentColor)
        return;
    float r = (float)((color >> 24) & 0xff);
    float g = (float)((color >> 16) & 0xff);
    float b = (float)((color >> 8) & 0xff);
    float a = (float)(color & 0xff);
    currentColor = color;
    glColor4f(r / 255.0f, g / 255.0f, b / 255.0f, a / 255.0f);
}

static void setTexture(int id)
{
    if (id != currentTextureId) {
        currentTextureId = id;
        glBindTexture(GL_TEXTURE_2D, (GLuint)id);
        currentTexCoordId = -1;
    }
}

static void setTexCoord(int id)
{
    if (id == currentTexCoordId)
        return;
    currentTexCoordId = id;
    glTexCoordPointer(2, GL_FLOAT, 0, getTexCoord(id));
}

// ---------------------------------------------------------------------------
// Record drawing
// ---------------------------------------------------------------------------

static void drawImageTopLeft()
{
    const uint8_t* rec = pDrawBuffer + currentIndex * kRecordSize;
    float x = *(const float*)(rec + 0x14);
    float y = *(const float*)(rec + 0x18);
    float w = *(const float*)(rec + 0x1c);
    float h = *(const float*)(rec + 0x20);
    int texture = *(const int*)(rec + 0x0c);
    int texCoord = *(const int*)(rec + 0x10);
    int blend = *(const int*)(rec + 0x04);
    uint32_t color = *(const uint32_t*)(rec + 0x08);

    setDrawType(1);
    setTexture(texture);
    setTexCoord(texCoord);
    setBlendEnabled(true);
    setBlendMode(blend);
    setColor(color | 0xffffff00u);

    float x1 = x + w;
    float y1 = y + h;
    vertex8[0] = x;  vertex8[1] = y;
    vertex8[2] = x1; vertex8[3] = y;
    vertex8[4] = x;  vertex8[5] = y1;
    vertex8[6] = x1; vertex8[7] = y1;

    glVertexPointer(2, GL_FLOAT, 0, vertex8);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
}

static void drawImageCenter()
{
    const uint8_t* rec = pDrawBuffer + currentIndex * kRecordSize;
    float x = *(const float*)(rec + 0x14);
    float y = *(const float*)(rec + 0x18);
    float w = *(const float*)(rec + 0x1c);
    float h = *(const float*)(rec + 0x20);
    float angle = *(const float*)(rec + 0x24);
    int texture = *(const int*)(rec + 0x0c);
    int texCoord = *(const int*)(rec + 0x10);
    int blend = *(const int*)(rec + 0x04);
    uint32_t color = *(const uint32_t*)(rec + 0x08);

    setDrawType(1);
    setTexture(texture);
    setTexCoord(texCoord);
    setBlendEnabled(true);
    setBlendMode(blend);
    setColor(color | 0xffffff00u);

    rotateVertex(x, y, w, h, angle, vertex8);

    glVertexPointer(2, GL_FLOAT, 0, vertex8);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
}

static void drawLine()
{
    const uint8_t* rec = pDrawBuffer + currentIndex * kRecordSize;
    float x = *(const float*)(rec + 0x0c);
    float y = *(const float*)(rec + 0x10);
    float x2 = *(const float*)(rec + 0x14);
    float y2 = *(const float*)(rec + 0x18);
    int blend = *(const int*)(rec + 0x04);
    uint32_t color = *(const uint32_t*)(rec + 0x08);

    setDrawType(2);
    if (color != currentColor) {
        float a = (float)(color & 0xff);
        float r = (float)((color >> 24) & 0xff);
        float g = (float)((color >> 16) & 0xff);
        float b = (float)((color >> 8) & 0xff);
        currentColor = color;
        glColor4f(r / 255.0f, g / 255.0f, b / 255.0f, a / 255.0f);
    }
    // The original tests the alpha byte only (its float copy from above).
    if ((float)(color & 0xff) == 255.0f) {
        setBlendEnabled(false);
    } else {
        setBlendEnabled(false);
        setBlendMode(blend);
    }

    vertex8[0] = x;  vertex8[1] = y;
    vertex8[2] = x2; vertex8[3] = y2;

    glVertexPointer(2, GL_FLOAT, 0, vertex8);
    glDrawArrays(GL_LINES, 0, 2);
}

static void drawRectTopLeft()
{
    const uint8_t* rec = pDrawBuffer + currentIndex * kRecordSize;
    float x = *(const float*)(rec + 0x0c);
    float y = *(const float*)(rec + 0x10);
    float w = *(const float*)(rec + 0x14);
    float h = *(const float*)(rec + 0x18);
    int blend = *(const int*)(rec + 0x04);
    uint32_t color = *(const uint32_t*)(rec + 0x08);

    setDrawType(3);
    setBlendEnabled(true);
    setBlendMode(blend);
    setColor(color);

    float x1 = x + w;
    float y1 = y + h;
    vertex8[0] = x;  vertex8[1] = y;
    vertex8[2] = x1; vertex8[3] = y;
    vertex8[4] = x;  vertex8[5] = y1;
    vertex8[6] = x1; vertex8[7] = y1;

    glVertexPointer(2, GL_FLOAT, 0, vertex8);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
}

static void drawRectCenter()
{
    const uint8_t* rec = pDrawBuffer + currentIndex * kRecordSize;
    float x = *(const float*)(rec + 0x0c);
    float y = *(const float*)(rec + 0x10);
    float w = *(const float*)(rec + 0x14);
    float h = *(const float*)(rec + 0x18);
    float angle = *(const float*)(rec + 0x1c);
    int blend = *(const int*)(rec + 0x04);
    uint32_t color = *(const uint32_t*)(rec + 0x08);

    setDrawType(4);
    setBlendEnabled(true);
    setBlendMode(blend);
    setColor(color);

    rotateVertex(x, y, w, h, angle, vertex8);

    glVertexPointer(2, GL_FLOAT, 0, vertex8);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
}

static void fillGradation()
{
    const uint8_t* rec = pDrawBuffer + currentIndex * kRecordSize;
    uint32_t c0 = *(const uint32_t*)(rec + 0x04);
    uint32_t c1 = *(const uint32_t*)(rec + 0x08);
    uint32_t c2 = *(const uint32_t*)(rec + 0x0c);
    uint32_t c3 = *(const uint32_t*)(rec + 0x10);

    setDrawType(3);
    setBlendEnabled(true);
    setBlendMode(0);

    glEnableClientState(GL_COLOR_ARRAY);

    uint32_t cols[4] = { c0, c1, c2, c3 };
    for (int i = 0; i < 4; ++i) {
        uint32_t c = cols[i];
        colorVertex[i * 4 + 0] = (float)((c >> 24) & 0xff) / 255.0f;
        colorVertex[i * 4 + 1] = (float)((c >> 16) & 0xff) / 255.0f;
        colorVertex[i * 4 + 2] = (float)((c >> 8) & 0xff) / 255.0f;
        colorVertex[i * 4 + 3] = (float)(c & 0xff) / 255.0f;
    }

    glColorPointer(4, GL_FLOAT, 0, colorVertex);

    vertex8[0] = -1.0f; vertex8[1] = -1.0f;
    vertex8[2] = 481.0f; vertex8[3] = -1.0f;
    vertex8[4] = -1.0f; vertex8[5] = 641.0f;
    vertex8[6] = 481.0f; vertex8[7] = 641.0f;

    glVertexPointer(2, GL_FLOAT, 0, vertex8);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);

    glDisableClientState(GL_COLOR_ARRAY);
}

// ---------------------------------------------------------------------------
// Frame setup
// ---------------------------------------------------------------------------

static void initDraw(int w, int h, int vw, int vh)
{
    surfaceW = (float)w;
    surfaceH = (float)h;
    virtualW = (float)vw;
    virtualH = (float)vh;

    texWidth = calcTextureSize(vw);
    texHeight = calcTextureSize(vh);

    fboTexCoord[0] = 0.0f;
    fboTexCoord[1] = 0.0f;
    fboTexCoord[2] = virtualW / (float)texWidth;
    fboTexCoord[3] = 0.0f;
    fboTexCoord[4] = 0.0f;
    fboTexCoord[5] = virtualH / (float)texHeight;
    fboTexCoord[6] = virtualW / (float)texWidth;
    fboTexCoord[7] = virtualH / (float)texHeight;
}

static void initDrawFrame()
{
    currentIndex = 0;
    currentDrawType = -1;
    currentBlendMode = -1;
    currentBlendEnabled = false;
    currentColor = 0xff;
    glColor4f(0.0f, 0.0f, 0.0f, 1.0f);
    glEnableClientState(GL_VERTEX_ARRAY);
    currentTextureId = -1;
    currentTexCoordId = -1;
    glHint(GL_FOG_HINT, GL_FASTEST);
    glHint(GL_LINE_SMOOTH_HINT, GL_FASTEST);
    glHint(GL_PERSPECTIVE_CORRECTION_HINT, GL_FASTEST);
    glDisable(GL_DITHER);
}

static void initFrameBuffer()
{
    useFbo = false;
    while (glGetError() != GL_NO_ERROR) {
        // drop any stale errors so the capability probe below is meaningful
    }

    glGenTextures(1, &fbTexture);
    glBindTexture(GL_TEXTURE_2D, fbTexture);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, texWidth, texHeight, 0,
                 GL_RGBA, GL_UNSIGNED_BYTE, 0);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glBindTexture(GL_TEXTURE_2D, 0);

    glGenFramebuffersOES(1, &fbObject);
    glBindFramebufferOES(GL_FRAMEBUFFER_OES, fbObject);
    glFramebufferTexture2DOES(GL_FRAMEBUFFER_OES, GL_COLOR_ATTACHMENT0_OES,
                              GL_TEXTURE_2D, fbTexture, 0);
    GLenum status = glCheckFramebufferStatusOES(GL_FRAMEBUFFER_OES);
    GLenum err = glGetError();
    glBindFramebufferOES(GL_FRAMEBUFFER_OES, 0);

    if (status == GL_FRAMEBUFFER_COMPLETE_OES && err == GL_NO_ERROR) {
        useFbo = true;
        TRACE("fbo ok: id=%u tex=%u %dx%d", fbObject, fbTexture,
              texWidth, texHeight);
    } else {
        // Some GLES1 drivers (e.g. ANGLE's) export the OES entry points but do
        // not implement them. Render straight to the surface in that case: the
        // viewport scales the fixed 480x640 space exactly like the FBO blit.
        TRACE("fbo unsupported (status=0x%04x err=0x%04x), drawing direct",
              status, err);
        if (fbTexture) {
            glDeleteTextures(1, &fbTexture);
            fbTexture = 0;
        }
        fbObject = 0;
        while (glGetError() != GL_NO_ERROR) {
        }
    }
}

static void drawFrameBufferToScreen()
{
    glLoadIdentity();
    glOrthof(0.0f, surfaceW, surfaceH, 0.0f, 0.5f, -0.5f);
    glViewport(0, 0, (int)surfaceW, (int)surfaceH);

    setDrawType(0);
    setTexture((int)fbTexture);
    glTexCoordPointer(2, GL_FLOAT, 0, fboTexCoord);
    setBlendEnabled(false);
    setBlendMode(0);
    glColor4f(1.0f, 1.0f, 1.0f, 1.0f);

    // The FBO texture is stored bottom-up, so the blit is vertically flipped:
    // screen (0,0) samples v = virtualH/texHeight.
    vertex8[0] = 0.0f;      vertex8[1] = surfaceH;
    vertex8[2] = surfaceW;  vertex8[3] = surfaceH;
    vertex8[4] = 0.0f;      vertex8[5] = 0.0f;
    vertex8[6] = surfaceW;  vertex8[7] = 0.0f;

    glVertexPointer(2, GL_FLOAT, 0, vertex8);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
}

// ---------------------------------------------------------------------------
// Measurement instrumentation (DD_STATS builds only)
// ---------------------------------------------------------------------------

#ifdef DD_STATS

// GameBase.y is a static int that the Java scheduler increments once per
// simulation tick; the 1 Hz HUD block resets it to 0. Reading it over JNI gives
// an exact tick count, unlike hashing the draw list (static scenes repeat).
static int readTickCounter(JNIEnv* env)
{
    static jclass cls = NULL;
    static jfieldID field = NULL;
    if (cls == NULL) {
        jclass local = env->FindClass("jakiganicsystems/danmakudeath/GameBase");
        if (local == NULL) {
            env->ExceptionClear();
            return -1;
        }
        cls = (jclass)env->NewGlobalRef(local);
        env->DeleteLocalRef(local);
        if (cls == NULL)
            return -1;
        field = env->GetStaticFieldID(cls, "y", "I");
        if (field == NULL) {
            env->ExceptionClear();
            return -1;
        }
    }
    return (int)env->GetStaticIntField(cls, field);
}

// Called once per presented frame, after the frame has been rendered.
static void statsAfterPresent(JNIEnv* env)
{
    static int presents = 0, ticks = 0, second = 0, lastCount = -1;
    static int slowMs = -1;

    if (slowMs < 0) {
        char buf[PROP_VALUE_MAX] = {0};
        if (__system_property_get("debug.dd.slowpresent", buf) > 0)
            slowMs = atoi(buf);
        else
            slowMs = 0;
        STAT("slow present = %d ms", slowMs);
    }

    int count = readTickCounter(env);
    if (count >= 0) {
        if (lastCount < 0)
            ;                        // first sample after (re)launch
        else if (count >= lastCount)
            ticks += count - lastCount;
        else
            ticks += count;          // HUD clock reset y to 0 this second
        lastCount = count;
    }

    ++presents;

    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    if (second == 0)
        second = (int)ts.tv_sec;
    else if (ts.tv_sec != second) {
        STAT("presents/s=%d ticks/s=%d tickcount=%d",
             presents, ticks, count);
        presents = ticks = 0;
        second = (int)ts.tv_sec;
    }

    // Emulate a GPU that cannot keep up, without touching the scheduler.
    if (slowMs > 0)
        usleep((useconds_t)slowMs * 1000);
}

#endif // DD_STATS

// Reports records whose float fields are NaN/Inf: those are the only values a
// record can carry that make the original math helpers undefined. The offset
// ranges are the float members of each record type (see build_record writers).
static void statsCheckRecord(int type, const uint8_t* rec)
{
#ifdef DD_STATS
    int first = -1, last = -1;
    switch (type) {
    case 0: case 1: first = 0x14; last = 0x24; break;
    case 2:         first = 0x0c; last = 0x18; break;
    case 3:         first = 0x0c; last = 0x18; break;
    case 4:         first = 0x0c; last = 0x1c; break;
    default:        return;
    }
    static int reported = 0;
    for (int off = first; off <= last; off += 4) {
        uint32_t bits = *(const uint32_t*)(rec + off);
        if ((bits & 0x7f800000u) != 0x7f800000u)
            continue;
        if (reported < 16) {
            ++reported;
            STAT("BAD record type=%d off=0x%02x value=0x%08x", type, off, bits);
        }
    }
#else
    (void)type; (void)rec;
#endif
}

static void draw(JNIEnv* env)
{
    initDrawFrame();

#ifdef DD_TRACE
    static int traceFrames = 0;
    int counts[6] = {0, 0, 0, 0, 0, 0};
    int traceLastUsed = -1;
#endif

    glLoadIdentity();
    glOrthof(0.0f, 480.0f, 640.0f, 0.0f, 0.5f, -0.5f);

    if (useFbo) {
        glViewport(0, 0, (int)virtualW, (int)virtualH);
        glBindFramebufferOES(GL_FRAMEBUFFER_OES, fbObject);
    } else {
        glViewport(0, 0, (int)surfaceW, (int)surfaceH);
    }

    glClear(GL_COLOR_BUFFER_BIT);

    for (; currentIndex <= kMaxIndex; ++currentIndex) {
        int type = *(const int*)(pDrawBuffer + currentIndex * kRecordSize);
        if (type >= 0 && type <= 5)
            statsCheckRecord(type, pDrawBuffer + currentIndex * kRecordSize);
        switch (type) {
        case 0: drawImageTopLeft(); break;
        case 1: drawImageCenter(); break;
        case 2: drawLine(); break;
        case 3: drawRectTopLeft(); break;
        case 4: drawRectCenter(); break;
        case 5: fillGradation(); break;
        case -1: goto end_of_records;   // 0xffffffff terminates the list
        default: break;
        }
#ifdef DD_TRACE
        if (type >= 0 && type < 6) {
            ++counts[type];
            traceLastUsed = currentIndex;
        }
#endif
    }
end_of_records:

    if (useFbo) {
        glBindFramebufferOES(GL_FRAMEBUFFER_OES, 0);
        drawFrameBufferToScreen();
    }

#ifdef DD_STATS
    {
        GLenum e = glGetError();
        static int reported = 0;
        if (e != GL_NO_ERROR && reported < 8) {
            ++reported;
            STAT("GL error 0x%04x after frame", e);
        }
    }
    statsAfterPresent(env);
#endif

#ifdef DD_TRACE
    if (traceFrames < 3) {
        TRACE("draw #%d surface=%gx%g virtual=%gx%g tex=%dx%d "
              "records=%d/%d/%d/%d/%d/%d last=%d err=0x%04x",
              traceFrames, surfaceW, surfaceH, virtualW, virtualH,
              texWidth, texHeight, counts[0], counts[1], counts[2],
              counts[3], counts[4], counts[5], traceLastUsed, glGetError());
        ++traceFrames;
    }
#endif
}

// ---------------------------------------------------------------------------
// JNI entry points
// ---------------------------------------------------------------------------

static void setBufferPointer(void* ptr)
{
    pDrawBuffer = (uint8_t*)ptr;
}

static void initMyMath()
{
    for (int i = 0; i <= 512; ++i) {
        double v = (double)i * 1.5707963267948966;
        v = v * 0.001953125;
        sinTable[i] = (float)sin(v);
    }
    for (int i = 0; i < 512; ++i) {
        double v = 0.0009765625 + (double)i * 0.001953125;
        double a = atan(v);
        a = a * 180.0;
        a = a / 3.141592653589793;
        atanTable[i] = (float)a;
    }
    atanTable[512] = 0.0f;
}

extern "C" {

JNIEXPORT void JNICALL
Java_jakiganicsystems_danmakudeath_JniBridge_nativeSetBuffer(JNIEnv* env, jclass,
                                                             jobject buffer)
{
    setBufferPointer(env->GetDirectBufferAddress(buffer));
}

JNIEXPORT jint JNICALL
Java_jakiganicsystems_danmakudeath_JniBridge_loadTexture(JNIEnv* env, jclass,
                                                         jintArray pixels,
                                                         jint width, jint height)
{
    jint* data = env->GetIntArrayElements(pixels, 0);
    uint32_t* p = (uint32_t*)data;
    int count = (int)(height * width);
    for (int i = 0; i < count; ++i) {
        uint32_t c = p[i];
        p[i] = (c & 0xff00ff00u) | ((c & 0xffu) << 16) | ((c & 0xffffffffu) >> 16 & 0xffu);
    }

    GLuint tex = 0;
    glGenTextures(1, &tex);
    glBindTexture(GL_TEXTURE_2D, tex);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, width, height, 0,
                 GL_RGBA, GL_UNSIGNED_BYTE, p);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, 9728.0f);  // GL_NEAREST
    glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, 9729.0f);  // GL_LINEAR

    env->ReleaseIntArrayElements(pixels, data, JNI_ABORT);
    return (jint)tex;
}

JNIEXPORT void JNICALL
Java_jakiganicsystems_danmakudeath_JniBridge_deleteTexture(JNIEnv*, jclass,
                                                           jint id)
{
    GLuint tex = (GLuint)id;
    glDeleteTextures(1, &tex);
}

JNIEXPORT void JNICALL
Java_jakiganicsystems_danmakudeath_JniBridge_nativeOnSurfaceCreated(
    JNIEnv* env, jclass, jobject buffer)
{
    initMyMath();
    setBufferPointer(env->GetDirectBufferAddress(buffer));
}

JNIEXPORT void JNICALL
Java_jakiganicsystems_danmakudeath_JniBridge_nativeOnSurfaceChanged(
    JNIEnv*, jclass, jint w, jint h, jint vw, jint vh)
{
    initDraw(w, h, vw, vh);
    TRACE("surface changed: %dx%d virtual %dx%d tex %dx%d", w, h, vw, vh,
          texWidth, texHeight);
    if (w != vw)
        initFrameBuffer();
}

JNIEXPORT void JNICALL
Java_jakiganicsystems_danmakudeath_JniBridge_nativeOnDrawFrame(JNIEnv* env, jclass)
{
    draw(env);
}

} // extern "C"
