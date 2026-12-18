/* neural_host: Fasih's out-of-process runner for optional neural voices (2.2).
 *
 * NVDA never loads onnxruntime or numpy (other add-ons ship their own copies, and two copies of those native
 * libraries in one process can hang the screen reader), so a neural voice runs here, in its own process, like Rawi.
 * Nothing neural ships with Fasih: onnxruntime, the acoustic model and the vocoder are all downloaded by the user
 * (Fasih menu > Neural voices), and this program only runs what it is given.
 *
 * usage: neural_host <onnxruntime library> <acoustic model.onnx> <vocoder.onnx> <hop> [threads
 *        [espeak library, its folder (holding espeak-ng-data), voice]]
 *
 * Any acoustic model that takes token_ids (int64 [1, N]) and gives a mel spectrogram [1, 80, frames] works; the
 * inputs it also has among pace, speaker, pitch_mul and pitch_add are filled in. Any vocoder that takes that mel
 * (named mel_spec or input), with an optional denoise input, and gives a wave works. So later voices of this kind
 * (MixerTTS, FastPitch, Vocos, HiFi-GAN without its denoiser) need a catalogue entry, not a new program.
 *
 * Protocol (stdin/stdout, little endian):
 *   start: the host writes uint32 1 when both models are loaded, or 0xFFFFFFFF and exits.
 *   'S' uint32 n, float pace, int32 speaker, float pitch_mul, float pitch_add, float denoise, float gain, float tempo,
 *       int64 ids[n]   (tempo > 1: WSOLA speeds the sound up further, pitch kept)
 *        -> blocks of uint32 count + int16 samples[count], ending with uint32 0 (0xFFFFFFFF: the request failed).
 *           The first block is short (56 frames), so speech starts while the rest is still being made.
 *   'C'  stop: the reply in progress ends at the next block with its uint32 0. Ignored when idle.
 *   'Q'  quit.
 * Plain C99; built with zig cc for Windows and Linux (build.sh). Riad Assoum (رياض أَسُّوم), PlanetBlindTech. */
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L     /* clock_gettime, nanosleep, poll with -std=c99 */
#endif
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include "onnxruntime_c_api.h"
#ifdef _WIN32
#include <windows.h>
#include <io.h>
#include <fcntl.h>
typedef wchar_t pchar;
#define PSTR(s) L##s
#else
#include <dlfcn.h>
#include <poll.h>
#include <time.h>
#include <unistd.h>
typedef char pchar;
#define PSTR(s) s
#endif

#define API_VERSION 16      /* onnxruntime 1.16 or newer */
static const OrtApi *ort;
static OrtEnv *env;
static OrtMemoryInfo *cpu;
static OrtAllocator *alloc;

typedef struct {
    OrtSession *s;
    size_t nin;
    char *in[8];
    ONNXTensorElementDataType ty[8];
    char *out;
} Model;
static Model am, voc;
static int hop = 256;

static void die_status(OrtStatus *st) {
    if (st) {
        fprintf(stderr, "neural_host: %s\n", ort->GetErrorMessage(st));
        ort->ReleaseStatus(st);
    }
}
#define CK(x) do { OrtStatus *_s = (x); if (_s) { die_status(_s); return 0; } } while (0)

static int load(Model *m, const pchar *path, int threads) {
    OrtSessionOptions *so;
    CK(ort->CreateSessionOptions(&so));
    CK(ort->SetIntraOpNumThreads(so, threads));
    CK(ort->SetInterOpNumThreads(so, 1));
    CK(ort->SetSessionGraphOptimizationLevel(so, ORT_ENABLE_ALL));
    CK(ort->CreateSession(env, path, so, &m->s));
    ort->ReleaseSessionOptions(so);
    CK(ort->SessionGetInputCount(m->s, &m->nin));
    if (m->nin > 8) m->nin = 8;
    for (size_t i = 0; i < m->nin; i++) {
        OrtTypeInfo *ti;
        const OrtTensorTypeAndShapeInfo *tt;
        CK(ort->SessionGetInputName(m->s, i, alloc, &m->in[i]));
        CK(ort->SessionGetInputTypeInfo(m->s, i, &ti));
        CK(ort->CastTypeInfoToTensorInfo(ti, &tt));
        CK(ort->GetTensorElementType(tt, &m->ty[i]));
        ort->ReleaseTypeInfo(ti);
    }
    CK(ort->SessionGetOutputName(m->s, 0, alloc, &m->out));
    return 1;
}

