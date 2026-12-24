// The head's firmware, for its RP2350-Zero. This file only moves bytes and pins. Every decision is in
// core/board.cpp, which is the same code the simulator tests. Pins: HARDWARE.md, "Head controller pins".
#include <cstdio>
#include <initializer_list>

#include "../core/board.hpp"
#include "hardware/adc.h"
#include "hardware/clocks.h"
#include "hardware/dma.h"
#include "hardware/gpio.h"
#include "hardware/irq.h"
#include "hardware/pio.h"
#include "hardware/pwm.h"
#include "hardware/uart.h"
#include "hardware/watchdog.h"
#include "lights.pio.h"
#include "pico/stdio.h"
#include "pico/stdio_usb.h"
#include "pico/time.h"
#include "pico/usb_reset.h"
#include "tusb.h"

// Opening the USB port at 1200 baud puts the board in its update mode, because BOOT is hard to reach.
static_assert(PICO_ENABLE_USB_RESET_VIA_BAUD_RATE, "no way in but the BOOT button");

#ifndef HEAD_SUPPLY_WIRED
#define HEAD_SUPPLY_WIRED 0  // 1 once the two resistors on GP26 are fitted. Left floating, it would read anything
#endif

namespace {
constexpr uint kPiTx = 0, kPiRx = 1;
constexpr uint kBrowLeft = 2, kBrowRight = 3;         // one PWM slice
constexpr uint kBusTx = 4, kBusRx = 5, kBusSend = 6;  // GP6 matters only if a buffer chip is fitted
constexpr uint kLights = 7;
constexpr uint kSupply = 26;
constexpr uint kBaud = 115200;  // both ports
constexpr uint32_t kTickUs = 1000;
constexpr uint32_t kWatchdogMs = 100;

// ---- listening. The chip holds only 32 bytes, 2.8 ms' worth, so an interrupt puts them somewhere bigger.
struct Ear {
  uart_inst_t* const uart;
  uint8_t bytes[1024] = {};  // 88 ms' worth
  volatile uint32_t in = 0, out = 0, lost = 0;

  void hear() {
    while (uart_is_readable(uart)) {
      const uint32_t d = uart_get_hw(uart)->dr;
      if (d & UART_UARTDR_OE_BITS) lost = lost + 1;
      if (in - out == sizeof bytes) { lost = lost + 1; continue; }
      bytes[in % sizeof bytes] = static_cast<uint8_t>(d);
      __compiler_memory_barrier();  // the byte first, then the news of it
      in = in + 1;
    }
  }
  size_t take(uint8_t* to, size_t most) {
    size_t n = 0;
    while (n < most && out != in) {
      to[n++] = bytes[out % sizeof bytes];
      __compiler_memory_barrier();
      out = out + 1;
    }
    return n;
  }
};
Ear pi_ear{uart0}, bus_ear{uart1};
void hear_pi() { pi_ear.hear(); }
void hear_bus() { bus_ear.hear(); }

void listen(uart_inst_t* uart, uint rx, irq_handler_t handler) {
  uart_init(uart, kBaud);  // 8N1 by default
  gpio_set_function(rx, GPIO_FUNC_UART);
  gpio_pull_up(rx);  // quiet, if nothing's connected
  irq_set_exclusive_handler(UART_IRQ_NUM(uart), handler);
  irq_set_enabled(UART_IRQ_NUM(uart), true);
  uart_set_irqs_enabled(uart, true, false);
}

// ---- the servos: one wire both ways, so let go of it except while talking. It has its own pull-up.
void let_go() {
  gpio_set_dir(kBusTx, GPIO_IN);
  gpio_set_function(kBusTx, GPIO_FUNC_SIO);
  gpio_put(kBusSend, false);
}

void bus_init() {
  gpio_init(kBusSend);
  gpio_set_dir(kBusSend, GPIO_OUT);
  gpio_init(kBusTx);
  gpio_pull_up(kBusTx);
  let_go();
  listen(uart1, kBusRx, hear_bus);
}

void bus_send(const uint8_t* packet, size_t n) {
  gpio_put(kBusSend, true);
  gpio_set_function(kBusTx, GPIO_FUNC_UART);
  uart_write_blocking(uart1, packet, n);
  uart_tx_wait_blocking(uart1);  // under 3 ms. Then let go at once: the servo answers after 0.5 ms.
  let_go();
}

// ---- the lights: 24 words, sent without us. A pause in the middle would start the chain again.
int lights_dma;

void lights_init() {
  const uint at = pio_add_program(pio0, &lights_program);
  pio_sm_config c = lights_program_get_default_config(at);
  sm_config_set_sideset_pins(&c, kLights);
  sm_config_set_out_shift(&c, false, true, 24);
  sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_TX);
  sm_config_set_clkdiv(&c, static_cast<float>(clock_get_hz(clk_sys)) / 8'000'000);
  pio_gpio_init(pio0, kLights);
  pio_sm_set_consecutive_pindirs(pio0, 0, kLights, 1, true);
  pio_sm_init(pio0, 0, at, &c);
  pio_sm_set_enabled(pio0, 0, true);

  lights_dma = dma_claim_unused_channel(true);
  dma_channel_config d = dma_channel_get_default_config(static_cast<uint>(lights_dma));  // 32 bits, reading onwards
  channel_config_set_dreq(&d, pio_get_dreq(pio0, 0, true));
  dma_channel_configure(static_cast<uint>(lights_dma), &d, &pio0->txf[0], nullptr, head::kLights, false);
}

