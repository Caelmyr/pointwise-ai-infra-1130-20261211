# 印标对位回归与操作手册

本手册覆盖两处独立缺陷的修复和前一次没有策略参数时的默认承诺，并给出可重做的命令行与 HTTP 步骤。所有命令使用 Python 3.11 标准库，`PYTHONPATH=src` 即可。

## 1. 自动回归

```sh
cd /workspace
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

新增的端到端用例在 `tests/test_pipeline.py`，共五组：

| 用例组 | 覆盖内容 |
|---|---|
| `TestSplitScan` | `[1,0,2,0]` 对照实扫 `[0,1,0,2]` 的整片与两片；指定的跨片分片；乱序、`null` 占位、重送；冲突整片拒收；缺槽作零；跨库导出安装后的带身份 |
| `TestEncoderFrame` | `hand=-1` 时从真实相位 3 落到峰 1；命令符号由 `hand` 推出；`shortest` 反送 |
| `TestDefaultPromise` | 无策略参数走 `preload`；八槽带从相位 2 出发的步数、行程、落点、开印许可；零步检字回执；同距离稳定选点 |
| `TestReindexedPress` | 纸不动、`origin=1, hand=-1` 改零后新工单实际对位开印；旧票回读不被重送改写；旧票不能开印 |
| `TestCrossProcess` | 分片带经真实文件库导出、安装、改零、重送、新工单和审计 |
| `TestDefaultPolicyContract` | 默认承诺常量与可接受策略清单 |

单独跑某一组：

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_pipeline.py' -v
```

## 2. 问题一：分片改变了带上的峰

**原因**：相关计算按片分别做模板 × 实扫的配对。模板槽落在 A 片、实扫槽落在 B 片时，这一对根本不相乘，于是分片方式会改变相位分数和峰。

**修复**：`correlate.scan.response` 先按采集面合并整环，再做两两相乘。片号只保留在收件记录里用于溯源，不再进入相关计算。缺槽不参与，等价于乘零；同面同槽同值只算一次，冲突在 `feed` 阶段整片拒收，因此合并后每个物理槽最多一个值。带身份 `basis`/`stamp` 只由有序的物理槽读数决定。

**手动复核**（两库使用同一环名 `scan`，便于核对带身份）：

```sh
cd /tmp && rm -rf split && mkdir split && cd split
export PYTHONPATH=/workspace/src

# 整片
python3 -m duomark --db whole.db new scan 4
python3 -m duomark --db whole.db feed scan whole-piece \
  '[{"side":"master","slot":0,"amplitude":1},{"side":"master","slot":2,"amplitude":2},{"side":"camera","slot":1,"amplitude":1},{"side":"camera","slot":3,"amplitude":2}]'
python3 -m duomark --db whole.db seal scan
python3 -m duomark --db whole.db compile scan
# => values [0,5,0,4], top 5, peaks [1]

# 指定的两片：模板槽 0 与实扫槽 3 同片，另外两个非零槽另一片
python3 -m duomark --db split.db new scan 4
python3 -m duomark --db split.db feed scan part-a \
  '[{"side":"master","slot":0,"amplitude":1},{"side":"camera","slot":3,"amplitude":2}]'
python3 -m duomark --db split.db feed scan part-b \
  '[{"side":"master","slot":2,"amplitude":2},{"side":"camera","slot":1,"amplitude":1}]'
# 乱序、占位、重送
python3 -m duomark --db split.db feed scan part-b \
  '[null,{"side":"camera","slot":1,"amplitude":1},{"side":"master","slot":2,"amplitude":2},null]'
python3 -m duomark --db split.db seal scan
python3 -m duomark --db split.db compile scan
# => 同一 values / top / peaks / basis
python3 -m duomark --db split.db verify-scans scan

python3 -m duomark --db whole.db export scan > whole.json
python3 -m duomark --db split.db export scan > split.json
python3 - <<'EOF'
import json
a = json.load(open('whole.json'))
b = json.load(open('split.json'))
print(a['basis'] == b['basis'], a['values'] == b['values'], a['peaks'] == b['peaks'],
      a['top'] == b['top'], a['stamp'] == b['stamp'])
EOF
```

**期望**：`[0,5,0,4]`，峰 `[1]`，`top=5`，`basis`、`values`、`peaks`、`stamp` 全部为 `True`，`verify-scans` 为 `intact: true`。`basis` 只由宽度和有序物理槽读数构成；`stamp` 另含环名，所以两库要用同一环名。

沿编带、导出、装机和读分入口核对整带、峰与带身份：

