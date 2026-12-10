# 垫序 · 攀石馆练习区训练计划推荐

攀石馆教练用开放练习区和已完成动作生成训练候选表。习练者登记自己希望复习的难度窗与动作类型，教练记录每次完成；研究计划不替代场馆的现场检查。

## 启动

```sh
python3 -m app demo
python3 -m unittest -q
docker compose up --build --wait
```

API 默认监听 `127.0.0.1:19916`。本地 CLI 操作通过 `python3 -m app commands --role operator` 查看。
服务端使用 Python 3.11.2 标准库。SQLite 持久化、HTTP 调用、权限及备份流程见 [运行文档](docs/operating.md)。
演示账号及登录方式见 [角色说明](docs/roles.md)。

## 业务记录

- **练习区开放登记**。区位名唯一，临时关闭即从在线练习区域移除。写入 `open-zone`，查询 `list-zones`，操作 `set-zone-status`, `active-zones`。
- **动作练习路线**。路线由区位颜色识别，关闭区与拆除路线不进入搜索。写入 `set-route`，查询 `list-routes`，操作 `current-routes`, `remove-route`。
- **训练者难度目标**。难度目标可调整，超过目标窗的路线不参与候选。写入 `enroll`，查询 `list-members`，操作 `revise-goals`, `matches-goals`。
- **练习完成回执**。以训练者路线日期去重，只读取过去七日已完成动作。写入 `log-practice`，查询 `list-practice`，操作 `recent-completed`。
- **练习轮换计划**。按近期完成动作计数逐次重排，支持偏好优先或动作覆盖优先。写入 `request-plan`，查询 `list-session`，操作 `recommend-practice`。
- **练习区场次领位**。前台在练习区开放登记里选定场次与其练习区，报到会员按训练目标、练习回执与当天开放路线领位；每区不超过区位容量，两个区的会员按推荐次序分流，满场后的报到排队且不挤掉已领位的人。写入 `open-shift`, `check-in`, `arrange-shift`，查询 `list-shifts`, `list-seats`, `seat-result`，操作 `set-shift-status`, `history-seats`。

## CLI 示例

```sh
python3 -m app seed
python3 -m app call recommend-practice --role viewer --body '{"record_id": "s1"}'
python3 -m app call set-zone-status --role admin --body '{"record_id": "z1", "expected": 1, "status": "closed"}'
python3 -m app call recommend-practice --role viewer --body '{"record_id": "s1"}'
python3 -m app call open-shift --role operator --body '{"record_id": "shift-1", "day": 20, "zones": ["z1", "z2"]}'
python3 -m app call check-in --role operator --body '{"shift_id": "shift-1", "member_ids": ["m1"]}'
python3 -m app call arrange-shift --role operator --body '{"record_id": "shift-1"}'
python3 -m app call seat-result --role viewer --body '{"shift_id": "shift-1", "member_id": "m1"}'
```

示例记录和验证命令在 `fixtures/`、`tests/`。授权边界和动作返回的记录版次均可从 HTTP 响应核查。
