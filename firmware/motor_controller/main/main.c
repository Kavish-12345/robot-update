/*
 * motor_controller: ESP32 firmware for the robot-update project.
 *
 * For now the motor and encoder are simulated, so everything can be tested
 * with just the ESP32 and ONE jumper wire from GPIO25 to GPIO32:
 *
 *   fake motor   : speed follows the commanded speed gradually (like fake_motor)
 *   fake encoder : GPIO25 outputs pulses at a rate proportional to the speed
 *   pulse counter: GPIO32 counts those pulses in hardware (PCNT)
 *                  -> "measured" speed, exactly like a real encoder would give
 *
 * In week 4 the fake parts are replaced by the real motor + encoder; the
 * counting and reporting code stays the same.
 *
 * Serial (USB, 115200 baud):
 *   commands in : "SPEED <rad/s>"   "VERSION"   "PING"
 *   reports out : one JSON line 10 times per second, e.g.
 *     {"t":1234,"fw":"1.0.0","target":1.000,"speed":0.985,"measured":0.980,"count":16}
 */

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/pulse_cnt.h"
#include "driver/uart.h"
#include "esp_app_desc.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define LED_GPIO        2        // on-board blue LED
#define ENC_OUT_GPIO    25       // fake encoder output  --jumper-->
#define ENC_IN_GPIO     32       // encoder input (counted by PCNT)

#define COUNTS_PER_REV  1000.0f  // encoder pulses per wheel revolution
#define MOTOR_TAU_S     0.2f     // motor response time (same as fake_motor)
#define MOTOR_LOOP_HZ   50
#define REPORT_HZ       10
#define MAX_SPEED       10.0f    // rad/s
#define TWO_PI          6.2831853f

static const char *s_fw_version;

// Motor state (shared between tasks)
static volatile float s_target;      // commanded speed [rad/s]
static volatile float s_speed;       // simulated motor speed [rad/s]
static volatile float s_measured;    // speed measured from encoder pulses [rad/s]
static volatile long long s_total_count;

static pcnt_unit_handle_t s_pcnt;
static esp_timer_handle_t s_pulse_timer;
static float s_pulse_hz;
static int s_pin_level;

/* ---------------------------------------------------------- fake encoder */

// Runs at twice the pulse rate: each call flips GPIO25 (one full pulse = two flips).
static void pulse_timer_cb(void *arg)
{
    s_pin_level = !s_pin_level;
    gpio_set_level(ENC_OUT_GPIO, s_pin_level);
}

static void set_pulse_rate(float hz)
{
    if (fabsf(hz - s_pulse_hz) < 0.02f * s_pulse_hz + 0.5f) {
        return;  // change too small to bother restarting the timer
    }
    esp_timer_stop(s_pulse_timer);  // ignore error if it was not running
    s_pulse_hz = hz;
    if (hz < 1.0f) {
        s_pulse_hz = 0;
        return;  // motor (almost) stopped: no pulses
    }
    uint64_t half_period_us = (uint64_t)(1e6f / (2.0f * hz));
    esp_timer_start_periodic(s_pulse_timer, half_period_us);
}

/* ------------------------------------------------------------ fake motor */

static void motor_task(void *arg)
{
    const float dt = 1.0f / MOTOR_LOOP_HZ;
    const float alpha = dt / MOTOR_TAU_S;  // 10% of the gap per tick
    while (1) {
        s_speed += alpha * (s_target - s_speed);
        set_pulse_rate(fabsf(s_speed) * COUNTS_PER_REV / TWO_PI);
        vTaskDelay(pdMS_TO_TICKS(1000 / MOTOR_LOOP_HZ));
    }
}

/* ------------------------------------------------------- report over USB */

static void report_task(void *arg)
{
    const float dt = 1.0f / REPORT_HZ;
    int tick = 0;
    while (1) {
        vTaskDelay(pdMS_TO_TICKS(1000 / REPORT_HZ));

        // Read and reset the hardware pulse counter
        int count = 0;
        pcnt_unit_get_count(s_pcnt, &count);
        pcnt_unit_clear_count(s_pcnt);
        s_total_count += count;

        // pulses per second -> revolutions per second -> rad/s
        // (a single-channel encoder has no direction, so take the sign of the motor)
        float measured = (count / dt) / COUNTS_PER_REV * TWO_PI;
        s_measured = (s_speed < 0) ? -measured : measured;

        printf("{\"t\":%lld,\"fw\":\"%s\",\"target\":%.3f,\"speed\":%.3f,"
               "\"measured\":%.3f,\"count\":%lld}\n",
               (long long)(esp_timer_get_time() / 1000), s_fw_version,
               s_target, s_speed, s_measured, s_total_count);

        // heartbeat LED: toggle every 0.5 s
        if (++tick % 5 == 0) {
            gpio_set_level(LED_GPIO, (tick / 5) % 2);
        }
    }
}

