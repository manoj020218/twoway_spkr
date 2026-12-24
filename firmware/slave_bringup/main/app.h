#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "freertos/FreeRTOS.h"

// audio.c - MAX98357A over I2S
typedef enum { AUD_OFF, AUD_TONE, AUD_LOOP } aud_mode_t;
void audio_init(void);
void audio_set(aud_mode_t mode, float hz, int vol_pct);
aud_mode_t audio_mode(void);

// mic.c - mic box over ADC1 continuous (DMA)
typedef struct {
    float dc_mv;      // bias point, expect ~1200
    float ac_mv;      // AC RMS: set VR1 so normal speech at 30 cm reads 250-300
    float pp_mv;      // peak to peak
    uint32_t clips;   // samples at the ADC rails in the last 250 ms
    float floor_mv;   // lowest AC RMS seen in the last ~5 s (noise floor)
    bool present;     // mic box seems connected (noise-floor heuristic, tune in P1.4)
} mic_stats_t;
void mic_init(void);
void mic_meter(bool on);
bool mic_meter_on(void);
void mic_loop(bool on);
size_t mic_loop_read(int16_t *dst, size_t n, TickType_t wait);
bool mic_record_dump(int seconds);
mic_stats_t mic_stats(void);
void mic_set_absent_mv(float mv);

// ui.c - PTT (remote box), MIC-LIVE LED, status pixel, BOOT button
void ui_init(void);
bool ui_ptt(void);                 // debounced, false while stuck
bool ui_ptt_stuck(void);
void ui_mic_live_request(bool on); // LED is also on while PTT is held
void ui_pixel_override(int r, int g, int b);   // r < 0 = back to automatic

// rs485.c
void rs485_init(void);
void rs485_cmd(int argc, char **argv);
void rs485_print_stats(void);
