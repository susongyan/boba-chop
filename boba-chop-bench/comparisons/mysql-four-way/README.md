# BobaChop / Druid / JSqlParser / ANTLR4：MySQL 解析微基准

## 版本与口径

- BobaChop: `714366392f8ecab658c9965eb30396e8e8ea9ae7`，MySQL 默认 profile；不含此前的本地 JOIN 快路径补丁。
- Druid: `1.2.28`，`SQLUtils.parseSingleStatement(sql, DbType.mysql)`；classpath 附 commons-lang3 3.18.0。
- JSqlParser: `4.9`（上一轮使用的 Java 8 兼容版本）。直接用同步的 `newParser(...).Statement()`，启用反斜杠转义，不测工具 API 的线程创建、调度和失败回退。每条固定样本在计时前选择其可用的最简单模式；派生表和混合语料中的 3 条需要复杂模式。此配置是对照测试的已知输入优化，生产动态输入不会免费知道这份模式表。
- ANTLR4: `4.13.2`，用同一提交的 `BobaChopSpec.g4`，每次新建 lexer/parser、检查语法和词法错误，保留生成语法树。它不生成与其余三者对等的领域 AST，也不是某生产 fork。旧 D7 正式基准测的是另一套协议，不能用这次数字替代。
- 四个被测入口都生成对象并写入同一个 volatile 槽，避免整树被优化掉；不做 SQL 执行、持久化、适配、配置池化或应用端缓存。只采解析调用线程的分配量，不计跨线程 GC 线程开销。
- 8 种固定形态沿用同一提交的 `Shapes.java`，另有 Mix65（仓内 MySQL 两份语料中共同接受的 65 条；剔除 JSqlParser 4.9 不接受的一条含 `<=>` 的 SQL）。Mix65 按随机种子 17 洗牌后循环，模板等权；不是生产流量权重。预检只看是否接受，不证明 AST 或 SQL 语义一致。

## 方法

Linux x86_64 云机，AMD EPYC 9V74，OpenJDK 21.0.13.1。单调用线程；进程固定在同一组逻辑 CPU 2、3（不是独占机器）。固定 1 GiB 堆，G1，ActiveProcessorCount=2。四轮，每个引擎每轮一个新 JVM，轮换引擎顺序与形态起点。先预热混合语料 2.5 秒，每形态再预热 650 ms，测量窗口至少 550 ms；若不足 1,000 次则延长，但延长至 4 秒后停止尝试达到该阈值。样本上限 200 万条。采样计时含 nanoTime 与发布结果槽的公共开销；分位数使用 nearest rank。汇总是每个独立 JVM 的分位数和 B/op 的中位数，不是把样本池合在一起重算。这是本机稳态微基准，没测 JVM 启动、并发吞吐、BobaPour 改写、数据库执行或生产尾延迟；绝对值与其他机器不可直接比较。慢解析样本在 4 秒窗口内可能不足 1,000 条，特别是 JSqlParser 4.9 的大批量形态；其 p99 只作数量级参考，原始 CSV 保留各轮样本数。

## 文件

- `raw.csv`：每轮、每引擎、每形态的样本量、绝对延迟、线程分配、窗口内收集次数。
- `summary.csv`：四轮汇总，p99 范围用于观察运行波动；延迟单位 ns。
- `preflight.txt`：共同接受面校验和 JSqlParser 模式选择。
- `ParserBench.java`、`reproduce.sh`、`run-timed.sh`、`summarize.py`、`verify_results.py`：可复跑工具。Linux + Java 21 + git/curl/taskset + Python 3；需要能下载 Maven Central 依赖、拉取锁定提交。可修改 CPUSET（默认 2,3）、PREWARM、WARM 和 MEASURE 的毫秒值。

```bash
./reproduce.sh raw-reproduced.csv
python3 summarize.py raw-reproduced.csv > summary-reproduced.csv
```

## 同机压力对照（2026-11-30）

历史四轮没有主动注入压力，也没有保存逐进程 CPU 负载/窃取时间、频率或持续主机采样。不能把历史四轮称为“静机”，也不能事后推断负载。下面的新实验独立于历史基准：**从新的同机 control 轮计算压力影响**，不拿旧轮次作分母。

- control：相同固定 CPU 与 JVM 参数，不启动额外压力进程；这是共享云机而非空载承诺。
- pressure：在 Java 同样可用的两个逻辑 CPU 上各绑一个 Python CPU worker；每约 50 ms 周期目标用 25 ms **进程 CPU 时间**做空转，剩余等待，目标约每核 50%。调度竞争时实际占用由 worker 的 CPU 秒 / 生命周期墙钟秒记录，不用目标值替代实测。
- 每种负载对同一解析器分两次新 JVM。两个条件在相同 round/engine 下使用同样形态顺序，条件先后在每轮交替。两轮 × 四引擎 × 两条件，每种九个形态，共 144 条窗口记录。
- 不测内存带宽、I/O、Redis 负荷或生产并发。宿主负载快照仅作背景，可能不可见；worker CPU 时间才是这次注入压力的直接证据。该实验有两组配对、不是生产 SLO 或新的正式 KPI。

### 数据及复跑

- [历史原始数据](historical/raw.csv)、[历史汇总](historical/summary.csv)
- [同机环境与 JVM 配置](paired/environment.json)、[每轮时间及 CPU 压力](paired/fork-telemetry.jsonl)
- [两条件原始数据](paired/paired-raw.csv)、[压力对照汇总](paired/summary.csv)

```bash
# 只验证编译与共同输入
PREFLIGHT_ONLY=1 ./reproduce.sh
# 实测两条件；CPUSET 必须是两个实际允许的 Linux 逻辑 CPU
CPUSET=2,3 PROFILE=paired ./reproduce.sh paired-reproduced
python3 summarize-paired.py paired-reproduced > paired-reproduced/summary.csv
```

### 压力轮结果

实测时段 08:47:17–08:52:06 UTC。两个压力进程各自占用固定逻辑 CPU 的 **47.9%–49.2%**（CPU 秒 / worker 墙钟秒），合计约一个逻辑核当量；不是将所有 CPU 打满。以下为两轮 p99 中位数，单位 µs；每格为同批次 **control → pressure**。

| SQL | BobaChop | Druid | JSqlParser 4.9 | ANTLR4 规格语法 |
|---|---:|---:|---:|---:|
| 简单 SELECT | 1.54 → 1.62 | 2.08 → 2.83 | 216 → 4,449 | 25.78 → 35.05 |
| JOIN + ORDER + LIMIT | 5.23 → 4.39 | 4.51 → 4.91 | 277 → 5,476 | 44.57 → 59.32 |
| UPDATE | 1.93 → 23.23 | 1.38 → 9.10 | 328 → 5,338 | 10.20 → 95.30 |
| INSERT 1000 行 | 565 → 5,081 | 374 → 4,303 | 47,138 → 86,690 | 9,102 → 18,132 |
| Mix65 | 2.35 → 2.54 | 2.53 → 2.92 | 236 → 3,711 | 46.67 → 59.86 |

大批量和部分短语句的尾延迟对这种 CPU 竞争很敏感。JOIN 的本次对照结果方向不一，不能解读为加压会提速，也不能据两轮给出稳定排序。JSqlParser 大批量单轮样本少，p99 仅供数量级参考。上述结果不更新 DESIGN v2.9 的正式 KPI。
