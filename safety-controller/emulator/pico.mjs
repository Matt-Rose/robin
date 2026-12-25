// Runs the compiled firmware on an emulated Pico, with two motors on its RS485 line and a Pi on
// its USB port. Reports what the pins did, as JSON. emulate.py decides whether that was right.
//   node pico.mjs firmware.bin bootrom.ts commands.json bump|hang|cut|snap
// cut: the stop button's wire was never connected. snap: it breaks while he's driving.
import * as fs from 'node:fs';
import { USBCDC, chip, hang, step, watchLights } from './chip.mjs';

const [firmware, bootrom, commandFile, scenario] = process.argv.slice(2);
const TROUBLE_AT = 2900, END = 3400; // ms
const HOLD = 300e6, FALLS = 100 / 1e6; // the relay lets go this many ns after the last edge, then mV per ns
const PIN = { drive: 2, bumpLeft: 10, bumpRight: 11, button: 12, charger: 13, relay: 15, lights: 22 };

const sim = await chip(firmware, bootrom);
const mcu = sim.rp2040;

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

// ---- switches at rest: bumpers and button closed to ground, charger open, RS485 idle
for (const pin of [PIN.bumpLeft, PIN.bumpRight, PIN.button]) mcu.gpio[pin].setInputValue(false);
for (const pin of [PIN.charger, 1]) mcu.gpio[pin].setInputValue(true);
// A pin with nothing on it goes where the firmware's own pull-up takes it, if it has turned that on.
const PULL_UP = 1 << 3;
let wired = scenario !== 'cut', floating = false;
const runButton = () => {
  const pulled = !wired && (mcu.gpio[PIN.button].padValue & PULL_UP) !== 0;
  if (pulled !== floating) mcu.gpio[PIN.button].setInputValue(floating = pulled);
};
// Only real changes of level: setting the pin up also counts as a change of state.
let relayWas = false;
mcu.gpio[PIN.relay].addListener(() => {
  if (high(PIN.relay) === relayWas) return;
  relayWas = !relayWas;
  report.relayEdges.push(ms());
  relayEdge = ns;
});

// ---- the motors' supply after the relay's contact, through 100k over 22k
let rail = 0, relayEdge = -Infinity;
const runRail = (passed) => {
  rail = ns - relayEdge < HOLD ? 13200 : Math.max(0, rail - FALLS * passed);
  mcu.adc.channelValues[0] = Math.round(rail * 22 / 122 / 3300 * 4096);
};

const runLights = watchLights(mcu, PIN.lights, report.strips);

const finish = () => {
  report.kept = mcu.peripherals[0x40058].scratchData[0];
  report.usb = Buffer.from(usb).toString('hex');
  fs.writeSync(1, JSON.stringify(report));
  process.exit(0);
};
mcu.peripherals[0x40058].onWatchdogTrigger = () => { report.watchdog = ms(); finish(); };

let sent = 0, troubled = false;
while (ms() < END) {
  const passed = step(sim);
  ns += passed;
  runRail(passed);
  runButton();
  runLights(ns);
  while (replies.length && replies[0].at <= ns) {
    if (high(PIN.drive)) report.talkedOver++;
    mcu.uart[0].feedByte(replies.shift().b);
  }
  for (; sent < commands.length && commands[sent].ms <= ms(); sent++)
    for (const byte of Buffer.from(commands[sent].hex, 'hex')) cdc.sendSerialByte(byte);
  if (!troubled && ms() >= TROUBLE_AT) {
    troubled = true;
    if (scenario === 'bump') mcu.gpio[PIN.bumpLeft].setInputValue(true);
    if (scenario === 'snap') wired = false;
    if (scenario === 'hang') hang(mcu);
  }
}
finish();
