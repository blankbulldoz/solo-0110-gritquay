# 砾舱 · 观测分段在线交接台

采集端持续写变长分段。处理端读取已封卷字节。值守员按接收舱交接两站的读写职责，并在原地址继续接收数据。薄脊和砾滩各有独立路由与镜写消息。所有随仓演练输入均为合成数据。

## 启动

需要 Docker 与 Compose。在仓库目录执行：

```bash
docker compose up -d --build --wait gateway sender receiver
```

浏览器打开 `http://127.0.0.1:18110/`。在页首选择接收舱。可查看读写站、候补站、待落地记录及现行设置。卷号查询显示逐段摘要，已封卷对象可直接下载。需要变更时使用「交接读写」和「应用设置」。双站核对在持续写入时显示分别采样的进度。

如端口占用，在 `up` 前设置 `GRIT_PORT`。各 PostgreSQL 站、Redis 消息流及入口控制库使用独立命名卷。`docker compose down` 停止本项目并保留演练状态。网关只发布本机端口，控制接口供该隔离演练使用。入口、发送者、接收者分别运行一个实例。

## 交接演练

```bash
docker compose run --rm -T --no-deps load
docker compose run --rm -T --no-deps load python -m drill.live --workers 8 --bytes 8192 --summary
docker compose run --rm -T --no-deps load python -m drill.contrast
```

独立负载容器默认开八路写入与一路区间读。它在同一入口上暂停派送、持续写入、恢复派送、交接薄脊和回切，同时保留砾滩写入。客户端记录的首发时间和完成时间可与每次控制请求相交。演练到末尾查两站的原始回执及实际字节摘要，复投旧请求并检查原回执，主动触发异文冲突。输出包含首发错误、P99、消息欠账、站点、双边核对、重投与每条客户端记录。`--summary` 去掉逐条列表。`drill.contrast` 使用同卷号在双舱构造欠段、同长度错段、封卷和同内容异请求的对照。

可用 `python -m drill.probe` 检查单项生产工作流。在负载容器里追加以下工作流名：`intake`、`draft`、`seal`、`read`、`receipt`、`relay`、`station-state`、`handover`、`pace`、`reconcile`、`trail`。控制类检查会调派或交接薄脊，应串行执行。

## HTTP 入口

替换 `/quay/ridge/` 中的 `ridge` 为 `shingle` 可访问砾滩。`GET /quay/bays` 返回中英文舱、站标识。健康入口 `/health` 提供网关运行实例标识。

| 用途 | 方法及相对路径 | 输入与结果 |
|---|---|---|
| 追加分段 | `POST intake` | `op: part`，另传 `request`、`roll`、`slot`、Base64 `data` 和小写 `sha256`。段号 `0..63`，每段 `1..65536` 字节 |
| 封卷 | `POST intake` | `op: seal`，另传 `request`、`roll`、段 `count` 和按段号拼接后的 `sha256` |
| 查看分段 | `GET roll/{roll}` | 有序段号、长度、摘要与已封卷清单，尚无段时为空 |
| 读取内容 | `GET data/{roll}` | 整卷、HTTP 单区间 206、条件读取 304、不可满足 416，尚未公开 404 |
| 查回执 | `GET receipt/{request}` | 提交时的站、代次、舱内序号和持久结果 |
| 预检 | `GET board` | 双站的位置、待落地和当前设置，两站独立取样 |
| 交接 | `POST handover` | 传现行 `generation` 和候补站 `target`，欠账过多或候补未追平返回 409 |
| 调派 | `POST pace` | 传当前 `revision`、布尔 `paused`、每轮 `batch` 和 `period_ms`，写入记录与效果可以同一地址查验 |
| 盘查 | `GET reconcile` | 对照回执、段及封卷摘要，加 `?detail=1` 可逐项核对实际字节摘要和回执身份 |
| 查操作 | `GET trail` | 按记录号正序返回最多 100 条，`?after=记录号` 本身不纳入下一页 |

写入首次成功为 `201`，同请求同语义重投为 `200`，`duplicate` 表示原回执。合法段带不同请求号重复提交可以有各自回执，只有最早持久落入该段的回执带 `new_part: true`。同请求异文、位置上已收到不同字节、欠段或超出声明、已封卷需要用响应里的 `error` 区分。整卷摘要不符返回 `422`。路线代次和操作记录由入口保存，首次封卷的字节内容保持固定。

项目保留生产工作流检查和对照演练。自动化测试套件延后。
