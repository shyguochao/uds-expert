#!/usr/bin/env python3
"""
UDS Message Parser - uds-expert skill helper
Parses raw UDS bytes (hex string or space-separated) and outputs structured field analysis.

Usage:
    python3 parse_uds.py "02 10 03 AA AA AA AA AA"
    python3 parse_uds.py "0210031003"
    python3 parse_uds.py --file trace.txt   # parse first UDS frame from text
"""

import sys
import re
import argparse

# ─────────────────────────── Service ID definitions ───────────────────────────
SERVICE_NAMES = {
    0x10: "DiagnosticSessionControl",
    0x11: "ECUReset",
    0x14: "ClearDiagnosticInformation",
    0x19: "ReadDTCInformation",
    0x22: "ReadDataByIdentifier",
    0x23: "ReadMemoryByAddress",
    0x27: "SecurityAccess",
    0x28: "CommunicationControl",
    0x2E: "WriteDataByIdentifier",
    0x2F: "InputOutputControlByIdentifier",
    0x31: "RoutineControl",
    0x34: "RequestDownload",
    0x35: "RequestUpload",
    0x36: "TransferData",
    0x37: "RequestTransferExit",
    0x38: "RequestFileTransfer",
    0x3D: "WriteMemoryByAddress",
    0x3E: "TesterPresent",
    0x85: "ControlDTCSetting",
    0x86: "ResponseOnEvent",
    0x87: "LinkControl",
}

NRC_NAMES = {
    0x10: "generalReject",
    0x11: "serviceNotSupported",
    0x12: "subFunctionNotSupported",
    0x13: "incorrectMessageLengthOrInvalidFormat",
    0x14: "responseTooLong",
    0x21: "busyRepeatRequest",
    0x22: "conditionsNotCorrect",
    0x24: "requestSequenceError",
    0x25: "noResponseFromSubnetComponent",
    0x26: "failurePreventsExecutionOfRequestedAction",
    0x31: "requestOutOfRange",
    0x33: "securityAccessDenied",
    0x35: "invalidKey",
    0x36: "exceededNumberOfAttempts",
    0x37: "requiredTimeDelayNotExpired",
    0x70: "uploadDownloadNotAccepted",
    0x71: "transferDataSuspended",
    0x72: "generalProgrammingFailure",
    0x73: "wrongBlockSequenceCounter",
    0x78: "requestCorrectlyReceivedResponsePending",
    0x7E: "subFunctionNotSupportedInActiveSession",
    0x7F: "serviceNotSupportedInActiveSession",
}

SESSION_NAMES = {0x01: "defaultSession", 0x02: "programmingSession", 0x03: "extendedDiagnosticSession"}
RESET_TYPES = {0x01: "hardReset", 0x02: "keyOffOnReset", 0x03: "softReset"}
ROUTINE_TYPES = {0x01: "startRoutine", 0x02: "stopRoutine", 0x03: "requestRoutineResults"}
COMPRESSION_MAP = {0x0: "noCompression", 0x1: "zlib", 0x2: "lzma"}
ENCRYPTING_MAP = {0x0: "noEncryption", 0x1: "AES128", 0x2: "AES256"}


def parse_hex_string(raw: str) -> list[int]:
    """Accept '02 10 03 AA AA AA AA AA' or '021003AAAAAAAA' formats."""
    cleaned = raw.strip().replace(" ", "").replace(":", "").replace("-", "")
    if not re.match(r'^[0-9A-Fa-f]+$', cleaned):
        raise ValueError(f"Invalid hex string: {raw!r}")
    if len(cleaned) % 2 != 0:
        raise ValueError("Hex string has odd length")
    return [int(cleaned[i:i+2], 16) for i in range(0, len(cleaned), 2)]


def fmt_hex(val: int, width: int = 2) -> str:
    return f"0x{val:0{width}X}"


