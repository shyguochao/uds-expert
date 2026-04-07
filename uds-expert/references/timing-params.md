# UDS Timing 参数完整参考

> ISO 14229-1 §7.2 — UDS Timing Parameters

## 目录
1. [Timing 参数总表](#timing-参数总表)
2. [参数详细说明](#参数详细说明)
3. [OTA 场景 Timing 分析](#ota-场景-timing-分析)
4. [Timing 违规诊断](#timing-违规诊断)

---

## Timing 参数总表

| 参数 | 全称 | 方向 | 默认值 | 说明 |
|------|------|------|--------|------|
| **P2Client** | Request-to-Response timeout (client) | Tester 侧 | 150 ms | Tester 等待 ECU 第一个响应的超时 |
| **P2Server** | Response time (server) | ECU 侧 | 25~50 ms | ECU 发出响应前的最大处理时间 |
| **P2*Client** | Extended response timeout (client) | Tester 侧 | 5000 ms | 收到 NRC 0x78 后，Tester 等待最终响应的超时 |
| **P2*Server** | Extended response time (server) | ECU 侧 | 5000 ms | ECU 在发出 NRC 0x78 后，必须在此时间内给出最终响应 |
| **P3Client** | Inter-request time (client) | Tester 侧 | 0 ms (min) | Tester 收到响应后可立即发下一请求的等待时间 |
| **P3Server** | Inter-request time (server) | ECU 侧 | 5 ms (min) | ECU 准备好接收下一请求的最短时间 |
| **S3Client** | Session keepalive timer (client) | Tester 侧 | 5000 ms | Tester 发送 TesterPresent 的最大间隔 |
| **S3Server** | Session timeout (server) | ECU 侧 | 5000 ms | ECU 等待 Tester 活动信号的超时，超时退回 defaultSession |

---

## 参数详细说明

### P2Client / P2Server

```
Tester ──── Request ────► ECU
       ◄─── Response ────     ← 必须在 P2Server 内发出
       │←── P2Client ──►│     ← Tester 等待窗口
```

- **P2Server 典型值**：25 ms（快速响应服务）、50 ms（复杂计算服务）
- **P2Client 应 > P2Server**，通常设为 150ms ~ 500ms
- 超出 P2Client 视为超时，Tester 应认为请求失败

### P2*Client / P2*Server（NRC 0x78 扩展机制）

```
Tester ──── Request ────► ECU
       ◄── NRC 0x78 ────       ← ECU 处理中，临时回复
       ◄── NRC 0x78 ────       ← 可多次
       ◄── Final Response ──   ← 必须在 P2* 内完成
       │←────── P2*Client ───►│
```

- 每收到一次 NRC 0x78，Tester **重置** P2*Client 计时器
- P2*Server 通常 = 5000 ms（擦除、校验等长操作）
- 若超出 P2*Client 无响应，连接失败

### S3Client / S3Server

```
                    ┌─── S3Client (< 5000ms) ───┐
Tester: ──$3E 80── ... ──$3E 80── ... ──$3E 80──►
ECU:  每次收到 $3E 后重置 S3Server 定时器
      若 S3Server 超时（无 $3E 到达），自动退回 defaultSession
```

**实践建议**：TesterPresent 发送间隔 = S3Client / 2（留充足裕量），通常每 2000ms 发一次。

---

## OTA 场景 Timing 分析

### 刷写效率关键指标

| 指标 | 计算方式 | 典型目标 |
|------|---------|---------|
| 单帧往返时间 | P2Server + 网络延迟 | < 5 ms（CAN 500kbps） |
| 连续帧间隔 STmin | FC 帧中协商 | 0~10 ms（越小越快） |
| BlockSize BS | FC 帧中协商 | 0=无限制（最快）、实际按 ECU 缓冲区设定 |
| 刷写速率 | maxBlockLen / 单帧时间 | CAN 500kbps 下约 3~6 KB/s |

### 刷写速率估算

**DoCAN 500kbps 场景**：
```
CAN 帧物理速率           = 500 kbps
每帧最大 CAN 数据        = 8 字节（标准帧）
ISO 15765-2 开销         = 1~2 字节 PCI
$36 UDS 开销             = 2 字节（SID + BSC）
实际每个 CF 数据字节     = 7 - (PCI=1) = 6 字节（典型）
若 maxBlockLen = 0x0082 = 130 字节
  则每帧数据             = 130 - 2 = 128 字节
  需要 CF 数量           = ceil(128 / 6) ≈ 22 个 CF
STmin = 0ms, BS = 0 时：
  22 CF 发送时间         ≈ 22 × 0.2ms = 4.4ms
  吞吐率                 ≈ 128 bytes / 5ms ≈ 25.6 KB/s
```

**影响刷写速率的因素**：
1. STmin（连续帧间隔，FC 中协商）
2. BlockSize（需要等 FC 的频率）
3. maxNumberOfBlockLength（ECU 返回的最大块大小）
4. P2Server（ECU 处理响应速度）
5. 网络负载（其他节点占用 CAN 带宽）

### 效率瓶颈诊断

| 现象 | 可能原因 |
|------|---------|
| 刷写速率远低于理论值 | STmin 设置过大（如 20ms+）|
| 频繁收到 NRC 0x78 | ECU Flash 写入慢，正常但影响实时吞吐 |
| 频繁超时重传 | P2Client 设置过小或网络不稳定 |
| 数据传完但速率低 | BS 不为 0，导致频繁等 FC 帧 |

---

## Timing 违规诊断

### 场景 1：Tester 超时（P2Client expired）

**日志特征**：发出请求后 N ms 无响应，Tester 报 timeout
**排查**：
1. P2Client 设置是否合理（建议 ≥ 500ms）
2. ECU 是否已收到请求（CAN 总线上能否看到请求帧）
3. ECU 是否在处理 NRC 0x78（需确认 Tester 是否正确处理 0x78）

### 场景 2：Session 意外断开

**日志特征**：刷写中途 ECU 退回 defaultSession
**排查**：
1. TesterPresent 发送间隔是否 < S3Server（通常 5000ms）
2. 是否在等 NRC 0x78 期间停止发送 $3E
3. S3Server 的实际配置值（某些 ECU 可能更短）

### 场景 3：P2*Client 超时

**日志特征**：发出 $31 FF 00（Erase）后长时间等待最终响应失败
**排查**：
1. P2*Client 是否设置充足（建议 ≥ 10000ms for erase）
2. ECU 在 NRC 0x78 后是否继续发送心跳（每次重置计时器）
3. 擦除是否触发了 ECU 内部错误导致无法给出最终响应