/* a one-value tensor of the input's own type (float, double, int32 or int64) */
static OrtValue *scalar(ONNXTensorElementDataType ty, double v, void *buf) {
    int64_t shape[1] = {1};
    size_t n;
    switch (ty) {
    case ONNX_TENSOR_ELEMENT_DATA_TYPE_DOUBLE: *(double *)buf = v; n = 8; break;
    case ONNX_TENSOR_ELEMENT_DATA_TYPE_INT32: *(int32_t *)buf = (int32_t)v; n = 4; break;
    case ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64: *(int64_t *)buf = (int64_t)v; n = 8; break;
    default: ty = ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT; *(float *)buf = (float)v; n = 4; break;
    }
    OrtValue *val = NULL;
    OrtStatus *st = ort->CreateTensorWithDataAsOrtValue(cpu, buf, n, shape, 1, ty, &val);
    if (st) { die_status(st); return NULL; }
    return val;
}

static FILE *in_f, *out_f;

static int rd(void *p, size_t n) { return fread(p, 1, n, in_f) == n; }
static void wr_u32(uint32_t v) { fwrite(&v, 4, 1, out_f); }

/* a byte waiting on stdin (a stop, or the next request) */
static int pending(void) {
#ifdef _WIN32
    DWORD avail = 0;
    HANDLE h = GetStdHandle(STD_INPUT_HANDLE);
    if (!PeekNamedPipe(h, NULL, 0, NULL, &avail, NULL)) return 0;
    return avail > 0;
#else
    struct pollfd p = {0, POLLIN, 0};
    return poll(&p, 1, 0) > 0 && (p.revents & POLLIN);
#endif
}
/* 2.23: every allocation is checked: out of memory ends this helper cleanly (Fasih sees it exit and says so), where an
 * unchecked NULL crashed it mid-speech, and a failed realloc no longer loses the old block */
static void *xmalloc(size_t n) {
    void *p = malloc(n ? n : 1);
    if (!p) { fprintf(stderr, "neural_host: out of memory\n"); exit(70); }
    return p;
}
static void *xrealloc(void *old, size_t n) {
    void *p = realloc(old, n ? n : 1);
    if (!p) { free(old); fprintf(stderr, "neural_host: out of memory\n"); exit(70); }
    return p;
}
static int stop_seen;

/* English and other languages (2.2): their text is turned into IPA by eSpeak NG (downloaded with them), here, outside
 * NVDA. 'P' uint32 n, utf-8 text -> uint32 m, utf-8 IPA (0xFFFFFFFF when there is no eSpeak). */
static char *(*esp_to_ph)(const void **, int, int);
static int phonemes(void) {
    uint32_t n;
    if (!rd(&n, 4) || n > 1000000) return -1;
    char *t = xmalloc(n + 1);
    if (!t || (n && !rd(t, n))) return -1;
    t[n] = 0;
    if (!esp_to_ph) { free(t); wr_u32(0xFFFFFFFFu); fflush(out_f); return 1; }
    size_t cap = 4 * n + 64, len = 0;
    char *o = xmalloc(cap);
    const void *p = t;
    while (p && *(const char *)p) {
        const char *r = esp_to_ph(&p, 1 /* utf-8 */, 0x02 /* IPA */);
        if (!r) break;                 /* eSpeak could not read the text: it did not move on, so asking again would never end */
        size_t l = strlen(r);
        if (len + l + 2 > cap) { cap = (len + l) * 2 + 64; o = xrealloc(o, cap); }
        if (len) o[len++] = ' ';
        memcpy(o + len, r, l);
        len += l;
    }
    wr_u32((uint32_t)len);
    fwrite(o, 1, len, out_f);
    fflush(out_f);
    free(o);
    free(t);
    return 1;
}

/* WSOLA time-scale modification (2.2): speeds speech up beyond what the model's own pace does well, without changing
 * its pitch. 30 ms Hann frames at 50% overlap; each frame is taken within +-8 ms of its nominal place where it best
 * continues the previous one (cross-correlation), so periods line up and nothing is smeared. Streaming: input comes
 * block by block, output is given as soon as it is final. */
typedef struct {
    double tempo;
    int N, Hs, D;
    float *win, *ola;
    float *in; int64_t in_len, in_cap, in_base;   /* input samples [in_base, in_base+in_len) */
    int64_t k;                                     /* next frame */
    int64_t prev;                                  /* where the previous frame was taken (absolute), -1 at the start */
} Wsola;
static Wsola ws;

