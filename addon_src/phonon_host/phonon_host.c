/* phonon_host: Fasih's out-of-process runner for optional Phonon voices (2.23).
 *
 * Phonon is Gradium's streaming speech model (github.com/gradium-ai/xn-ptts). Its Windows runtime (ptts_ffi.dll and
 * libunwind.dll), as built by OnjLouis for his Phonon add-on (github.com/OnjLouis/phononNVDA), and the models are
 * downloaded by the user (Fasih menu > Phonon voices); Fasih ships none of it. NVDA never loads the runtime: it runs
 * here, in its own process, like the neural voices.
 *
 * usage: phonon_host <ptts library> <model folder> <language> [gpu: 0 or 1]
 *
 * The model speaks at 24 kHz in frames of 80 ms, as it makes them. This program turns them into Fasih's sound:
 *   - the silence the model puts before and after speech is cut (Fasih adds its own pauses between sentences), and a
 *     pause inside a sentence never lasts longer than Fasih's voices make it at that speed;
 *   - pitch: the sound is resampled (cubic), which raises or lowers it, and the time-scaling below gives back the length;
 *   - speed: Sonic (quality 1), as Fasih's own voices and neural_host, smooth at a screen reader's fast rates;
 *   - tone: three filters (low shelf 250 Hz, peak 2.5 kHz, high shelf 6 kHz) bring each voice to Fasih's balance;
 *   - level: the voice's gain, then a look-ahead limiter, as in neural_host;
 *   - no break in the middle, with smooth start ('H' 1): sound is held back at the start until what is ready lasts
 *     longer than what is left to make will take, at the speed this computer has shown so far (on a fast computer,
 *     60 ms of sound, or longer when the runtime hands its frames over in batches).
 *
 * Protocol (stdin/stdout, little endian):
 *   start: the host writes uint32 1 (CPU) or 2 (graphics card) when the model is loaded, or 0xFFFFFFFF and exits.
 *   'V' uint32 n, name[n]          the voice (a file of the model's voices folder)  -> uint32 1, or 0
 *   'L' uint32 n, code[n]          the language the text is normalized as            -> uint32 1, or 0
 *   'T' float t                    sampling temperature (variation; 0 = none)         -> uint32 1, or 0
 *   'W' uint32 n, text[n]          warm-up: says the text and throws the sound away, so the first sentence of a voice
 *                                  does not pay for the model's first run (a quarter of a second)  -> uint32 1, or 0
 *   'H' uint32 hold (1: a sentence waits until the computer can keep up with it; 0: it starts at once) -> uint32 1
 *   'A' float seconds              sound still to be heard before the next request: that request holds back less
 *                                  (no reply)
 *   'D' float d                    the model's own speed (duration_delta, below 0 faster; Fasih's runtime build only)
 *                                  -> uint32 1, or 0 when the runtime or the model has no such control
 *   'S' uint32 n, text[n] (UTF-8), float tempo, float pitch, float gain, float eq_low_db, float eq_mid_db,
 *       float eq_high_db, float max_pause_s
 *        -> blocks of uint32 count + int16 samples[count], ending with uint32 0 (0xFFFFFFFF: the request failed).
 *   'C'  stop: the reply in progress ends at the next frame with its uint32 0. Ignored when idle.
 *   'Q'  quit.
 * Plain C99; built with zig cc for Windows and Linux (build.sh). Riad Assoum (رياض أَسُّوم). */
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <math.h>
#include "../sonic/sonic.h"
#ifdef _WIN32
#include <windows.h>
#include <io.h>
#include <fcntl.h>
#else
#include <dlfcn.h>
#include <poll.h>
#include <time.h>
#endif

#define RATE 24000
#define MAX_TEXT 16384

typedef struct { uint32_t frames; size_t samples; double ttfa_ms, total_ms; } PttsResult;
typedef bool (*FrameFn)(const float *, size_t, void *);
static void *(*p_new)(const char *, uint32_t, const char *);
static void *(*p_new_vulkan)(const char *, const char *, const char *);
static bool (*p_speak)(void *, const char *, FrameFn, void *, PttsResult *);
static bool (*p_set_voice)(void *, const char *);
static bool (*p_set_language)(void *, const char *);
static bool (*p_set_temperature)(void *, float);
static bool (*p_set_condition)(void *, const char *, float);   /* 3.0: Fasih's own runtime build only */
static const char *(*p_last_error)(const void *);
static void *eng;

static FILE *in_f, *out_f;
static int rd(void *p, size_t n) { return fread(p, 1, n, in_f) == n; }
static void wr_u32(uint32_t v) { fwrite(&v, 4, 1, out_f); }

static void *xmalloc(size_t n) {
    void *p = malloc(n ? n : 1);
    if (!p) { fprintf(stderr, "phonon_host: out of memory\n"); exit(70); }
    return p;
}
static void *xrealloc(void *old, size_t n) {
    void *p = realloc(old, n ? n : 1);
    if (!p) { free(old); fprintf(stderr, "phonon_host: out of memory\n"); exit(70); }
    return p;
}

