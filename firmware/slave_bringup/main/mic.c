// Mic box input: ADC1 channel 0 (GPIO0) in continuous/DMA mode at 16 kHz.
// - level meter (DC bias, AC RMS, peak-peak, clips) every 250 ms, for VR1 setting
// - DC-blocked 16-bit PCM to a stream buffer for the loopback test
// - "rec": capture up to 3 s to RAM and dump it as base64 for tools/capture_wav.py
// - mic box presence guess from the noise floor (the CCTV preamp always hisses a little)
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/stream_buffer.h"
#include "esp_adc/adc_continuous.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "mbedtls/base64.h"
#include "board.h"
#include "app.h"

#define READ_BYTES  (64 * SOC_ADC_DIGI_RESULT_BYTES)   // 64 samples = 4 ms per read
#define STAT_N      (AUDIO_RATE / 4)                   // stats every 250 ms
#define FLOOR_WIN   20                                 // 20 x 250 ms = 5 s noise-floor window

static adc_continuous_handle_t s_adc;
static adc_cali_handle_t s_cali;
static bool s_cali_ok;
static StreamBufferHandle_t s_loop_buf;
static volatile bool s_loop_on, s_meter_on;
static volatile float s_absent_mv = 1.0f;
static mic_stats_t s_stats;
static portMUX_TYPE s_lock = portMUX_INITIALIZER_UNLOCKED;

static int16_t *volatile s_rec;
static volatile size_t s_rec_len, s_rec_pos;

static float raw_mv(float raw)
{
    int mv = 0;
    int r = (int)lroundf(raw);
    if (r < 0) r = 0;
    if (r > 4095) r = 4095;
    if (s_cali_ok && adc_cali_raw_to_voltage(s_cali, r, &mv) == ESP_OK) return (float)mv;
    return raw * 2500.0f / 4095.0f;
}

static void print_meter(const mic_stats_t *s)
{
    char bar[31];
    int n = (int)(s->ac_mv / 600.0f * 30.0f);
    if (n > 30) n = 30;
    for (int i = 0; i < 30; i++) bar[i] = i < n ? '#' : (i == 12 || i == 15 ? '|' : '.');
    bar[30] = 0;
    const char *hint = s->clips ? "CLIPPING - turn VR1 down"
                     : s->ac_mv > 450 ? "loud"
                     : s->ac_mv >= 250 ? "speech target OK"
                     : "";
    printf("MIC dc=%4.0fmV ac=%5.1fmV pp=%5.0fmV clips=%-3lu floor=%4.1fmV %s [%s] %s\n",
           s->dc_mv, s->ac_mv, s->pp_mv, (unsigned long)s->clips, s->floor_mv,
           s->present ? "box:yes" : "box:NO?", bar, hint);
}

static void mic_task(void *arg)
{
    static uint8_t buf[READ_BYTES];
    double sum = 0, sum2 = 0;
    int mn = 4095, mx = 0;
    uint32_t n = 0, clips = 0;
    float hp_x1 = 0, hp_y1 = 0;
    float floors[FLOOR_WIN];
    int fi = 0, fcount = 0;
    int16_t pcm[READ_BYTES / SOC_ADC_DIGI_RESULT_BYTES];

    for (;;) {
        uint32_t got = 0;
        if (adc_continuous_read(s_adc, buf, READ_BYTES, &got, 100) != ESP_OK) continue;
        size_t k = 0;
        for (uint32_t i = 0; i + SOC_ADC_DIGI_RESULT_BYTES <= got; i += SOC_ADC_DIGI_RESULT_BYTES) {
            const adc_digi_output_data_t *d = (const adc_digi_output_data_t *)&buf[i];
            if (d->type2.unit != 0 || d->type2.channel != MIC_ADC_CHANNEL) continue;
            const int raw = d->type2.data;
            sum += raw;
            sum2 += (double)raw * raw;
            if (raw < mn) mn = raw;
            if (raw > mx) mx = raw;
            if (raw <= 8 || raw >= 4087) clips++;
            n++;
            // DC blocker (about 13 Hz), then 12-bit -> 16-bit scale
            const float x = (float)raw;
            const float y = x - hp_x1 + 0.995f * hp_y1;
            hp_x1 = x;
            hp_y1 = y;
            float s = y * 16.0f;
            pcm[k++] = (int16_t)(s > 32767.f ? 32767.f : (s < -32768.f ? -32768.f : s));
        }
        if (k && s_loop_on) xStreamBufferSend(s_loop_buf, pcm, k * sizeof(int16_t), 0);
        int16_t *rec = s_rec;
        if (k && rec) {
            size_t room = s_rec_len - s_rec_pos;
            size_t c = k < room ? k : room;
            memcpy(rec + s_rec_pos, pcm, c * sizeof(int16_t));
            s_rec_pos += c;
        }

        if (n >= STAT_N) {
            const double mean = sum / n;
            double var = sum2 / n - mean * mean;
            if (var < 0) var = 0;
            const double rms = sqrt(var);
            mic_stats_t st;
            st.dc_mv = raw_mv((float)mean);
            st.ac_mv = raw_mv((float)(mean + rms)) - st.dc_mv;
            st.pp_mv = raw_mv((float)mx) - raw_mv((float)mn);
            st.clips = clips;
            floors[fi] = st.ac_mv;
            fi = (fi + 1) % FLOOR_WIN;
            if (fcount < FLOOR_WIN) fcount++;
            float fl = 1e9f;
            for (int j = 0; j < fcount; j++) fl = fminf(fl, floors[j]);
            st.floor_mv = fl;
            // Not connected = only ADC noise left at the bias point. Needs a full window first.
            st.present = fcount < FLOOR_WIN || fl >= s_absent_mv;
            taskENTER_CRITICAL(&s_lock);
            s_stats = st;
            taskEXIT_CRITICAL(&s_lock);
            if (s_meter_on) print_meter(&st);
            sum = sum2 = 0;
            mn = 4095;
            mx = 0;
            n = clips = 0;
        }
    }
}

