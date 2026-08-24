#!/usr/bin/env python3
# vim:tabstop=4 softtabstop=4 shiftwidth=4 textwidth=160 smarttab expandtab colorcolumn=160
#
# Copyright (C) 2026 Birte Kristina Friesel
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""n6705b-logger -- Data Logger for Keysight N6705B DC Power Analyzers

DESCRIPTION

n6705b-logger logs voltage and current readings provided by the SCPI / GPIB
interface of Keysight N6705B DC Power Analyzers. Data can be stored in text or
CSV files.

WARNING

This software is provided by the copyright holders and contributors "as is" and
any express or implied warranties, including, but not limited to, the implied
warranties of merchantability and fitness for a particular purpose are
disclaimed.  In no event shall the copyright holder or contributors be liable
for any direct, indirect, incidental, special, exemplary, or consequential
damages (including, but not limited to, procurement of substitute goods or
services; loss of use, data, or profits; or business interruption) however
caused and on any theory of liability, whether in contract, strict liability,
or tort (including negligence or otherwise) arising in any way out of the use
of this software, even if advised of the possibility of such damage.

OPTIONS
"""

import argparse
import pyvisa
import sys
import time


def wrap_write_channel(msg):
    if " " in msg:
        wrap_write(f"{msg}, (@{args.channel})")
    else:
        wrap_write(f"{msg} (@{args.channel})")


def wrap_write(msg):
    pa.write(msg)
    status = int(pa.query("*ESR?").strip())
    if status != 0:
        print(f"Error {status:02x} at '{msg}'", file=sys.stderr)
        if status & 0x04:
            print("  - Query Error: output buffer underrun or overrun", file=sys.stderr)
        if status & 0x08:
            print(
                "  - Device-Dependent Error: self-test or calibration error",
                file=sys.stderr,
            )
        if status & 0x10:
            print("  - Executior Error", file=sys.stderr)
        if status & 0x20:
            print("  - Command Error", file=sys.stderr)
        if status & 0x80:
            print("  - Power On", file=sys.stderr)

        err = pa.query("system:error?").strip()
        while err != '+0,"No error"':
            print(f"    {err}", file=sys.stderr)
            err = pa.query("system:error?").strip()
        pa.write(f"abort:elog (@{args.channel})")
        if args.voltage:
            pa.write(f"output off, (@{args.channel})")
        sys.exit(status)


def parse_args():
    parser = argparse.ArgumentParser(
        formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__
    )
    parser.add_argument(
        "--channel", metavar="CHANNEL", default=1, type=int, choices=[1, 2, 3, 4]
    )
    parser.add_argument(
        "--id", metavar="RESOURCE", default="TCPIP::131.173.38.95::INSTR", type=str
    )
    parser.add_argument(
        "--integration-time", metavar="SECONDS", default=0.02, type=float
    )
    parser.add_argument("--list-ids", action="store_true")
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--four-wire", action="store_true")
    parser.add_argument(
        "--mode",
        metavar="MODE",
        choices="PS4Q PS2Q PS1Q Battery Charger CCLoad CVLoad VMeter AMeter".split(),
    )
    parser.add_argument(
        "--quiet", action="store_true", help="Do not show interactive view on stdout"
    )
    parser.add_argument("--voltage", metavar="VOLT", type=float)
    parser.add_argument("--current-limit", metavar="AMPERE", type=float)
    parser.add_argument("--current-range", metavar="AMPERE", type=float)
    parser.add_argument(
        "--save", metavar="FILE", type=str, help="Save measurement data in FILE"
    )
    parser.add_argument(
        "duration", type=float, nargs="?", help="Measurement duration in seconds"
    )
    args = parser.parse_args()
    return args


if __name__ == "__main__":
    args = parse_args()

    channel = f"(@{args.channel})"

    rm = pyvisa.ResourceManager()

    if args.list_ids:
        for resource in rm.list_resources():
            print(resource)
        sys.exit(0)

    pa = rm.open_resource(args.id)

    pa.write("*CLS")

    if args.reset:
        pa.write("*RST")

    model = pa.query("*IDN?").strip()
    slot = pa.query(f"system:channel:model? {channel}").strip()
    serial = pa.query(f"system:channel:serial? {channel}").strip()

    if args.self_test:
        self_test_result = int(pa.query("*TST?").strip())
        if self_test_result == 0:
            print(f"{model} / {slot} {serial}: Self test OK")
        else:
            print(f"{model} / {slot} {serial}", file=sys.stderr)
            print("*** Self test FAILED ***", file=sys.stderr)
    else:
        print(f"{model} / {slot} {serial}")

    # display data
    wrap_write("disp:view meter1")
    # wrap_write("sense:function:current 1, (@1)")
    # wrap_write("sense:function:voltage 1, (@1)")

    # acquire data
    if args.mode:
        if args.mode == "PS1Q":
            wrap_write_channel("source:emulation PS1Q")
            wrap_write_channel("source:function voltage")
        elif args.mode == "AMeter":
            pass
        else:
            print(f"Mode {args.mode} is not supported yet", file=sys.stderr)
            sys.exit(1)

    wrap_write_channel("sense:elog:function:current 1")
    wrap_write_channel("sense:elog:function:voltage 1")

    if args.current_range:
        wrap_write_channel(f"sense:elog:current:range {args.current_range}")

    current_range = float(pa.query(f"sense:elog:current:range? (@{args.channel})"))
    print(f"Current range: {current_range} A")

    if args.four_wire:
        wrap_write_channel("voltage:sense:source external")
    else:
        wrap_write_channel("voltage:sense:source internal")

    if args.save is not None:
        output_handle = open(args.save, "w")
        if args.save.endswith(".csv"):
            print("voltage,current", file=output_handle)
        elif args.save.endswith(".json"):
            import json

            output = {
                "model": model,
                "slot": slot,
                "serial": serial,
                "mode": args.mode,
                "period": args.integration_time,
                "currentRange": current_range,
                "voltage": args.voltage,
                "currentLimit": args.current_limit,
                "fourWire": args.four_wire,
                "voltages": list(),
                "currents": list(),
            }
        else:
            print(f"# {model} / {slot} {serial}", file=output_handle)
            print(
                f"# Integration time (elog period): {args.integration_time} s",
                file=output_handle,
            )
            print(
                f"# ≙ Sample rate: {1 / args.integration_time} Hz", file=output_handle
            )
            print(f"# Current range: {current_range} A", file=output_handle)
            print("# Voltage[V] Current[A]", file=output_handle)
    else:
        import tempfile

        output_handle = tempfile.TemporaryFile("w")

    wrap_write_channel(f"sense:elog:period {args.integration_time}")
    wrap_write_channel("initiate:immediate:elog")
    wrap_write_channel("trigger:elog:immediate")

    if args.current_limit:
        wrap_write_channel(f"current:limit:positive {args.current_limit}")
    if args.voltage:
        wrap_write_channel(f"voltage {args.voltage}")
        wrap_write_channel("output on")

    done = False
    start_time = time.monotonic()

    try:
        while not done:
            time.sleep(min(args.integration_time * 10, 1))
            data = list(
                map(float, pa.query(f"fetch:elog? 4096, {channel}").strip().split(","))
            )
            for i in range(0, len(data), 2):
                if args.save and args.save.endswith(".csv"):
                    print(f"{data[i+1]},{data[i]}", file=output_handle)
                elif args.save and args.save.endswith(".json"):
                    output["currents"].append(data[i])
                    output["voltages"].append(data[i + 1])
                else:
                    print(f"{data[i+1]} {data[i]}", file=output_handle)
            if not args.quiet:
                print(f"\r\033[2K{data[-1]:2.8f} V  {data[-2]:2.8f} A", end="")
            if args.duration and time.monotonic() - start_time >= args.duration:
                done = True
    except KeyboardInterrupt:
        pass

    if args.save and args.save.endswith(".json"):
        json.dump(output, output_handle)

    output_handle.close()

    pa.write(f"abort:elog {channel}")
    if args.voltage:
        pa.write(f"output off, {channel}")