def decode_service(data: list[int]) -> dict:
    result = {"raw": " ".join(f"{b:02X}" for b in data), "frames": []}

    # Detect ISO 15765-2 frame type from first byte
    pci = data[0]
    frame_type = (pci >> 4) & 0xF

    if frame_type == 0x0:
        # Single Frame
        sf_dl = pci & 0x0F
        payload = data[1:1 + sf_dl]
        result["transport"] = {"type": "SingleFrame (SF)", "PCI": fmt_hex(pci), "SF_DL": sf_dl}
        result["uds_payload"] = payload
    elif frame_type == 0x1:
        # First Frame
        ff_dl = ((pci & 0x0F) << 8) | data[1]
        payload = data[2:]
        result["transport"] = {"type": "FirstFrame (FF)", "PCI": f"{fmt_hex(pci)} {fmt_hex(data[1])}", "FF_DL": ff_dl}
        result["uds_payload"] = payload
    elif frame_type == 0x2:
        # Consecutive Frame
        sn = pci & 0x0F
        result["transport"] = {"type": "ConsecutiveFrame (CF)", "PCI": fmt_hex(pci), "SN": sn}
        result["uds_payload"] = data[1:]
        result["note"] = "CF payload — not a complete UDS message"
        return result
    elif frame_type == 0x3:
        # Flow Control
        fs = pci & 0x0F
        bs = data[1]
        st_min = data[2]
        st_min_val = st_min if st_min <= 0x7F else (st_min - 0xF0) * 100  # µs
        st_unit = "ms" if st_min <= 0x7F else "µs"
        result["transport"] = {
            "type": "FlowControl (FC)",
            "FS": {0: "ContinueToSend", 1: "Wait", 2: "Overflow"}.get(fs, f"Reserved({fs})"),
            "BlockSize (BS)": bs,
            "STmin (raw)": fmt_hex(st_min),
            "STmin (value)": f"{st_min_val} {st_unit}",
        }
        result["note"] = "FC frame — no UDS service layer"
        return result
    else:
        result["transport"] = {"type": f"Unknown PCI nibble: {frame_type}"}
        result["uds_payload"] = data
        return result

    # ── Decode UDS layer ──────────────────────────────────────────────────────
    payload = result.get("uds_payload", [])
    if not payload:
        result["uds"] = {"error": "Empty UDS payload"}
        return result

    sid = payload[0]
    is_response = (sid & 0x40) != 0
    base_sid = sid & ~0x40 if is_response else sid
    service_name = SERVICE_NAMES.get(base_sid, f"Unknown({fmt_hex(base_sid)})")

    uds = {
        "SID": fmt_hex(sid),
        "direction": "Response (positive)" if is_response else "Request",
        "service": service_name,
    }

    # Negative Response
    if sid == 0x7F:
        req_sid = payload[1] if len(payload) > 1 else 0
        nrc = payload[2] if len(payload) > 2 else 0
        uds["direction"] = "Response (negative)"
        uds["requestSID"] = f"{fmt_hex(req_sid)} ({SERVICE_NAMES.get(req_sid, 'Unknown')})"
        uds["NRC"] = fmt_hex(nrc)
        uds["NRC_meaning"] = NRC_NAMES.get(nrc, "Unknown NRC")
        uds["suggestion"] = _nrc_suggestion(req_sid, nrc)
        result["uds"] = uds
        return result

    sub = payload[1] if len(payload) > 1 else None

    # Service-specific decoding
    if base_sid == 0x10 and sub is not None:
        uds["subFunction"] = fmt_hex(sub & 0x7F)
        uds["session"] = SESSION_NAMES.get(sub & 0x7F, f"Unknown({fmt_hex(sub & 0x7F)})")
        uds["suppressPosRsp"] = bool(sub & 0x80)

    elif base_sid == 0x11 and sub is not None:
        uds["resetType"] = RESET_TYPES.get(sub, fmt_hex(sub))

    elif base_sid == 0x27 and sub is not None:
        uds["subFunction"] = fmt_hex(sub)
        uds["type"] = "requestSeed" if sub % 2 == 1 else "sendKey"
        uds["securityLevel"] = f"Level {(sub + 1) // 2}"
        if not is_response and sub % 2 == 0 and len(payload) > 2:
            uds["key"] = " ".join(f"{b:02X}" for b in payload[2:])
        elif is_response and sub % 2 == 1 and len(payload) > 2:
            uds["seed"] = " ".join(f"{b:02X}" for b in payload[2:])

    elif base_sid == 0x31 and sub is not None:
        uds["routineControlType"] = ROUTINE_TYPES.get(sub, fmt_hex(sub))
        if len(payload) > 3:
            uds["routineIdentifier"] = f"{fmt_hex(payload[2])}{payload[3]:02X}"
        if len(payload) > 4:
            uds["routineOption"] = " ".join(f"{b:02X}" for b in payload[4:])

    elif base_sid == 0x34 and not is_response:
        if len(payload) >= 3:
            comp = (payload[1] >> 4) & 0xF
            enc = payload[1] & 0xF
            addr_and_len_fmt = payload[2]
            mem_size_len = (addr_and_len_fmt >> 4) & 0xF
            mem_addr_len = addr_and_len_fmt & 0xF
            uds["dataFormatIdentifier"] = fmt_hex(payload[1])
            uds["compressionMethod"] = COMPRESSION_MAP.get(comp, fmt_hex(comp))
            uds["encryptingMethod"] = ENCRYPTING_MAP.get(enc, fmt_hex(enc))
            uds["memoryAddressLen"] = mem_addr_len
            uds["memorySizeLen"] = mem_size_len
            if len(payload) >= 3 + mem_addr_len + mem_size_len:
                addr_bytes = payload[3:3 + mem_addr_len]
                size_bytes = payload[3 + mem_addr_len:3 + mem_addr_len + mem_size_len]
                uds["memoryAddress"] = "0x" + "".join(f"{b:02X}" for b in addr_bytes)
                uds["memorySize"] = int("".join(f"{b:02X}" for b in size_bytes), 16)
                uds["memorySizeHex"] = "0x" + "".join(f"{b:02X}" for b in size_bytes)

    elif base_sid == 0x34 and is_response:
        if len(payload) >= 2:
            length_format = payload[1]
            max_block_len_size = (length_format >> 4) & 0xF
            if len(payload) >= 2 + max_block_len_size:
                block_bytes = payload[2:2 + max_block_len_size]
                max_block = int("".join(f"{b:02X}" for b in block_bytes), 16)
                uds["lengthFormatIdentifier"] = fmt_hex(length_format)
                uds["maxNumberOfBlockLength"] = max_block
                uds["maxNumberOfBlockLengthHex"] = "0x" + "".join(f"{b:02X}" for b in block_bytes)

    elif base_sid == 0x36:
        if len(payload) > 1:
            uds["blockSequenceCounter"] = payload[1]
        if not is_response and len(payload) > 2:
            uds["transferDataLen"] = len(payload) - 2
            uds["transferDataPreview"] = " ".join(f"{b:02X}" for b in payload[2:min(10, len(payload))]) + (
                "..." if len(payload) > 10 else "")

    elif base_sid == 0x3E and sub is not None:
        uds["subFunction"] = fmt_hex(sub & 0x7F)
        uds["suppressPosRsp"] = bool(sub & 0x80)

    elif base_sid == 0x22 or base_sid == 0x2E:
        if len(payload) >= 3:
            did = (payload[1] << 8) | payload[2]
            uds["dataIdentifier"] = fmt_hex(did, 4)
        if base_sid == 0x2E and len(payload) > 3:
            uds["dataRecord"] = " ".join(f"{b:02X}" for b in payload[3:])

    elif base_sid == 0x19 and sub is not None:
        uds["subFunction"] = fmt_hex(sub)
        subfunc_names = {
            0x01: "reportNumberOfDTCByStatusMask",
            0x02: "reportDTCByStatusMask",
            0x03: "reportDTCSnapshotIdentification",
            0x04: "reportDTCSnapshotRecordByDTCNumber",
            0x06: "reportDTCExtendedDataRecordByDTCNumber",
            0x0A: "reportSupportedDTC",
        }
        uds["subFunctionName"] = subfunc_names.get(sub, "other")
        if len(payload) > 2:
            uds["statusMask"] = fmt_hex(payload[2])

    result["uds"] = uds
    return result


