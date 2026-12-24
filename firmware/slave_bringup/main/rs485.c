// RS485 link test: UART1 250000 8N1, ESP-IDF RS485 half-duplex mode, the
// UART driver raises DE (GPIO1, "RTS") only while it is sending.
//
// Modes (console "485 ..."):
//   echo        send back every byte received      -> PC: tools/rs485_test.py echo
//   send [n]    send n test frames, one per 20 ms   -> PC: tools/rs485_test.py listen
//   stop        back to idle (receive and count only)
// Test frame: A5 5A | seq(2, big endian) | len(1)=32 | payload(32) | CRC16-CCITT(2, big endian)
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/uart.h"
#include "board.h"
#include "app.h"

#define UARTN       RS485_UART_NUM
#define PAYLOAD     32
#define FRAME_LEN   (2 + 2 + 1 + PAYLOAD + 2)

typedef enum { M_IDLE, M_ECHO, M_SEND } mode_t485;
static volatile mode_t485 s_mode = M_IDLE;
static volatile uint32_t s_send_left;
static volatile uint32_t s_rx_bytes, s_tx_bytes, s_frames_sent;

static uint16_t crc16(const uint8_t *d, size_t n)
{
    uint16_t c = 0xFFFF;
    while (n--) {
        c ^= (uint16_t)(*d++) << 8;
        for (int i = 0; i < 8; i++) c = (c & 0x8000) ? (c << 1) ^ 0x1021 : c << 1;
    }
    return c;
}

static void build_frame(uint8_t *f, uint16_t seq)
{
    f[0] = 0xA5;
    f[1] = 0x5A;
    f[2] = seq >> 8;
    f[3] = seq & 0xFF;
    f[4] = PAYLOAD;
    for (int i = 0; i < PAYLOAD; i++) f[5 + i] = (uint8_t)(seq * 7 + i * 13);
    const uint16_t c = crc16(f, 5 + PAYLOAD);
    f[5 + PAYLOAD] = c >> 8;
    f[6 + PAYLOAD] = c & 0xFF;
}

static void rs485_task(void *arg)
{
    static uint8_t buf[256];
    uint8_t frame[FRAME_LEN];
    uint16_t seq = 0;
    TickType_t next = xTaskGetTickCount();

    for (;;) {
        const int n = uart_read_bytes(UARTN, buf, sizeof buf, pdMS_TO_TICKS(5));
        if (n > 0) {
            s_rx_bytes += n;
            if (s_mode == M_ECHO) {
                uart_write_bytes(UARTN, buf, n);
                s_tx_bytes += n;
            }
        }
        if (s_mode == M_SEND && xTaskGetTickCount() >= next) {
            next = xTaskGetTickCount() + pdMS_TO_TICKS(20);
            build_frame(frame, seq++);
            uart_write_bytes(UARTN, frame, sizeof frame);
            uart_wait_tx_done(UARTN, pdMS_TO_TICKS(20));
            s_tx_bytes += sizeof frame;
            s_frames_sent++;
            if (s_send_left && --s_send_left == 0) {
                s_mode = M_IDLE;
                printf("485: sent %lu frames, done\n", (unsigned long)s_frames_sent);
            }
        }
    }
}

void rs485_init(void)
{
    // GPIO1 (DE) has a 10k pull-down on the board, so the transceiver is in
    // receive mode from power-on until the driver takes the pin.
    uart_config_t cfg = {
        .baud_rate = RS485_BAUD,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .rx_flow_ctrl_thresh = 122,
        .source_clk = UART_SCLK_DEFAULT,
    };
    ESP_ERROR_CHECK(uart_driver_install(UARTN, 1024, 1024, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(UARTN, &cfg));
    ESP_ERROR_CHECK(uart_set_mode(UARTN, UART_MODE_RS485_HALF_DUPLEX));   // mode first: DE never glitches high
    ESP_ERROR_CHECK(uart_set_pin(UARTN, PIN_RS485_TX, PIN_RS485_RX, PIN_RS485_DE, UART_PIN_NO_CHANGE));
    ESP_ERROR_CHECK(uart_set_rx_timeout(UARTN, 3));
    xTaskCreate(rs485_task, "rs485", 3072, NULL, 8, NULL);
}

void rs485_print_stats(void)
{
    printf("485: %d baud, mode=%s, rx=%lu B, tx=%lu B, frames sent=%lu\n", RS485_BAUD,
           s_mode == M_ECHO ? "echo" : s_mode == M_SEND ? "send" : "idle",
           (unsigned long)s_rx_bytes, (unsigned long)s_tx_bytes, (unsigned long)s_frames_sent);
}

void rs485_cmd(int argc, char **argv)
{
    if (argc < 2 || !strcmp(argv[1], "stat")) {
        rs485_print_stats();
    } else if (!strcmp(argv[1], "echo")) {
        s_mode = M_ECHO;
        printf("485: echo mode - run: python tools/rs485_test.py echo --port <dongle COM>\n");
    } else if (!strcmp(argv[1], "send")) {
        s_send_left = argc > 2 ? strtoul(argv[2], NULL, 10) : 0;
        s_frames_sent = 0;
        s_mode = M_SEND;
        printf("485: sending %s frames every 20 ms - run: python tools/rs485_test.py listen --port <dongle COM>\n",
               s_send_left ? argv[2] : "endless");
    } else if (!strcmp(argv[1], "stop")) {
        s_mode = M_IDLE;
        rs485_print_stats();
    } else if (!strcmp(argv[1], "clear")) {
        s_rx_bytes = s_tx_bytes = s_frames_sent = 0;
    } else {
        printf("485 echo | send [n] | stop | stat | clear\n");
    }
}