/* ---------------------------------------------------- commands over USB */

static void handle_command(char *line)
{
    if (strncmp(line, "SPEED", 5) == 0) {
        float v = atof(line + 5);
        if (v > MAX_SPEED) v = MAX_SPEED;
        if (v < -MAX_SPEED) v = -MAX_SPEED;
        s_target = v;
        printf("{\"ack\":\"SPEED\",\"target\":%.3f}\n", v);
    } else if (strcmp(line, "VERSION") == 0) {
        printf("{\"ack\":\"VERSION\",\"fw\":\"%s\"}\n", s_fw_version);
    } else if (strcmp(line, "PING") == 0) {
        printf("{\"ack\":\"PONG\"}\n");
    } else if (line[0] != '\0') {
        printf("{\"error\":\"unknown command\",\"got\":\"%s\"}\n", line);
    }
}

static void command_task(void *arg)
{
    char line[64];
    int len = 0;
    uint8_t c;
    while (1) {
        if (uart_read_bytes(UART_NUM_0, &c, 1, pdMS_TO_TICKS(50)) != 1) {
            continue;
        }
        if (c == '\r' || c == '\n') {
            line[len] = '\0';
            handle_command(line);
            len = 0;
        } else if (len < (int)sizeof(line) - 1) {
            line[len++] = (char)c;
        }
    }
}

/* ----------------------------------------------------------------- setup */

static void setup_gpio(void)
{
    gpio_reset_pin(LED_GPIO);
    gpio_set_direction(LED_GPIO, GPIO_MODE_OUTPUT);
    gpio_reset_pin(ENC_OUT_GPIO);
    gpio_set_direction(ENC_OUT_GPIO, GPIO_MODE_OUTPUT);
    gpio_set_level(ENC_OUT_GPIO, 0);
}

static void setup_pulse_counter(void)
{
    pcnt_unit_config_t unit_cfg = {.high_limit = 30000, .low_limit = -30000};
    ESP_ERROR_CHECK(pcnt_new_unit(&unit_cfg, &s_pcnt));

    // ignore spikes shorter than 1 us (electrical noise)
    pcnt_glitch_filter_config_t filter = {.max_glitch_ns = 1000};
    ESP_ERROR_CHECK(pcnt_unit_set_glitch_filter(s_pcnt, &filter));

    pcnt_chan_config_t chan_cfg = {.edge_gpio_num = ENC_IN_GPIO, .level_gpio_num = -1};
    pcnt_channel_handle_t chan;
    ESP_ERROR_CHECK(pcnt_new_channel(s_pcnt, &chan_cfg, &chan));
    // count +1 on each rising edge, ignore falling edges
    ESP_ERROR_CHECK(pcnt_channel_set_edge_action(chan, PCNT_CHANNEL_EDGE_ACTION_INCREASE,
                                                 PCNT_CHANNEL_EDGE_ACTION_HOLD));
    // with no jumper the input must read 0, not float and pick up noise
    gpio_set_pull_mode(ENC_IN_GPIO, GPIO_PULLDOWN_ONLY);

    ESP_ERROR_CHECK(pcnt_unit_enable(s_pcnt));
    ESP_ERROR_CHECK(pcnt_unit_clear_count(s_pcnt));
    ESP_ERROR_CHECK(pcnt_unit_start(s_pcnt));
}

static void setup_pulse_timer(void)
{
    esp_timer_create_args_t args = {.callback = pulse_timer_cb, .name = "enc_pulse"};
    ESP_ERROR_CHECK(esp_timer_create(&args, &s_pulse_timer));
}

void app_main(void)
{
    s_fw_version = esp_app_get_description()->version;

    // lets command_task read what you type in the serial monitor
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 1024, 0, 0, NULL, 0));

    setup_gpio();
    setup_pulse_counter();
    setup_pulse_timer();

    printf("{\"event\":\"boot\",\"fw\":\"%s\"}\n", s_fw_version);

    xTaskCreate(motor_task, "motor", 4096, NULL, 5, NULL);
    xTaskCreate(report_task, "report", 4096, NULL, 4, NULL);
    xTaskCreate(command_task, "command", 4096, NULL, 3, NULL);
}
