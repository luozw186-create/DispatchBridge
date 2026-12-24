# DispatchBridge

[English](README.md)

给同时使用多个 AI 助手的人的文件派工桥：任务文件丢进收件箱，守门校验后
由指定 agent 领取执行，结果带审计记录回来，拍板权始终在人手里。

无服务器、无数据库、无账号，试用不需要任何 API key。
Python 3.11+，仅标准库，零运行时依赖。

## 为什么做这个

同时用多个 AI 助手（编码 CLI、桌面聊天 App、调研工具）时，工作交接通常
靠复制粘贴：谁被派了什么、批没批准、凭什么算做完，都没有记录。

DispatchBridge 把交接变成文件协议：

- **任务 = 一个 Markdown 文件**：frontmatter 写明执行者、验收标准、
  动作类别、超时。
- **执行前先守门**：字段校验、执行者白名单、路径围栏；危险动作
  （删除 / 对外发送 / 支付 / 系统设置）一律等人工批准，任务文件不能
  自己批准自己。
- **状态机落在磁盘上**：`inbox → claimed → running → done / failed`，
  手工交接进入 `awaiting-result`（待回传），需批准的任务进入
  `needs-approval`。原子改名领取，按任务 ID 及内容哈希去重。
- **适配器**：`manual` 生成可直接粘贴的提示词文件，覆盖桌面 App 型
  助手；`command` 用 argv 模板调用任意 CLI agent（永不拼 shell 字符串，
  任务内容不进 shell）。
- **结果与审计**：`results/<id>.md` 保存交付物，
  `results/receipts/<id>.md` 独立保存最终回执，所有状态变化追加到
  `audit.jsonl`。手工交接需要人工确认验收；如果主人配置了验收命令，
  还必须通过命令验证。

它故意不做编排器、不做看板、不做终端聚合，只做派工、守门与验收。

## 快速开始（5 分钟）

```bash
git clone <this-repo> && cd dispatchbridge
python3 -m venv .venv && . .venv/bin/activate
pip install -e .

dispatchbridge init ~/my-workspace
cd ~/my-workspace
dispatchbridge new --id hello-1 --assignee assistant \
  --title "Summarize the meeting notes" \
  --acceptance "A 5-bullet summary exists in results/" \
  --action research \
  --body "Summarize the fictional notes in notes/meeting.md."
dispatchbridge run --dry-run   # 只看会发生什么，不改任何文件
dispatchbridge run             # 生成 prompts/hello-1.prompt.md，状态为待回传
dispatchbridge status
dispatchbridge doctor
```

把 `prompts/hello-1.prompt.md` 粘贴到桌面助手，收到实际交付物后保存为
`results/hello-1.md`，对照验收标准检查，再由人运行
`dispatchbridge complete hello-1`。如果配置了验收命令，该命令也必须
通过，任务才会变成 `done`。也可以在 `dispatchbridge.json` 里配置
CLI agent（示例见英文 README）。

危险动作会等你批准：`dispatchbridge run` 先把它放进 needs-approval，
你确认后 `dispatchbridge approve <id>`，再 `run` 才执行或交接；
人工批准动作不等于验收，手工交接仍需回传和确认。

示例见 [examples/minimal](examples/minimal) 与
[examples/multi-ai-workspace](examples/multi-ai-workspace)
（角色模板 / 日记 / 额度台账骨架，示例数据全部虚构）。

## 文档

- 任务格式：[docs/task-format.md](docs/task-format.md)
- 安全模型：[docs/security-model.md](docs/security-model.md)
- 适配器：[docs/adapters.md](docs/adapters.md)
- 常见问题：[docs/faq.md](docs/faq.md)

## 安全默认

- 新工作区默认 manual 适配器，不会自动执行任何东西。
- `--dry-run` 不改文件。
- 任务内容永不进入 shell 字符串；命令是主人配置的 argv 数组。
- 附件必须是工作区相对路径，拒绝绝对路径与 `..`。
- 无遥测，自身不发网络请求。

不要运行不可信来源的任务文件：任务可以让已配置的 CLI agent 在你的机器上
干真活。见 [SECURITY.md](SECURITY.md)。

## 开发

```bash
PYTHONPATH=src:. python3 -m unittest discover -s tests -v
```

## 许可证

MIT，见 [LICENSE](LICENSE)。
