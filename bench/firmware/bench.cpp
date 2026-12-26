// The bench Pico's firmware (work order 30). This file only moves bytes and pins. Every decision is in
// core/bench.cpp, which is the same code that the pretend bench runs. The wiring is in ../README.md.
#include <initializer_list>

#include "../core/bench.hpp"
#include "hardware/adc.h"
#include "hardware/dma.h"
#include "hardware/gpio.h"
#include "hardware/irq.h"
#include "hardware/sync.h"
#include "hardware/uart.h"
#include "hardware/watchdog.h"
#include "pico/stdio.h"
#include "pico/stdio_usb.h"
#include "pico/time.h"
#include "tusb.h"

#if !PICO_RP2040
#error "Use a plain Pico. The first Pico 2s have a fault (E9) that can hold a line up, and one is what's being measured"
#endif

namespace {
// The robot's pins have the same numbers here as on the safety Pico, where they can.
constexpr uint kToMotors = 1, kFromMotors = 5;  // UART0 and UART1, listening only
constexpr uint kMotorTx = 0, kMotorDrive = 2;     // to a motor alone, on UART0 with what it says on GP1. Otherwise let go
constexpr uint kLeft = 10, kRight = 11, kStop = 12, kCharger = 13, kRun = 14;  // held low or let go, never driven high
constexpr uint kPulse = 9;  // not 15: the first Picos borrow that one while USB starts. Driven only to test the gate
constexpr uint kChargerWire = 16, kCoilContact = 17, kPower = 18;  // high: clear, closed, closed
constexpr uint kButton = 19;                                       // to ground when pressed
constexpr uint kTiming = 20;
constexpr uint kLed = 25;  // lit while the supply's relay is closed

constexpr uint kBaud = 115200;
constexpr uint32_t kTickUs = 1000;
constexpr uint32_t kWatchdogMs = 100;

// ---- what happens on the lines, stamped by an interrupt that nothing else can hold up
struct Events {
  bench::Event ring[512];
  volatile uint32_t in = 0, out = 0, lost = 0;
  volatile bool wanted = false;
};
Events events;

__force_inline void note(uint32_t us, uint8_t kind, uint8_t value) {
  if (!events.wanted) return;
  if (events.in - events.out == count_of(events.ring)) { events.lost = events.lost + 1; return; }
  events.ring[events.in % count_of(events.ring)] = {us, kind, value};
  __compiler_memory_barrier();  // the event first, then the news of it
  events.in = events.in + 1;
}

// What a motor alone says, for the decisions as well as for the recording.
volatile bool motor_alone = false;
volatile uint8_t said[64];
volatile uint32_t said_in = 0;
uint32_t said_out = 0;

__force_inline void hear(uart_inst_t* uart, uint8_t kind) {
  constexpr uint32_t kSinceItsStart = 95 * 100'000 / kBaud;  // it's whole in the middle of its stop bit
  const uint32_t us = time_us_32() - kSinceItsStart;
  while (uart_is_readable(uart)) {
    const uint32_t d = uart_get_hw(uart)->dr;
    if (d & UART_UARTDR_OE_BITS) events.lost = events.lost + 1;
    if (motor_alone && uart == uart0) {
      kind = bench::kFromMotors;
      said[said_in % sizeof said] = static_cast<uint8_t>(d);
      said_in = said_in + 1;
    }
    note(us, kind, static_cast<uint8_t>(d));
  }
}
void __not_in_flash_func(hear_to_motors)() { hear(uart0, bench::kToMotors); }
void __not_in_flash_func(hear_from_motors)() { hear(uart1, bench::kFromMotors); }

void __not_in_flash_func(on_edge)() {
  const uint32_t us = time_us_32();
  const uint32_t edges = gpio_get_irq_event_mask(kPulse);
  gpio_acknowledge_irq(kPulse, edges);
  const bool level = gpio_get(kPulse);
  if (edges == (GPIO_IRQ_EDGE_RISE | GPIO_IRQ_EDGE_FALL)) note(us, bench::kPulse, !level);  // too quick to tell apart
  note(us, bench::kPulse, level);
}

void listen(uart_inst_t* uart, uint pin, irq_handler_t handler) {
  uart_init(uart, kBaud);                // 8N1 by default
  uart_set_fifo_enabled(uart, false);    // or it saves bytes up before it says so, and their times are lost
  gpio_set_function(pin, GPIO_FUNC_UART);
  gpio_pull_up(pin);  // quiet, if nothing's connected
  irq_set_exclusive_handler(UART_IRQ_NUM(uart), handler);
  irq_set_priority(UART_IRQ_NUM(uart), PICO_HIGHEST_IRQ_PRIORITY);
  uart_set_irqs_enabled(uart, true, false);
  irq_set_enabled(UART_IRQ_NUM(uart), true);
}

// Its two pins are only ever driven while a motor is on the bench alone.
void motor_wire(bool alone) {
  if (alone == motor_alone) return;
  motor_alone = alone;
  said_out = said_in;
  gpio_put(kMotorDrive, false);
  gpio_set_dir(kMotorDrive, alone);
  gpio_set_function(kMotorTx, alone ? GPIO_FUNC_UART : GPIO_FUNC_SIO);
}

// 0.9 ms, and then it lets go of the line at once, because the motor answers quickly.
void motor_send(const uint8_t* frame) {
  gpio_put(kMotorDrive, true);
  const uint32_t us = time_us_32();
  uart_write_blocking(uart0, frame, sc::kMotorFrame);
  uart_tx_wait_blocking(uart0);
  gpio_put(kMotorDrive, false);
  for (uint32_t i = 0; i < sc::kMotorFrame; i++) {
    const uint32_t interrupts = save_and_disable_interrupts();  // they write to the same list
    note(us + i * 10 * 1'000'000 / kBaud, bench::kToMotors, frame[i]);
    restore_interrupts(interrupts);
  }
}

void edges_init() {
  gpio_init(kPulse);
  gpio_pull_down(kPulse);  // as the safety Pico's own pin does, in reset
  irq_set_exclusive_handler(IO_IRQ_BANK0, on_edge);
  irq_set_priority(IO_IRQ_BANK0, PICO_HIGHEST_IRQ_PRIORITY);
  gpio_set_irq_enabled(kPulse, GPIO_IRQ_EDGE_RISE | GPIO_IRQ_EDGE_FALL, true);
  irq_set_enabled(IO_IRQ_BANK0, true);
}

// ---- the three channels. The converter never stops: 0, 1, 2, 0, 1, 2... Two DMA channels take turns to put it in memory.
// Each reading is the mean of 4 of each channel, spread over its 100 us, so all three belong to the same moment to 8 us.
constexpr uint32_t kEach = 4 * bench::kChannels;  // conversions in one reading
constexpr uint32_t kHalf = 4096;                  // conversions that each DMA channel looks after. Both: 68 ms
constexpr uint32_t kRing = 2 * kHalf;
constexpr uint32_t kDivider = 48 * bench::kSampleUs / kEach;  // of its 48 MHz clock, which keeps step with the timer
static_assert(kDivider * kEach == 48 * bench::kSampleUs && kDivider >= 96);
alignas(kHalf * 2) uint16_t ring[2][kHalf];

class Sampler {
 public:
  void start() {
    adc_init();
    for (const uint pin : {26u, 27u, 28u}) adc_gpio_init(pin);
    adc_select_input(0);
    adc_set_round_robin(0b111);
    adc_fifo_setup(true, true, 1, false, false);
    adc_set_clkdiv(static_cast<float>(kDivider - 1));
    for (int& d : dma_) d = dma_claim_unused_channel(true);
    for (int i = 0; i < 2; i++) {
      dma_channel_config c = dma_channel_get_default_config(static_cast<uint>(dma_[i]));
      channel_config_set_transfer_data_size(&c, DMA_SIZE_16);
      channel_config_set_read_increment(&c, false);
      channel_config_set_write_increment(&c, true);
      channel_config_set_ring(&c, true, 13);  // back to the start of its own half, ready for its next turn
      channel_config_set_dreq(&c, DREQ_ADC);
      channel_config_set_chain_to(&c, static_cast<uint>(dma_[1 - i]));
      dma_channel_configure(static_cast<uint>(dma_[i]), &c, ring[i], &adc_hw->fifo, kHalf, false);
    }
    dma_channel_start(static_cast<uint>(dma_[0]));
    const uint32_t interrupts = save_and_disable_interrupts();
    began_ = time_us_64();
    adc_run(true);
    restore_interrupts(interrupts);
  }