def _nrc_suggestion(req_sid: int, nrc: int) -> str:
    suggestions = {
        (0x27, 0x35): "Key calculation error — check seed/key algorithm and security level alignment",
        (0x27, 0x36): "Too many failed security access attempts — ECU may be locked; wait or reset",
        (0x27, 0x37): "Security delay active — wait for required time delay before retrying",
        (0x27, 0x33): "Security access denied — verify session is programmingSession before $27",
        (0x34, 0x22): "Conditions not correct — check ECU is in programmingSession and security unlocked",
        (0x34, 0x31): "Request out of range — check memory address and size validity",
        (0x34, 0x70): "Upload/download not accepted — ECU rejected download, verify preconditions",
        (0x36, 0x73): "Wrong block sequence counter — resend from correct BSC or restart transfer",
        (0x36, 0x72): "General programming failure — flash write error; check voltage and erase status",
        (0x36, 0x71): "Transfer data suspended — check network stability and retry",
        (0x37, 0x72): "General programming failure at exit — verify CRC/checksum of transferred data",
        (0x31, 0x22): "Conditions not correct for routine — check prerequisites (erase before program?)",
        (0x10, 0x22): "Conditions not correct — check if ECU allows session switch in current state",
        (None, 0x78): "Response pending (NRC 0x78) — ECU is still processing; wait for final response",
        (None, 0x21): "Busy, repeat request — back off and retry after a short delay",
        (None, 0x7F): "Service not supported in active session — switch to correct session first",
        (None, 0x7E): "Sub-function not supported in active session",
    }
    return suggestions.get((req_sid, nrc), suggestions.get((None, nrc), "Check service preconditions and session state"))


