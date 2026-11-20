# 完美平台 MessageTransfer 适配

## 参考与实机读取

用户提供的 [lsxll666/AntiCheatToggle](https://github.com/lsxll666/AntiCheatToggle) 将 `MessageTransfer` 列为完美平台过滤驱动，其实现通过 .NET ServiceController 请求停止/启动。我们于 2026-11-20 阅读其 [源码](https://github.com/lsxll666/AntiCheatToggle/blob/main/AntiCheatToggle.cs) 后，独立实现了精确适配，没有复制或分发该项目的代码与 EXE。

对本机组件的只读核验结果：

| 字段 | 观察值 |
| --- | --- |
| 服务名 / 文件名 | MessageTransfer / MessageTransfer.sys |
| 类型 | SERVICE_FILE_SYSTEM_DRIVER（2） |
| 原启动方式 | 自动（2）；仅为本机观察，不作为恢复默认值 |
| ErrorControl | Ignore（0） |
| 数字签名 | Windows Authenticode：Valid |
| 签名发布者 | 完美世界征奇（上海）多媒体科技有限公司 |
| 接受的控制请求 | SERVICE_ACCEPT_STOP（1） |

v0.1.0 将所有文件系统驱动拒绝操作，导致 MessageTransfer 即使登记也无法切换；此外，为自动启动的驱动调用延迟自动启动接口会使恢复出现错误。v0.1.1 修复这两项问题。

## 开关行为

只有服务名、文件名、厂商签名、文件系统驱动类型精确匹配且文件哈希可读时，才能使用本规则。仍拒绝引导/系统启动、关键错误控制及不稳定状态。其他文件系统驱动无法通过本机登记获得此权限。

- 临时停止：先保存快照，检查停止能力，发送标准停止请求并等待 `Stopped`。启动方式不变。
- 停用至恢复：先保存快照，再禁用启动；接受正常停止请求时尝试停止，不接受时明确提示重启。停止失败会保留已禁用设置与恢复记录，显示部分完成的真实结果。
- 恢复：按快照恢复实际原启动设置；原先运行则请求启动并等待 `Running`，原先停止则恢复停止状态。自动启动驱动不会调用仅适用于普通服务的延迟自动启动接口。
- 自保护、依赖阻塞或超时：报告具体错误，保留快照，不强制结束进程、不停止依赖、不使用额外驱动卸载手段；需要时提示重启。

同样补充了 `perfectworld.exe`、`pwautil.exe`、`WmgpOptimizer.exe` 的精确进程识别和关闭前检查，界面只读显示。不会按名称片段杀进程。

## 范围与验证

参考项目还包含其他安全软件目标、直接写入服务启动注册表及无快照时使用默认恢复值。本项目仅针对反作弊，未加入 `rsKernelEngine` 等通用安全软件；启动设置仍走 SCM，恢复仍要求本工具记录。没有根据该项目的 README 推断所有 VirtualBox `-104` 错误都由反作弊造成。

自动化测试覆盖身份规则、过滤驱动边界、停止能力变化、临时停止、禁用与恢复、停止/启动失败及延迟自动启动兼容性；所有变更测试使用内存后端。实机仅验证读取，不代表已实测停止该驱动、恢复游戏或排除所有 VirtualBox 冲突。

API 依据：[ControlService](https://learn.microsoft.com/en-us/windows/win32/api/winsvc/nf-winsvc-controlservice)、[SERVICE_STATUS](https://learn.microsoft.com/en-us/windows/win32/api/winsvc/ns-winsvc-service_status)、[ChangeServiceConfig2](https://learn.microsoft.com/en-us/windows/win32/api/winsvc/nf-winsvc-changeserviceconfig2w)。