static void ws_start(double tempo, int rate) {
    ws.tempo = tempo;
    ws.N = (int)(rate * 0.030) & ~1;
    ws.Hs = ws.N / 2;
    ws.D = (int)(rate * 0.008);
    free(ws.win); free(ws.ola);
    ws.win = xmalloc(sizeof(float) * ws.N);
    ws.ola = calloc(ws.N, sizeof(float));
    for (int i = 0; i < ws.N; i++) ws.win[i] = 0.5f - 0.5f * cosf(2.0f * 3.14159265f * i / ws.N);
    ws.in_len = 0; ws.in_base = 0; ws.k = 0; ws.prev = -1;
}
static void ws_push(const float *x, int64_t n) {
    if (ws.in_len + n > ws.in_cap) {
        ws.in_cap = (ws.in_len + n) * 2 + 4096;
        ws.in = xrealloc(ws.in, sizeof(float) * ws.in_cap);
    }
    memcpy(ws.in + ws.in_len, x, sizeof(float) * n);
    ws.in_len += n;
}
static float ws_at(int64_t i) {
    i -= ws.in_base;
    return (i >= 0 && i < ws.in_len) ? ws.in[i] : 0.0f;
}
/* makes every frame whose input is all here (or all of it, at the end); out gets the final samples */
static int64_t ws_run(float *out, int64_t cap, int final) {
    int64_t made = 0;
    for (;;) {
        int64_t nominal = (int64_t)(ws.k * ws.Hs * ws.tempo);
        int64_t need = nominal + ws.D + ws.N;
        if (!final && need > ws.in_base + ws.in_len) break;
        if (final && nominal >= ws.in_base + ws.in_len) break;
        if (made + 2 * ws.Hs > cap) break;
        int64_t best = nominal;
        if (ws.prev >= 0) {
            /* the frame that best continues the previous one: its natural next frame is prev + Hs */
            int64_t nat = ws.prev + ws.Hs;
            double bc = -1e30;
            for (int64_t d = -ws.D; d <= ws.D; d += 2) {
                int64_t c = nominal + d;
                if (c < ws.in_base) continue;
                double acc = 0;
                for (int i = 0; i < ws.N; i += 2) acc += (double)ws_at(nat + i) * ws_at(c + i);
                if (acc > bc) { bc = acc; best = c; }
            }
        }
        for (int i = 0; i < ws.N; i++) ws.ola[i] += ws.win[i] * ws_at(best + i);
        memcpy(out + made, ws.ola, sizeof(float) * ws.Hs);
        made += ws.Hs;
        memmove(ws.ola, ws.ola + ws.Hs, sizeof(float) * ws.Hs);
        memset(ws.ola + ws.Hs, 0, sizeof(float) * ws.Hs);
        ws.prev = best;
        ws.k++;
        /* input before what any later frame can use is dropped */
        int64_t keep = (int64_t)(ws.k * ws.Hs * ws.tempo) - ws.D - 2;
        if (ws.prev + ws.Hs < keep) keep = ws.prev + ws.Hs;
        if (keep > ws.in_base) {
            int64_t drop = keep - ws.in_base;
            if (drop > ws.in_len) drop = ws.in_len;
            memmove(ws.in, ws.in + drop, sizeof(float) * (ws.in_len - drop));
            ws.in_len -= drop; ws.in_base += drop;
        }
    }
    if (final && made + ws.Hs <= cap) {           /* the last half frame */
        memcpy(out + made, ws.ola, sizeof(float) * ws.Hs);
        made += ws.Hs;
    }
    return made;
}

/* Output level (2.2): a look-ahead limiter instead of Fasih's output filter, whose 2 ms gain steps clicked on these
 * voices (their peaks stand higher above their loudness than RHVoice's). The gain is lowered smoothly, starting 10 ms
 * before a peak that would pass 97% of full scale, and comes back over about 80 ms; the waveform is never cut. */
