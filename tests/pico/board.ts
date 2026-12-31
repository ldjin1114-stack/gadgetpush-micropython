/** Starts MicroPython for the Raspberry Pi Pico W in the emulator rp2040js, once, until the program ends or resets the board.
 *
 *  tsx board.ts <firmware.uf2> <files.img>
 *
 *  micropython.py next to this file prepares the files and calls it. The emulator has no Wi-Fi chip, so boot.py replaces
 *  the module socket with one that talks to the Bridge below, and that one opens real connections from this computer.
 *  Exit code 3: the program called machine.reset(). 0: it ended by itself.
 */
import fs from 'node:fs';
import net from 'node:net';
import { bootromB1 } from './bootrom.js';
import { loadUF2 } from './load-flash.js';
import { BasePeripheral } from '../src/peripherals/peripheral.js';
import { Simulator } from '../src/simulator.js';
import { USBCDC } from '../src/usb/cdc.js';
import { ConsoleLogger, LogLevel } from '../src/utils/logging.js';

const [firmware, files] = process.argv.slice(2);
const FILES_AT = 0x12c000; // MicroPython for the Pico W keeps its files in the last 848 KB of the flash
const NANOS = 8; // of one cycle at 125 MHz

const sim = new Simulator();
const { rp2040: mcu, clock } = sim;
mcu.logger = new ConsoleLogger(LogLevel.Error);
mcu.loadBootrom(bootromB1);
loadUF2(firmware, mcu);
const image = fs.readFileSync(files);
mcu.flash.set(image, FILES_AT);

let running = false;
let printed = '';

function end(code: number) {
  running = false;
  fs.writeFileSync(files, mcu.flash.subarray(FILES_AT, FILES_AT + image.length));
  process.stdout.write('', () => process.exit(code));
}

/** What the board reaches in place of the Wi-Fi chip, at 0x40070000. While it waits for the network the board stands still. */
class Bridge extends BasePeripheral {
  link?: net.Socket;
  open = 0;
  address = '';
  got: number[] = [];

  wait(done: () => boolean) {
    running = false;
    const started = Date.now();
    const look = () => {
      if (done() || Date.now() - started > 20000) {
        running = true;
        go();
      } else setTimeout(look, 2);
    };
    setTimeout(look, 0);
  }

  readUint32(offset: number) {
    if (offset === 0x04) return this.open; // 1: connected, 0: not, or the other side has closed
    if (offset === 0x08) return this.got.length;
    if (offset === 0x0c) return this.got.shift() ?? 0xffffffff;
    if (offset === 0x18) return Math.floor(Date.now() / 1000);
    return 0;
  }

  writeUint32(offset: number, value: number) {
    if (offset === 0x00 && value !== 10) this.address += String.fromCharCode(value);
    else if (offset === 0x00) {
      const [host, port] = this.address.split(' ');
      this.address = '';
      this.got = [];
      let settled = false;
      const link = (this.link = net.connect(Number(port), host));
      link.on('connect', () => ((this.open = 1), (settled = true)));
      link.on('data', (data) => this.link === link && data.forEach((b) => this.got.push(b)));
      const began = Date.now();
      let came = 0;
      link.on('data', (data) => (came += data.length));
      link.on('close', () => {
        if (process.env.SHOW) console.error(`closed: sent ${link.bytesWritten} got ${came} after ${Date.now() - began} ms, own ${this.link !== link}`);
      });
      link.on('close', () => this.link === link && ((this.open = 0), (settled = true)));
      link.on('error', () => 0);
      this.wait(() => settled);
    } else if (offset === 0x0c) this.link?.write(Uint8Array.of(value));
    else if (offset === 0x10) this.wait(() => this.got.length > 0 || !this.open);
    else if (offset === 0x14) {
      this.link?.destroy();
      this.link = undefined;
      this.open = 0;
      this.got = [];
    } else if (offset === 0x1c) {
      const char = String.fromCharCode(value);
      process.stdout.write(Uint8Array.of(value));
      printed = (printed + char).slice(-40);
      if (printed.endsWith('MPY: soft reboot') || printed.endsWith('\n>>> ')) end(0);
    }
  }
}
mcu.peripherals[0x40070] = new Bridge(mcu, 'BRIDGE');