  // Call it once, before take(). False: the readings can't be trusted, and only a restart will help.
  bool look() {
    const uint64_t made = (time_us_64() - began_) * kEach / bench::kSampleUs;
    ready_ = made > 3 ? made - 3 : 0;
    // The clock says how many there are. The DMA must agree, or they've stopped, or the channels are mixed up.
    const int32_t ahead = position() - static_cast<int32_t>(made % kRing);
    const int32_t wrapped = (ahead + static_cast<int32_t>(kRing + kHalf)) % static_cast<int32_t>(kRing) - static_cast<int32_t>(kHalf);
    wrong_ = wrapped > 12 || wrapped < -12 ? wrong_ + 1 : 0;  // once can be bad luck: the two were changing places
    return wrong_ < 5 && !(adc_hw->fcs & ADC_FCS_OVER_BITS);
  }
  // How many readings were overwritten before anyone came for them.
  uint32_t skip() {
    if (ready_ - taken_ <= kRing - 400) return 0;
    const uint32_t n = static_cast<uint32_t>(ready_ - taken_ - kHalf) / kEach;
    taken_ += static_cast<uint64_t>(n) * kEach;
    return n;
  }
  bool take(uint16_t to[bench::kChannels], uint32_t& us) {
    if (ready_ - taken_ < kEach || ready_ < taken_) return false;
    us = static_cast<uint32_t>(began_ + taken_ / kEach * bench::kSampleUs) + 46;  // the middle of it
    uint32_t sum[bench::kChannels] = {};
    for (uint32_t i = 0; i < kEach; i++) sum[i % bench::kChannels] += ring[0][(taken_ + i) % kRing];
    for (int c = 0; c < bench::kChannels; c++) to[c] = static_cast<uint16_t>((sum[c] + 2) / 4);
    taken_ += kEach;
    return true;
  }