#define LA_MAX 1024
static struct { int D, pos, fill; float ring[LA_MAX], req[LA_MAX]; double g, att, rel; } lim;
static void lim_start(int rate) {
    lim.D = (int)(rate * 0.010); if (lim.D > LA_MAX) lim.D = LA_MAX; if (lim.D < 8) lim.D = 8;
    lim.pos = 0; lim.fill = lim.D; lim.g = 1.0;      /* starts full of silence: 10 ms of it lead the sound */
    for (int k = 0; k < LA_MAX; k++) { lim.ring[k] = 0.0f; lim.req[k] = 1.0f; }
    lim.att = 1.0 - exp(-4.0 / lim.D);               /* about 2.5 ms: down before the peak, without a step */
    lim.rel = 1.0 - exp(-1.0 / (rate * 0.08));
}
/* one sample in (already scaled, 1.0 = full scale), the sample from 10 ms earlier out, at a gain that is down in time
 * for any peak now in the look-ahead */
static int16_t lim_step(float in) {
    const float C = 0.97f;
    float delayed = lim.ring[lim.pos], a = fabsf(in);
    lim.ring[lim.pos] = in;
    lim.req[lim.pos] = a > C ? C / a : 1.0f;
    lim.pos = (lim.pos + 1) % lim.D;
    float target = 1.0f;
    for (int k = 0; k < lim.D; k++) if (lim.req[k] < target) target = lim.req[k];
    lim.g += (target - lim.g) * (target < lim.g ? lim.att : lim.rel);
    float y = delayed * (float)lim.g;
    if (y > C) y = C; else if (y < -C) y = -C;       /* only where the look-ahead fell short; rare */
    return (int16_t)(y * 32767.0f);
}


/* Never a stop in the middle (2.2). Sound is held back at the start of a sentence until what is ready lasts longer
 * than what is still to be made will take, at the speed this computer has shown so far; after that it is sent as it
 * is made, and it can no longer run dry. On a fast computer that is after the first block (a few hundredths of a
 * second); on a slow one speech starts later but then runs without a break. */
static int16_t *held; static int64_t held_n, held_cap;
static int started;
static int64_t sent_samples;
static void send_now(const int16_t *p, int64_t n) {
    if (n <= 0) return;
    wr_u32((uint32_t)n);
    fwrite(p, 2, n, out_f);
    fflush(out_f);
    sent_samples += n;
}
static void out_pcm(const int16_t *p, int64_t n) {
    if (started) { send_now(p, n); return; }
    if (held_n + n > held_cap) { held_cap = (held_n + n) * 2; held = xrealloc(held, sizeof(int16_t) * held_cap); }
    memcpy(held + held_n, p, sizeof(int16_t) * n);
    held_n += n;
}
static void release_held(void) {
    started = 1;
    send_now(held, held_n);
    held_n = 0;
}
static double now_s(void) {
#ifdef _WIN32
    LARGE_INTEGER f, c; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&c);
    return (double)c.QuadPart / (double)f.QuadPart;
#else
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec * 1e-9;
#endif
}

static void emit(const float *w, int64_t len, float gain, int flush) {
    /* gain: the driver's level for this voice; x 32000/32767 x 2 keeps the level it was measured at (Fasih's output
     * filter added 6 dB) */
    const float k = gain * (32000.0f / 32767.0f) * 2.0f;
    int64_t total = (len > 0 ? len : 0) + (flush ? lim.D : 0);
    if (total <= 0) return;
    int16_t *pcm = xmalloc(sizeof(int16_t) * total);
    int64_t m = 0;
    for (int64_t i = 0; i < len; i++) pcm[m++] = lim_step(w[i] * k);
    if (flush) for (int i = 0; i < lim.D; i++) pcm[m++] = lim_step(0.0f);
    out_pcm(pcm, m);
    free(pcm);
}
static double tempo_now = 1.0;

