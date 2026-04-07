# ISO 14229-1 OTA 刷写相关服务结构参考

> 重点覆盖 OTA 升级流程涉及的 UDS 服务：$27 $28 $31 $34 $36 $37 $38 $3E $85

## 目录
1. [标准 OTA 刷写流程概览](#标准-ota-刷写流程概览)
2. [$10 DiagnosticSessionControl](#10-diagnosticsessioncontrol)
3. [$27 SecurityAccess](#27-securityaccess)
4. [$28 CommunicationControl](#28-communicationcontrol)
5. [$31 RoutineControl](#31-routinecontrol)
6. [$34 RequestDownload](#34-requestdownload)
7. [$36 TransferData](#36-transferdata)
8. [$37 RequestTransferExit](#37-requesttransferexit)
9. [$38 RequestFileTransfer](#38-requestfiletransfer)
10. [$3E TesterPresent](#3e-testerpresent)
11. [$85 ControlDTCSetting](#85-controldtcsetting)
12. [$11 ECUReset](#11-ecureset)

---

## 标准 OTA 刷写流程概览

```
Tester                                    ECU
  │── $10 02 (进入 programmingSession) ──► │
  │◄── $50 02 ─────────────────────────── │
  │── $85 02 (关闭 DTC 记录) ───────────► │
  │── $28 03 01 (禁止非诊断通信) ────────► │
  │── $27 01 (requestSeed) ─────────────► │
  │◄── $67 01 + Seed ──────────────────── │
  │── $27 02 (sendKey) ─────────────────► │
  │◄── $67 02 ────────────────────────── │
  │── $31 01 FF 00 (Erase Routine) ─────► │  [可能 0x78 响应]
  │◄── $71 01 FF 00 ───────────────────── │
  │── $34 (RequestDownload) ────────────► │
  │◄── $74 + maxBlockLen ───────────────── │
  │── $36 01 + data (BSC=0x01) ─────────► │
  │◄── $76 01 ────────────────────────── │
  │── $36 02 + data ────────────────────► │
  │◄── $76 02 ────────────────────────── │
  │     ... (循环直到所有数据传完) ...      │
  │── $37 (RequestTransferExit) ────────► │  [可能 0x78 响应]
  │◄── $77 ────────────────────────────── │
  │── $31 01 02 09 (Checksum Check) ────► │  [可能 0x78 响应]
  │◄── $71 01 02 09 ───────────────────── │
  │── $11 01 (ECU Reset) ───────────────► │
```

---

## $10 DiagnosticSessionControl

**请求格式**：
```
[PCI] 10 [subFunction]
```

| 字段 | 字节 | 取值 | 说明 |
|------|------|------|------|
| SID | 1 | 0x10 | — |
| subFunction | 1 | 0x01=default / 0x02=programming / 0x03=extended | Bit7=suppressPosRsp |

**正响应格式**：`50 [subFunction] [P2Server_max_H] [P2Server_max_L] [P2Star_H] [P2Star_L]`

| 字段 | 含义 |
|------|------|
| P2Server_max | ECU 正常响应超时（ms），通常 25~50ms |
| P2*Server | NRC 0x78 后的扩展等待超时（ms），通常 5000ms |

---

## $27 SecurityAccess

**请求 Seed**：
```
[PCI] 27 [level*2-1]
```
**发送 Key**：
```
[PCI] 27 [level*2] [key bytes...]
```

| 安全级别 | requestSeed subFunc | sendKey subFunc |
|---------|-------------------|----------------|
| Level 1 | 0x01 | 0x02 |
| Level 2 | 0x03 | 0x04 |

**正响应（Seed）**：`67 01 [seed bytes...]`
**正响应（Key OK）**：`67 02`

**典型算法（示例）**：
```python
# 常见简单算法示例（实际项目以 ECU 供应商规范为准）
def calculate_key(seed: bytes, level: int) -> bytes:
    mask = 0xDEADBEEF  # 项目相关
    seed_int = int.from_bytes(seed, 'big')
    key = seed_int ^ mask
    return key.to_bytes(len(seed), 'big')
```

---

## $28 CommunicationControl

**请求格式**：
```
[PCI] 28 [controlType] [communicationType]
```

| controlType | 含义 |
|-------------|------|
| 0x00 | enableRxAndTx |
| 0x01 | enableRxAndDisableTx |
| 0x02 | disableRxAndEnableTx |
| 0x03 | disableRxAndTx |

| communicationType | 含义 |
|------------------|------|
| 0x01 | normalCommunicationMessages |
| 0x02 | nmCommunicationMessages |
| 0x03 | networkManagementCommunicationMessages |

**OTA 典型用法**：`28 03 01`（禁止所有应用层通信，只保留诊断）

---

## $31 RoutineControl

**请求格式**：
```
[PCI] 31 [routineControlType] [routineIdentifier H] [routineIdentifier L] [option...]
```

| routineControlType | 含义 |
|-------------------|------|
| 0x01 | startRoutine |
| 0x02 | stopRoutine |
| 0x03 | requestRoutineResults |

**OTA 常用 Routine Identifier**：

| Identifier | 用途 |
|-----------|------|
| 0xFF 00 | Flash Erase (擦除，需附加地址和长度参数) |
| 0x02 09 | CheckProgrammingDependencies |
| 0x02 0F | CheckMemory / Checksum Verification |
| 0x01 02 | SoftwareUpdate Check |
| 0xF0 01 | Check Programming Preconditions |

**Flash Erase 请求示例**（含地址和长度）：
```
[PCI] 31 01 FF 00 [memAddrBytes...] [memSizeBytes...]
```

---

## $34 RequestDownload

**请求格式**：
```
[PCI] 34 [dataFormatIdentifier] [addressAndLengthFormatIdentifier] [memoryAddress...] [memorySize...]
```

| 字段 | 含义 |
|------|------|
| dataFormatIdentifier | 高4位=压缩方式，低4位=加密方式；0x00=无压缩无加密 |
| addressAndLengthFormatIdentifier | 高4位=memorySize字节数，低4位=memoryAddress字节数 |
| memoryAddress | Flash 目标地址（大端） |
| memorySize | 待写入数据总字节数（大端） |

**压缩方式（高4位）**：

| 值 | 含义 |
|----|------|
| 0x0 | 无压缩 |
| 0x1 | zlib/deflate |

**正响应格式**：
```
74 [lengthFormatIdentifier] [maxNumberOfBlockLength...]
```

| 字段 | 含义 |
|------|------|
| lengthFormatIdentifier | 高4位=maxNumberOfBlockLength 字节数 |
| maxNumberOfBlockLength | 每个 $36 帧允许携带的最大数据字节数（含 SID + BSC） |

**效率计算**：
```
实际每帧数据字节 = maxNumberOfBlockLength - 2  (减去 SID 0x36 和 BSC 各1字节)
总帧数 ≈ ceil(totalSize / (maxNumberOfBlockLength - 2))
```

---

## $36 TransferData

**请求格式**：
```
[PCI] 36 [blockSequenceCounter] [transferData...]
```

| 字段 | 含义 |
|------|------|
| blockSequenceCounter (BSC) | 从 0x01 开始，每帧递增，0xFF 后回绕到 0x00 |
| transferData | 实际固件数据，最大长度 = maxNumberOfBlockLength - 2 |

**正响应**：`76 [BSC]`

**效率关键参数**（在 DoCAN 场景）：
- STmin：连续帧最小间隔（FC 帧中定义）
- BlockSize (BS)：发送多少个 CF 后等待下一个 FC
- 刷写速率 = (数据量) / (总时间) = f(STmin, BS, 网络负载)

**刷写速率估算公式**：
```
单帧数据量 = maxBlockLen - 2 (bytes)
单帧时间 ≈ STmin + 传输延迟
吞吐率 ≈ 单帧数据量 / 单帧时间
```

---

## $37 RequestTransferExit

**请求格式**：`[PCI] 37 [transferRequestParameterRecord...]`（可选附加参数，如 CRC）

**正响应**：`77 [transferResponseParameterRecord...]`

**注意**：某些 ECU 在 $37 响应前执行 Flash CRC/Checksum 校验，可能触发 NRC 0x78。

---

## $38 RequestFileTransfer

**请求格式**：
```
[PCI] 38 [modeOfOperation] [filePathAndNameLength H] [filePathAndNameLength L] [filePathAndName...] [dataFormatIdentifier] [fileSizeParameterLength] [fileSizeUncompressed...] [fileSizeCompressed...]
```

| modeOfOperation | 含义 |
|----------------|------|
| 0x01 | addFile |
| 0x02 | deleteFile |
| 0x03 | replaceFile |
| 0x04 | readFile |
| 0x05 | readDir |

**正响应**：`78 [lengthFormatIdentifier] [maxBlockLen...] [fileSizeOrDirInfoLen H] [fileSizeOrDirInfoLen L]`

---

## $3E TesterPresent

**请求格式**：`[PCI] 3E [subFunction]`

| subFunction | 含义 |
|-------------|------|
| 0x00 | 正常 TesterPresent，期望响应 |
| 0x80 | suppressPosRspMsgIndicationBit，不期望正响应 |

**S3Server**：ECU 等待 Tester 的最大超时（通常 5000ms），超时后 ECU 自动退出非 default Session。

**OTA 实践**：后台任务周期性发送 `3E 80`（每 2000ms），保持 Session 活跃。

---

## $85 ControlDTCSetting

**请求格式**：`[PCI] 85 [DTCSettingType] [DTCGroupType...]`

| DTCSettingType | 含义 |
|---------------|------|
| 0x01 | on（恢复 DTC 记录） |
| 0x02 | off（禁止 DTC 记录） |

**OTA 用法**：进入刷写前发送 `85 02`，刷写完成后发送 `85 01`。

---

## $11 ECUReset

**请求格式**：`[PCI] 11 [resetType]`

| resetType | 含义 |
|-----------|------|
| 0x01 | hardReset |
| 0x02 | keyOffOnReset |
| 0x03 | softReset |

**OTA 用法**：刷写验证通过后，发送 `11 01` 触发 ECU 重启并激活新固件。
