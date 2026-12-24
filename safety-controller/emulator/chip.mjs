// An emulated Pico with a program in it, and a light strip to watch. Shared with the head's emulator.
import * as fs from 'node:fs';
import { pathToFileURL } from 'node:url';
import { Simulator } from 'rp2040js';
export { USBCDC } from 'rp2040js';

for (const name of ['warn', 'info', 'debug']) console[name] = () => {};

export async function chip(firmware, bootrom) {
  const { bootromB1 } = await import(pathToFileURL(bootrom));
  const sim = new Simulator();
  sim.rp2040.loadBootrom(bootromB1);
  sim.rp2040.flash.set(fs.readFileSync(firmware));
  sim.rp2040.core.PC = 0x10000000;
  return sim;
}

// Runs one instruction, or sleeps. Returns the nanoseconds it took.
export function step(sim) {
  const { core } = sim.rp2040;
  const ns = core.waiting ? Math.min(sim.clock.nanosToNextAlarm || 1000, 20000) : core.executeInstruction() * 8; // 125 MHz
  sim.clock.tick(ns);
  return ns;
}

// An instruction that jumps to itself.
export function hang(mcu) {
  new DataView(mcu.sram.buffer).setUint16(0x30000, 0xe7fe, true);
  mcu.core.PC = 0x20030000;
}

// The emulator runs its PIO on wall-clock time and gives it a queue half the real length when joined, so clock it
// here at 8 MHz and lengthen the queue as the chip would. `seen` gets each whole strip: { ms, bits }.
export function watchLights(mcu, pin, seen, began = 0) {
  const pio = mcu.pio[0], machine = pio.machines[0];
  pio.run = () => {};
  const longQueue = new machine.txFIFO.constructor(8);
  let due = began, now = began, rose = 0, fell = 0, bits = [];
  mcu.gpio[pin].addListener(() => {
    if (mcu.gpio[pin].value === 1) {
      if (now - fell > 50e3 && bits.length) { seen.push({ ms: fell / 1e6, bits: bits.join('') }); bits = []; }
      rose = now;
    } else {
      fell = now;
      if (rose) bits.push(now - rose > 560 ? 1 : 0);
    }
  });
  return (ns) => {
    if ((machine.shiftCtrl >>> 30) & 1) machine.txFIFO = longQueue;
    while (!pio.stopped && due <= ns) {
      const op = pio.instructions[machine.pc];
      now = due;
      pio.step();
      due += 125 * (machine.waiting ? 1 : 1 + ((op >> 8) & 15));
    }
  };
}