 private:
  int32_t position() const {
    for (int d : dma_)
      if (dma_channel_is_busy(static_cast<uint>(d)))
        return static_cast<int32_t>((dma_channel_hw_addr(static_cast<uint>(d))->write_addr - reinterpret_cast<uintptr_t>(ring)) / 2);
    return -1000;
  }
  int dma_[2];
  uint64_t began_ = 0, taken_ = 0, ready_ = 0;  // conversions
  int wrong_ = 0;
};

// Channels 0 and 1, in mV, from the sum of ten readings. As high as it could be with resistors that are 1% out, so
// the power is never cut late. With the worst of them, a setting at a profile's very top may cut itself off.
constexpr float kMvPerSum = 3300.0f / 4095 * (100 * 1.01f + 15 * 0.99f) / (15 * 0.99f) / 10;

// ---- to the Mac. Dropped, never waited for, if it isn't reading
bool send(const uint8_t* packet, size_t n, uint32_t spare) {
  if (!stdio_usb_connected() || tud_cdc_write_available() < n + spare) return false;
  stdio_put_string(reinterpret_cast<const char*>(packet), static_cast<int>(n), false, false);
  return true;
}
constexpr uint32_t kSpare = 256;  // kept free for the state, so that it gets through when readings don't

// ---- the outputs
void hold_low(uint pin, bool hold) { gpio_set_dir(pin, hold); }

void outputs_init() {
  for (const uint pin : {kPower, kChargerWire, kCoilContact, kLed}) {
    gpio_init(pin);  // low
    gpio_set_dir(pin, GPIO_OUT);
  }
  for (const uint pin : {kLeft, kRight, kStop, kCharger, kRun, kMotorTx, kMotorDrive}) {
    gpio_init(pin);  // let go, and low when it's held
    gpio_disable_pulls(pin);
  }
  gpio_init(kTiming);
  gpio_disable_pulls(kTiming);
  gpio_put(kTiming, true);
  gpio_init(kButton);
  gpio_pull_up(kButton);
}

// Its edges are heard and timed just the same when this Pico makes them.
void pulse_set(bool drive, bool level) {
  gpio_put(kPulse, level);
  gpio_set_dir(kPulse, drive);
}

void outputs_set(bool power, uint8_t on) {
  gpio_put(kPower, power);
  gpio_put(kLed, power);
  hold_low(kStop, on & bench::kStopReleased);
  hold_low(kLeft, on & bench::kLeftReleased);
  hold_low(kRight, on & bench::kRightReleased);
  hold_low(kCharger, !(on & bench::kChargerPinClear));  // these two are the other way round
  hold_low(kRun, !(on & bench::kRunning));
  gpio_put(kChargerWire, on & bench::kChargerWireClear);
  gpio_put(kCoilContact, on & bench::kCoilContact);
  gpio_set_dir(kTiming, on & bench::kTimingCheck);  // 3.3 V, or let go
}
}  // namespace

