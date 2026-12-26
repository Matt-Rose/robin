// Safety controller firmware for the Pico 2. This file only moves bytes and pins. Every
// decision is in core/controller.cpp, which is the same code the simulator tests.
#include <initializer_list>

#include "../core/controller.hpp"
#include "board.hpp"
#include "hardware/adc.h"
#include "hardware/clocks.h"
#include "hardware/gpio.h"
#include "hardware/pio.h"
#include "hardware/uart.h"
#include "hardware/watchdog.h"
#include "lights.pio.h"
#include "pico/stdio.h"
#include "pico/stdio_usb.h"
#include "pico/rand.h"
#include "pico/time.h"
#include "sensors.hpp"
#include "tusb.h"

static_assert(CFG_TUD_CDC_TX_BUFSIZE >= 2 * sc::kMaxPacket, "a status packet must fit, or none is ever sent");

namespace {
constexpr uint32_t kTickUs = 5000;
constexpr uint32_t kWatchdogMs = 50;

void input(uint pin) {
  gpio_init(pin);
  gpio_pull_up(pin);
}

void motor_bus_init() {
  uart_init(uart0, 115200);  // 8N1 by default
  gpio_set_function(board::kMotorTx, GPIO_FUNC_UART);
  gpio_set_function(board::kMotorRx, GPIO_FUNC_UART);
  gpio_pull_up(board::kMotorRx);  // the RS485 board lets go of this line while we talk
  gpio_init(board::kMotorDrive);
  gpio_set_dir(board::kMotorDrive, GPIO_OUT);
}

void motor_send(const uint8_t* frame) {
  while (uart_is_readable(uart0)) uart_getc(uart0);
  gpio_put(board::kMotorDrive, true);
  uart_write_blocking(uart0, frame, sc::kMotorFrame);
  uart_tx_wait_blocking(uart0);  // 0.9 ms. Then let go at once: the motor answers quickly.
  gpio_put(board::kMotorDrive, false);
}

void relay_sense_init() {
  adc_init();
  adc_gpio_init(board::kRelaySense);  // no pulls
  adc_select_input(board::kRelaySense - 26);
}

uint16_t relay_mv() {
  uint32_t sum = 0;
  for (int i = 0; i < 8; i++) sum += adc_read();  // 2 us each
  const uint32_t pin = sum * 3300 / (8 * 4096);
  return static_cast<uint16_t>(pin * (board::kSenseTop + board::kSenseBottom) / board::kSenseBottom);
}

// The relay's bad releases, where a crash can't reach them and a power cut does.
constexpr uint32_t kKept = 0x52424E00;  // so that anything else there isn't taken for a count
uint8_t kept_bad_releases() {
  const uint32_t kept = watchdog_hw->scratch[0];
  return (kept & 0xFFFFFF00) == kKept ? static_cast<uint8_t>(kept) : 0;
}

void led(sc::State s, uint32_t now) {
  bool on = false;
  switch (s) {
    case sc::State::Parked:  on = now % 2000 < 50; break;   // a blip
    case sc::State::Arming:  on = now % 200 < 100; break;   // quick blinking
    case sc::State::Run:     on = true; break;
    case sc::State::Stopped: on = now % 1000 < 500; break;  // slow blinking
  }
  gpio_put(board::kLed, on);
}
void lights_init() {
  const uint at = pio_add_program(pio0, &lights_program);
  pio_sm_config c = lights_program_get_default_config(at);
  sm_config_set_sideset_pins(&c, board::kLights);
  sm_config_set_out_shift(&c, false, true, 24);
  sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_TX);  // 8 words deep: exactly one strip
  sm_config_set_clkdiv(&c, static_cast<float>(clock_get_hz(clk_sys)) / 8'000'000);
  pio_gpio_init(pio0, board::kLights);
  pio_sm_set_consecutive_pindirs(pio0, 0, board::kLights, 1, true);
  pio_sm_init(pio0, 0, at, &c);
  pio_sm_set_enabled(pio0, 0, true);
}