static int pending(void) {
#ifdef _WIN32
    DWORD avail = 0;
    if (!PeekNamedPipe(GetStdHandle(STD_INPUT_HANDLE), NULL, 0, NULL, &avail, NULL)) return 0;
    return avail > 0;
#else
    struct pollfd p = {0, POLLIN, 0};
    return poll(&p, 1, 0) > 0 && (p.revents & POLLIN);
#endif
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

/* ---- growable float buffer ---- */
typedef struct { float *d; int64_t n, cap; } Buf;
static void buf_push(Buf *b, const float *x, int64_t n) {
    if (n <= 0) return;
    if (b->n + n > b->cap) { b->cap = (b->n + n) * 2 + 4096; b->d = xrealloc(b->d, sizeof(float) * b->cap); }
    memcpy(b->d + b->n, x, sizeof(float) * n);
    b->n += n;
}

/* ---- pitch: cubic (Catmull-Rom) resampling by p; p > 1 raises the pitch and shortens the sound ---- */
static struct { double p, pos; Buf in; int64_t base; } rs;
static void rs_start(double p) { rs.p = p; rs.pos = 1.0; rs.in.n = 0; rs.base = 0; }
static float rs_at(int64_t i) { i -= rs.base; return (i >= 0 && i < rs.in.n) ? rs.in.d[i] : 0.0f; }
static void rs_run(const float *x, int64_t n, int final, Buf *out) {
    if (rs.p == 1.0) { buf_push(out, x, n); return; }
    buf_push(&rs.in, x, n);
    int64_t last = rs.base + rs.in.n;
    for (;;) {
        int64_t i = (int64_t)rs.pos;
        if (i + 2 >= last && !final) break;
        if (i >= last) break;
        double t = rs.pos - i;
        float y0 = rs_at(i - 1), y1 = rs_at(i), y2 = rs_at(i + 1), y3 = rs_at(i + 2);
        float a = -0.5f * y0 + 1.5f * y1 - 1.5f * y2 + 0.5f * y3, b = y0 - 2.5f * y1 + 2.0f * y2 - 0.5f * y3;
        float c = -0.5f * y0 + 0.5f * y2, v = ((a * (float)t + b) * (float)t + c) * (float)t + y1;
        buf_push(out, &v, 1);
        rs.pos += rs.p;
    }
    int64_t keep = (int64_t)rs.pos - 2;
    if (keep > rs.base) {
        int64_t drop = keep - rs.base; if (drop > rs.in.n) drop = rs.in.n;
        memmove(rs.in.d, rs.in.d + drop, sizeof(float) * (rs.in.n - drop));
        rs.in.n -= drop; rs.base += drop;
    }
}

/* ---- speed: Sonic, quality 1 (2.23; it replaced WSOLA) ---- */
/* 2.23: the speed changed with Sonic (as Fasih's own voices are, quality 1), which drops or repeats whole pitch periods
 * and stays smooth at a screen reader's faster rates; the 30 ms slices of the WSOLA it replaces were heard as a choppy,
 * broken-up voice there (reported by Abdulmajeed Almarzoqi) */
static struct { double tempo; sonicStream so; } ws;
static void ws_start(double tempo) {
    ws.tempo = tempo;
    if (ws.so) sonicDestroyStream(ws.so);
    ws.so = NULL;
    if (tempo > 0.99 && tempo < 1.01) return;
    ws.so = sonicCreateStream(RATE, 1);
    if (!ws.so) exit(70);
    sonicSetSpeed(ws.so, (float)tempo);
    sonicSetQuality(ws.so, 1);
}
static void ws_run(const float *x, int64_t n, int final, Buf *out) {
    if (!ws.so) { buf_push(out, x, n); return; }
    while (n > 0) {
        int k = n > 65536 ? 65536 : (int)n;
        if (!sonicWriteFloatToStream(ws.so, (float *)x, k)) exit(70);
        x += k; n -= k;
    }
    if (final) sonicFlushStream(ws.so);
    float tmp[4096];
    int got;
    while ((got = sonicReadFloatFromStream(ws.so, tmp, 4096)) > 0) buf_push(out, tmp, got);
}

/* ---- silence: none before speech, none after it, and no pause inside longer than max_pause ---- */
#define BLK 240                                     /* 10 ms */
static struct { int started; Buf quiet, part; double max_pause; float thr; int64_t sent; } sg;
static void sg_start(double max_pause) {
    sg.started = 0; sg.quiet.n = 0; sg.part.n = 0; sg.max_pause = max_pause; sg.thr = 0.006f;   /* about -44 dBFS */
    sg.sent = 0;
}
static void sg_block(const float *b, Buf *out) {
    double e = 0; for (int i = 0; i < BLK; i++) e += (double)b[i] * b[i];
    int loud = sqrt(e / BLK) > sg.thr;
    if (!sg.started) {
        if (!loud) { sg.quiet.n = 0; buf_push(&sg.quiet, b, BLK); return; }   /* keeps the 10 ms before the onset */
        sg.started = 1;
        buf_push(out, sg.quiet.d, sg.quiet.n); sg.quiet.n = 0;
        buf_push(out, b, BLK); return;
    }
    int64_t cap = (int64_t)(sg.max_pause * RATE), fade = RATE / 25;
    if (!loud) {
        /* the first 40 ms after a word (where it fades) go out at once: a pause or the end of the sentence, they are
         * heard either way, and the end no longer waits for the model to finish */
        buf_push(&sg.quiet, b, BLK);
        int64_t lim2 = fade < cap / 2 ? fade : cap / 2;
        if (sg.sent < lim2) {
            int64_t k = sg.quiet.n < lim2 ? sg.quiet.n : lim2;
            buf_push(out, sg.quiet.d + sg.sent, k - sg.sent);
            sg.sent = k;
        }
        return;
    }
    if (sg.quiet.n > cap) {
        /* a long pause: its start and its end are kept (where the sound fades and comes back), its middle goes */
        int64_t h = cap / 2;
        if (h > sg.sent) buf_push(out, sg.quiet.d + sg.sent, h - sg.sent);
        buf_push(out, sg.quiet.d + sg.quiet.n - (cap - h), cap - h);
    } else buf_push(out, sg.quiet.d + sg.sent, sg.quiet.n - sg.sent);
    sg.quiet.n = 0; sg.sent = 0;
    buf_push(out, b, BLK);
}
static void sg_run(const float *x, int64_t n, int final, Buf *out) {
    buf_push(&sg.part, x, n);
    int64_t k = 0;
    for (; k + BLK <= sg.part.n; k += BLK) sg_block(sg.part.d + k, out);
    memmove(sg.part.d, sg.part.d + k, sizeof(float) * (sg.part.n - k)); sg.part.n -= k;
    if (final && sg.started) {
        /* after the last word: its fading has gone out already; the rest of the trailing silence goes */
        sg.quiet.n = 0; sg.sent = 0;
    }
}

/* ---- tone: RBJ biquads ---- */
typedef struct { double b0, b1, b2, a1, a2, z1, z2; int on; } Bq;
static Bq eq[3];
static void bq_set(Bq *f, int kind, double fc, double db, double q) {
    f->z1 = f->z2 = 0; f->on = fabs(db) > 0.05;
    if (!f->on) return;
    double A = pow(10.0, db / 40.0), w = 2 * 3.14159265358979 * fc / RATE, cw = cos(w), sw = sin(w);
    double b0, b1, b2, a0, a1, a2;
    if (kind == 1) {                                /* peak */
        double al = sw / (2 * q);
        b0 = 1 + al * A; b1 = -2 * cw; b2 = 1 - al * A; a0 = 1 + al / A; a1 = -2 * cw; a2 = 1 - al / A;
    } else {                                        /* shelves, slope 1 */
        double al = sw / 2 * sqrt(2.0), sA = 2 * sqrt(A) * al;
        if (kind == 0) {
            b0 = A * ((A + 1) - (A - 1) * cw + sA); b1 = 2 * A * ((A - 1) - (A + 1) * cw); b2 = A * ((A + 1) - (A - 1) * cw - sA);
            a0 = (A + 1) + (A - 1) * cw + sA; a1 = -2 * ((A - 1) + (A + 1) * cw); a2 = (A + 1) + (A - 1) * cw - sA;
        } else {
            b0 = A * ((A + 1) + (A - 1) * cw + sA); b1 = -2 * A * ((A - 1) + (A + 1) * cw); b2 = A * ((A + 1) + (A - 1) * cw - sA);
            a0 = (A + 1) - (A - 1) * cw + sA; a1 = 2 * ((A - 1) - (A + 1) * cw); a2 = (A + 1) - (A - 1) * cw - sA;
        }
    }
    f->b0 = b0 / a0; f->b1 = b1 / a0; f->b2 = b2 / a0; f->a1 = a1 / a0; f->a2 = a2 / a0;
}
static float bq_step(Bq *f, float x) {
    if (!f->on) return x;
    double y = f->b0 * x + f->z1;
    f->z1 = f->b1 * x - f->a1 * y + f->z2;
    f->z2 = f->b2 * x - f->a2 * y;
    return (float)y;
}

/* ---- level: look-ahead limiter (neural_host's) ---- */
#define LA 240
static struct { int pos; float ring[LA], req[LA]; double g, att, rel; } lim;
static void lim_start(void) {
    lim.pos = 0; lim.g = 1.0;
    for (int k = 0; k < LA; k++) { lim.ring[k] = 0.0f; lim.req[k] = 1.0f; }
    lim.att = 1.0 - exp(-4.0 / LA); lim.rel = 1.0 - exp(-1.0 / (RATE * 0.08));
}
static int16_t lim_step(float in) {
    const float C = 0.97f;
    float delayed = lim.ring[lim.pos], a = fabsf(in);
    lim.ring[lim.pos] = in; lim.req[lim.pos] = a > C ? C / a : 1.0f;
    lim.pos = (lim.pos + 1) % LA;
    float target = 1.0f;
    for (int k = 0; k < LA; k++) if (lim.req[k] < target) target = lim.req[k];
    lim.g += (target - lim.g) * (target < lim.g ? lim.att : lim.rel);
    float y = delayed * (float)lim.g;
    if (y > C) y = C; else if (y < -C) y = -C;
    return (int16_t)lrintf(y * 32767.0f);
}

/* ---- output, held back at the start until it cannot run dry ---- */
static int16_t *held; static int64_t held_n, held_cap;
static int started, stop_seen, failed_write;
/* 2.23: the time spent waiting for the driver to take the sound. Its queue runs at most 3 s ahead of what is heard,
 * so a long sentence, made faster than it is spoken, waits here; that wait is not the computer's pace and is left out
 * of every time measured below. Counted in, it made a fast computer look as slow as the speech itself after a few
 * sentences read, and every sentence after that (at Rate boost above all) was held back 150 to 400 ms. */
static double out_wait;
static void send_now(const int16_t *p, int64_t n) {
    if (n <= 0) return;
    double t = now_s();
    wr_u32((uint32_t)n);
    if (fwrite(p, 2, n, out_f) != (size_t)n) failed_write = 1;
    fflush(out_f);
    out_wait += now_s() - t;
}
static void out_pcm(const int16_t *p, int64_t n) {
    if (started) { send_now(p, n); return; }
    if (held_n + n > held_cap) { held_cap = (held_n + n) * 2; held = xrealloc(held, sizeof(int16_t) * held_cap); }
    memcpy(held + held_n, p, sizeof(int16_t) * n); held_n += n;
}
static void release_held(void) { started = 1; send_now(held, held_n); held_n = 0; }

/* ---- one request ---- */
static struct {
    float gain; double ahead, tempo, t0, spent, worst, last_t, t_first, start_wait; int64_t first_frames, frames_in, frames_est, quiet_raw, voiced_raw, voiced_frames, letters;
    int ended, calls; Buf a, b, c;
} rq;
/* learned from the sentences already spoken: frames of speech for each letter (this voice's pace), and how long this
 * computer takes to make one frame; so the start of a sentence holds back what it needs, neither more nor less.
 * learned_wait: the longest wait between two hand-overs of frames near the start of a sentence. A runtime may hand
 * frames over in batches (OnjLouis's build of 2026-10: two single frames, then three or more at a time), so the sound
 * already sent must last through that wait, whatever the average pace. */
static double learned_fpl = 0.0, learned_per = 0.0, learned_wait = 0.0;
/* the least sound held back at the start of a sentence: two frames at Rate boost. One frame (as when the computer is
 * fast enough that nothing else is needed) left the first word with a break whenever the second frame came a little
 * late; this much is what neural_host's Phonon mode held, and it did not break (2026-12). */
#define START_FLOOR_S 0.06
/* the hand-overs whose waits are learned: the first ones after the start-up, while little sound is ahead */
#define START_CALLS 6
/* 2.23: Fasih's timing log (Fasih-config\\timing.log, when the user turned it on), inherited from NVDA's environment */
static FILE *prof_f;
static double next_ahead = 0;  /* 'A': sound still waiting to be heard before the next sentence (seconds) */
static int hold_mode = 1;     /* 'H': whether a sentence waits until it can no longer break (1) or starts at once (0) */

static void chain(const float *x, int64_t n, int final) {
    rq.a.n = rq.b.n = rq.c.n = 0;
    rs_run(x, n, final, &rq.a);
    ws_run(rq.a.d, rq.a.n, final, &rq.b);
    sg_run(rq.b.d, rq.b.n, final, &rq.c);
    if (rq.c.n == 0 && !final) return;
    int64_t tail = final ? LA : 0;
    int16_t *pcm = xmalloc(sizeof(int16_t) * (rq.c.n + tail));
    int64_t m = 0;
    const float k = rq.gain;
    for (int64_t i = 0; i < rq.c.n; i++) {
        float v = rq.c.d[i];
        for (int f = 0; f < 3; f++) v = bq_step(&eq[f], v);
        pcm[m++] = lim_step(v * k);
    }
    for (int64_t i = 0; i < tail; i++) pcm[m++] = lim_step(0.0f);
    out_pcm(pcm, m);
    free(pcm);
}

static bool on_frame(const float *pcm, size_t n, void *user) {
    (void)user;
    if (pending()) {
        int c = fgetc(in_f);
        if (c == 'C') { stop_seen = 1; return false; }
        if (c == 'Q' || c == EOF) { stop_seen = 2; return false; }
    }
    double t = now_s() - out_wait;                      /* the time spent making sound, not waiting to send it */
    int64_t frames = (int64_t)(n / 1920 ? n / 1920 : 1);
    double step = (t - rq.last_t) / (double)frames;        /* what each of these frames took */
    rq.calls++;
    if (rq.calls >= 2 && rq.calls <= START_CALLS && t - rq.last_t > rq.start_wait) rq.start_wait = t - rq.last_t;
    rq.last_t = t;
    rq.spent = t - rq.t0;
    if (rq.frames_in == 0) { rq.t_first = t; rq.first_frames = frames; }   /* the first frames carry the start-up */
    rq.frames_in += frames;
    if (rq.frames_in > 1 && step > rq.worst) rq.worst = step;
    chain(pcm, (int64_t)n, 0);
    /* the model's closing silence: after the last word it goes on making up to most of a second of silence, which is
     * cut anyway; once there has been more silence than any pause inside a sentence, it is stopped there, so the next
     * sentence does not wait for it */
    {
        double e = 0; for (size_t i = 0; i < n; i++) e += (double)pcm[i] * pcm[i];
        if (n && sqrt(e / n) > sg.thr) { rq.voiced_raw += (int64_t)n; rq.quiet_raw = 0; rq.voiced_frames = rq.frames_in; }
        else if (rq.voiced_raw) rq.quiet_raw += (int64_t)n;
        /* 2.23: after 1.5 s, not 0.4 s: the model pauses 0.5 to 0.7 s at a comma, which cut a long sentence's last words
         * (WhatsApp's «...، ١١:٤٥ م، تم التسليم»), and it ends by itself a quarter of a second after its last word, so
         * only a model that goes on making silence is stopped here (reported by Abdulmajeed Almarzoqi) */
        if (rq.voiced_raw && rq.quiet_raw >= (int64_t)(1.5 * RATE) && rq.frames_in >= rq.frames_est * 7 / 10) {
            rq.ended = 1;
            return false;
        }
    }
    if (!started && sg.started) {
        /* what is left will take about this long a frame (the average, or the slowest frame so far if that is slower:
         * the start is the slowest part, and a computer busy with something else slows down); the sound held back must
         * outlast it, with a margin */
        /* 2.23: the pace of the frames after the first ones (which carry the model's start-up), blended with what was
         * learned on the sentences before. The slowest single frame no longer decides: one hiccup (another program
         * busy for a tenth of a second) made a long sentence wait seconds although it was made twice as fast as it
         * is spoken; the margin below covers such hiccups. */
        double per = rq.spent / (double)rq.frames_in;
        if (rq.frames_in - rq.first_frames >= 3) per = (t - rq.t_first) / (double)(rq.frames_in - rq.first_frames);
        /* 2.23: before three frames past the start-up, the pace measured so far is mostly the start-up itself (about
         * as long as two frames): it made every sentence at Rate boost look too slow to start, and wait 8 frames
         * (150 to 400 ms) before any sound. The pace learned on the sentences before is the better guess there. */
        if (learned_per > 0)
            per = rq.frames_in - rq.first_frames >= 8 ? 0.7 * per + 0.3 * learned_per
                : rq.frames_in - rq.first_frames >= 3 ? 0.5 * (per + learned_per) : learned_per;
        double out_per = 0.080 / rq.tempo;                 /* seconds of sound one frame gives, after the speed */
        /* a short text whose sound has stopped for a tenth of a second is said: nothing is left to wait for */
        int word_done = rq.frames_est * out_per < 0.35 && rq.voiced_raw > 0 && rq.quiet_raw >= (int64_t)(0.10 * RATE);
        /* 2.23: less where pauses are shortened: what the frames so far gave (once the speech has started) */
        if (rq.frames_in - rq.first_frames >= 3) {
            double got = (double)held_n / RATE / (double)rq.frames_in;
            if (got < out_per) out_per = 0.5 * (got + out_per);
        }
        int64_t left = rq.frames_est - rq.frames_in; if (left < 0) left = 0;
        double need = per > 0.85 * out_per ? (per - 0.85 * out_per) * left * 1.3 + 0.15 : 0.0;
        /* a word or two (under about a third of a second of sound) is held back whole when the computer is slower than
         * the speech: waiting for its last syllable costs less than a break inside it */
        if (per > out_per && rq.frames_est * out_per < 0.35) {   /* 2.23: only when it truly cannot keep up */
            need = rq.frames_est * out_per;
            /* the word is over once its sound has stopped after enough of it: then it goes at once, not after the
             * model's closing silence (which took a short word another quarter of a second or more) */
            if (word_done) need = 0;
        }
        /* a computer near the speech's own pace is measured on a few more frames before the sound starts: the first
         * ones say too little, and a guess too low there breaks the speech a few seconds in */
        int sure = word_done || rq.frames_in - rq.first_frames >= 8 || per < 0.7 * out_per || rq.frames_in >= rq.frames_est;
        /* 2.23: never less than the floor, nor less than the longest wait for frames seen near the start of the
         * sentences before (with a margin); a word that is over (word_done), or shorter than that, is sent whole */
        double least = START_FLOOR_S > 1.25 * learned_wait ? START_FLOOR_S : 1.25 * learned_wait;
        if (need < least && !word_done) need = least;
        /* 3.0: the sound of the sentence before that is still to be heard plays first, so this one has that much of a
         * head start: only the rest is held back. A text cut into pieces (an index mark, a long sentence, its first
         * clause) waited its whole hold after each piece was heard, which is the wait people heard between pieces */
        /* 3.0: a long sentence keeps a cushion against the computer slowing down in its middle (NVDA, a browser): a
         * tenth of the sound it will make, from the floor up to 0.6 s. The pace alone let a 14-second sentence start
         * with 80 ms held back, and a moment's slowdown later in it broke the speech */
        double cushion = 0.1 * rq.frames_est * out_per;
        if (cushion > 0.6) cushion = 0.6;
        if (need < cushion && !word_done) need = cushion;
        if (rq.ahead > 0) {
            double head = 0.7 * rq.ahead;           /* what is still to be heard is an estimate: not all of it is trusted */
            need -= head;
            if (need <= 0) { need = 0; if (head >= least) sure = 1; }
        }
        if (!hold_mode) { need = 0; sure = 1; }      /* at once: the first sound goes as soon as it is made */
        if (sure && (double)held_n / RATE >= need) {
            if (prof_f) fprintf(prof_f, "phonon: sound starts %.0f ms into the sentence, %lld of about %lld frames made, %.1f ms a frame (%.1f ms of sound each), %.0f ms held back\n",
                                1000 * (now_s() - rq.t0), (long long)rq.frames_in, (long long)rq.frames_est, 1000 * per, 1000 * out_per, 1000.0 * held_n / RATE);
            release_held();
        }
    }
    return !failed_write;
}

/* letters of text, its marks (harakat, Quranic signs, combining accents), spaces and punctuation not counted */
static int64_t letters(const char *t) {
    int64_t k = 0;
    const unsigned char *s = (const unsigned char *)t;
    while (*s) {
        uint32_t c; int len;
        if (*s < 0x80) { c = *s; len = 1; }
        else if ((*s & 0xE0) == 0xC0) { c = *s & 0x1F; len = 2; }
        else if ((*s & 0xF0) == 0xE0) { c = *s & 0x0F; len = 3; }
        else { c = *s & 0x07; len = 4; }
        for (int i = 1; i < len; i++) { if ((s[i] & 0xC0) != 0x80) { len = i; break; } c = (c << 6) | (s[i] & 0x3F); }
        s += len;
        int mark = (c >= 0x0300 && c <= 0x036F) || (c >= 0x0610 && c <= 0x061A) || (c >= 0x064B && c <= 0x065F) ||
                   c == 0x0670 || (c >= 0x06D6 && c <= 0x06ED);
        int sep = c < 0x80 ? !((c >= '0' && c <= '9') || ((c | 32) >= 'a' && (c | 32) <= 'z')) : (c == 0x060C || c == 0x061B || c == 0x061F);
        if (!mark && !sep) k++;
    }
    return k;
}

static bool discard(const float *pcm, size_t n, void *user) { (void)pcm; (void)n; (void)user; return true; }

static int speak(void) {
    uint32_t n;
    float tempo, pitch, gain, el, em, eh, maxp;
    if (!rd(&n, 4) || n == 0 || n > MAX_TEXT) return -1;
    char *text = xmalloc(n + 1);
    if (!rd(text, n)) { free(text); return -1; }
    text[n] = 0;
    if (!rd(&tempo, 4) || !rd(&pitch, 4) || !rd(&gain, 4) || !rd(&el, 4) || !rd(&em, 4) || !rd(&eh, 4) || !rd(&maxp, 4)) {
        free(text); return -1;
    }
    if (!isfinite(tempo) || !isfinite(pitch) || !isfinite(gain) || !isfinite(el) || !isfinite(em) || !isfinite(eh) ||
        !isfinite(maxp) || tempo < 0.25f || tempo > 8.0f || pitch < 0.5f || pitch > 2.0f || gain < 0 || gain > 16.0f) {
        free(text); wr_u32(0xFFFFFFFFu); fflush(out_f); return 1;
    }
    #define CLAMP(v, a, b) ((v) < (a) ? (a) : (v) > (b) ? (b) : (v))
    rs_start(pitch);
    /* resampling by p shortens the sound by p: the time-scaling makes up the rest of the speed */
    ws_start(tempo / pitch);
    sg_start(maxp > 0.02f ? maxp : 0.02f);
    bq_set(&eq[0], 0, 250.0, CLAMP(el, -9.0f, 9.0f), 0.7);
    bq_set(&eq[1], 1, 2500.0, CLAMP(em, -9.0f, 9.0f), 0.9);
    bq_set(&eq[2], 2, 6000.0, CLAMP(eh, -9.0f, 9.0f), 0.7);
    lim_start();
    rq.ahead = next_ahead; next_ahead = 0;
    rq.gain = gain; rq.tempo = tempo; out_wait = 0; rq.t0 = now_s(); rq.spent = 0; rq.frames_in = 0;
    /* the frames still to come that hold speech: about 0.6 a letter (measured), so 0.7 a letter and 2 more; harakat,
     * spaces and punctuation are not counted (the model's closing silence is made too, but nothing waits for it) */
    rq.letters = letters(text);
    rq.frames_est = (int64_t)((learned_fpl > 0 ? learned_fpl * 1.15 : 0.9) * rq.letters + 3);
    rq.voiced_frames = 0;
    rq.worst = 0; rq.last_t = rq.t0; rq.quiet_raw = rq.voiced_raw = 0; rq.ended = 0; rq.calls = 0; rq.start_wait = 0;
    started = 0; held_n = 0; stop_seen = 0; failed_write = 0;
    PttsResult res; memset(&res, 0, sizeof res);
    bool ok = p_speak(eng, text, on_frame, NULL, &res);
    free(text);
    if (stop_seen) { wr_u32(0); fflush(out_f); return stop_seen == 2 ? -1 : 1; }
    if (failed_write) return -1;
    if (!ok && !rq.ended) {
        const char *e = p_last_error(eng);
        /* nothing left to say once normalized (a lone symbol): an empty reply, not a failure */
        if (e && strstr(e, "nothing to synthesize")) { wr_u32(0); fflush(out_f); return 1; }
        if (e) fprintf(stderr, "phonon_host: %.200s\n", e);
        wr_u32(0xFFFFFFFFu); fflush(out_f); return 1;
    }
    chain(NULL, 0, 1);
    if (!started) release_held();
    if (rq.letters >= 4 && rq.voiced_frames > 0) {
        /* 3.0: learned only from texts of 16 letters or more, and kept between 0.8 and 2.2. A word or two carries the
         * model's opening frames, which are many for so few letters (22 frames for 4 letters): learned from NVDA's short
         * messages, it reached about 2.6 frames a letter, a 230-letter sentence was thought to need 785 frames instead
         * of the 325 it took, and Wait before speaking held it back 5.8 s */
        if (rq.letters >= 16) {
            double fpl = (double)rq.voiced_frames / (double)rq.letters;
            if (fpl < 0.8) fpl = 0.8;
            if (fpl > 2.2) fpl = 2.2;
            learned_fpl = learned_fpl > 0 ? 0.7 * learned_fpl + 0.3 * fpl : fpl;
        }
        /* the steady cost of a frame (start-up left out); it follows a slower computer faster than a quicker one */
        if (rq.frames_in - rq.first_frames >= 3) {
            double per = (rq.last_t - rq.t_first) / (double)(rq.frames_in - rq.first_frames);
            learned_per = learned_per <= 0 ? per : per > learned_per ? 0.5 * learned_per + 0.5 * per : 0.8 * learned_per + 0.2 * per;
        }
        /* the longest wait near the start, learned the same way: a runtime that hands frames over in batches does it
         * in every sentence, so it is learned in two or three; one stall (another program busy) moves it only part of
         * the way, and never past a quarter of a second */
        if (rq.calls > START_CALLS) {
            double w = rq.start_wait < 0.25 ? rq.start_wait : 0.25;
            learned_wait = w > learned_wait ? 0.5 * learned_wait + 0.5 * w : 0.8 * learned_wait + 0.2 * w;
        }
    }
    if (prof_f) fprintf(prof_f, "phonon: %lld letters, %lld frames made in %.0f ms (%.1fx as fast as spoken)\n", (long long)rq.letters,
                        (long long)rq.frames_in, 1000 * rq.spent, rq.spent > 0 ? rq.frames_in * 0.080 / rq.spent : 0.0);
    wr_u32(0);
    fflush(out_f);
    return 1;
}

static int read_str(char *dst, uint32_t cap) {
    uint32_t n;
    if (!rd(&n, 4) || n == 0 || n >= cap) return 0;
    if (!rd(dst, n)) return 0;
    dst[n] = 0;
    return 1;
}

#ifdef _WIN32
static char *utf8(const wchar_t *w) {
    int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, NULL, 0, NULL, NULL);
    char *s = xmalloc(n > 0 ? n : 1);
    WideCharToMultiByte(CP_UTF8, 0, w, -1, s, n, NULL, NULL);
    return s;
}
#define SYM(lib, name) GetProcAddress((HMODULE)(lib), name)
int wmain(int argc, wchar_t **argv) {
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
    /* 3.0: no input buffer. A stop ('C') is looked for in the pipe itself (PeekNamedPipe); a buffered read could take it
     * out of the pipe along with the request before it, where that check would never see it, and the whole sentence
     * was then made before the stop was read */
    setvbuf(stdin, NULL, _IONBF, 0);
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
    /* 3.0: speech comes before the browser and NVDA's other work, so a busy computer does not starve it; a voice
     * converting text to audio (a 5th argument of 1) is the reverse: it takes what is free and gives way to the rest */
    if (argc > 5 && argv[5][0] == L'1') {
        SetPriorityClass(GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS);
    } else {
        SetPriorityClass(GetCurrentProcess(), ABOVE_NORMAL_PRIORITY_CLASS);
        SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_ABOVE_NORMAL);
    }
    in_f = stdin; out_f = stdout;
    if (argc < 4) { fprintf(stderr, "usage: phonon_host <ptts library> <model folder> <language> [gpu] [background]\n"); return 2; }
    /* the runtime's own folder is searched for libunwind.dll, which it needs */
    void *lib = LoadLibraryExW(argv[1], NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    char *dir = utf8(argv[2]), *lang = utf8(argv[3]);
    int gpu = argc > 4 && argv[4][0] == L'1';
#else
#define SYM(lib, name) dlsym(lib, name)
int main(int argc, char **argv) {
    setvbuf(stdin, NULL, _IONBF, 0);              /* 3.0: as on Windows, so poll() sees every stop */
    in_f = stdin; out_f = stdout;
    if (argc < 4) { fprintf(stderr, "usage: phonon_host <ptts library> <model folder> <language> [gpu] [background]\n"); return 2; }
    void *lib = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    char *dir = argv[2], *lang = argv[3];
    int gpu = argc > 4 && argv[4][0] == '1';
#endif
    if (lib) {
        *(void **)&p_new = SYM(lib, "ptts_new");
        *(void **)&p_new_vulkan = SYM(lib, "ptts_new_vulkan");
        *(void **)&p_speak = SYM(lib, "ptts_speak");
        *(void **)&p_set_voice = SYM(lib, "ptts_set_voice");
        *(void **)&p_set_language = SYM(lib, "ptts_set_language");
        *(void **)&p_set_temperature = SYM(lib, "ptts_set_temperature");
        *(void **)&p_last_error = SYM(lib, "ptts_last_error");
        *(void **)&p_set_condition = SYM(lib, "ptts_set_condition");
    }
    {
        /* Fasih's timing log, when the user turned it on (the environment is NVDA's, set by the driver) */
#ifdef _WIN32
        wchar_t pf[1024];
        DWORD pn = GetEnvironmentVariableW(L"FASIH_PROFILE_FILE", pf, 1024);
        if (pn > 0 && pn < 1024) prof_f = _wfopen(pf, L"a");
#else
        const char *pf = getenv("FASIH_PROFILE_FILE");
        if (pf && *pf) prof_f = fopen(pf, "a");
#endif
        /* 3.0: unbuffered: Windows treats a line buffer as a full one, so the lines stayed in the helper, reached the
         * log in lumps of 4 KB or only when it closed, and a log sent right away had none of them */
        if (prof_f) setvbuf(prof_f, NULL, _IONBF, 0);
        /* 3.0: which runtime this is: Fasih's build hands over each frame as it is made, OnjLouis's several at once */
        if (prof_f) fprintf(prof_f, "phonon: runtime %s (%s)\n", lib && SYM(lib, "ptts_set_condition") ? "Fasih's build" : "OnjLouis's",
                            lib ? "loaded" : "not loaded");
    }
    if (!lib || !p_new || !p_speak || !p_set_voice || !p_set_language || !p_last_error) {
#ifdef _WIN32
        fprintf(stderr, "phonon_host: the Phonon runtime could not be loaded (Windows error %lu)\n", (unsigned long)GetLastError());
#else
        fprintf(stderr, "phonon_host: the Phonon runtime could not be loaded: %s\n", lib ? "a function is missing" : dlerror());
#endif
        wr_u32(0xFFFFFFFFu); fflush(out_f); return 1;
    }
    uint32_t mode = 1;
    if (gpu && p_new_vulkan) {
        eng = p_new_vulkan(dir, lang, NULL);
        if (eng) mode = 2;
    }
    if (!eng) eng = p_new(dir, 0, lang);
    if (!eng) {
        const char *e = p_last_error(NULL);
        fprintf(stderr, "phonon_host: %.300s\n", e ? e : "the model could not be loaded");
        wr_u32(0xFFFFFFFFu); fflush(out_f); return 1;
    }
    wr_u32(mode);
    fflush(out_f);
    char name[512];
    for (;;) {
        int c = fgetc(in_f);
        if (c == EOF || c == 'Q') break;
        if (c == 'C') continue;                       /* a stop that came after the reply ended */
        if (c == 'V') { if (!read_str(name, sizeof name)) break; wr_u32(p_set_voice(eng, name) ? 1 : 0); fflush(out_f); continue; }
        if (c == 'L') { if (!read_str(name, sizeof name)) break; wr_u32(p_set_language(eng, name) ? 1 : 0); fflush(out_f); continue; }
        if (c == 'T') {
            float t;
            if (!rd(&t, 4)) break;
            wr_u32(p_set_temperature && isfinite(t) && t >= 0 && t <= 2 && p_set_temperature(eng, t) ? 1 : 0);
            fflush(out_f); continue;
        }
        if (c == 'H') {                               /* 2.23: 1 waits so the speech never breaks, 0 speaks at once */
            uint32_t h;
            if (!rd(&h, 4)) break;
            hold_mode = h ? 1 : 0;
            wr_u32(1); fflush(out_f); continue;
        }
        if (c == 'A') {                               /* 3.0: for the next request only, no reply */
            float a;
            if (!rd(&a, 4)) break;
            next_ahead = isfinite(a) && a > 0 && a < 60 ? a : 0;
            continue;
        }
        if (c == 'D') {                               /* 3.0: the model's own speed (duration_delta; below 0 is faster) */
            float d;
            if (!rd(&d, 4)) break;
            wr_u32(p_set_condition && isfinite(d) && d >= -3 && d <= 3 && p_set_condition(eng, "duration_delta", d) ? 1 : 0);
            fflush(out_f); continue;
        }
        if (c == 'W') {
            static char w[512];
            PttsResult res;
            if (!read_str(w, sizeof w)) break;
            wr_u32(p_speak(eng, w, discard, NULL, &res) ? 1 : 0); fflush(out_f); continue;
        }
        if (c != 'S') break;
        if (speak() < 0) break;
    }
    return 0;
}
