// Neck test firmware for the head's RP2350-Zero (work order 12). This file only moves bytes and
// pins. Every decision is in core/neck_test.cpp, which is the same code the simulator tests.
// Pins: HARDWARE.md, "Head controller pins".
#include "../core/neck_test.hpp"
#include "hardware/gpio.h"
#include "hardware/uart.h"
#include "hardware/watchdog.h"
#include "pico/stdio.h"
#include "pico/stdio_usb.h"
#include "pico/time.h"
#include "tusb.h"

static_assert(CFG_TUD_CDC_TX_BUFSIZE >= sizeof(head::Out::host), "a report must fit, or none is ever sent");

namespace {
constexpr uint kBusTx = 4, kBusRx = 5, kBusSend = 6;  // GP6 matters only if a buffer chip is fitted
constexpr uint32_t kTickUs = 1000;
constexpr uint32_t kWatchdogMs = 100;

// One wire both ways: let go of it except while talking. The bus has its own pull-up.
void let_go() {
  gpio_set_dir(kBusTx, GPIO_IN);
  gpio_set_function(kBusTx, GPIO_FUNC_SIO);
  gpio_put(kBusSend, false);
}

void bus_init() {
  uart_init(uart1, head::kFactoryBaud);  // 8N1 by default
  gpio_set_function(kBusRx, GPIO_FUNC_UART);
  gpio_pull_up(kBusRx);
  gpio_init(kBusSend);
  gpio_set_dir(kBusSend, GPIO_OUT);
  gpio_init(kBusTx);
  gpio_pull_up(kBusTx);
  let_go();
}

void bus_send(const uint8_t* packet, size_t n) {
  gpio_put(kBusSend, true);
  gpio_set_function(kBusTx, GPIO_FUNC_UART);
  uart_write_blocking(uart1, packet, n);
  uart_tx_wait_blocking(uart1);  // under 3 ms. Then let go at once: the servo answers after 0.5 ms.
  let_go();
}
}  // namespace

int main() {
  watchdog_enable(kWatchdogMs, true);
  bus_init();
  stdio_usb_init();
  static head::NeckTest test;  // its first words to the servos are "go limp"
  static head::Out out;
  uint32_t baud = head::kFactoryBaud;
  absolute_time_t next = get_absolute_time();

  for (;;) {
    uint8_t servo[64];
    char host[64];
    size_t servo_n = 0, host_n = 0;
    while (servo_n < sizeof servo && uart_is_readable(uart1)) servo[servo_n++] = static_cast<uint8_t>(uart_getc(uart1));
    for (int c; host_n < sizeof host && (c = stdio_getchar_timeout_us(0)) >= 0;) host[host_n++] = static_cast<char>(c);

    test.tick(to_ms_since_boot(get_absolute_time()), servo, servo_n, host, host_n, out);

    if (out.baud != baud) uart_set_baudrate(uart1, baud = out.baud);  // nothing is being sent: that's waited for
    if (out.servo_n) bus_send(out.servo, out.servo_n);
    // Reports are dropped, never waited for, if the Mac isn't reading.
    if (out.host_n && stdio_usb_connected() && tud_cdc_write_available() >= out.host_n)
      stdio_put_string(out.host, static_cast<int>(out.host_n), false, false);
    watchdog_update();

    next = delayed_by_us(next, kTickUs);
    if (absolute_time_diff_us(get_absolute_time(), next) < 0) next = get_absolute_time();  // late: don't bunch up
    sleep_until(next);
  }
}
