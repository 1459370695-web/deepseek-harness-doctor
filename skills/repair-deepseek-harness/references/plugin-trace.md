# 插件操作追查

当 Harness 在调试自身插件时停止响应，从客户端外部检查日常桌面实例使用的配置。先定位相关工作区及事件时间。把插件管理日志、补丁修改时间、最后一次工具调用放到同一时区对照。目录在排查时已不存在，不能证明它在故障前就已消失。

## 单会话检查

仅在确需追查时，选择该项目对应的单个 `session.v4.jsonl.zstd`。源日志含私人内容。脚本在本地解压所选文件，不输出聊天正文和工具原始参数。不要上传原件。以下命令从技能目录执行，`$log` 指向该文件。

```sh
node scripts/trace-plugin.cjs "$log"
node scripts/trace-plugin.cjs "$log" include:my-plugin
```

需要支持 Zstd 的 Node 24。默认列出 `plugin_manager` 的 `set_plugin` 操作，范围包括下表六个内置 ID 和案例中的 `dsh-prompt-commands`、`dsh-memory`、`dsh-cmdlist-probe`。其他目标仅计入 `other_switches`。需要时显式追加完整 ID，输出将包含这些 ID。安装与卸载另查 `profiles/desktop/.plugin-manager/logs/`。时间以 UTC 输出。

- `recorded` 表示日志包含匹配返回，仍需检查实际效果。`error` 表示返回带错误标记。
- `not_recorded` 表示没有匹配返回。若该事件的序号等于 `last_event_seq`，记录在此中断。对照磁盘配置，切勿直接重放调用。若文件仍在写入，待写入结束再判断。
- 只处理每帧内含完整 JSON 行的 v4 日志。输入上限 64 MiB，单帧解压上限 16 MiB，累计解压上限 256 MiB。读取失败或无匹配项都不能排除其他插件故障。

## 0.3.0-rc.2 中的顶层补丁 ID

| ID | 对应组件 |
|---|---|
| commands | 内置命令服务 |
| file-upload | 上传服务，注册为 fileUploads，依赖 commands |
| session-controller | 会话控制器，依赖 fileUploads |
| session | 会话存储 |
| ui-conversation | 对话界面 |
| ui-workspace | 工作区界面 |

特别注意 `include:dsh-prompt-commands` 与 `include:commands` 指向不同组件。即使没有上传附件，启动时仍可能需要上传服务。按安装版本核对依赖关系。工具调用和配置落盘能够证明发生了修改，后续服务的实际状态需要额外证据。

## 恢复后继续开发

保留能从应用外回退的配置与源码。在独立测试环境确认桌面配置、插件链接和会话存储与日常实例分开。仅新建工作区无法证明隔离。没有合适环境时先做离线测试。每轮只切换一个已确认的自制插件 ID，验证目标功能、历史列表、新建会话及重启后的状态。工具没有返回或会话控件消失时，停止继续切换，从应用外核对最近改动。
