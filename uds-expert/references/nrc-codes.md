# NRC (Negative Response Code) 完整参考

> ISO 14229-1 Table A.1 — Negative Response Codes

## 目录
1. [通用 NRC 快速查表](#通用-nrc-快速查表)
2. [OTA 刷写高频 NRC 详细分析](#ota-刷写高频-nrc-详细分析)
3. [NRC 0x78 (responsePending) 专题](#nrc-0x78-responsepending-专题)
4. [按服务分类的 NRC 适用范围](#按服务分类的-nrc-适用范围)

---

## 通用 NRC 快速查表

| NRC | 名称 | 含义 | 常见触发原因 |
|-----|------|------|------------|
| 0x10 | generalReject | ECU 拒绝请求（通用） | 内部错误，ECU 无法处理 |
| 0x11 | serviceNotSupported | 不支持该服务 | 该 ECU 未实现此 SID |
| 0x12 | subFunctionNotSupported | 不支持该子功能 | subFunction 参数值非法 |
| 0x13 | incorrectMessageLengthOrInvalidFormat | 消息长度或格式错误 | 字节数不符合服务规范 |
| 0x14 | responseTooLong | 响应数据过长 | 请求数据量超过 ECU 能力 |
| 0x21 | busyRepeatRequest | ECU 繁忙，请重试 | ECU 正在处理其他请求 |
| 0x22 | conditionsNotCorrect | 条件不满足 | Session/Security 前置条件未达到 |
| 0x24 | requestSequenceError | 请求顺序错误 | 跳过了必要的前置步骤 |
| 0x25 | noResponseFromSubnetComponent | 子网节点无响应 | 网关转发时目标 ECU 离线 |
| 0x26 | failurePreventsExecution | 故障阻止执行 | ECU 存在阻止操作的活跃故障 |
| 0x31 | requestOutOfRange | 请求超出范围 | 地址/标识符/参数值越界 |
| 0x33 | securityAccessDenied | 安全访问被拒绝 | 未解锁或 Session 不匹配 |
| 0x35 | invalidKey | 密钥无效 | Seed/Key 算法计算错误 |
| 0x36 | exceededNumberOfAttempts | 超过最大尝试次数 | 连续安全解锁失败次数过多 |
| 0x37 | requiredTimeDelayNotExpired | 安全等待时间未到 | 触发了防暴力破解延迟机制 |
| 0x70 | uploadDownloadNotAccepted | 不接受上传/下载 | ECU 拒绝 $34/$35 请求 |
| 0x71 | transferDataSuspended | 数据传输挂起 | 传输过程中出现暂停 |
| 0x72 | generalProgrammingFailure | 刷写通用失败 | Flash 擦写/校验失败 |
| 0x73 | wrongBlockSequenceCounter | 块序列号错误 | BSC 不连续或从错误值开始 |
| 0x78 | requestCorrectlyReceivedResponsePending | 请求已接收，等待响应 | ECU 仍在处理，非错误 |
| 0x7E | subFunctionNotSupportedInActiveSession | 子功能在当前 Session 不支持 | 需切换到正确 Session |
| 0x7F | serviceNotSupportedInActiveSession | 服务在当前 Session 不支持 | 需切换到 programmingSession |

---

## OTA 刷写高频 NRC 详细分析

### NRC 0x22 — conditionsNotCorrect

**触发场景**：
- 尝试在 defaultSession 下执行 $34 RequestDownload
- SecurityAccess 未解锁就执行写操作
- ECU 电压过低或过高
- 未执行必要的 $28 CommunicationControl 或 $85 ControlDTCSetting

**排查步骤**：
1. 确认当前 Session：$10 02 是否成功响应 $50 02？
2. 确认安全解锁：$27 01 → $67 01 + seed → $27 02 + key → $67 02？
3. 检查是否需要先执行 $28 03 01（禁止非诊断报文）
4. 检查 ECU 供电电压（通常要求 9~16V）

---

### NRC 0x35 — invalidKey

**触发场景**：$27 sendKey 时 ECU 校验密钥失败

**排查步骤**：
1. 确认 Seed 字节顺序（大端/小端）是否与算法一致
2. 确认使用了正确的安全级别对应的算法
3. 确认 Seed 未过期（有些 ECU 每次 requestSeed 后需立刻 sendKey）
4. 检查 DWORD 拼接方式是否与 ECU 实现一致

**注意**：连续 3 次 0x35 通常触发 0x36（锁定），需等待或硬复位。

---

### NRC 0x73 — wrongBlockSequenceCounter

**BSC 规则**：
- 第一个 $36 CF 的 BSC = 0x01
- 每次递增 1，达到 0xFF 后回绕到 0x00
- ECU 期望值与实际值不匹配即返回 0x73

**排查步骤**：
1. 检查 Tester 侧 BSC 起始值是否为 0x01（而非 0x00）
2. 检查回绕逻辑（0xFF → 0x00 不是 0xFF → 0x01）
3. 检查是否在重传时未重置 BSC 到正确值
4. 检查 $34 响应后是否正确重置 BSC 计数器

---

### NRC 0x72 — generalProgrammingFailure

**常见原因**：
| 阶段 | 可能原因 |
|------|---------|
| $36 传输中 | Flash 写入失败，地址对齐问题 |
| $37 退出时 | CRC/Checksum 校验失败 |
| $31 擦除后 | Flash 擦除不完整 |
| 供电 | 刷写过程中电压跌落 |

**排查**：查看 $37 或 $31 routineResults 中是否有附加错误信息。

---

### NRC 0x70 — uploadDownloadNotAccepted

**常见原因**：
- 内存地址超出 ECU Flash 有效范围
- dataFormatIdentifier 中的压缩/加密方式 ECU 不支持
- 数据大小超过 ECU 可用 Flash 空间
- ECU 内部状态未就绪（未完成擦除）

---

## NRC 0x78 (responsePending) 专题

0x78 **不是错误**，是 ECU 告知 Tester "请求已收到，处理中，稍等"。

**响应格式**：`03 7F <reqSID> 78`

**处理规范**：
- Tester 收到 0x78 后必须重置 P2Client 定时器，等待最终响应（P2*Client，通常 5000ms）
- 可能连续收到多个 0x78（如大文件擦除期间）
- 最终响应为正响应或其他 NRC

**在 OTA 场景中的典型出现位置**：
- $31 01 FF 00（Flash Erase Routine）执行期间
- $37 RequestTransferExit 校验期间
- $31 checksum 验证例程执行期间

---

## 按服务分类的 NRC 适用范围

| 服务 | 常见 NRC |
|------|---------|
| $10 DSC | 0x12, 0x22, 0x7F |
| $27 SecurityAccess | 0x13, 0x22, 0x24, 0x33, 0x35, 0x36, 0x37 |
| $28 CommControl | 0x12, 0x22, 0x31 |
| $31 RoutineControl | 0x12, 0x22, 0x24, 0x31, 0x72, 0x78 |
| $34 RequestDownload | 0x13, 0x22, 0x31, 0x70 |
| $36 TransferData | 0x13, 0x71, 0x72, 0x73, 0x78 |
| $37 RequestTransferExit | 0x22, 0x72, 0x78 |
| $38 RequestFileTransfer | 0x13, 0x22, 0x31, 0x70 |
| $3E TesterPresent | 0x12, 0x7E |
| $85 ControlDTCSetting | 0x12, 0x22, 0x31 |