void mic_init(void)
{
    s_loop_buf = xStreamBufferCreate(AUDIO_RATE / 4 * sizeof(int16_t), 1);   // 250 ms

    adc_continuous_handle_cfg_t hc = {
        .max_store_buf_size = 4096,
        .conv_frame_size = READ_BYTES,
    };
    ESP_ERROR_CHECK(adc_continuous_new_handle(&hc, &s_adc));
    adc_digi_pattern_config_t pat = {
        .atten = ADC_ATTEN_DB_12,       // 0 .. ~2.5 V calibrated; bias sits at ~1.2 V
        .channel = MIC_ADC_CHANNEL,
        .unit = ADC_UNIT_1,
        .bit_width = SOC_ADC_DIGI_MAX_BITWIDTH,
    };
    adc_continuous_config_t cfg = {
        .pattern_num = 1,
        .adc_pattern = &pat,
        .sample_freq_hz = AUDIO_RATE,
        .conv_mode = ADC_CONV_SINGLE_UNIT_1,
        .format = ADC_DIGI_OUTPUT_FORMAT_TYPE2,
    };
    ESP_ERROR_CHECK(adc_continuous_config(s_adc, &cfg));

    adc_cali_curve_fitting_config_t cc = {
        .unit_id = ADC_UNIT_1,
        .chan = MIC_ADC_CHANNEL,
        .atten = ADC_ATTEN_DB_12,
        .bitwidth = ADC_BITWIDTH_12,
    };
    s_cali_ok = adc_cali_create_scheme_curve_fitting(&cc, &s_cali) == ESP_OK;
    if (!s_cali_ok) printf("WARN: no ADC calibration in eFuse, mV values are approximate\n");

    ESP_ERROR_CHECK(adc_continuous_start(s_adc));
    xTaskCreate(mic_task, "mic", 4096, NULL, 7, NULL);
}

void mic_meter(bool on) { s_meter_on = on; }
bool mic_meter_on(void) { return s_meter_on; }
void mic_set_absent_mv(float mv) { s_absent_mv = mv; }

void mic_loop(bool on)
{
    s_loop_on = on;
    if (!on) xStreamBufferReset(s_loop_buf);
}

size_t mic_loop_read(int16_t *dst, size_t n, TickType_t wait)
{
    return xStreamBufferReceive(s_loop_buf, dst, n * sizeof(int16_t), wait) / sizeof(int16_t);
}

mic_stats_t mic_stats(void)
{
    mic_stats_t s;
    taskENTER_CRITICAL(&s_lock);
    s = s_stats;
    taskEXIT_CRITICAL(&s_lock);
    return s;
}

// Capture `seconds` (1..3) of DC-blocked PCM, then print:
//   WAV <rate> <samples>
//   B64 <base64 chunk>   (many lines)
//   B64END
bool mic_record_dump(int seconds)
{
    if (seconds < 1) seconds = 1;
    if (seconds > 3) seconds = 3;
    const size_t len = (size_t)seconds * AUDIO_RATE;
    int16_t *b = malloc(len * sizeof(int16_t));
    if (!b) {
        printf("ERR: not enough RAM for %d s\n", seconds);
        return false;
    }
    s_rec_len = len;
    s_rec_pos = 0;
    s_rec = b;
    while (s_rec_pos < len) vTaskDelay(pdMS_TO_TICKS(20));
    s_rec = NULL;
    vTaskDelay(pdMS_TO_TICKS(10));

    printf("WAV %d %u\n", AUDIO_RATE, (unsigned)len);
    const uint8_t *p = (const uint8_t *)b;
    const size_t total = len * sizeof(int16_t);
    unsigned char out[1100];
    for (size_t off = 0; off < total; off += 768) {
        size_t chunk = total - off < 768 ? total - off : 768;
        size_t olen = 0;
        mbedtls_base64_encode(out, sizeof out - 1, &olen, p + off, chunk);
        out[olen] = 0;
        printf("B64 %s\n", out);
    }
    printf("B64END\n");
    free(b);
    return true;
}
