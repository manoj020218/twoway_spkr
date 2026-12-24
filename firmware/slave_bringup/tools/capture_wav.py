#!/usr/bin/env python3
"""Record the mic box through the board and save a WAV for Audacity (P1.4).

Close the PlatformIO monitor first (only one program can open the COM port).

  python capture_wav.py --port COM31 --seconds 3 --out mic_test.wav

Needs: pip install pyserial
"""
import argparse, base64, sys, time, wave
import serial


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', required=True, help='the C3 SuperMini USB port')
    ap.add_argument('--seconds', type=int, default=3, choices=[1, 2, 3])
    ap.add_argument('--out', default='mic_test.wav')
    a = ap.parse_args()

    with serial.Serial(a.port, 115200, timeout=1) as p:
        time.sleep(0.3)
        p.reset_input_buffer()
        p.write(f'rec {a.seconds}\r'.encode())
        rate = n = None
        data = bytearray()
        deadline = time.time() + a.seconds + 20
        while time.time() < deadline:
            line = p.readline().decode(errors='replace').strip()
            if line.startswith('WAV '):
                _, rate, n = line.split()
                rate, n = int(rate), int(n)
            elif line.startswith('B64 '):
                data += base64.b64decode(line[4:])
            elif line == 'B64END':
                break
            elif line.startswith('ERR'):
                print(line)
                return 1
        if rate is None or len(data) != n * 2:
            print(f'incomplete capture: got {len(data)} of {(n or 0) * 2} bytes')
            return 1

    with wave.open(a.out, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(data))
    print(f'saved {a.out}: {n} samples at {rate} Hz ({n / rate:.1f} s)')


if __name__ == '__main__':
    sys.exit(main())
