# 数据布局与操作链

`capture` 的收件表按环名、采集面和物理槽唯一。物理片保留首次取得一个槽的来源，冻结身份记录实际槽，不从文件分片推测圆周方向。`correlate` 编出物理正向的长度等于环宽的整数带，提供整带、排名和实际槽位覆盖。分片只是传输切分，不是物理分界：同面同槽的去重发生在整环范围，模板槽与实扫槽的两两相乘也跨片进行，因此整片与任意合法分片得到同一条带、同一组峰和同一带身份。`sleeve` 负责导出、校验与跨库领取。

印台库独立保存 `press_tapes`、`stations`、`index_changes` 和 `impressions`。`motor` 的物理位置留在 `stations`，编码器可以以新编号继续读取当前位置，真实落点始终由 `(origin + hand*detent) mod width` 换算。相对步数由物理位移和 `hand` 共同决定：要把纸沿物理正向移动 `d`，命令为 `hand*d`。因此反向安装的编码器即使收到负刻度，也可能是正向送纸。`register` 的对位票分别留存请求目标、提交时的参考系、相对命令和测到的实际落点。`gate` 读取最后的实际验标，并要求票仍属当前带、当前读头且未被超越。`review` 查看历史原票与当前参考系中的读数，`drill` 运行真正的演练和小型测量。

设备执行器为本地数字试台，由 `motor.move` 按独立设备状态模拟相对步进。实际落点进入验标，不使用所请求的目标冒充。在每次发步中锁住当前站点，实际步进和回执提交同一数据库事务。上次命令作为档案继续存在。读入提交时的绘制参考系，便可核对过去的实际位置。

| 子包 | 常用命令 |
|---|---|
| `capture` | `feed`、`coverage`、`verify-scans` |
| `correlate` | `compile`、`lag-rank`、`contrast` |
| `sleeve` | `export`、`mount`、`strip` |
| `motor` | `start`、`reindex`、`index-history` |
| `register` | `align`、`ticket`、`gate` |
| `review` | `check-press`、`reconcile`、`shift` |
| `drill` | `demo`、`reindex-drill`、`default-drill`、`reindex-pair`、`fanout`、`bench` |
