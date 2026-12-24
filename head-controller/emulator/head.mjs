// Runs the head's compiled firmware on an emulated board, with a Pi on one serial port, three servos on the other,
// lights, eyebrows and a Mac on its USB port. Reports what the pins did, as JSON. emulate.py judges it.
//   node head.mjs firmware.bin bootrom.ts script.json
// Bytes take their real time here, and only move if the pins are set up for them: the emulator alone sends in
// no time, has no queue to overflow, and doesn't care which pin is which.
import * as fs from 'node:fs';
import { USBCDC, chip, hang, step, watchLights } from '../../safety-controller/emulator/chip.mjs';

const [firmware, bootrom, scriptFile] = process.argv.slice(2);
const script = JSON.parse(fs.readFileSync(scriptFile, 'utf-8')); // { pi: [{ms, hex}], hang, update, end }
const PIN = { piTx: 0, piRx: 1, browLeft: 2, browRight: 3, busTx: 4, busRx: 5, busSend: 6, lights: 7 };
const UART = 2, BAUD = 115200, BYTE = 1e10 / BAUD; // ns

const report = {
  pi: [], strips: [], brows: [[], []], torque: [], goals: [], servos: [], usb: '', overrun: [0, 0], garbled: 0,
  talkedOver: 0, watchdog: [], update: null,
};
let ns = 0;
const ms = () => ns / 1e6;

// ---- three servos, as the numbering tool leaves them. How they move doesn't matter here
const crc16 = (bytes) => bytes.reduce((crc, byte) => {
  crc ^= byte << 8;
  for (let i = 0; i < 8; i++) crc = crc & 0x8000 ? ((crc << 1) ^ 0x8005) & 0xffff : (crc << 1) & 0xffff;
  return crc;
}, 0);
class Servo {
  constructor(id, pos) {
    this.id = id;
    this.r = new DataView(new ArrayBuffer(256));
    this.pos = pos;
    this.moved = this.heard = 0;
    for (const [at, size, v] of [[0, 2, 1200], [7, 1, id], [11, 1, 3], [36, 2, 885], [38, 2, 1750], [100, 2, 885], [102, 2, 1750], [146, 1, 31]])
      this.put(at, size, v);
  }
  put(at, size, v) { for (let i = 0; i < size; i++) this.r.setUint8(at + i, (v >> (8 * i)) & 255); }
  live() {
    if (this.r.getUint8(64)) {
      const watchdog = this.r.getUint8(98);
      if (watchdog && watchdog < 128 && ns - this.heard > watchdog * 20e6) { this.put(98, 1, 255); this.put(116, 4, Math.round(this.pos)); }
      const most = 1200 * (ns - this.moved) / 1e9; // steps
      this.pos += Math.max(-most, Math.min(most, this.r.getInt32(116, true) - this.pos));
    }
    this.moved = ns;
    this.put(132, 4, Math.round(this.pos));
  }
  store(at, bytes) {
    if (at < 64 && this.r.getUint8(64)) return 7;
    const torque = this.r.getUint8(64);
    bytes.forEach((b, i) => this.r.setUint8(at + i, b));
    if (at === 11) this.put(36, 2, 885);
    if (at === 64 && bytes[0] !== torque) report.torque.push({ ms: ms(), id: this.id, on: bytes[0] });
    if (at === 116) report.goals.push({ ms: ms(), id: this.id });
    return 0;
  }
  // The answer to a whole packet, or null.
  obey(p) {
    const everyone = p[4] === 0xfe;
    if (!everyone && p[4] !== this.id) return null;
    this.live();
    this.heard = ns;
    const d = p.slice(8, -2), at = d[0];
    let data = [], error = 0;
    if (p[7] === 1) data = [this.r.getUint8(0), this.r.getUint8(1), 52];
    else if (p[7] === 2) for (let i = 0; i < d[2]; i++) data.push(this.r.getUint8(at + i));
    else if (p[7] === 3) error = this.store(at, d.slice(2));
    else if (p[7] === 0x83) {
      for (let i = 4; i < d.length; i += 1 + d[2]) if (d[i] === this.id) this.store(at, d.slice(i + 1, i + 1 + d[2]));
    } else error = 2;
    if (everyone) return null;
    const a = [0xff, 0xff, 0xfd, 0, this.id, data.length + 4, 0, 0x55, error, ...data];
    const c = crc16(a);
    return [...a, c & 255, c >> 8];
  }
}
const servos = [new Servo(1, 2100), new Servo(2, 2000), new Servo(3, 2048)];

// ---- the servos' wire
let packet = [], answer = []; // answer: { at, b }
function onWire(byte) {
  if (answer.length) report.talkedOver++;
  packet.push(byte);
  while (packet.length && [0xff, 0xff, 0xfd, 0].some((b, i) => i < packet.length && packet[i] !== b)) packet.shift();
  if (packet.length < 7 || packet.length < 7 + packet[5]) return;
  const p = packet;
  packet = [];
  if (crc16(p.slice(0, -2)) !== (p.at(-2) | (p.at(-1) << 8))) return void report.garbled++;
  for (const s of servos) s.obey(p)?.forEach((b, i) => answer.push({ at: ns + 0.5e6 + BYTE * (i + 1), b }));
}

