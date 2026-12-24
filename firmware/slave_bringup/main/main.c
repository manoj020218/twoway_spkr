// Smart Two Way Speaker - slave unit P1 bring-up firmware.
// Tests every block of the zero PCB from the USB console (type "help").
// This is NOT the product firmware: no BLE, no protocol. P2 builds on these drivers.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/usb_serial_jtag.h"
#include "driver/usb_serial_jtag_vfs.h"
#include "esp_chip_info.h"
#include "esp_system.h"
#include "board.h"
#include "app.h"

static void help(void)
{
    printf("\n--- Smart Two Way Speaker slave: bring-up console ---\n"
           " status               everything at a glance\n"
           " tone [hz] [vol%%]     sine to speaker (default 1000 Hz, 30%%)\n"
           " stop                 silence, amp OFF (SD low)\n"
           " mic                  toggle live mic level meter (set VR1: speech at 30 cm -> ac 250-300 mV)\n"
           " loop [vol%%]          mic box -> speaker (default 15%%). Keep the mic box away from the speaker!\n"
           " rec [s]              record 1-3 s, dump for tools/capture_wav.py\n"
           " absent <mV>          mic-box-missing threshold for the noise floor (default 1.0)\n"
           " led on|off           MIC-LIVE LED request (it is also on while PTT is held)\n"
           " pix r g b | pix auto status pixel override (0-60) / automatic\n"
           " 485 echo|send [n]|stop|stat|clear   RS485 link test at %d baud\n"
           " reboot\n"
           "PTT and BOOT button events print by themselves.\n\n", RS485_BAUD);
}

static void status(void)
{
    const mic_stats_t m = mic_stats();
    const aud_mode_t a = audio_mode();
    printf("audio: %s | PTT: %s%s | mic: dc=%.0f mV ac=%.1f mV floor=%.1f mV box=%s\n",
           a == AUD_TONE ? "tone" : a == AUD_LOOP ? "loop" : "off",
           ui_ptt() ? "PRESSED" : "released", ui_ptt_stuck() ? " (STUCK)" : "",
           m.dc_mv, m.ac_mv, m.floor_mv, m.present ? "yes" : "NOT DETECTED?");
    if (m.dc_mv < 1000 || m.dc_mv > 1400)
        printf("  WARN: mic bias should be ~1.2 V (check R2/R3/R4, C52, GPIO0 wiring)\n");
    rs485_print_stats();
    printf("free heap: %lu B\n", (unsigned long)esp_get_free_heap_size());
}

static void run(char *line)
{
    char *argv[6];
    int argc = 0;
    for (char *t = strtok(line, " \t"); t && argc < 6; t = strtok(NULL, " \t")) argv[argc++] = t;
    if (!argc) return;
    const char *c = argv[0];

    if (!strcmp(c, "help") || !strcmp(c, "?")) {
        help();
    } else if (!strcmp(c, "status")) {
        status();
    } else if (!strcmp(c, "tone")) {
        const float hz = argc > 1 ? atof(argv[1]) : 1000;
        const int vol = argc > 2 ? atoi(argv[2]) : 30;
        mic_loop(false);
        audio_set(AUD_TONE, hz, vol);
        printf("tone %.0f Hz at %d%%\n", hz, vol);
    } else if (!strcmp(c, "stop")) {
        audio_set(AUD_OFF, 0, 0);
        mic_loop(false);
        ui_mic_live_request(false);
        printf("audio off, amp SD low\n");
    } else if (!strcmp(c, "mic")) {
        mic_meter(!mic_meter_on());
        printf("mic meter %s\n", mic_meter_on() ? "ON (type mic again to stop)" : "off");
    } else if (!strcmp(c, "loop")) {
        const int vol = argc > 1 ? atoi(argv[1]) : 15;
        mic_loop(true);
        ui_mic_live_request(true);
        audio_set(AUD_LOOP, 0, vol);
        printf("loopback at %d%% - howling means mic and speaker are too close; 'stop' to end\n", vol);
    } else if (!strcmp(c, "rec")) {
        ui_mic_live_request(true);
        printf("recording...\n");
        mic_record_dump(argc > 1 ? atoi(argv[1]) : 3);
        ui_mic_live_request(audio_mode() == AUD_LOOP);
    } else if (!strcmp(c, "absent") && argc > 1) {
        mic_set_absent_mv(atof(argv[1]));
        printf("mic box missing when the noise floor stays below %.2f mV for 5 s\n", atof(argv[1]));
    } else if (!strcmp(c, "led") && argc > 1) {
        ui_mic_live_request(!strcmp(argv[1], "on"));
    } else if (!strcmp(c, "pix")) {
        if (argc >= 4) ui_pixel_override(atoi(argv[1]) % 61, atoi(argv[2]) % 61, atoi(argv[3]) % 61);
        else ui_pixel_override(-1, 0, 0);
    } else if (!strcmp(c, "485")) {
        rs485_cmd(argc, argv);
    } else if (!strcmp(c, "reboot")) {
        esp_restart();
    } else {
        printf("unknown command '%s' - type help\n", c);
    }
}

void app_main(void)
{
    // Order matters: outputs that must stay quiet at boot go first.
    ui_init();       // MIC-LIVE LED off, pixel blue
    audio_init();    // amp SD low, then I2S clocks
    rs485_init();    // receive mode
    mic_init();

    usb_serial_jtag_driver_config_t uc = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&uc));
    usb_serial_jtag_vfs_use_driver();
    setvbuf(stdout, NULL, _IONBF, 0);

    esp_chip_info_t ci;
    esp_chip_info(&ci);
    printf("\nSmart Two Way Speaker slave bring-up | ESP32-C3 rev %d.%d | %d Hz audio | RS485 %d baud\n",
           ci.revision / 100, ci.revision % 100, AUDIO_RATE, RS485_BAUD);
    help();

    char line[96];
    size_t len = 0;
    printf("> ");
    for (;;) {
        uint8_t ch;
        if (usb_serial_jtag_read_bytes(&ch, 1, portMAX_DELAY) != 1) continue;
        if (ch == '\r' || ch == '\n') {
            if (!len) continue;
            printf("\n");
            line[len] = 0;
            run(line);
            len = 0;
            printf("> ");
        } else if ((ch == 8 || ch == 127) && len) {
            len--;
            printf("\b \b");
        } else if (ch >= 32 && len < sizeof line - 1) {
            line[len++] = (char)ch;
            printf("%c", ch);
        }
    }
}
