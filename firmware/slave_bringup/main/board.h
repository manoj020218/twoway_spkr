// Smart Two Way Speaker - slave unit v1 pin map (PROJECT_MASTER.md section 3).
// Do not change a pin here without changing the zero-PCB layout script too.
#pragma once

#define PIN_MIC_ADC        0    // ADC1_CH0, mic box AUDIO via J5 pin 3 (bias ~1.2 V)
#define MIC_ADC_CHANNEL    0    // ADC_CHANNEL_0
#define PIN_RS485_DE       1    // DE + /RE tied, HIGH = transmit (10k pull-down on board)
#define PIN_LED_MIC_LIVE   2    // red LED, active LOW (strap pin, 10k pull-up on board)
#define PIN_PTT            3    // PTT in the remote mic box via J5 pin 4, active LOW
#define PIN_STATUS_PIXEL   4    // WS2812 data
#define PIN_I2S_BCLK       5
#define PIN_I2S_LRC        6
#define PIN_I2S_DOUT       7
#define PIN_BOOT_CFG       9    // onboard BOOT button (strap), active LOW
#define PIN_AMP_SD         10   // MAX98357A SD: HIGH = on (left ch), LOW = shutdown
#define PIN_RS485_RX       20
#define PIN_RS485_TX       21

#define AUDIO_RATE         16000
#define RS485_BAUD         250000
#define RS485_UART_NUM     1

// Remote PTT box: a press held longer than this is treated as a stuck
// button or a shorted cable and ignored until it is released.
#define PTT_STUCK_MS       60000