/* runs the vocoder on mel frames [s, e) of a [80, T] mel and writes samples [(a-s)*hop, (b-s)*hop) */
static int vocode(const float *mel, int64_t T, int64_t s, int64_t e, int64_t a, int64_t b, float denoise, float gain,
                  int last) {
    int64_t n = e - s;
    float *m = xmalloc(sizeof(float) * 80 * n);
    if (!m) return 0;
    for (int c = 0; c < 80; c++) memcpy(m + c * n, mel + c * T + s, sizeof(float) * n);
    int64_t shape[3] = {1, 80, n};
    OrtValue *ins[8] = {0};
    const char *names[8] = {0};
    double bufs[8];
    size_t k = 0;
    OrtStatus *st = NULL;
    for (size_t i = 0; i < voc.nin; i++) {
        const char *nm = voc.in[i];
        if (!strcmp(nm, "mel_spec") || !strcmp(nm, "input") || !strcmp(nm, "mel")) {
            st = ort->CreateTensorWithDataAsOrtValue(cpu, m, sizeof(float) * 80 * n, shape, 3,
                                                     ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, &ins[k]);
            if (st) break;
        } else if (!strcmp(nm, "denoise") || !strcmp(nm, "strength")) {
            ins[k] = scalar(voc.ty[i], denoise, &bufs[k]);
        } else {
            continue;
        }
        names[k++] = nm;
    }
    OrtValue *out = NULL;
    if (!st) st = ort->Run(voc.s, NULL, names, (const OrtValue *const *)ins, k, (const char *const *)&voc.out, 1, &out);
    for (size_t i = 0; i < k; i++) if (ins[i]) ort->ReleaseValue(ins[i]);
    if (st) { die_status(st); free(m); return 0; }
    float *w;
    OrtTensorTypeAndShapeInfo *info;
    size_t count;
    ort->GetTensorMutableData(out, (void **)&w);
    ort->GetTensorTypeAndShape(out, &info);
    ort->GetTensorShapeElementCount(info, &count);
    ort->ReleaseTensorTypeAndShapeInfo(info);
    int64_t from = (a - s) * hop, to = (b - s) * hop;
    if (to > (int64_t)count) to = (int64_t)count;
    if (last) {
        /* the end: trailing silence after the last sound is cut, 40 ms kept (the " ." the driver adds for a
         * clean ending leaves some) */
        int64_t keep = (int64_t)(0.04 * hop * 86.13);
        int64_t z = to;
        while (z > from && fabsf(w[z - 1]) < 0.004f) z--;
        if (z + keep < to) to = z + keep;
    }
    if (tempo_now == 1.0) {
        emit(w + from, to - from, gain, last);
    } else {
        if (to > from) ws_push(w + from, to - from);
        int64_t cap = (int64_t)((ws.in_len + ws.N * 2) / ws.tempo) + ws.N * 2;
        float *o = xmalloc(sizeof(float) * cap);
        emit(o, ws_run(o, cap, last), gain, last);
        free(o);
    }
    ort->ReleaseValue(out);
    free(m);
    return 1;
}

