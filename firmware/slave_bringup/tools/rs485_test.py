#!/usr/bin/env python3
"""RS485 link test against the slave bring-up firmware (P1.6).

Wiring: PC USB-RS485 dongle A/B/GND  <->  board J6 A/B/G (or the breakout's A+/B-/GND).

  board:  485 echo         PC:  python rs485_test.py echo   --port COM7 [--frames 10000]
  board:  485 send 10000   PC:  python rs485_test.py listen --port COM7

Pass = 0 bad frames, 0 lost. Needs: pip install pyserial
"""
import argparse, os, sys, time
import serial

PAYLOAD = 32
FRAME_LEN = 2 + 2 + 1 + PAYLOAD + 2


def crc16(d):
    c = 0xFFFF
    for b in d:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c


def frame(seq, payload):
    body = bytes([0xA5, 0x5A, seq >> 8 & 0xFF, seq & 0xFF, len(payload)]) + payload
    c = crc16(body)
    return body + bytes([c >> 8, c & 0xFF])


def echo(port, n):
    ok = bad = lost = 0
    t0 = time.time()
    for seq in range(n):
        f = frame(seq & 0xFFFF, os.urandom(PAYLOAD))
        port.reset_input_buffer()
        port.write(f)
        back = port.read(len(f))
        if len(back) < len(f):
            lost += 1
        elif back != f:
            bad += 1
        else:
            ok += 1
        if seq % 500 == 499:
            print(f'{seq + 1}/{n}  ok={ok} bad={bad} lost={lost}')
    dt = time.time() - t0
    print(f'\nRESULT echo: {ok} ok, {bad} corrupted, {lost} lost of {n} in {dt:.1f} s  ->  {"PASS" if ok == n else "FAIL"}')


def listen(port, seconds):
    buf = bytearray()
    good = bad = 0
    last = None
    gaps = 0
    t_end = time.time() + seconds
    while time.time() < t_end:
        buf += port.read(256)
        while len(buf) >= FRAME_LEN:
            i = buf.find(b'\xA5\x5A')
            if i < 0:
                buf.clear()
                break
            if i:
                del buf[:i]
                continue
            if len(buf) < FRAME_LEN:
                break
            f = bytes(buf[:FRAME_LEN])
            if f[4] == PAYLOAD and crc16(f[:-2]) == (f[-2] << 8 | f[-1]):
                seq = f[2] << 8 | f[3]
                if last is not None and seq != (last + 1) & 0xFFFF:
                    gaps += 1
                last = seq
                good += 1
                del buf[:FRAME_LEN]
            else:
                bad += 1
                del buf[:2]
        if good and good % 500 == 0:
            print(f'good={good} bad={bad} sequence gaps={gaps}', end='\r')
    print(f'\nRESULT listen: {good} good frames, {bad} bad, {gaps} sequence gaps  ->  '
          f'{"PASS" if good and not bad and not gaps else "FAIL"}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['echo', 'listen'])
    ap.add_argument('--port', required=True)
    ap.add_argument('--baud', type=int, default=250000)
    ap.add_argument('--frames', type=int, default=10000, help='echo: frames to send')
    ap.add_argument('--seconds', type=int, default=210, help='listen: how long (10000 frames = 200 s)')
    a = ap.parse_args()
    with serial.Serial(a.port, a.baud, timeout=0.1) as p:
        echo(p, a.frames) if a.mode == 'echo' else listen(p, a.seconds)


if __name__ == '__main__':
    sys.exit(main())
