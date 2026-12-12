/* neural_host: Fasih's out-of-process runner for optional neural voices (2.2).
 *
 * NVDA never loads onnxruntime or numpy (other add-ons ship their own copies, and two copies of those native
 * libraries in one process can hang the screen reader), so a neural voice runs here, in its own process, like Rawi.
 * Nothing neural ships with Fasih: onnxruntime, the acoustic model and the vocoder are all downloaded by the user
 * (Fasih menu > Neural voices), and this program only runs what it is given.
 *
 * usage: neural_host <onnxruntime library> <acoustic model.onnx> <vocoder.onnx> <hop> [threads]
 *
 * Any acoustic model that takes token_ids (int64 [1, N]) and gives a mel spectrogram [1, 80, frames] works; the
 * inputs it also has among pace, speaker, pitch_mul and pitch_add are filled in. Any vocoder that takes that mel
 * (named mel_spec or input), with an optional denoise input, and gives a wave works. So later voices of this kind
 * (MixerTTS, FastPitch, Vocos, HiFi-GAN without its denoiser) need a catalogue entry, not a new program.
 *
 * Protocol (stdin/stdout, little endian):
 *   start: the host writes uint32 1 when both models are loaded, or 0xFFFFFFFF and exits.
 *   'S' uint32 n, float pace, int32 speaker, float pitch_mul, float pitch_add, float denoise, float gain, int64 ids[n]
 *        -> blocks of uint32 count + int16 samples[count], ending with uint32 0 (0xFFFFFFFF: the request failed).
 *           The first block is short (56 frames), so speech starts while the rest is still being made.
 *   'C'  stop: the reply in progress ends at the next block with its uint32 0. Ignored when idle.
 *   'Q'  quit.
 * Plain C99; built with zig cc for Windows and Linux (build.sh). Riad Assoum (رياض أَسُّوم), PlanetBlindTech. */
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
static int stop_seen;

/* runs the vocoder on mel frames [s, e) of a [80, T] mel and writes samples [(a-s)*hop, (b-s)*hop) */
static int vocode(const float *mel, int64_t T, int64_t s, int64_t e, int64_t a, int64_t b, float denoise, float gain,
                  int last) {
    int64_t n = e - s;
    float *m = malloc(sizeof(float) * 80 * n);
    if (!m) return 0;
    for (int c = 0; c < 80; c++) memcpy(m + c * n, mel + c * T + s, sizeof(float) * n);
    int64_t shape[3] = {1, 80, n};
    OrtValue *ins[8] = {0};
    const char *names[8];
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
    if (to > from) {
        int64_t len = to - from;
        int16_t *pcm = malloc(sizeof(int16_t) * len);
        for (int64_t i = 0; i < len; i++) {
            /* the models peak above full scale now and then: a soft knee above 24000 instead of a hard clip */
            float v = w[from + i] * 32000.0f * gain, av = fabsf(v);
            if (av > 24000.0f) {
                av = 24000.0f + 8700.0f * tanhf((av - 24000.0f) / 8700.0f);
                v = v < 0 ? -av : av;
            }
            pcm[i] = (int16_t)v;
        }
        wr_u32((uint32_t)len);
        fwrite(pcm, 2, len, out_f);
        fflush(out_f);
        free(pcm);
    }
    ort->ReleaseValue(out);
    free(m);
    return 1;
}

static int speak(void) {
    uint32_t n;
    float pace, pm, pa, dn, gain;
    int32_t spk;
    if (!rd(&n, 4) || !rd(&pace, 4) || !rd(&spk, 4) || !rd(&pm, 4) || !rd(&pa, 4) || !rd(&dn, 4) || !rd(&gain, 4))
        return -1;
    if (n == 0 || n > 100000) return -1;
    int64_t *ids = malloc(sizeof(int64_t) * n);
    if (!ids || !rd(ids, sizeof(int64_t) * n)) return -1;
    int64_t shape[2] = {1, n};
    OrtValue *ins[8] = {0};
    const char *names[8];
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
        else continue;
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
    int ok = nd == 3 && dims[1] == 80;
    /* blocks: 56 frames first (about 0.65 s of speech at 22 kHz), then 260; 32 frames of context on each side so
     * the seams sound as one pass */
    const int64_t FIRST = 56, BLOCK = 260, CTX = 32;
    int64_t a = 0;
    while (ok && a < T) {
        if (pending()) {
            int c = fgetc(in_f);
            if (c == 'C') { stop_seen = 1; break; }
            if (c == 'Q' || c == EOF) { stop_seen = 2; break; }
        }
        int64_t b = a + (a == 0 ? FIRST : BLOCK);
        if (b + 40 >= T) b = T;               /* no tiny last block */
        int64_t s = a - CTX < 0 ? 0 : a - CTX, e = b + CTX > T ? T : b + CTX;
        ok = vocode(mel, T, s, e, a, b, dn, gain, b == T);
        a = b;
    }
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
    wr_u32(1);
    fflush(out_f);
    for (;;) {
        int c = fgetc(in_f);
        if (c == EOF || c == 'Q') break;
        if (c == 'C') continue;                  /* a stop that came after the reply ended */
        if (c != 'S') break;
        stop_seen = 0;
        if (speak() < 0) break;
    }
    return 0;
}