void lights_send(const head::Rgb* lights) {
  static uint32_t words[head::kLights];
  // The last picture went long ago: it takes 0.7 ms. If it's stuck, stop here and let the watchdog restart
  // us, or the status would go on saying that signs are showing.
  dma_channel_wait_for_finish_blocking(static_cast<uint>(lights_dma));
  for (int i = 0; i < head::kLights; i++) {
    const head::Rgb& l = lights[i];
    words[i] = static_cast<uint32_t>(l.g) << 24 | static_cast<uint32_t>(l.r) << 16 | static_cast<uint32_t>(l.b) << 8;
  }
  dma_channel_set_read_addr(static_cast<uint>(lights_dma), words, true);
}

// ---- the eyebrows: 50 Hz, counted in microseconds. A width of 0 is no pulse, which leaves a servo limp.
void brows_init() {
  static_assert(kBrowLeft / 2 == kBrowRight / 2, "they share a slice");
  const uint slice = pwm_gpio_to_slice_num(kBrowLeft);
  pwm_config c = pwm_get_default_config();
  pwm_config_set_clkdiv(&c, static_cast<float>(clock_get_hz(clk_sys)) / 1'000'000);
  pwm_config_set_wrap(&c, 20'000 - 1);
  pwm_init(slice, &c, true);
  for (const uint pin : {kBrowLeft, kBrowRight}) {
    pwm_set_gpio_level(pin, 0);
    gpio_set_function(pin, GPIO_FUNC_PWM);
  }
}

uint16_t supply_mv() {
  if (!HEAD_SUPPLY_WIRED) return 0;
  return static_cast<uint16_t>(adc_read() * 2 * 3300 / 4096);  // halved by the resistors
}
}  // namespace

int main() {
  const bool crashed = watchdog_enable_caused_reboot();
  head::Kept kept;  // these registers survive a restart, and not a power cut
  if (crashed) kept = {watchdog_hw->scratch[0], watchdog_hw->scratch[1]};
  watchdog_enable(kWatchdogMs, true);

  bus_init();
  listen(uart0, kPiRx, hear_pi);
  gpio_set_function(kPiTx, GPIO_FUNC_UART);
  lights_init();
  brows_init();
  if (HEAD_SUPPLY_WIRED) {
    adc_init();
    adc_gpio_init(kSupply);
    adc_select_input(kSupply - 26);
  }
  stdio_usb_init();

  static head::Board board(kept);
  static head::BoardIn in;
  static head::BoardOut out;
  static uint8_t from_pi[256], from_bus[256];
  static uint8_t to_pi[head::kMaxPacket];
  size_t to_pi_n = 0, to_pi_sent = 0;
  uint32_t logged = 0, slowest = 0;
  absolute_time_t next = get_absolute_time();

  for (;;) {
    const absolute_time_t began = get_absolute_time();
    const uint32_t now = to_ms_since_boot(began);
    in.pi = from_pi;
    in.pi_n = pi_ear.take(from_pi, sizeof from_pi);
    in.servos = from_bus;
    in.servos_n = bus_ear.take(from_bus, sizeof from_bus);
    in.supply_mv = supply_mv();

    board.tick(now, in, out);
    watchdog_hw->scratch[0] = out.kept.updating;
    watchdog_hw->scratch[1] = out.kept.neck;

    if (out.draw) lights_send(out.lights);
    pwm_set_gpio_level(kBrowLeft, out.brow_us[0]);
    pwm_set_gpio_level(kBrowRight, out.brow_us[1]);
    if (out.pi_n) {
      for (size_t i = 0; i < out.pi_n; i++) to_pi[i] = out.pi[i];  // the last went long ago: they're 50 ms apart
      to_pi_n = out.pi_n;
      to_pi_sent = 0;
    }
    while (to_pi_sent < to_pi_n && uart_is_writable(uart0)) uart_get_hw(uart0)->dr = to_pi[to_pi_sent++];
    if (out.servos.n) bus_send(out.servos.bytes, out.servos.n);

    // Here, after the work, and never from an interrupt: they would go on feeding it after a crash.
    watchdog_update();

    const uint32_t took = static_cast<uint32_t>(absolute_time_diff_us(began, get_absolute_time()));
    if (took > slowest) slowest = took;
    if (now - logged >= 1000) {
      logged = now;
      static char line[160];
      const int n = snprintf(line, sizeof line, "head: up %lu s%s, lost %lu from the Pi and %lu from the servos, slowest loop %lu us\r\n",
                             static_cast<unsigned long>(now / 1000), crashed ? " since a crash" : "",
                             static_cast<unsigned long>(pi_ear.lost), static_cast<unsigned long>(bus_ear.lost),
                             static_cast<unsigned long>(slowest));
      // Dropped, never waited for, if nobody's reading.
      if (n > 0 && stdio_usb_connected() && tud_cdc_write_available() >= static_cast<uint32_t>(n))
        stdio_put_string(line, n, false, false);
    }

    next = delayed_by_us(next, kTickUs);
    if (absolute_time_diff_us(get_absolute_time(), next) < 0) next = get_absolute_time();  // late: don't bunch up
    sleep_until(next);
  }
}