// ---- the board, which can be restarted
const RESTART = new Error('restart'); // thrown, because the emulated watchdog would otherwise go on for ever
let board;
async function start(scratch) {
  const sim = await chip(firmware, bootrom), mcu = sim.rp2040, watchdog = mcu.peripherals[0x40058], began = ns;
  if (scratch) { watchdog.scratchData.set(scratch); watchdog.reason = 1; }
  const high = (pin) => mcu.gpio[pin].value === 1;
  const talks = (pin) => mcu.gpio[pin].functionSelect === UART;

  // Serial ports that take their time: 32 bytes of queue each way.
  const ports = [0, 1].map((which) => {
    const uart = mcu.uart[which], queue = [];
    let due = 0;
    uart.onByte = (b) => {
      if (queue.length >= 33) return void report.overrun[which]++; // the 33rd is the one being sent
      if (!queue.length) due = ns + 1e10 / uart.baudRate;
      queue.push(b);
    };
    Object.defineProperty(uart, 'flags', { get: () =>
      (uart.rxFIFO.full ? 0x40 : 0) | (uart.rxFIFO.empty ? 0x10 : 0) | (queue.length > 1 ? 0 : 0x80) |
      (queue.length > 32 ? 0x20 : 0) | (queue.length ? 8 : 0) });
    return {
      send(to) { while (queue.length && due <= ns) { to(queue.shift()); due += 1e10 / uart.baudRate; } },
      hear(b) {
        if (!uart.enabled) return;
        if (uart.rxFIFO.full) report.overrun[which]++;
        else uart.feedByte(Math.abs(uart.baudRate / BAUD - 1) < 0.02 ? b : b ^ 0x55);
      },
    };
  });

  // Eyebrows: the width of every pulse.
  [PIN.browLeft, PIN.browRight].forEach((pin, side) => {
    let rose = null;
    mcu.gpio[pin].addListener(() => {
      const now = began + sim.clock.nanos;
      if (high(pin)) rose ??= now;
      else if (rose !== null) { report.brows[side].push({ ms: rose / 1e6, us: (now - rose) / 1e3 }); rose = null; }
    });
  });
  mcu.adc.channelValues[0] = Math.round(2.5 / 3.3 * 4096); // 5 V, halved

  const usb = new USBCDC(mcu.usbCtrl);
  usb.onSerialData = (bytes) => { report.usb += Buffer.from(bytes).toString('latin1'); };
  const lights = watchLights(mcu, PIN.lights, report.strips, ns);

  board = { sim, mcu, ports, usb, lights, high, talks };
  watchdog.onWatchdogTrigger = () => { throw RESTART; };
}

// "Set line coding", as a Mac sends it when a program opens the port at this speed.
function openAt(baud) {
  const { mcu } = board, usb = mcu.usbCtrl, before = usb.onEndpointRead;
  usb.onEndpointRead = (endpoint, size) => {
    if (endpoint !== 0) return before(endpoint, size);
    if (size) usb.endpointReadDone(0, new Uint8Array([baud & 255, baud >> 8, 0, 0, 0, 0, 8]));
  };
  usb.sendSetupPacket(new Uint8Array([0x21, 0x20, 0, 0, 0, 0, 7, 0]));
}

const script_pi = script.pi.map(({ ms, hex }) => ({ ms, bytes: [...Buffer.from(hex, 'hex')] }));
let due = 0, sending = [], hung = false, opened = false, fromHead = [];
await start(null);
while (ms() < script.end) {
  try {
    ns += step(board.sim);
  } catch (e) {
    if (e !== RESTART) throw e;
    if (opened) { report.update = ms(); break; } // the boot ROM's own restart, into its USB drive
    report.watchdog.push(ms());
    if (report.watchdog.length > 3) break;
    await start(board.mcu.peripherals[0x40058].scratchData.slice());
    continue;
  }
  const { mcu, ports, high, talks } = board;
  board.lights(ns);

  // Pi to head. Never faster than the wire.
  while (script_pi.length && script_pi[0].ms <= ms()) {
    const { bytes } = script_pi.shift();
    if (!sending.length) due = ns + BYTE;
    sending.push(...bytes);
  }
  for (; sending.length && due <= ns; due += BYTE) {
    const b = sending.shift();
    if (talks(PIN.piRx)) ports[0].hear(b);
  }
  // Head to Pi.
  ports[0].send((b) => {
    if (!talks(PIN.piTx)) return;
    if (b) return void fromHead.push(b);
    report.pi.push({ ms: ms(), hex: Buffer.from([...fromHead, 0]).toString('hex') });
    fromHead = [];
  });
  // Head to servos, which it hears itself.
  ports[1].send((b) => {
    if (!talks(PIN.busTx) || !high(PIN.busSend)) return;
    onWire(b);
    if (talks(PIN.busRx)) ports[1].hear(b);
  });
  // Servos to head, unless it's still holding the wire.
  while (answer.length && answer[0].at <= ns) {
    const { b } = answer.shift();
    const clash = talks(PIN.busTx) || high(PIN.busSend);
    if (clash) report.talkedOver++;
    if (talks(PIN.busRx)) ports[1].hear(clash ? 0 : b);
  }

  if (!hung && ms() >= script.hang) { hung = true; hang(mcu); }
  if (!opened && ms() >= script.update) { opened = true; openAt(1200); }
}
for (const s of servos) { s.live(); report.servos.push([...new Uint8Array(s.r.buffer)]); }
fs.writeSync(1, JSON.stringify(report));
process.exit(0);