def print_result(result: dict, indent: int = 0):
    pad = "  " * indent
    for k, v in result.items():
        if isinstance(v, dict):
            print(f"{pad}{k}:")
            print_result(v, indent + 1)
        elif isinstance(v, list):
            vals = " ".join(f"{b:02X}" for b in v) if v and isinstance(v[0], int) else str(v)
            print(f"{pad}{k}: {vals}")
        else:
            print(f"{pad}{k}: {v}")


def main():
    parser = argparse.ArgumentParser(description="UDS Message Parser")
    parser.add_argument("hex", nargs="?", help="Hex string of UDS frame (with or without spaces)")
    parser.add_argument("--file", help="Text file containing hex frames (one per line)")
    args = parser.parse_args()

    if args.file:
        try:
            with open(args.file) as f:
                lines = [l.strip() for l in f if l.strip() and not l.startswith("#")]
            for i, line in enumerate(lines):
                print(f"\n{'='*60}")
                print(f"Frame {i+1}: {line}")
                print('='*60)
                try:
                    data = parse_hex_string(line)
                    print_result(decode_service(data))
                except Exception as e:
                    print(f"Parse error: {e}")
        except FileNotFoundError:
            print(f"File not found: {args.file}")
            sys.exit(1)
    elif args.hex:
        try:
            data = parse_hex_string(args.hex)
            print(f"\nParsing: {args.hex}")
            print("=" * 60)
            print_result(decode_service(data))
        except Exception as e:
            print(f"Parse error: {e}")
            sys.exit(1)
    else:
        parser.print_help()
        print("\nExamples:")
        print("  python3 parse_uds.py '02 10 03 AA AA AA AA AA'   # DSC to programmingSession")
        print("  python3 parse_uds.py '06 27 01 AA AA AA AA AA'   # SecurityAccess requestSeed")
        print("  python3 parse_uds.py '03 7F 36 73 AA AA AA AA'   # NRC wrongBlockSequenceCounter")
        print("  python3 parse_uds.py '10 14 00 AA AA AA AA AA'   # FF for RequestDownload")


if __name__ == "__main__":
    main()
