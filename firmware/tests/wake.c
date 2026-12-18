// Host HAL for tools/test_wake.py. Count requested delays, never CPU or radio time.
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

#define PROJECT_CHAMELEON_ULTRA 1
#define NRF_POWER_RESETREAS_OFF_MASK 1
#define NRF_POWER_RESETREAS_NFC_MASK 2
#define NRF_POWER_RESETREAS_LPCOMP_MASK 4
#define NRF_POWER_RESETREAS_VBUS_MASK 8
#define NRF_POWER_RESETREAS_SREQ_MASK 16
#define RESET_ON_LF_FIELD_EXISTS_Msk 1
#define GPREGRET_CLEAR_VALUE_DEFAULT 0xffffffffU
#define NRFX_POWER_USB_STATE_DISCONNECTED 0
#define NRF_LOG_INFO(...) ((void)0)
#define TAG_FIELD_LED_ON() ((void)0)
#define TAG_FIELD_LED_OFF() ((void)0)
#define RGB_LIST_NUM 8
#define RGB_RED 0
#define LED_1 0
#define NRF_DRV_PWM_PIN_NOT_USED 255
#define nrfx_pwm_uninit(...) ((void)0)
#define nrf_drv_pwm_init(...) ((void)0)
#define nrf_drv_pwm_simple_playback(...) ((void)0)
#define get_pwmduty(n) ((uint16_t)(n))
#define APP_ERROR_CHECK(x) do { if (x) abort(); } while (0)
#define app_timer_create(...) 0
#define app_timer_stop(...) (timeout = 0, 0)
#define APP_TIMER_TICKS(x) (x)
#define app_timer_start(t, ticks, arg) (timeout = (ticks), 0)
#define nrfx_power_usbstatus_get() 0
#define sd_power_reset_reason_get(p) (*(p) = reason)
#define sd_power_gpregret_get(n, p) (*(p) = retained)
#define sd_power_reset_reason_clr(x) ((void)0)
#define sd_power_gpregret_clr(...) ((void)0)
#define settings_get_animation_config() animation
#define settings_get_sleep_timeout() 8000
#define tag_emulation_get_slot() slot_id
#define get_color_by_slot(x) 0
#define set_slot_light_color(x) (color_seen = (x))
#define advertising_start(x) (broadcasting = true)
#define tag_emulation_factory_init() (factory = true)
#define nrf_gpio_cfg_output(x) ((void)0)
#define pcd_14a_reader_antenna_off() ((void)0)
#define pcd_14a_reader_uninit() ((void)0)
#define lf_125khz_radio_uninit() ((void)0)
#define pcd_14a_reader_init() ((void)0)
#define pcd_14a_reader_reset() ((void)0)
#define lf_125khz_radio_init() ((void)0)
#define tag_emulation_sense_end() ((void)0)
#define rgb_marquee_stop() ((void)0)
#define memset(addr, v, n) ((void)(addr))  // no retained SRAM on host

typedef int ret_code_t;
typedef enum {DEVICE_MODE_NONE, DEVICE_MODE_READER, DEVICE_MODE_TAG} device_mode_t;
enum {SettingsAnimationModeFull, SettingsAnimationModeMinimal, SettingsAnimationModeNone,
      SettingsAnimationModeSymmetric};
enum {LF_ANT_DRIVER = 8, READER_POWER, HF_ANT_SEL};
struct { uint32_t output_pins[4]; } pwm_config;
struct { uint16_t channel_0, channel_1, channel_2, channel_3; } pwm_sequ_val;
uint32_t leds[] = {0,1,2,3,4,5,6,7}, reverse[] = {7,6,5,4,3,2,1,0};
uint32_t *hw_get_led_array(void) { return leds; }
uint32_t *hw_get_led_reversal_array(void) { return reverse; }
bool pins[11];
void nrf_gpio_pin_set(uint32_t pin) { pins[pin] = true; }
void nrf_gpio_pin_clear(uint32_t pin) { pins[pin] = false; }
bool nrf_gpio_pin_out_read(uint32_t pin) { return pins[pin]; }

uint32_t reason, retained, m_reset_source, m_gpregret_val, timeout;
unsigned delay_ms, first_sense, sense_count, saves;
uint8_t animation, slot_id, color_seen;
bool broadcasting, factory, powering_down, inject_field, immediate_loss, press_button;
bool g_is_low_battery_shutdown, g_is_tag_emulating, g_is_ble_connected;
volatile bool m_is_field_on, m_system_off_processing;
void sleep_timer_stop(void);
void sleep_timer_start(uint32_t);
void tag_emulation_save(void) {
    ++saves;
    if (press_button) m_system_off_processing = false;
    if (inject_field) {
        sleep_timer_stop();
        g_is_tag_emulating = true;
        if (immediate_loss) {
            g_is_tag_emulating = false;
            sleep_timer_start(3000);
        }
    }
}
void bsp_delay_ms(uint16_t ms) { delay_ms += ms; }
void tag_emulation_sense_run(void) {
    if (!sense_count++) first_sense = delay_ms;
    if (pins[READER_POWER] || pins[LF_ANT_DRIVER] || !pins[HF_ANT_SEL]) abort();
}

#include "paths.h"