static int speak(void) {
    uint32_t n;
    float pace, pm, pa, dn, gain, tempo;
    int32_t spk;
    if (!rd(&n, 4) || !rd(&pace, 4) || !rd(&spk, 4) || !rd(&pm, 4) || !rd(&pa, 4) || !rd(&dn, 4) || !rd(&gain, 4) || !rd(&tempo, 4))
        return -1;
    if (n == 0 || n > 100000) return -1;
    /* 2.23: a value that is not a number (NaN, infinity) is refused: a NaN gain turned into full-scale noise */
    if (!isfinite(pace) || !isfinite(pm) || !isfinite(pa) || !isfinite(dn) || !isfinite(gain) || !isfinite(tempo) ||
        pace <= 0 || tempo <= 0 || gain < 0) return -1;
    int64_t *ids = xmalloc(sizeof(int64_t) * n);
    if (!ids || !rd(ids, sizeof(int64_t) * n)) return -1;
    int64_t shape[2] = {1, n};
    OrtValue *ins[8] = {0};
    const char *names[8] = {0};
    double bufs[8];
    size_t k = 0;
    OrtStatus *st = NULL;
    for (size_t i = 0; i < am.nin; i++) {
        const char *nm = am.in[i];
        if (!strcmp(nm, "token_ids")) {
            st = ort->CreateTensorWithDataAsOrtValue(cpu, ids, sizeof(int64_t) * n, shape, 2,
                                                     ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64, &ins[k]);
            if (st) break;
        } else if (!strcmp(nm, "pace")) ins[k] = scalar(am.ty[i], pace, &bufs[k]);
        else if (!strcmp(nm, "speaker")) ins[k] = scalar(am.ty[i], spk, &bufs[k]);
        else if (!strcmp(nm, "pitch_mul")) ins[k] = scalar(am.ty[i], pm, &bufs[k]);
        else if (!strcmp(nm, "pitch_add")) ins[k] = scalar(am.ty[i], pa, &bufs[k]);
        else ins[k] = scalar(am.ty[i], 0, &bufs[k]);     /* any other one-value input (emotion...): 0 */
        names[k++] = nm;
    }
    OrtValue *out = NULL;
    if (!st) st = ort->Run(am.s, NULL, names, (const OrtValue *const *)ins, k, (const char *const *)&am.out, 1, &out);
    for (size_t i = 0; i < k; i++) if (ins[i]) ort->ReleaseValue(ins[i]);
    free(ids);
    if (st) { die_status(st); wr_u32(0xFFFFFFFFu); fflush(out_f); return 0; }
    float *mel;
    OrtTensorTypeAndShapeInfo *info;
    int64_t dims[3] = {0, 0, 0};
    size_t nd;
    ort->GetTensorMutableData(out, (void **)&mel);
    ort->GetTensorTypeAndShape(out, &info);
    ort->GetDimensionsCount(info, &nd);
    if (nd == 3) ort->GetDimensions(info, dims, 3);
    ort->ReleaseTensorTypeAndShapeInfo(info);
    int64_t T = dims[2];
    tempo_now = (tempo > 1.01f && tempo < 4.0f) ? tempo : 1.0;
    lim_start((int)(hop * 86.13 + 0.5));
    if (tempo_now != 1.0) ws_start(tempo_now, (int)(hop * 86.13 + 0.5));
    int ok = nd == 3 && dims[1] == 80;
    /* blocks of 32, 64, 128, then 256 frames, with 32 frames of context on each side so the seams sound as one pass */
    const int64_t CTX = 32;
    const double rate = hop * 86.13;
    int64_t a = 0, size = 32;
    double spent = 0;                /* seconds the vocoder took so far */
    int64_t made = 0;                /* frames it made, context included */
    started = 0; held_n = 0; sent_samples = 0;
    while (ok && a < T) {
        if (pending()) {
            int c = fgetc(in_f);
            if (c == 'C') { stop_seen = 1; break; }
            if (c == 'Q' || c == EOF) { stop_seen = 2; break; }
        }
        int64_t b = a + size;
        if (b + 24 >= T) b = T;               /* no tiny last block */
        int64_t s = a - CTX < 0 ? 0 : a - CTX, e = b + CTX > T ? T : b + CTX;
        double t0 = now_s();
        ok = vocode(mel, T, s, e, a, b, dn, gain, b == T);
        {
            /* tests: FASIH_NEURAL_SLOW=k makes the vocoder k times slower, as on a slow computer */
            static double slow = -1;
            if (slow < 0) { const char *e2 = getenv("FASIH_NEURAL_SLOW"); slow = e2 ? atof(e2) : 0; }
            if (slow > 1) {
                double extra = (now_s() - t0) * (slow - 1);
#ifdef _WIN32
                Sleep((DWORD)(extra * 1000));
#else
                struct timespec ts = {(time_t)extra, (long)((extra - (time_t)extra) * 1e9)}; nanosleep(&ts, NULL);
#endif
            }
        }
        spent += now_s() - t0;
        made += e - s;
        a = b;
        if (size < 256) size *= 2;
        if (!started && ok) {
            /* the rest will take about spent/made per frame (its context included); the sound held back must last
             * longer than that, with a margin */
            double per = spent / (double)made;
            int64_t left = T - a, blocks = (left + 255) / 256;
            double need = per * (left + 2 * CTX * blocks) * 1.3 + 0.02;
            double ready = held_n / rate;
            if (a >= T || ready >= need) release_held();
        }
    }
    if (ok && !stop_seen && !started) release_held();
    ort->ReleaseValue(out);
    wr_u32(ok ? 0 : 0xFFFFFFFFu);
    fflush(out_f);
    return stop_seen == 2 ? -1 : 1;
}