```sh
python3 -m duomark --db split.db mount sleeve @split.json
python3 -m duomark --db split.db strip sleeve 0 4
python3 -m duomark --db press-whole.db mount sleeve @whole.json
python3 -m duomark --db press-split.db mount sleeve @split.json
python3 -m duomark --db press-split.db tape sleeve
python3 -m duomark --db press-split.db density sleeve 1
python3 -m duomark --db press-split.db archive-peaks sleeve
```

两座独立印台的 `tape`、`density 1`、`archive-peaks` 应给出相同 `stamp`、`signal` 与峰。

## 3. 问题二：反向编码器把纸转错位置

**原因**：`register.job` 把带的物理相位直接当成编码器刻度（`target_detent` 原样返回），并且从上次回执的 `landed_detent`（编码器坐标）当作起点。换 `origin`/`hand` 后，这两个量都不是物理相位，相对步数就落在错误的真实位置。

**修复**：
- 起点取当前 `station` 的真实物理相位 `gauge['physical']`（同时也是 `gauge['detent']`）。
- 目标取带的峰（物理相位）。
- 相对步数由 `motor.steps_between` 用物理位移和 `hand` 推出：物理正向 $d$ 步对应命令 `hand*d`。`shortest` 允许取反弧，此时才是反送。
- 回执里的 `target_detent` 用当前参考系换算，`landed_phase` 始终来自 `motor.move` 的实测落点，验标分数取实测落点的带值。
- `gate` 额外要求票上的 `tape` 是当前安装带。

**手动复核**（用上面的两片带，独立印台，真实相位 0，`origin=0, hand=-1`）：

```sh
cd /tmp && rm -rf frame && mkdir frame && cd frame
export PYTHONPATH=/workspace/src

# 4 槽带 [0,5,0,4]，峰在物理相位 1
python3 -m duomark --db scan.db new scan 4
python3 -m duomark --db scan.db feed scan a \
  '[{"side":"master","slot":0,"amplitude":1},{"side":"camera","slot":3,"amplitude":2}]'
python3 -m duomark --db scan.db feed scan b \
  '[{"side":"master","slot":2,"amplitude":2},{"side":"camera","slot":1,"amplitude":1}]'
python3 -m duomark --db scan.db seal scan
python3 -m duomark --db scan.db export scan > tape.json

python3 -m duomark --db press.db mount sleeve @tape.json
python3 -m duomark --db press.db start press sleeve 0 0 -1
python3 -m duomark --db press.db station press
# detent 0, physical 0, hand -1
python3 -m duomark --db press.db align press order-a
# 目标物理相位 1，正向位移 1，hand=-1 => steps -1, travel 1, reversed false, landed_phase 1
python3 -m duomark --db press.db gate press order-a
# gate ready, physical 1
```

若要让反向编码器真的走出“负刻度但仍正向”，可从真实相位 3 出发：

```sh
python3 -m duomark --db press3.db mount sleeve @tape.json
python3 -m duomark --db press3.db start press sleeve 3 0 -1
python3 -m duomark --db press3.db align press order
# detent 1, physical 3, steps -2, travel 2, reversed false, landed_phase 1, score 5
```

**期望**：`landed_phase` 等于某个 `peaks` 值，`score == top`，`gate` 为 `accepted`，`gate` 命令返回 `ready`，`check-press` 的 `intact` 为 `true`。

## 4. 默认承诺：不带策略参数的送纸

`align PRESS ORDER` 不带 `POLICY` 时使用 `preload`：

- 只沿物理正向送纸，保留同侧预紧，可能比最短路多走几步。
- 目标总是当前带的某个最高相位。
- 已在最高相位时发零步，仍生成回执，`gate` 可检字。
- 距离相同的候选按“先正向、再最低物理相位”稳定选定，保证同场重放一致。
- 显式 `preload` 与 `shortest` 两个试车入口继续可用；旧名 `legacy` 不再接受，避免出现无法解释的第三种语义。

**八槽试车**（模板槽 0、4 各 1，实扫槽 1、5 各 1，带值 `[0,2,0,0,0,2,0,0]`，峰 `[1,5]`，从 `origin=0, hand=+1`、纸面物理相位 2 出发）：

```sh
cd /tmp && rm -rf promise && mkdir promise && cd promise
export PYTHONPATH=/workspace/src
python3 -m duomark --db run.db default-drill class-run | python3 -m json.tool
```

或逐步：

```sh
python3 -m duomark --db run.db new run 8
python3 -m duomark --db run.db feed run p \
  '[{"side":"master","slot":0,"amplitude":1},{"side":"master","slot":4,"amplitude":1},{"side":"camera","slot":1,"amplitude":1},{"side":"camera","slot":5,"amplitude":1}]'
python3 -m duomark --db run.db seal run
python3 -m duomark --db run.db export run > tape.json
python3 -m duomark --db run.db mount run @tape.json
python3 -m duomark --db run.db start run run 2 0 1
python3 -m duomark --db run.db align run trial            # 无策略参数
python3 -m duomark --db run.db gate run trial
```

