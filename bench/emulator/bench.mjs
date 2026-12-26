// Runs the bench Pico's compiled firmware on an emulated board, with a Mac on its USB port and made-up signals on its
// inputs. Reports what its pins did and what it said, as JSON. emulate.py judges it.
//   node bench.mjs firmware.bin bootrom.ts script.json
import * as fs from 'node:fs';
import { USBCDC, chip, hang } from '../../safety-controller/emulator/chip.mjs';

const [firmware, bootrom, scriptFile] = process.argv.slice(2);
// { inputs: [{ ms, what, ... }] in order, hang, end }
const script = JSON.parse(fs.readFileSync(scriptFile, 'utf-8'));
const WATCHED = [...script.outputs, ...script.held];
const PULSE = 9, BUTTON = 19, UART = 2, BIT = 1e9 / 115200; // ns
const NAMES = ['low', 'high', 'free', 'free', 'free', 'free'];

const report = { pins: Object.fromEntries(WATCHED.map((p) => [p, []])), usb: [], frames: [], answers: [], watchdog: [], conversions: 0, overflowed: false };
const RESTART = new Error('restart'); // thrown, because the emulated watchdog would otherwise go on for ever
const levels = { [PULSE]: false, [BUTTON]: true };
const counts = [0, 0, 0];
let board, began = 0, stalled = false;
const ns = () => began + board.sim.clock.nanos;

// The emulator's serial port sends at once. The chip takes 87 us a byte, holds one more, and says when it's still busy.
// On UART0's other end is a motor: it answers 0.2 ms after a whole message, if the line has been let go by then.
function motorLine(mcu, clock) {
  const uart = mcu.uart[0], plain = Object.getPrototypeOf(uart);
  let free = 0, frame = [], answer = null;
  const quiet = Object.getOwnPropertyDescriptor(plain, 'flags').get;
  Object.defineProperty(uart, 'flags', { get() {
    const left = free - clock.nanos;
    return left <= 0 ? quiet.call(this) : (quiet.call(this) & ~0x80) | 0x08 | (left > 10 * BIT ? 0x20 : 0);
  } });
  const mine = () => NAMES[mcu.gpio[2].value] === 'high' && mcu.gpio[0].functionSelect === UART;
  uart.onByte = (b) => {
    if (!mine()) return;
    if (!frame.length) report.frames.push({ ms: ns() / 1e6, hex: '', ended: 0, let_go: 0 });
    free = Math.max(free, clock.nanos) + 10 * BIT;
    frame.push(b);
    if (frame.length < 10) return;
    Object.assign(report.frames.at(-1), { hex: Buffer.from(frame).toString('hex'), ended: (began + free) / 1e6 });
    frame = [];
    answer = { at: free + 0.2e6, bytes: Buffer.from(script.answer, 'hex') };
  };
  return () => {
    if (!answer || clock.nanos < answer.at) return;
    if (mine()) return void (answer = null);  // talked over
    const { at, bytes } = answer;
    report.answers.push((began + at) / 1e6);
    bytes.forEach((b, i) => inputs.push({ at: began + at + (i * 10 + 9.5) * BIT, what: 'byte', pin: 1, is: b }));
    inputs.sort((x, y) => x.at - y.at);
    answer = null;
  };
}

// The emulator's converter drifts and always reads channel 0, so it's clocked here, as the chip's is.
function clockConverter(mcu, clock) {
  const adc = mcu.adc;
  let due = null, channel = 0;
  adc.multiShotAlarm.schedule = () => {};
  adc.onADCRead = () => { if (due === null) { due = clock.nanos + 2000; channel = adc.activeChannel; } };
  return () => {
    while (!stalled && due !== null && due <= clock.nanos) {
      report.conversions++;
      const round = (adc.cs >> 16) & 31;
      const value = counts[channel] ?? 0;
      if (round) do channel = (channel + 1) % 5; while (!((round >> channel) & 1));
      due += Math.max(adc.divider, 96) / 48 * 1e3;
      adc.completeADCRead(value, false);
      if (adc.fcs & (1 << 11)) report.overflowed = true;
    }
  };
}

async function start() {
  const sim = await chip(firmware, bootrom), mcu = sim.rp2040;
  for (const pin of WATCHED) {
    const say = () => {
      const seen = report.pins[pin], now = NAMES[mcu.gpio[pin].value];
      if (seen.at(-1)?.is !== now) seen.push({ ms: (began + sim.clock.nanos) / 1e6, is: now });
    };
    mcu.gpio[pin].addListener(say);
    say();
  }
  for (const [pin, level] of Object.entries(levels)) mcu.gpio[pin].setInputValue(level);
  mcu.gpio[PULSE].addListener((now) => mcu.gpio[PULSE].setInputValue(now < 2 ? now === 1 : levels[PULSE]));  // it hears itself
  const usb = new USBCDC(mcu.usbCtrl);
  usb.onSerialData = (b) => { report.usb.push({ ms: ns() / 1e6, hex: Buffer.from(b).toString('hex') }); };
  mcu.peripherals[0x40058].onWatchdogTrigger = () => { throw RESTART; };
  board = { sim, mcu, usb, motor: motorLine(mcu, sim.clock), convert: clockConverter(mcu, sim.clock) };
}

// A serial port that saves bytes up says so late: after the fourth, or once the line has been quiet for 32 bits.
const saved = [[], []];
function hear(which, byte) {
  const uart = board.mcu.uart[which];
  if (!uart.enabled || Math.abs(uart.baudRate / 115200 - 1) > 0.02) return;
  if (!uart.fifosEnabled) return void uart.feedByte(byte);
  saved[which].push(byte);
  if (saved[which].length === 4) for (const b of saved[which].splice(0)) uart.feedByte(b);
}

const inputs = script.inputs.map((i) => ({ ...i, at: i.ms * 1e6 + (i.what === 'byte' ? 9.5 * BIT : 0) })).sort((a, b) => a.at - b.at);
let hung = false;
await start();
while (ns() < script.end * 1e6) {
  const { sim, mcu } = board, { core } = mcu;
  try {
    const took = core.waiting ? Math.min(sim.clock.nanosToNextAlarm || 1000, 4000) : core.executeInstruction() * 8; // 125 MHz
    sim.clock.tick(took);
  } catch (e) {
    if (e !== RESTART) throw e;
    report.watchdog.push(ns() / 1e6);
    began = ns();
    if (report.watchdog.length > 3) break;
    await start();
    continue;
  }
  board.convert();
  board.motor();
  while (inputs.length && inputs[0].at <= ns()) {
    const i = inputs.shift();
    if (i.what === 'mac') for (const b of Buffer.from(i.hex, 'hex')) board.usb.sendSerialByte(b);
    if (i.what === 'level') mcu.gpio[i.pin].setInputValue((levels[i.pin] = i.is));
    if (i.what === 'stall') stalled = true;
    if (i.what === 'counts') counts[i.channel] = i.is;
    if (i.what === 'byte' && mcu.gpio[i.pin].functionSelect === UART) hear(i.pin === 1 ? 0 : 1, i.is);
  }
  if (!hung && ns() >= script.hang * 1e6) { hung = true; hang(mcu); }
}
fs.writeSync(1, JSON.stringify(report));
process.exit(0);