int main() {
  watchdog_enable(kWatchdogMs, false);  // false: a debugger halting this must cut the power too
  outputs_init();
  stdio_usb_init();
  listen(uart0, kToMotors, hear_to_motors);
  listen(uart1, kFromMotors, hear_from_motors);
  edges_init();

  static bench::Bench bench;
  static Sampler sampler;
  static uint8_t packet[sc::kMaxPacket];
  uint16_t pending[bench::kMostSamples][bench::kChannels];
  int pending_n = 0;
  uint32_t pending_from = 0;
  uint32_t sums[2] = {}, summed = 0, volts_mv = 0;
  uint32_t dropped = 0;
  uint32_t told = 0;
  int profile = 0;
  sampler.start();
  absolute_time_t next = get_absolute_time();

  for (;;) {
    const bool good = sampler.look();

    if (const uint32_t lost = sampler.skip()) {
      if (events.wanted) dropped += lost + static_cast<uint32_t>(pending_n);
      pending_n = 0;
    }
    uint16_t three[bench::kChannels];
    uint32_t highest = 0;
    for (uint32_t us; sampler.take(three, us);) {
      for (int c = 0; c < 2; c++) sums[c] += three[c];
      if (++summed == 10) {
        const uint32_t mv = static_cast<uint32_t>(static_cast<float>(MAX(sums[0], sums[1])) * kMvPerSum);
        highest = MAX(highest, mv);
        volts_mv = highest;
        sums[0] = sums[1] = summed = 0;
      }
      if (!events.wanted) { pending_n = 0; continue; }
      if (pending_n == 0) pending_from = us;
      for (int c = 0; c < bench::kChannels; c++) pending[pending_n][c] = three[c];
      if (++pending_n < bench::kMostSamples) continue;
      if (!send(packet, bench::samples(pending_from, pending, pending_n, packet), kSpare)) dropped += static_cast<uint32_t>(pending_n);
      pending_n = 0;
    }

    while (events.out != events.in) {
      bench::Event some[bench::kMostEvents];
      int n = 0;
      for (; n < bench::kMostEvents && events.out != events.in; events.out = events.out + 1) some[n++] = events.ring[events.out % count_of(events.ring)];
      if (events.wanted && !send(packet, bench::events(some, n, packet), kSpare)) dropped += static_cast<uint32_t>(n);
    }

    uint8_t rx[256];
    size_t rx_n = 0;
    for (int c; rx_n < sizeof rx && (c = stdio_getchar_timeout_us(0)) >= 0;) rx[rx_n++] = static_cast<uint8_t>(c);
    const uint32_t now = to_ms_since_boot(get_absolute_time());
    for (; said_out != said_in; said_out++) {
      const uint8_t b = said[said_out % sizeof said];
      bench.from_motor(now, &b, 1);
    }
    bench.tick(now, !gpio_get(kButton), volts_mv, rx, rx_n);
    outputs_set(bench.power(), bench.outputs());
    pulse_set(bench.drives_pulse(), bench.pulse());
    motor_wire(bench.motor_alone());
    events.wanted = bench.record();
    if (uint8_t frame[sc::kMotorFrame]; bench.to_motor(now, frame)) motor_send(frame);

    if (now - told >= 50) {
      told = now;
      send(packet, bench.state(time_us_32(), static_cast<uint16_t>(dropped + events.lost), packet), 0);
      send(packet, bench::Bench::profile(profile, packet), 0);
      profile = (profile + 1) % bench::kProfileCount;
    }

    // Here, after the work, and never from an interrupt: they would go on feeding it after a crash. Without readings
    // it can't see the voltage, so then it restarts, which cuts the power.
    if (good) watchdog_update();

    next = delayed_by_us(next, kTickUs);
    if (absolute_time_diff_us(get_absolute_time(), next) < 0) next = get_absolute_time();  // late: don't bunch up
    sleep_until(next);
  }
}
