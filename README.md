# uds-expert

UDS (Unified Diagnostic Services) expert skill for AI agents, covering ISO 14229, DoCAN (ISO 15765-2), and DoIP (ISO 13400) with focus on OTA firmware flashing.

## Install

```bash
npx skills add shyguochao/uds-expert
```

## Capabilities

| Capability | Description |
|---|---|
| Message Parsing | Decode raw hex bytes — service type, direction, all field meanings |
| Problem Diagnosis | Analyze NRC error codes, find root cause, provide fix steps |
| Efficiency Analysis | Extract STmin/BS/maxBlockLen from logs, calculate flash throughput, identify bottlenecks |
| ASC Log Analysis | Parse CANoe ASC logs, auto-discover UDS channel pairs, generate efficiency reports |
| Protocol Q&A | Answer questions on UDS services, Timing parameters, framing, DoIP connection flow |
| Code Review | Review Python/C/C++ UDS implementations for BSC errors, Timing issues, etc. |

## Trigger Scenarios

This skill activates when you need to:

1. Parse raw UDS hex bytes or message logs
2. Analyze NRC error codes to locate diagnostic issues
3. Analyze flashing efficiency parameters (STmin, BlockSize, maxBlockLength, flash rate)
4. Answer UDS/DoCAN/DoIP protocol questions
5. Review UDS-related code implementations
6. Troubleshoot UDS diagnostic errors during OTA upgrades
7. Parse CANoe ASC logs and generate flash efficiency reports

## Key Features

- **Auto CAN ID pair discovery**: Identifies request/response channel pairs via UDS SID pattern matching — no manual configuration needed, avoids the common OBD2 +0x08 assumption trap
- **Flash bottleneck analysis**: Distinguishes between transport-layer bottlenecks (STmin) and ECU Flash write speed bottlenecks
- **Built-in parse script**: `scripts/parse_uds.py` for batch UDS byte decoding
- **Reference docs**: Complete NRC table, ISO 14229 service structures, DoCAN/DoIP protocol details, OTA efficiency analysis guide

## Reference Docs

| Scenario | File |
|---|---|
| NRC error code analysis | `references/nrc-codes.md` |
| OTA flashing service structures ($34 $36 $37) | `references/iso14229-services.md` |
| P2/P2*/S3 Timing parameter analysis | `references/timing-params.md` |
| DoCAN STmin/BlockSize/CF flow | `references/docan-transport.md` |
| DoIP connection/NACK/efficiency | `references/doip-ref.md` |
| Flash efficiency bottleneck analysis / CAN ID auto-discovery | `references/efficiency-analysis.md` |

## Parse Script Usage

```bash
python3 uds-expert/scripts/parse_uds.py "03 7F 36 73 AA AA AA AA"
python3 uds-expert/scripts/parse_uds.py "30 00 01 AA AA AA AA AA"  # FC frame
python3 uds-expert/scripts/parse_uds.py --file trace.txt            # Batch parse
```

## License

MIT