同一张带和同一个起点，用显式最短路的独立印台对照：

```sh
python3 -m duomark --db short.db mount run @tape.json
python3 -m duomark --db short.db start run run 2 0 1
python3 -m duomark --db short.db align run trial shortest
python3 -m duomark --db short.db gate run trial
```

零步情形（另起一座印台，纸本来就在峰位）：

```sh
python3 -m duomark --db zero.db mount run @tape.json
python3 -m duomark --db zero.db start run run 1 0 1
python3 -m duomark --db zero.db align run trial
python3 -m duomark --db zero.db gate run trial
```

**这一场的默认代价**：`steps=3`，`travel=3`，`reversed=false`，`landed_phase=5`，`score=2`，`gate=accepted`，`permit=ready`。同样起点若显式 `shortest`，会走 `steps=-1`、`travel=1`、`reversed=true` 到相位 1：默认承诺多走 2 步，换取全程正向送纸。

零步情形回执为 `steps=0, travel=0, landed_phase=1, gate=accepted`，`gate` 仍返回 `ready`。

## 5. 改零后的复验

同一印台、同一张带，纸保持原处，只把编码器改成 `origin=1, hand=-1`，然后：

```sh
cd /tmp && rm -rf rezero && mkdir rezero && cd rezero
export PYTHONPATH=/workspace/src
python3 -m duomark --db pair.db reindex-pair unit | python3 -m json.tool
```

逐步（接着第 4 节同一座库，`trial` 就是改零前已领取的旧工单）：

```sh
python3 -m duomark --db run.db reindex run 1 -1
python3 -m duomark --db run.db station run
# physical 保持 5，detent 变 4，epoch 1
python3 -m duomark --db run.db align run trial      # 重送旧工单：返回原票，不移动纸
python3 -m duomark --db run.db ticket run trial     # 与上面完全相同，回读原票
python3 -m duomark --db run.db gate run trial       # 拒绝：历史回执
python3 -m duomark --db run.db align run second     # 新工单号：零步，落在相位 5
python3 -m duomark --db run.db gate run second      # ready
python3 -m duomark --db run.db reconcile run trial  # issues [], still_on_mark true
python3 -m duomark --db run.db check-press run
```

`align run trial` 返回的仍是 epoch 0、`steps=3`、`landed_phase=5` 的原票；它不会因为重送再度发步，也不会改写 `trial` 或 `second` 的许可。`gate run trial` 因为原票属于旧读头（`epoch=0`）被拒；`second` 用 epoch 1 的新参考系对位，当前纸面本就合格，故为 `steps=0`。

**期望**：重送旧工单只回读原票（`same_receipt=true`），纸不动；旧票不能开印；新工单在 `epoch=1` 下用新参考系对位并在当前纸面开印；`check-press` 的 `intact` 为 `true`。

同样的流程可走 HTTP，两个接口共用同一印台库：

```sh
python3 -m duomark --db run.db serve --host 127.0.0.1 --port 8080 &
curl -s -X POST http://127.0.0.1:8080/align/run -d '{"operation":"http-job"}'
curl -s -X POST http://127.0.0.1:8080/gate/run  -d '{"operation":"http-job"}'
```

`http-job` 是改零后新开的工单号：当前纸面在相位 5，会发零步回执并在新参考系下开印；`trial` 仍不能开印，重送 `trial` 也不会改变 `http-job` 的回执。`gate` 只允许最新一张已验标回执，所以 `second` 会被 `http-job` 按「已被后续回执超越」拒绝——这是既有的一次一张规则，不是改零引入的。

## 6. 改动清单

| 文件 | 变更 |
|---|---|
| `src/duomark/correlate/scan.py` | 相关计算跨片合并整环，修复分片改变峰 |
| `src/duomark/motor/panel.py` | 新增 `steps_between`：物理位移 + `hand` 决定相对命令 |
| `src/duomark/register/job.py` | 起点取真实物理相位，目标取物理峰，新增 `preload` 默认承诺，拒收 `legacy` |
| `src/duomark/register/book.py` | `gate` 校验票对应的带身份 |
| `src/duomark/drill/rehearse.py` | 新增 `default-drill` 与 `reindex-pair` 演练 |
| `tests/test_pipeline.py` | 新增端到端回归 |
| `docs/SPEC.md`、`docs/DESIGN.md` | 语义与操作链更新 |
