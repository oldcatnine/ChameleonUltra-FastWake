"""Verify a Chameleon Ultra v2.3.0 application-only DFU ZIP. Requires cryptography."""

import argparse
import hashlib
import json
import re
import struct
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils

# firmware/application/application.ld, excluding the SoftDevice and bootloader.
FLASH, FLASH_END = 0x27000, 0xF3000
RAM, RAM_END = 0x20002AE8, 0x20038000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique_object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate DFU manifest key")
    return result


def read_package(path):
    names = {"bin_file": "application.bin", "dat_file": "application.dat"}
    limits = {"manifest.json": 4096, names["bin_file"]: FLASH_END - FLASH, names["dat_file"]: 512}
    with ZipFile(path) as archive:
        require(sorted(archive.namelist()) == sorted(limits), "expected application-only ZIP")
        for name, limit in limits.items():
            require(archive.getinfo(name).file_size <= limit, f"{name} exceeds size limit")
        manifest = json.loads(archive.read("manifest.json"), object_pairs_hook=unique_object)
        require(manifest == {"manifest": {"application": names}}, "unexpected DFU manifest")
        return archive.read(names["bin_file"]), archive.read(names["dat_file"])


def uint(data, pos):
    value = 0
    for n in range(5):
        require(pos < len(data), "truncated protobuf integer")
        byte = data[pos]
        pos += 1
        value |= (byte & 127) << (7 * n)
        if byte < 128:
            require(value <= 0xFFFFFFFF, "oversized protobuf integer")
            return value, pos
    raise ValueError("invalid protobuf integer")


def fields(data, integers=(), blobs=()):
    """Decode only the singular fields and single packed sd_req in this DFU profile."""
    result = {}
    pos = 0
    while pos < len(data):
        key, pos = uint(data, pos)
        field, wire = divmod(key, 8)
        require(field not in result, "duplicate DFU field")
        value, pos = uint(data, pos)
        if wire == 0 and field in integers:
            result[field] = value
        elif wire == 2 and field in blobs:
            require(pos + value <= len(data), "truncated DFU field")
            result[field] = data[pos:pos + value]
            pos += value
        else:
            raise ValueError(f"unexpected DFU field {field} or wire type {wire}")
    return result


def verify_signature(source, payload, signature):
    match = re.search(r"\bpk\[64\]\s*=\s*\{([^}]+)\}", source.read_text(encoding="utf-8"))
    require(match, "DFU public key not found")
    raw = bytes(int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]{2})\b", match[1]))
    require(len(raw) == len(signature) == 64, "bad public key or signature size")

    # Nordic stores the two 256-bit integers in each pair in little-endian order.
    def pair(b):
        return int.from_bytes(b[:32], "little"), int.from_bytes(b[32:], "little")

    key = ec.EllipticCurvePublicNumbers(*pair(raw), ec.SECP256R1()).public_key()
    try:
        key.verify(utils.encode_dss_signature(*pair(signature)), payload, ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        raise ValueError("invalid DFU signature") from None


def verify_dat(dat, image, version, public_key):
    # nrf52_sdk/components/libraries/bootloader/dfu/dfu-cc.proto.
    # Verify the original InitCommand bytes, not a re-encoded protobuf.
    packet = fields(dat, blobs=(2,))
    signed = fields(packet[2], integers=(2,), blobs=(1, 3))
    command = fields(signed[1], integers=(1,), blobs=(2,))
    require(signed[2] == 0 and command[1] == 1, "expected ECDSA P-256 signed INIT")
    verify_signature(public_key, command[2], signed[3])
    init = fields(command[2], integers=(1, 2, 4, 5, 6, 7, 9), blobs=(3, 8, 10))
    require(init[1] == version, f"DFU version {init[1]} differs from expected {version}")
    require(init[2] == 0 and init[3] == b"\x80\x02", "expected Ultra HW 0, S140 0x0100")
    require(init[4] == 0 and not any(init.get(i) for i in (5, 6, 9)), "expected release app only")
    require(init[7] == len(image), "application size mismatch")
    digest = fields(init[8], integers=(1,), blobs=(2,))
    require(digest[1] == 3 and digest[2][::-1] == hashlib.sha256(image).digest(), "SHA-256 hash mismatch")
    if 10 in init:
        boot = fields(init[10], integers=(1,), blobs=(2,))
        require(boot == {1: 1, 2: b""}, "expected generated CRC boot validation")


def verify_hex(path, image, reset):
    """Compare every byte of the contiguous application emitted by GNU objcopy."""
    offset = cursor = 0
    eof = False
    for number, line in enumerate(path.read_text(encoding="ascii").splitlines(), 1):
        error = f"invalid Intel HEX at line {number}"
        require(not eof and line.startswith(":"), error)
        record = bytes.fromhex(line[1:])
        require(len(record) >= 5 and len(record) == record[0] + 5 and sum(record) % 256 == 0, error)
        size, addr, kind = struct.unpack_from(">BHB", record)
        data = record[4:-1]
        if kind == 0:
            require(offset + addr == FLASH + cursor, f"unexpected HEX address on line {number}")
            require(data == image[cursor:cursor + size], f"HEX data mismatch on line {number}")
            cursor += size
            continue
        require(addr == 0, error)
        if kind == 1 and size == 0:
            eof = True
        elif kind in (2, 4) and size == 2:
            offset = int.from_bytes(data, "big") << (4 if kind == 2 else 16)
        elif kind in (3, 5) and size == 4:
            segment, pc = struct.unpack(">HH", data)
            entry = (segment << (4 if kind == 3 else 16)) + pc
            require(entry == reset, "HEX entry point mismatch")
        else:
            raise ValueError(error)
    require(eof and cursor == len(image), "incomplete Intel HEX")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--version", type=int, required=True, help="expected numeric DFU application version")
    parser.add_argument("--upstream", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--hex", type=Path, help="cross-check against the application HEX")
    parser.add_argument("--bin", type=Path, help="cross-check against the application BIN")
    args = parser.parse_args()
    try:
        image, dat = read_package(args.zip)
        verify_dat(dat, image, args.version, args.upstream / "firmware/bootloader/src/dfu_public_key.c")
        require(len(image) >= 8 and len(image) % 4 == 0, "invalid application size")
        sp, reset = struct.unpack_from("<II", image)
        require(RAM < sp <= RAM_END and sp % 8 == 0, "invalid initial stack pointer")
        require(reset & 1 and FLASH + 8 <= reset < FLASH + len(image), "invalid Thumb reset vector")
        if args.bin:
            require(args.bin.read_bytes() == image, "external BIN mismatch")
        if args.hex:
            verify_hex(args.hex, image, reset)
    except KeyError as error:
        parser.error(f"missing required DFU field {error}")
    except (BadZipFile, OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))
    print(f"Verified Ultra app signature and SHA-256, HW=0 SD=0x0100 version={args.version}")
    print(f"size={len(image)} SP={sp:#x} reset={reset:#x} SHA256={hashlib.sha256(image).hexdigest()}")
    if args.hex and args.bin:
        print("HEX and BIN match package")


if __name__ == "__main__":
    main()
