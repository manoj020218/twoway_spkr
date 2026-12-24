// PTT (in the remote MIC + PTT box, cable to J5 pin 4), MIC-LIVE LED,
// WS2812 status pixel and the onboard BOOT button.
//
// Remote PTT handling:
//  - board side has 10k pull-up, 1k series, 100 nF: firmware adds a 30 ms debounce
//  - unplugged cable reads "released" (pull-up), so it can never key the mic by itself
//  - a press longer than PTT_STUCK_MS = stuck button or shorted cable: reported once,
//    ignored until it is released
#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/rmt_tx.h"
#include "board.h"
#include "app.h"

#define TICK_MS 10

static rmt_channel_handle_t s_rmt;
static rmt_encoder_handle_t s_enc;
static volatile bool s_ptt, s_stuck, s_live_req;
static volatile int s_ov_r = -1, s_ov_g, s_ov_b;

static void pixel(uint8_t r, uint8_t g, uint8_t b)
{
    const uint8_t grb[3] = {g, r, b};
    rmt_transmit_config_t t = {.loop_count = 0};
    rmt_transmit(s_rmt, s_enc, grb, sizeof grb, &t);
    rmt_tx_wait_all_done(s_rmt, 20);
}

static void led_live(bool on) { gpio_set_level(PIN_LED_MIC_LIVE, on ? 0 : 1); }

static void ui_task(void *arg)
{
    int stable = 0, raw_last = 1, boot_last = 1;
    uint32_t held_ms = 0;
    uint32_t last_rgb = 0xFFFFFFFF;
    uint32_t t = 0;

    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(TICK_MS));
        t += TICK_MS;

        // PTT debounce: 3 equal reads in a row
        const int raw = gpio_get_level(PIN_PTT);
        stable = raw == raw_last ? stable + 1 : 0;
        raw_last = raw;
        if (stable == 3) {
            const bool pressed = raw == 0;
            if (pressed != s_ptt && !(pressed && s_stuck)) {
                s_ptt = pressed;
                held_ms = 0;
                printf("PTT: %s\n", pressed ? "PRESSED" : "released");
            }
            if (!pressed && s_stuck) {
                s_stuck = false;
                printf("PTT: stuck condition cleared\n");
            }
        }
        if (s_ptt) {
            held_ms += TICK_MS;
            if (held_ms >= PTT_STUCK_MS) {
                s_ptt = false;
                s_stuck = true;
                printf("PTT: STUCK (held > %d s) - check the mic box button and cable. Ignored until released.\n",
                       PTT_STUCK_MS / 1000);
            }
        }

        const int boot = gpio_get_level(PIN_BOOT_CFG);
        if (boot != boot_last) {
            boot_last = boot;
            if (!boot) printf("BOOT button pressed (will be CONFIG / BLE pairing in P2)\n");
        }

        led_live(s_ptt || s_live_req);

        // status pixel: kept dim (WS2812 runs from 5 V via 1N4148)
        uint8_t r, g, b;
        if (s_ov_r >= 0) {
            r = s_ov_r; g = s_ov_g; b = s_ov_b;
        } else if (s_stuck) {
            const bool on = (t / 250) & 1;          // blinking amber
            r = on ? 40 : 0; g = on ? 18 : 0; b = 0;
        } else if (s_ptt || s_live_req) {
            r = 40; g = 0; b = 0;                   // red: mic live
        } else if (!mic_stats().present) {
            r = 0; g = 0; b = ((t / 500) & 1) ? 30 : 4;   // slow blue blink: mic box missing?
        } else {
            r = 0; g = 12; b = 0;                   // dim green: idle, all OK
        }
        const uint32_t rgb = (uint32_t)r << 16 | g << 8 | b;
        if (rgb != last_rgb) {
            pixel(r, g, b);
            last_rgb = rgb;
        }
    }
}

void ui_init(void)
{
    // MIC-LIVE LED is active LOW and GPIO2 is a strap pin: drive it HIGH (off) first.
    gpio_set_level(PIN_LED_MIC_LIVE, 1);
    gpio_config_t out = {.pin_bit_mask = 1ULL << PIN_LED_MIC_LIVE, .mode = GPIO_MODE_OUTPUT};
    gpio_config(&out);
    gpio_set_level(PIN_LED_MIC_LIVE, 1);

    gpio_config_t in = {
        .pin_bit_mask = (1ULL << PIN_PTT) | (1ULL << PIN_BOOT_CFG),
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
    };
    gpio_config(&in);

    rmt_tx_channel_config_t cc = {
        .gpio_num = PIN_STATUS_PIXEL,
        .clk_src = RMT_CLK_SRC_DEFAULT,
        .resolution_hz = 10 * 1000 * 1000,   // 0.1 us per tick
        .mem_block_symbols = 48,
        .trans_queue_depth = 2,
    };
    ESP_ERROR_CHECK(rmt_new_tx_channel(&cc, &s_rmt));
    rmt_bytes_encoder_config_t ec = {
        .bit0 = {.level0 = 1, .duration0 = 3, .level1 = 0, .duration1 = 9},   // 0.3 us high, 0.9 us low
        .bit1 = {.level0 = 1, .duration0 = 9, .level1 = 0, .duration1 = 3},   // 0.9 us high, 0.3 us low
        .flags.msb_first = 1,
    };
    ESP_ERROR_CHECK(rmt_new_bytes_encoder(&ec, &s_enc));
    ESP_ERROR_CHECK(rmt_enable(s_rmt));
    pixel(0, 0, 30);   // blue = booting

    xTaskCreate(ui_task, "ui", 3072, NULL, 5, NULL);
}

bool ui_ptt(void) { return s_ptt; }
bool ui_ptt_stuck(void) { return s_stuck; }
void ui_mic_live_request(bool on) { s_live_req = on; }

void ui_pixel_override(int r, int g, int b)
{
    s_ov_g = g;
    s_ov_b = b;
    s_ov_r = r;
}
