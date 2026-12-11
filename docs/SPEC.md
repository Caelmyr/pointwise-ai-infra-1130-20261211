# 印标带与印台

`new RING WIDTH` 登记一个 2 至 256 槽的环。`feed RING PIECE SAMPLES` 接收一片读数，例如 `[{"side":"camera","slot":3,"amplitude":-8},null]`。采集面为 `master` 或 `camera`。槽位 `0` 到 `width-1` 用同一个环的物理正向。幅值使用有符号的 16 位整数，允许显式零；`null` 是传输占位，缺物理槽在相关计算里作零。一面至少需要一个实收槽。同面同槽已登记相同值可重送，冲突整片告退。分片顺序、占位位置和重送都不改变冻结内容：身份只由有序的物理槽读数决定。`seal RING` 固定逻辑内容，`compile RING` 输出全环相位分数和峰。相位 `s` 的分数是对每个模板槽 `i`，把模板值与实扫槽 `(i+s) mod n` 的值相乘并精确求和；所有片一起参与，保留有符号整数和所有并列最高相位。

`export RING` 输出带。`mount TAPE PACKAGE` 将该带安装到印台的本地带簿。`tape TAPE` 和 `density TAPE PHASE` 复查实际安装的带。`stamp` 绑定一个确定的传输内容，用于交接和重领。相同带以同一个名字重领可重复执行，已占的名字不能另指一张带。

`start PRESS TAPE PHYSICAL ORIGIN HAND` 登记当前物理位置和编码器零点，`hand` 取 `+1` 或 `-1`。印台的真实物理相位是 `(origin + hand * detent) mod width`。步进器只接收相对步数，下游的 `steps` 是编码器的正负步数。物理进纸方向用 `hand * steps` 判定，即 `steps * hand > 0` 才是正向送纸；编码器刻度为负不代表反送。`station PRESS` 分别显示 `detent` 和 `physical`。`reindex PRESS ORIGIN HAND` 更换测量线编号，保存新的 `epoch`，纸不会移动。

`align PRESS ORDER [POLICY]` 实际模拟转动并保存回执。不写 `POLICY` 时采用默认承诺 `preload`：始终正向送纸，保留同侧预紧，可能多走几步；`shortest` 允许反送，以最少行程为目标。两种策略都从当前物理纸面出发，把纸落到带的某个最高相位。距离相同时按「先正向、再最低物理相位」稳定选定，因此同一场初始条件每次重放都选同一点。纸已在最高相位时允许零步，并照常发出可检字的回执。回执保留计算起点、目标、编码器步数、实际落点、实际带分和验标是否成功；验标使用实测落点，不用请求目标代替。`ticket PRESS ORDER` 读原票，`history PRESS` 按提交顺序读票。`gate PRESS ORDER` 检查这项当前的实物对位是否准许开印。它只有在验标成功、属于当前读头、对应当前安装的带，并且没有被后续回执超越时返回 `ready`；重送旧工单只回读原票，不移动纸，也不改变新工单的许可。`index-history PRESS` 查看校零记录，`reconcile PRESS ORDER` 对照原票和当前实物。

## HTTP 面板

| 动作 | URI | JSON 字段 |
|---|---|---|
| 健康 | `GET /healthz` | 无 |
| 查看次序和编码器 | `GET /station/{press}`, `GET /frames/{press}`, `GET /history/{press}` | 无 |
| 环和带 | `GET /compile/{ring}`, `GET /tape/{tape}` | 无 |
| 接入扫描片 | `POST /feed/{ring}` | `part`, `samples` |
| 安装 | `POST /mount/{tape}`, `POST /start/{press}` | `tape` 或 `mounted`, `physical`, `origin`, `hand` |
| 重新读零点 | `POST /reindex/{press}` | `origin`, `hand` |
| 实际发步与验标 | `POST /align/{press}`, `POST /gate/{press}` | `operation`，发步接受可选 `policy`（缺省为 `preload`） |