#ifdef _WIN32
int wmain(int argc, wchar_t **argv) {
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
#else
int main(int argc, char **argv) {
#endif
    in_f = stdin;
    out_f = stdout;
    if (argc < 5) {
        fprintf(stderr, "usage: neural_host <onnxruntime> <model.onnx> <vocoder.onnx> <hop> [threads]\n");
        return 2;
    }
    int threads = 2;
#ifdef _WIN32
    hop = _wtoi(argv[4]);
    if (argc > 5) threads = _wtoi(argv[5]);
    HMODULE lib = LoadLibraryExW(argv[1], NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    const OrtApiBase *(*get_base)(void) = lib ? (const OrtApiBase *(*)(void))GetProcAddress(lib, "OrtGetApiBase") : NULL;
#else
    hop = atoi(argv[4]);
    if (argc > 5) threads = atoi(argv[5]);
    void *lib = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    const OrtApiBase *(*get_base)(void) = lib ? (const OrtApiBase *(*)(void))dlsym(lib, "OrtGetApiBase") : NULL;
#endif
    if (hop <= 0) hop = 256;
    if (threads < 1) threads = 1;
    if (!get_base || !(ort = get_base()->GetApi(API_VERSION))) {
        fprintf(stderr, "neural_host: onnxruntime could not be loaded\n");
        wr_u32(0xFFFFFFFFu);
        return 1;
    }
    OrtStatus *st = ort->CreateEnv(ORT_LOGGING_LEVEL_ERROR, "fasih", &env);
    if (!st) st = ort->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &cpu);
    if (!st) st = ort->GetAllocatorWithDefaultOptions(&alloc);
    if (st || !load(&am, argv[2], threads) || !load(&voc, argv[3], threads)) {
        die_status(st);
        wr_u32(0xFFFFFFFFu);
        fflush(out_f);
        return 1;
    }
    if (argc > 7) {
        /* eSpeak NG: its data path is given relative to its own folder, which becomes the current one, so a user
         * name in any script works (eSpeak takes a narrow path) */
        int (*esp_init)(int, int, const char *, int) = NULL;
        int (*esp_voice)(const char *) = NULL;
#ifdef _WIN32
        SetCurrentDirectoryW(argv[7]);
        HMODULE el = LoadLibraryExW(argv[6], NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
        if (el) {
            esp_init = (int (*)(int, int, const char *, int))GetProcAddress(el, "espeak_Initialize");
            esp_voice = (int (*)(const char *))GetProcAddress(el, "espeak_SetVoiceByName");
            esp_to_ph = (char *(*)(const void **, int, int))GetProcAddress(el, "espeak_TextToPhonemes");
        }
        char vname[64] = "en-us";
        if (argc > 8) WideCharToMultiByte(CP_UTF8, 0, argv[8], -1, vname, sizeof vname, NULL, NULL);
#else
        if (chdir(argv[7]) != 0) fprintf(stderr, "neural_host: no folder %s\n", argv[7]);
        void *el = dlopen(argv[6], RTLD_NOW | RTLD_LOCAL);
        if (el) {
            esp_init = (int (*)(int, int, const char *, int))dlsym(el, "espeak_Initialize");
            esp_voice = (int (*)(const char *))dlsym(el, "espeak_SetVoiceByName");
            esp_to_ph = (char *(*)(const void **, int, int))dlsym(el, "espeak_TextToPhonemes");
        }
        const char *vname = argc > 8 ? argv[8] : "en-us";
#endif
        if (!esp_init || !esp_voice || !esp_to_ph || esp_init(2 /* synchronous */, 0, "espeak-ng-data", 0) <= 0
            || esp_voice(vname) != 0) {
            fprintf(stderr, "neural_host: eSpeak NG could not be loaded\n");
            esp_to_ph = NULL;
            wr_u32(0xFFFFFFFFu);
            fflush(out_f);
            return 1;
        }
    }
    {
        /* the block sizes speech uses (context included) run once now, so the first sentence does not pay for
         * onnxruntime preparing each new size */
        static const int sizes[] = {64, 96, 160, 288, 320};
        for (int i = 0; i < 5; i++) {
            float *z = xmalloc(sizeof(float) * 80 * sizes[i]);
            for (int k = 0; k < 80 * sizes[i]; k++) z[k] = -8.0f;
            FILE *keep = out_f;
            out_f = fopen(
#ifdef _WIN32
                "NUL",
#else
                "/dev/null",
#endif
                "wb");
            if (out_f) {
                started = 1;
                lim_start((int)(hop * 86.13 + 0.5));
                vocode(z, sizes[i], 0, sizes[i], 0, sizes[i], 0.025f, 1.0f, 0);
                fclose(out_f);
            }
            out_f = keep;
            free(z);
        }
        started = 0;
    }
    wr_u32(1);
    fflush(out_f);
    for (;;) {
        int c = fgetc(in_f);
        if (c == EOF || c == 'Q') break;
        if (c == 'C') continue;                  /* a stop that came after the reply ended */
        if (c == 'P') { if (phonemes() < 0) break; continue; }
        if (c != 'S') break;
        stop_seen = 0;
        if (speak() < 0) break;
    }
    return 0;
}