/** Random bits, for the keys of a secure connection. The other registers say that it runs. */
class Oscillator extends BasePeripheral {
  readUint32(offset: number) {
    return offset === 0x1c ? Number(Math.random() < 0.5) : 0xffffffff;
  }
  writeUint32() {}
}
mcu.peripherals[0x40060] = new Oscillator(mcu, 'ROSC');

// The emulator does not write to its flash. These are the functions in the ROM that do it on a board.
const hooks = new Map<number, () => void>();
const { core } = mcu;
const rom: { [name: string]: () => void } = {
  IF: () => undefined, // connect the flash
  EX: () => undefined, // leave the mode in which programs run from it
  FC: () => undefined, // empty the cache
  CX: () => undefined, // and back
  RE: () => void mcu.flash.fill(0xff, core.registers[0], core.registers[0] + core.registers[1]),
  RP: () => {
    const [to, from, count] = core.registers;
    for (let i = 0; i < count; i++) mcu.flash[to + i] &= mcu.readUint8(from + i);
  },
};
for (let at = mcu.readUint16(0x14); mcu.readUint16(at); at += 4) {
  const code = mcu.readUint16(at);
  const work = rom[String.fromCharCode(code & 0xff, code >> 8)];
  if (work) hooks.set(mcu.readUint16(at + 2) & ~1, work);
}
if (hooks.size !== 6) throw new Error(`found ${hooks.size} of 6 functions in the ROM`);

const watchdog = mcu.peripherals[0x40058] as unknown as { reason: number; onWatchdogTrigger: () => void };
watchdog.onWatchdogTrigger = () => end(3);
if (process.env.AFTER_RESET) watchdog.reason = 2; // machine.reset() leaves this behind on a Pico

function go() {
  for (let i = 0; i < 1_000_000 && running; i++) {
    if (core.waiting) {
      const nanos = clock.nanosToNextAlarm;
      clock.tick(nanos);
      i += nanos / NANOS;
    } else {
      const work = core.PC < 0x4000 ? hooks.get(core.PC) : undefined;
      if (work) {
        work();
        core.PC = core.LR & ~1;
        clock.tick(NANOS);
      } else clock.tick(core.executeInstruction() * NANOS);
    }
  }
  if (running) setImmediate(go);
}

if (process.env.SHOW) {
  // what the board says over USB, and where it is after so many seconds
  new USBCDC(mcu.usbCtrl).onSerialData = (value) => void process.stderr.write(value);
  setTimeout(() => {
    const hex = (n: number) => (n >>> 0).toString(16);
    console.error(`\nstill running: pc ${hex(core.PC)} lr ${hex(core.LR)} waiting ${core.waiting} at ${clock.nanos / 1e9} s`);
    console.error('registers', [...core.registers].map(hex).join(' '));
    const back = [];
    for (let at = core.registers[13]; at < 0x20042000 && back.length < 24; at += 4) {
      const word = mcu.readUint32(at);
      if (word & 1 && word > 0x10000100 && word < 0x10100000) back.push(hex(word - 1));
    }
    console.error('callers', back.join(' '));
    const seen = new Map<string, number>();
    const read = mcu.readUint32.bind(mcu);
    const write = mcu.writeUint32.bind(mcu);
    const count = (what: string) => seen.set(what, (seen.get(what) ?? 0) + 1);
    mcu.readUint32 = (at: number) => {
      const value = read(at);
      if (at >>> 0 >= 0x40000000) count(`read ${hex(at)} = ${hex(value)} from ${hex(core.PC)}`);
      return value;
    };
    mcu.writeUint32 = (at: number, value: number) => {
      if (at >>> 0 >= 0x40000000) count(`write ${hex(at)} = ${hex(value)} from ${hex(core.PC)}`);
      write(at, value);
    };
    for (let i = 0; i < 300000 && !core.waiting; i++) clock.tick(core.executeInstruction() * NANOS);
    [...seen].sort((a, b) => b[1] - a[1]).slice(0, 25).forEach(([what, n]) => console.error(String(n).padStart(7), what));
    process.exit(9);
  }, 1000 * Number(process.env.SHOW));
}
core.PC = 0x10000000;
running = true;
go();
