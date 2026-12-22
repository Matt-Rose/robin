// Runs the compiled firmware on an emulated Pico, with two motors on its RS485 line and a Pi on
// its USB port. Reports what the pins did, as JSON. emulate.py decides whether that was right.
//   node pico.mjs firmware.bin bootrom.ts commands.json bump|hang
import * as fs from 'node:fs';
import { pathToFileURL } from 'node:url';
import { Simulator, USBCDC } from 'rp2040js';

const [firmware, bootrom, commandFile, scenario] = process.argv.slice(2);
const TROUBLE_AT = 2300, END = 2600; // ms
const PIN = { drive: 2, bumpLeft: 10, bumpRight: 11, button: 12, charger: 13, relay: 15, lights: 22 };

const { bootromB1 } = await import(pathToFileURL(bootrom));
const sim = new Simulator();
const mcu = sim.rp2040;
mcu.loadBootrom(bootromB1);
mcu.flash.set(fs.readFileSync(firmware));
for (const name of ['warn', 'info', 'debug']) console[name] = () => {};

let ns = 0;
const ms = () => ns / 1e6;
const high = (pin) => mcu.gpio[pin].value === 1;
const report = { frames: [], usb: '', relayEdges: [], strips: [], talkedOver: 0, watchdog: null };

// ---- the Pi
const commands = JSON.parse(fs.readFileSync(commandFile, 'utf-8'));
const usb = [];
const cdc = new USBCDC(mcu.usbCtrl);
cdc.onSerialData = (bytes) => usb.push(...bytes);

// ---- the motors: answer every good frame 0.3 ms later
const crc8 = (bytes) => bytes.reduce((crc, byte) => {
  crc ^= byte;
  for (let i = 0; i < 8; i++) crc = crc & 1 ? (crc >> 1) ^ 0x8c : crc >> 1;
  return crc;
}, 0);
let frame = [];
const replies = [];
mcu.uart[0].onByte = (byte) => {
  if (!high(PIN.drive)) report.talkedOver++;
  frame.push(byte);
  if (frame.length < 10) return;
  const [id, , hi, lo, , , , brake] = frame;
  const good = crc8(frame.slice(0, 9)) === frame[9];
  const rpm = ((hi << 8) | lo) << 16 >> 16;
  report.frames.push({ ms: ms(), id, rpm, brake: brake === 0xff, good });
  const now = (brake === 0xff ? 0 : rpm) & 0xffff;
  const reply = [id, 2, 0, 0, now >> 8, now & 255, 0, 0, 0];
  reply.push(crc8(reply));
  if (good) reply.forEach((b, i) => replies.push({ at: ns + 300e3 + 87e3 * (i + 1), b }));
  frame = [];
};

// ---- switches at rest: bumpers and RS485 idle, button and charger open
for (const pin of [PIN.bumpLeft, PIN.bumpRight]) mcu.gpio[pin].setInputValue(false);
for (const pin of [PIN.button, PIN.charger, 1]) mcu.gpio[pin].setInputValue(true);
// Only real changes of level: setting the pin up also counts as a change of state.
let relayWas = false;
mcu.gpio[PIN.relay].addListener(() => {
  if (high(PIN.relay) === relayWas) return;
  relayWas = !relayWas;
  report.relayEdges.push(ms());
});

// ---- the lights. The emulator runs its PIO on wall-clock time and gives it a queue half the
// real length when joined, so clock it here at 8 MHz and lengthen the queue as the chip would.
const pio = mcu.pio[0], machine = pio.machines[0];
pio.run = () => {};
const longQueue = new machine.txFIFO.constructor(8);
let pioDue = 0, pioNow = 0, rose = 0, fell = 0, bits = [];
mcu.gpio[PIN.lights].addListener(() => {
  if (high(PIN.lights)) {
    if (pioNow - fell > 50e3 && bits.length) { report.strips.push({ ms: fell / 1e6, bits: bits.join('') }); bits = []; }
    rose = pioNow;
  } else {
    fell = pioNow;
    if (rose) bits.push(pioNow - rose > 560 ? 1 : 0);
  }
});
const runLights = () => {
  if ((machine.shiftCtrl >>> 30) & 1) machine.txFIFO = longQueue;
  while (!pio.stopped && pioDue <= ns) {
    const op = pio.instructions[machine.pc];
    pioNow = pioDue;
    pio.step();
    pioDue += 125 * (machine.waiting ? 1 : 1 + ((op >> 8) & 15));
  }
};

const finish = () => {
  report.usb = Buffer.from(usb).toString('hex');
  fs.writeSync(1, JSON.stringify(report));
  process.exit(0);
};
mcu.peripherals[0x40058].onWatchdogTrigger = () => { report.watchdog = ms(); finish(); };

mcu.core.PC = 0x10000000;
let sent = 0, troubled = false;
while (ms() < END) {
  const step = mcu.core.waiting
    ? Math.min(sim.clock.nanosToNextAlarm || 1000, 20000)
    : mcu.core.executeInstruction() * 8; // 125 MHz
  sim.clock.tick(step);
  ns += step;
  runLights();
  while (replies.length && replies[0].at <= ns) {
    if (high(PIN.drive)) report.talkedOver++;
    mcu.uart[0].feedByte(replies.shift().b);
  }
  for (; sent < commands.length && commands[sent].ms <= ms(); sent++)
    for (const byte of Buffer.from(commands[sent].hex, 'hex')) cdc.sendSerialByte(byte);
  if (!troubled && ms() >= TROUBLE_AT) {
    troubled = true;
    if (scenario === 'bump') mcu.gpio[PIN.bumpLeft].setInputValue(true);
    else { // hang: an instruction that jumps to itself
      new DataView(mcu.sram.buffer).setUint16(0x30000, 0xe7fe, true);
      mcu.core.PC = 0x20030000;
    }
  }
}
finish();
