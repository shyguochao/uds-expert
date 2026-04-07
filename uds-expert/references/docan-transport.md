# ISO 15765-2 DoCAN 传输层参考

> DoCAN = Diagnostics over CAN，基于 ISO 15765-2

## 目录
1. [帧类型与 PCI 结构](#帧类型与-pci-结构)
2. [完整传输流程](#完整传输流程)
3. [Flow Control 参数详解](#flow-control-参数详解)
4. [效率分析与优化](#效率分析与优化)
5. [常见问题诊断](#常见问题诊断)
6. [CAN FD 扩展说明](#can-fd-扩展说明)

---

## 帧类型与 PCI 结构

### Single Frame (SF) — PCI Nibble = 0x0

```
Byte 0       Byte 1..N
[0x0 | DL]   [UDS Data...]
```

| 字段 | 位 | 说明 |
|------|-----|------|
| Frame Type | [7:4] = 0x0 | SF 标识 |
| SF_DL | [3:0] | UDS 有效数据长度（1~7 bytes） |

**适用**：UDS 数据 ≤ 7 字节时使用（标准 CAN）

### First Frame (FF) — PCI Nibble = 0x1

```
Byte 0         Byte 1         Byte 2..7
[0x1 | DL_H]  [DL_L]         [UDS Data 前6字节]
```

| 字段 | 说明 |
|------|------|
| FF_DL | 两字节合并，完整 UDS 消息总长度（8~4095 bytes） |
| 首帧数据 | 携带前 6 字节 UDS 数据 |

**扩展 FF_DL**（数据 > 4095 字节时）：
```
Byte 0    Byte 1    Byte 2..5           Byte 6..7
[0x10]    [0x00]    [FF_DL 4字节大端]   [数据前2字节]
```

### Consecutive Frame (CF) — PCI Nibble = 0x2

```
Byte 0          Byte 1..7
[0x2 | SN]      [UDS Data 7字节]
```

| 字段 | 说明 |
|------|------|
| SN | Sequence Number，从 0x1 开始，0xF 后回绕到 0x0 |

**注意**：CF 的 SN 与 UDS $36 的 BSC 是不同概念：
- CF SN：网络层，控制帧顺序（0-F 回绕）
- BSC：UDS 层，控制数据块计数（0x01-0xFF 回绕到0x00）

### Flow Control (FC) — PCI Nibble = 0x3

```
Byte 0          Byte 1         Byte 2
[0x3 | FS]      [BlockSize]    [STmin]
```

| 字段 | 说明 |
|------|------|
| FS (FlowStatus) | 0=ContinueToSend, 1=Wait, 2=Overflow |
| BlockSize (BS) | 发送方在收到下一个 FC 前最多发送的 CF 数量；0=无限制 |
| STmin | 连续帧最小发送间隔 |

---

## 完整传输流程

### 多帧传输时序

```
Sender (Tester)                    Receiver (ECU)
     │──── FF (首帧，含总长) ────►│
     │◄─── FC (BS=5, STmin=1ms) ──│  ← ECU 告知传输参数
     │──── CF SN=1 ───────────────►│  ┐
     │──── CF SN=2 ───────────────►│  │ STmin 间隔
     │──── CF SN=3 ───────────────►│  │ 发送 BS 个 CF
     │──── CF SN=4 ───────────────►│  │ 后等待下一个 FC
     │──── CF SN=5 ───────────────►│  ┘
     │◄─── FC (BS=5, STmin=1ms) ──│  ← 继续
     │──── CF SN=6 ───────────────►│
     │     ...直到所有 CF 发完      │
     │◄─── UDS 响应（正/负） ──────│
```

### 接收方超时处理

| 超时 | 说明 | 典型值 |
|------|------|--------|
| N_Bs | Sender 发 FF 后等待第一个 FC 的超时 | 1000 ms |
| N_Cr | Receiver 等待下一个 CF 的超时 | 1000 ms |
| N_As | Sender 确认帧发送完成的超时 | 25 ms |
| N_Ar | Receiver 确认帧发送完成的超时 | 25 ms |

---

## Flow Control 参数详解

### BlockSize (BS)

| 值 | 含义 | 适用场景 |
|----|------|---------|
| 0x00 | 无限制，接收方不再发 FC，发送方发完所有 CF | 高吞吐刷写，推荐值 |
| 0x01~0xFE | 每发 N 个 CF 等一次 FC | ECU 缓冲区受限 |
| 0xFF | Reserved | — |

**刷写建议**：BS=0 可最大化吞吐，但要求 ECU 有足够缓冲区。

### STmin（连续帧最小间隔）

| 值范围 | 单位 | 说明 |
|--------|------|------|
| 0x00 | — | 0 ms（无间隔，尽快发送） |
| 0x01~0x7F | ms | 1~127 ms |
| 0x80~0xF0 | — | Reserved |
| 0xF1~0xF9 | 100 µs | 100~900 µs（高速传输） |
| 0xFA~0xFF | — | Reserved |

**解码示例**：
```python
def decode_stmin(raw: int) -> str:
    if raw <= 0x7F:
        return f"{raw} ms"
    elif 0xF1 <= raw <= 0xF9:
        return f"{(raw - 0xF0) * 100} µs"
    else:
        return f"Reserved (0x{raw:02X})"
```

---

## 效率分析与优化

### 刷写速率计算（CAN 500kbps）

```
理论 CAN 帧速率（500kbps 标准帧）：
  帧长 = 111 bits（8字节数据）
  帧率 ≈ 500000 / 111 ≈ 4500 帧/秒

每个 CF 携带 7 字节有效数据
STmin = 0ms, BS = 0 时：
  吞吐 ≈ 4500 × 7 / 1024 ≈ 30.7 KB/s（理论上限）

实际受限因素：
  - P2Server（ECU 每个 $36 响应时间）
  - 总线负载（其他节点报文）
  - maxNumberOfBlockLength（每次 $36 请求数量）
```

### 效率指标汇总模板

当用户需要分析刷写效率时，输出以下格式：

```
## 刷写效率指标分析

| 指标 | 从日志读取值 | 评估 |
|------|------------|------|
| STmin | X ms | [优/良/差] |
| BlockSize (BS) | X | [0=最优] |
| maxBlockLength | X bytes | — |
| 每帧净数据 | X-2 bytes | — |
| 平均帧往返时间 | X ms | — |
| 实测吞吐率 | X KB/s | — |
| 理论最大吞吐 | X KB/s | — |
| 效率利用率 | X% | — |
| 总传输耗时 | X s | — |
| 总数据量 | X KB | — |
```

---

## 常见问题诊断

### 问题 1：传输中途 CF 丢失

**现象**：接收方报 N_Cr 超时
**原因**：总线负载过高、发送方 STmin 未遵守
**排查**：
1. 检查 CAN 总线负载率（建议 < 60%）
2. 确认发送方 STmin 遵从 FC 中的值
3. 检查是否有优先级更高报文抢占

### 问题 2：Overflow (FS=2)

**现象**：ECU 返回 FC 中 FS=2
**原因**：ECU 接收缓冲区满，无法接受更多数据
**处理**：必须终止当前传输，重新发起请求

### 问题 3：Wait (FS=1) 频繁出现

**现象**：ECU 频繁回复 FS=Wait，传输慢
**原因**：ECU 处理能力不足或正在等待内部资源
**处理**：
- 等待直到收到 FS=0 的 FC
- 若超过 N_Bs 无 FC，视为超时

---

## CAN FD 扩展说明

ISO 15765-2 支持 CAN FD（最大 64 字节有效载荷）：

| 帧类型 | 标准 CAN | CAN FD |
|--------|---------|--------|
| SF 最大数据 | 7 bytes | 62 bytes |
| CF 最大数据 | 7 bytes | 63 bytes |
| FF 最大长度 | 4095 bytes（2字节DL） | 使用扩展 DL（4字节） |

**CAN FD SF 格式**（数据 > 7 字节）：
```
Byte 0    Byte 1    Byte 2..N
[0x00]    [SF_DL]   [UDS Data...]
```

**效率对比**：
- CAN 500kbps：理论约 25~30 KB/s
- CAN FD 2Mbps + 8Mbps data：理论约 500~800 KB/s