static void reset(unsigned cause, unsigned lf, unsigned effect, unsigned slot) {
    for (int i = 0; i < 11; ++i) pins[i] = false;
    rfid_state = DEVICE_MODE_NONE;
    broadcasting = factory = powering_down = inject_field = false;
    immediate_loss = press_button = false;
    g_is_tag_emulating = m_is_field_on = m_system_off_processing = false;
    g_is_low_battery_shutdown = false;
    delay_ms = first_sense = sense_count = saves = timeout = 0;
    reason = cause; retained = lf; animation = effect; slot_id = slot;
    color_seen = 255;
    sleep_timer_stop();
}
static unsigned failures;
#define CHECK(c) do { if (!(c)) { if (++failures <= 6) \
    fprintf(stderr, "line %d: %s (cause=%u slot=%d effect=%d delay=%u)\n", \
        __LINE__, #c, reason, slot_id, animation, first_sense); } } while (0)
static void idle(void) {}
#ifndef BASELINE
static void cancel_then_expire(void) {
    sleep_timer_start(1);
    timer_sleep_event_handle(NULL);
}
#endif

int main(void) {
    const unsigned sources[] = {NRF_POWER_RESETREAS_NFC_MASK, NRF_POWER_RESETREAS_LPCOMP_MASK,
                                NRF_POWER_RESETREAS_SREQ_MASK,
                                NRF_POWER_RESETREAS_OFF_MASK | NRF_POWER_RESETREAS_NFC_MASK};
    for (unsigned mode = 0; mode < 4; ++mode) {
        printf("mode %u, requested ms before sensing, HF slots 1-8:", mode);
        for (unsigned slot = 0; slot < 8; ++slot) {
            for (int i = 0; i < 4; ++i) {
                reset(sources[i], i == 2, mode, slot);
                boot();
                if (!i) printf(" %u", first_sense);
                CHECK(sense_count == 1 && rfid_state == DEVICE_MODE_TAG);
#ifndef BASELINE
                CHECK(first_sense == 0 && delay_ms == 0);
                CHECK(color_seen == ((i == 1 || i == 2) ? 2 : 1));
                CHECK(pins[slot] && !factory && broadcasting == (i == 3));
                CHECK(timeout == (i == 3 ? 8000 : 4000));
#endif
            }
        }
        puts("");
    }
    reset(1, 0, 0, 0); boot();
    CHECK(broadcasting && timeout == 8000 && first_sense == 1460);
    reset(8, 0, 0, 0); boot();
    CHECK(broadcasting && !timeout && first_sense == 60);
    reset(0, 0, 0, 0); boot();
    CHECK(factory && timeout == 1000 && first_sense == 1500);
    reset(2, 0, 2, 0); pins[READER_POWER] = true; boot();
    CHECK(first_sense == 60);
    reset(4, 0, 2, 0); pins[LF_ANT_DRIVER] = true; boot();
    CHECK(first_sense == 60);
    reset(2, 0, 2, 0); m_is_field_on = true; boot();
    CHECK(!m_is_field_on && first_sense == 60);
    reset(2, 0, 2, 0); reader_mode_enter(); boot();
    CHECK(first_sense == 60);
    reset(2, 0, 0, 0); boot();
    delay_ms = 0; timer_sleep_event_handle(NULL); sleep_system_run(system_off_enter, idle);
    printf("HF shutdown animation requested ms: %u\n", delay_ms);
    CHECK(powering_down && saves == 1);
#ifndef BASELINE
    CHECK(delay_ms == 0);
    reset(2, 0, 0, 0); boot();
    inject_field = true;
    timer_sleep_event_handle(NULL); sleep_system_run(system_off_enter, idle);
    CHECK(saves == 1 && !powering_down && !m_system_off_processing && !timeout);
    g_is_tag_emulating = inject_field = false;
    sleep_timer_start(3000); timer_sleep_event_handle(NULL);
    sleep_system_run(system_off_enter, idle);
    CHECK(powering_down && saves == 2);
    reset(4, 0, 0, 0); boot();
    inject_field = immediate_loss = true;
    timer_sleep_event_handle(NULL); sleep_system_run(system_off_enter, idle);
    CHECK(!powering_down && timeout == 3000 && !m_system_off_processing);
    inject_field = false;
    timer_sleep_event_handle(NULL); sleep_system_run(system_off_enter, idle);
    CHECK(powering_down && saves == 2);
    reset(2, 0, 0, 0); boot(); press_button = true;
    timer_sleep_event_handle(NULL); sleep_system_run(system_off_enter, idle);
    CHECK(!powering_down && timeout == 4000 && !m_system_off_processing);
    reset(2, 0, 0, 0); boot();
    timer_sleep_event_handle(NULL); sleep_system_run(cancel_then_expire, idle);
    sleep_system_run(system_off_enter, idle);
    CHECK(powering_down && saves == 1);
    reset(2, 0, 0, 0); boot(); g_is_low_battery_shutdown = true;
    timer_sleep_event_handle(NULL); sleep_system_run(system_off_enter, idle);
    CHECK(powering_down && delay_ms == 800);
#endif
    printf("128 field wake scenarios plus control cases, %u failures\n", failures);
    return failures ? 1 : 0;
}
