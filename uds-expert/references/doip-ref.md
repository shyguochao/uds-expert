# ISO 13400 DoIP 参考

> DoIP = Diagnostics over IP，基于 ISO 13400-2

## 目录
1. [DoIP 架构概览](#doip-架构概览)
2. [通用消息头结构](#通用消息头结构)
3. [连接建立流程](#连接建立流程)
4. [诊断消息格式](#诊断消息格式)
5. [常用 Payload Type 速查](#常用-payload-type-速查)
6. [NACK 代码表](#nack-代码表)
7. [DoIP vs DoCAN 对比](#doip-vs-docan-对比)
8. [DoIP 刷写效率分析](#doip-刷写效率分析)

---

## DoIP 架构概览

```
 ┌──────────────────┐        TCP/UDP         ┌─────────────────────┐
 │   Tester / OTA   │◄──────────────────────►│   DoIP Gateway/ECU  │
 │  (External Test  │     Port 13400          │   (DoIP Entity)     │
 │   Equipment)     │                         │         │           │
 └──────────────────┘                         │    ┌────┴────┐      │
                                              │    │  ECU 1  │      │
                                              │    │  ECU 2  │      │
                                              │    │  ECU N  │      │
                                              └────┴─────────┴──────┘
```

**传输层**：
- UDP 13400：车辆发现、路由激活
- TCP 13400：诊断消息传输（可靠传输）

---

## 通用消息头结构

所有 DoIP 消息均以 8 字节通用头开始：

```
 0        1        2        3
 ┌────────┬────────┬────────┬────────┐
 │Protocol│Version │Inv Ver │        │  Bytes 0-3
 │Version │Inv(~V) │        │        │
 ├────────┴────────┼────────┴────────┤
 │  Payload Type (2 bytes, big-endian)│  Bytes 4-5
 ├───────────────────────────────────┤
 │  Payload Length (4 bytes, big-end)│  Bytes 6-9
 └───────────────────────────────────┘
 │  Payload (variable)               │  Bytes 10+
```

| 字段 | 字节 | 说明 |
|------|------|------|
| Protocol Version | 1 | 当前版本 0x02（ISO 13400-2:2012），0x03（2019） |
| Inverse Version | 1 | ~Protocol Version（取反校验） |
| Payload Type | 2 | 消息类型，见下表 |
| Payload Length | 4 | Payload 字节数（不含头部） |

---

## 连接建立流程

### Step 1：车辆发现（UDP 广播）

```
Tester ──── Vehicle Announcement Request (0x0003) ────► 255.255.255.255:13400
       ◄─── Vehicle Announcement (0x0004) ──────────── DoIP Entity
            含：VIN、EID（Entity ID）、GID（Group ID）、逻辑地址
```

### Step 2：TCP 连接建立

```
Tester ──── TCP connect ──────────────────────────────► DoIP Entity:13400
       ◄─── TCP SYN-ACK ────────────────────────────── DoIP Entity
```

### Step 3：路由激活（Routing Activation）

```
Tester ──── Routing Activation Request (0x0005) ─────► DoIP Entity
            SourceAddress: Tester 逻辑地址
            ActivationType: 0x00（default）
       ◄─── Routing Activation Response (0x0006) ─────
            ResponseCode: 0x10（成功）
```

### Step 4：诊断消息传输

路由激活成功后，可通过 TCP 发送 UDS 诊断消息（Payload Type 0x8001）。

---

## 诊断消息格式

### 诊断消息请求（Payload Type 0x8001）

```
DoIP Header (8 bytes)
├── Payload Type: 0x8001
└── Payload:
    ├── Source Address   (2 bytes)  ← Tester 逻辑地址
    ├── Target Address   (2 bytes)  ← 目标 ECU 逻辑地址
    └── UDS Message      (N bytes)  ← 完整 UDS PDU（无 ISO 15765-2 分帧）
```

**关键差异**：DoIP 中 UDS 消息**不需要** ISO 15765-2 分帧（SF/FF/CF/FC），TCP 层保证完整性。

### 诊断消息正确接收确认（Payload Type 0x8002）

```
DoIP Header
└── Payload:
    ├── Source Address   (2 bytes)
    ├── Target Address   (2 bytes)
    └── ACK Code         (1 byte)  ← 0x00 = confirmed
```

### 诊断消息负确认（Payload Type 0x8003）

```
DoIP Header
└── Payload:
    ├── Source Address   (2 bytes)
    ├── Target Address   (2 bytes)
    └── NACK Code        (1 byte)  ← 见 NACK 代码表
```

---

## 常用 Payload Type 速查

| Payload Type | 方向 | 名称 | 说明 |
|-------------|------|------|------|
| 0x0000 | — | Generic DoIP Header NACK | 头部格式错误响应 |
| 0x0001 | T→E | Vehicle Identification Request | 车辆发现请求 |
| 0x0002 | T→E | Vehicle Identification Request (EID) | 按 EID 发现 |
| 0x0003 | T→E | Vehicle Identification Request (VIN) | 按 VIN 发现 |
| 0x0004 | E→T | Vehicle Announcement / ID Response | 车辆响应 |
| 0x0005 | T→E | Routing Activation Request | 路由激活请求 |
| 0x0006 | E→T | Routing Activation Response | 路由激活响应 |
| 0x0007 | Both | Alive Check Request | 保活检查 |
| 0x0008 | Both | Alive Check Response | 保活响应 |
| 0x4001 | E→T | DoIP Entity Status Request | 实体状态请求 |
| 0x4002 | T→E | DoIP Entity Status Response | 实体状态响应 |
| 0x8001 | T→E | Diagnostic Message | UDS 诊断请求 |
| 0x8002 | E→T | Diagnostic Message Positive ACK | 诊断消息已接收确认 |
| 0x8003 | E→T | Diagnostic Message Negative ACK | 诊断消息拒绝 |

---

## NACK 代码表

### Generic Header NACK (Payload Type 0x0000)

| Code | 含义 | 常见原因 |
|------|------|---------|
| 0x00 | incorrectPatternFormat | 协议版本字节格式错误 |
| 0x01 | unknownPayloadType | 未知的 Payload Type |
| 0x02 | messageTooLarge | Payload 超过最大值 |
| 0x03 | outOfMemory | DoIP 实体内存不足 |
| 0x04 | invalidPayloadLength | Payload 长度与实际不符 |

### Routing Activation Response Codes

| Code | 含义 | 处理方式 |
|------|------|---------|
| 0x00 | deniedUnknownSourceAddress | 检查 Source Address 配置 |
| 0x01 | deniedAllSocketsRegistered | 所有连接已占用，断开其他连接 |
| 0x02 | deniedSourceAddressAlreadyActive | 该地址已有活跃连接 |
| 0x03 | deniedMissingAuthentication | 需要认证 |
| 0x04 | deniedRejectedConfirmation | — |
| 0x05 | deniedUnsupportedActivationType | 检查 ActivationType 值 |
| 0x10 | successfullyActivated | 成功，可开始发送诊断消息 |
| 0x11 | activatedConfirmationRequired | 需要额外确认步骤 |

### Diagnostic Message NACK Codes

| Code | 含义 | 处理方式 |
|------|------|---------|
| 0x02 | invalidSourceAddress | Tester 地址未注册 |
| 0x03 | unknownTargetAddress | 目标 ECU 逻辑地址未知 |
| 0x04 | diagnosticMessageTooLarge | UDS 消息超长 |
| 0x05 | outOfMemory | DoIP 实体内存不足 |
| 0x06 | targetUnreachable | 目标 ECU 不可达（下线） |
| 0x07 | unknownNetwork | 目标网络未知 |
| 0x08 | transportProtocolError | 传输层错误 |

---

## DoIP vs DoCAN 对比

| 特性 | DoCAN (ISO 15765-2) | DoIP (ISO 13400) |
|------|-------------------|-----------------|
| 物理层 | CAN / CAN FD | Ethernet (100/1000M) |
| 传输层 | — | TCP / UDP |
| 最大数据帧 | 8B (CAN) / 64B (CAN FD) | 无限制（TCP 分段） |
| UDS 分帧 | 需要 SF/FF/CF/FC | 不需要，TCP 保证完整性 |
| 典型吞吐 | 3~30 KB/s | 1~100 MB/s |
| 连接建立 | 无需额外步骤 | 需要路由激活 |
| 多 ECU 寻址 | 通过 CAN ID | 通过逻辑地址 |
| Timing 参数 | STmin, BS, N_Cr 等 | TCP keepalive, T_TCP_General_Inactivity |

---

## DoIP 刷写效率分析

### 理论吞吐上限

```
100M Ethernet：
  TCP 有效载荷约占 94%（减去以太帧/IP/TCP 头）
  DoIP 头 8 字节，诊断消息附加 4 字节（Source+Target Address）
  若每个 $36 Block = 0xFFE 字节（4094 字节有效数据）
  1s 可发 ~23000 帧
  理论吞吐 ≈ 23000 × 4094 / 1024 / 1024 ≈ ~89 MB/s
```

### 实际效率瓶颈

1. **ECU Flash 写入速度**：通常 50~500 KB/s，是主要瓶颈
2. **P2*Server 配置**：影响每个 $36 的等待时间
3. **TCP 往返时延**：车内 Ethernet 通常 < 1ms，影响较小
4. **DoIP 路由层转发延迟**：网关转发到目标 ECU 的附加延迟

### DoIP 效率指标汇总

当分析 DoIP 刷写日志时，关注：
- 路由激活响应时间
- 每个 $36 ACK（0x8002）到下一个 $36 发送的间隔
- $36 请求到 $76 正响应的 RTT
- 是否存在 Diagnostic Message NACK