// Puts a whole strip in the PIO's queue, which sends it without us. If the last one hasn't gone,
// this one is dropped. Never waits.
void lights_send(const sc::Controller& c, uint32_t now) {
  static uint32_t sent = 0;
  if (now - sent < 50 || !pio_sm_is_tx_fifo_empty(pio0, 0)) return;
  sent = now;
  sc::Rgb rgb[sc::kLights];
  sc::draw_lights(c.lights(), now, rgb);
  static_assert(sc::kLights <= 8, "more than the queue holds: this would block");
  for (const sc::Rgb& l : rgb)
    pio_sm_put(pio0, 0, static_cast<uint32_t>(l.g) << 24 | static_cast<uint32_t>(l.r) << 16 | static_cast<uint32_t>(l.b) << 8);
}
}  // namespace

int main() {
  // The relay first. Its pin is an input until here, and the pump ignores a steady level anyway.
  gpio_init(board::kRelayPulse);
  gpio_put(board::kRelayPulse, false);
  gpio_set_dir(board::kRelayPulse, GPIO_OUT);

  const bool crashed = watchdog_enable_caused_reboot();
  watchdog_enable(kWatchdogMs, false);  // false: a debugger halting the code must stop the robot too

  // Straight after a crash the relay's capacitor is still holding, and the motors may be running
  // at their last speed. Talk to them before anything slower.
  motor_bus_init();
  static const sc::Config config;
  static sc::Controller controller(config, crashed, crashed ? kept_bad_releases() : 0, static_cast<uint8_t>(get_rand_32()));
  uint8_t brake[sc::kMotorFrame];
  for (int round = 0; round < 2; round++) {
    for (uint8_t id = 1; id <= 2; id++) {
      sc::motor_brake(brake, id);
      motor_send(brake);
      sleep_ms(2);
    }
  }
  watchdog_update();

  for (uint pin : {board::kBumpLeft, board::kBumpRight, board::kStopButton, board::kCharger}) input(pin);
  gpio_init(board::kLed);
  gpio_set_dir(board::kLed, GPIO_OUT);
  lights_init();
  stdio_usb_init();
  sensors::start();
  relay_sense_init();

  static sc::Inputs in;
  static sc::Outputs out;
  static uint8_t pi_rx[256], motor_rx[32];
  absolute_time_t next = get_absolute_time();

  for (;;) {
    in.now_ms = to_ms_since_boot(get_absolute_time());
    in.bump_left = gpio_get(board::kBumpLeft);
    in.bump_right = gpio_get(board::kBumpRight);
    in.stop_button = gpio_get(board::kStopButton);
    in.charger = !gpio_get(board::kCharger);
    in.relay_mv = relay_mv();
    sensors::latest(in.floor, in.depth, in.battery);
    in.setting_up = sensors::setting_up();

    in.pi_rx = pi_rx;
    in.pi_rx_n = 0;
    for (int c; in.pi_rx_n < sizeof pi_rx && (c = stdio_getchar_timeout_us(0)) >= 0;)
      pi_rx[in.pi_rx_n++] = static_cast<uint8_t>(c);
    in.motor_rx = motor_rx;
    in.motor_rx_n = 0;
    while (in.motor_rx_n < sizeof motor_rx && uart_is_readable(uart0))
      motor_rx[in.motor_rx_n++] = static_cast<uint8_t>(uart_getc(uart0));

    controller.tick(in, out);

    // These three lines must stay here, after tick() and in the main loop. If the relay's pulse
    // came from a timer or PWM, or the watchdog were fed from an interrupt, a crashed program
    // would keep the motors on.
    gpio_put(board::kRelayPulse, out.relay_pin);
    motor_send(out.motor_tx);
    watchdog_update();
    watchdog_hw->scratch[0] = kKept | controller.bad_releases();

    // Status is dropped, never waited for, if the Pi isn't reading.
    if (out.pi_tx_n && stdio_usb_connected() && tud_cdc_write_available() >= out.pi_tx_n)
      stdio_put_string(reinterpret_cast<const char*>(out.pi_tx), static_cast<int>(out.pi_tx_n), false, false);

    led(controller.state(), in.now_ms);
    lights_send(controller, in.now_ms);  // after the real work, and only if the loop got this far
    if (controller.state() == sc::State::Parked || controller.state() == sc::State::Stopped)
      sensors::restart_if_stuck(in.now_ms);

    next = delayed_by_us(next, kTickUs);
    if (absolute_time_diff_us(get_absolute_time(), next) < 0) next = get_absolute_time();  // late: don't bunch up
    sleep_until(next);
  }
}
