// MAX98357A output: I2S standard (Philips) 16 kHz, 16-bit stereo; the same
// mono sample goes to both slots because SD driven HIGH selects the left one.
#include <math.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/i2s_std.h"
#include "driver/gpio.h"
#include "board.h"
#include "app.h"

#define BLOCK 256   // samples per write = 16 ms

static i2s_chan_handle_t s_tx;
static volatile aud_mode_t s_mode = AUD_OFF;
static volatile float s_hz = 1000.0f;
static volatile int s_vol = 30;

static void amp_enable(bool on) { gpio_set_level(PIN_AMP_SD, on ? 1 : 0); }

static int16_t sat16(int32_t v) { return v > 32767 ? 32767 : (v < -32768 ? -32768 : (int16_t)v); }

static void audio_task(void *arg)
{
    static int16_t mono[BLOCK];
    static int16_t stereo[BLOCK * 2];
    float phase = 0;
    aud_mode_t last = AUD_OFF;
    int settle = 0;

    for (;;) {
        aud_mode_t m = s_mode;
        if (m != last) {
            if (m == AUD_OFF) {
                amp_enable(false);          // amp off first, then the clocks keep sending zeros
            } else if (last == AUD_OFF) {
                settle = 4;                 // ~64 ms of zeros with clocks running, then amp on (no pop)
            }
            last = m;
        }

        if (m == AUD_TONE) {
            const float step = 2.0f * (float)M_PI * s_hz / AUDIO_RATE;
            const float amp = 32767.0f * s_vol / 100.0f;
            for (int i = 0; i < BLOCK; i++) {
                mono[i] = (int16_t)(amp * sinf(phase));
                phase += step;
                if (phase > 2.0f * (float)M_PI) phase -= 2.0f * (float)M_PI;
            }
        } else if (m == AUD_LOOP) {
            size_t got = mic_loop_read(mono, BLOCK, pdMS_TO_TICKS(40));
            for (size_t i = got; i < BLOCK; i++) mono[i] = 0;
            const int v = s_vol;
            for (int i = 0; i < BLOCK; i++) mono[i] = sat16((int32_t)mono[i] * v / 100);
        } else {
            memset(mono, 0, sizeof mono);
        }

        if (settle > 0) {
            memset(mono, 0, sizeof mono);
            if (--settle == 0) amp_enable(true);
        }

        for (int i = 0; i < BLOCK; i++) {
            stereo[2 * i] = mono[i];
            stereo[2 * i + 1] = mono[i];
        }
        size_t written;
        i2s_channel_write(s_tx, stereo, sizeof stereo, &written, portMAX_DELAY);
    }
}

void audio_init(void)
{
    // SD low before anything else: the amp stays off while I2S starts.
    gpio_set_level(PIN_AMP_SD, 0);
    gpio_config_t io = {.pin_bit_mask = 1ULL << PIN_AMP_SD, .mode = GPIO_MODE_OUTPUT};
    gpio_config(&io);
    gpio_set_level(PIN_AMP_SD, 0);

    i2s_chan_config_t cc = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    cc.auto_clear = true;
    ESP_ERROR_CHECK(i2s_new_channel(&cc, &s_tx, NULL));
    i2s_std_config_t sc = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(AUDIO_RATE),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED,
            .bclk = PIN_I2S_BCLK,
            .ws = PIN_I2S_LRC,
            .dout = PIN_I2S_DOUT,
            .din = I2S_GPIO_UNUSED,
            .invert_flags = {.mclk_inv = false, .bclk_inv = false, .ws_inv = false},
        },
    };
    ESP_ERROR_CHECK(i2s_channel_init_std_mode(s_tx, &sc));
    ESP_ERROR_CHECK(i2s_channel_enable(s_tx));
    xTaskCreate(audio_task, "audio", 4096, NULL, 6, NULL);
}

void audio_set(aud_mode_t mode, float hz, int vol_pct)
{
    if (vol_pct < 0) vol_pct = 0;
    if (vol_pct > 100) vol_pct = 100;
    if (hz > 0) s_hz = hz;
    s_vol = vol_pct;
    s_mode = mode;
}

aud_mode_t audio_mode(void) { return s_mode; }
