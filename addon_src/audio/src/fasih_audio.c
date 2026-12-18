/* Fasih 2.2: the encoders of Tools > Fasih > Convert text to audio. MP3 by shine (LGPL 2), Opus by libopus (BSD).
   Mono 16-bit samples in, encoded bytes out; the Ogg pages of an .opus file are written by the add-on in Python. */
#include <stdlib.h>
#include <string.h>
#include "shine.h"
#include "opus.h"
#ifdef _WIN32
#define X __declspec(dllexport)
#else
#define X __attribute__((visibility("default")))
#endif

X int fa_version(void) { return 1; }

X void* fa_mp3_open(int rate, int kbps, int quality)
{
  shine_config_t c;
  shine_set_config_mpeg_defaults(&c.mpeg);
  c.wave.channels = 1; c.wave.samplerate = rate;
  c.mpeg.mode = SHINE_MONO; c.mpeg.bitrate = kbps; c.mpeg.quality = quality;
  if (shine_check_config(rate, kbps) < 0) return NULL;
  return shine_initialise(&c);
}

X int fa_mp3_samples(void* s) { return shine_samples_per_pass((shine_t)s); }

static int copy_out(unsigned char* d, int w, unsigned char* out, int cap)
{
  if (w < 0 || w > cap) return -1;
  if (w) memcpy(out, d, (size_t)w);
  return w;
}

X int fa_mp3_encode(void* s, const short* pcm, unsigned char* out, int cap)
{
  int w = 0; unsigned char* d = shine_encode_buffer_interleaved((shine_t)s, (const int16_t*)pcm, &w);
  return copy_out(d, w, out, cap);
}

X int fa_mp3_flush(void* s, unsigned char* out, int cap)
{
  int w = 0; unsigned char* d = shine_flush((shine_t)s, &w);
  return copy_out(d, w, out, cap);
}

X void fa_mp3_close(void* s) { if (s) shine_close((shine_t)s); }

X void* fa_opus_open(int rate, int bitrate)
{
  int err = 0;
  OpusEncoder* o = opus_encoder_create(rate, 1, OPUS_APPLICATION_AUDIO, &err);
  if (!o || err != OPUS_OK) return NULL;
  opus_encoder_ctl(o, OPUS_SET_BITRATE(bitrate));
  opus_encoder_ctl(o, OPUS_SET_SIGNAL(OPUS_SIGNAL_VOICE));
  opus_encoder_ctl(o, OPUS_SET_COMPLEXITY(10));
  return o;
}

X int fa_opus_lookahead(void* o)
{
  opus_int32 la = 0; opus_encoder_ctl((OpusEncoder*)o, OPUS_GET_LOOKAHEAD(&la)); return (int)la;
}

X int fa_opus_encode(void* o, const short* pcm, int frame, unsigned char* out, int cap)
{
  /* 2.23: no encoder or no buffers is an error, not a crash (libopus checks the frame size itself) */
  if (!o || !pcm || !out || cap <= 0 || frame <= 0) return OPUS_BAD_ARG;
  return opus_encode((OpusEncoder*)o, (const opus_int16*)pcm, frame, out, cap);
}

X void fa_opus_close(void* o) { if (o) opus_encoder_destroy((OpusEncoder*)o); }

/* Fasih's output stage (loudness.py): DC high-pass, make-up gain and the 2 ms look-ahead limiter, the same
   arithmetic in the same order as the Python version, so the sound is identical sample for sample. Runs without
   Python's lock, so several voices converting text to audio no longer wait for each other here. */
#define FA_BLOCK 48
typedef struct {
    double x1, y1, g, held_peak, makeup;
    int nheld, ncarry;
    double held[FA_BLOCK], carry[FA_BLOCK];
} fa_limit_state;

static const double FA_CEIL = 0.97 * 32767, FA_RELEASE = 1.024, FA_HP = 0.9965;

static int fa_emit(fa_limit_state *s, double next_peak, short *dst)
{
    int n = s->nheld, i;
    double pk, g0, lim, g1, step, g;
    if (!n) return 0;
    pk = s->held_peak > 1e-9 ? s->held_peak : 1e-9;
    g0 = FA_CEIL / pk;
    if (s->g <= g0) g0 = s->g;
    pk = s->held_peak; if (next_peak > pk) pk = next_peak; if (1e-9 > pk) pk = 1e-9;
    lim = FA_CEIL / pk; if (lim > 1.0) lim = 1.0;
    g1 = lim; if (g0 * FA_RELEASE < g1) g1 = g0 * FA_RELEASE; if (1.0 < g1) g1 = 1.0;
    step = (g1 - g0) / n;
    g = g0;
    for (i = 0; i < n; i++) {
        long long v;
        g += step;
        v = (long long)(s->held[i] * g);
        dst[i] = (short)(v > 32767 ? 32767 : (v < -32768 ? -32768 : v));
    }
    s->g = g1;
    return n;
}

static double fa_peak(const double *b, int n)
{
    double mx = b[0], mn = b[0];
    int i;
    for (i = 1; i < n; i++) { if (b[i] > mx) mx = b[i]; if (b[i] < mn) mn = b[i]; }
    return mx > -mn ? mx : -mn;
}

X int fa_limit_size(void) { return (int)sizeof(fa_limit_state); }

X void fa_limit_reset(fa_limit_state *s, double makeup)
{
    if (!s) return;
    memset(s, 0, sizeof *s);
    s->g = 1.0;
    s->makeup = makeup;
}

/* n samples in; out must hold n + FA_BLOCK samples. Returns the samples written. */
X int fa_limit_process(fa_limit_state *s, const short *in, int n, short *out)
{
    int i, w = 0;
    if (!s || !in || !out || n <= 0) return 0;
    for (i = 0; i < n; i++) {
        double x = in[i], y = x - s->x1 + FA_HP * s->y1;
        s->x1 = x; s->y1 = y;
        s->carry[s->ncarry++] = y * s->makeup;
        if (s->ncarry == FA_BLOCK) {
            double pk = fa_peak(s->carry, FA_BLOCK);
            w += fa_emit(s, pk, out + w);
            memcpy(s->held, s->carry, sizeof s->held);
            s->nheld = FA_BLOCK; s->held_peak = pk; s->ncarry = 0;
        }
    }
    return w;
}

/* End of an utterance: out must hold 2 * FA_BLOCK samples. */
X int fa_limit_flush(fa_limit_state *s, short *out)
{
    int w;
    double pk;
    if (!s || !out) return 0;
    pk = s->ncarry ? fa_peak(s->carry, s->ncarry) : 0.0;
    w = fa_emit(s, pk, out);
    memcpy(s->held, s->carry, sizeof s->carry);
    s->nheld = s->ncarry; s->held_peak = pk; s->ncarry = 0;
    w += fa_emit(s, 0.0, out + w);
    s->nheld = 0; s->held_peak = 0.0;
    return w;
}
