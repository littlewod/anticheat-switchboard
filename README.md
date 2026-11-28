# 反作弊开关台 · AntiCheat Switchboard

集中查看和切换 Windows 反作弊服务与驱动。为需要在游戏与 VirtualBox / VMware 等工作环境之间切换的用户设计。

**v0.2.0 预发布版 · Windows 10 / 11 x64 · 中文桌面界面 · MIT**

[下载 Windows 便携版](https://github.com/littlewod/anticheat-switchboard/releases) · [自动构建](https://github.com/littlewod/anticheat-switchboard/actions)

![演示界面，非本机状态](docs/screenshot.png)

## 使用

下载 Release 中的 `AntiCheatSwitchboard-windows-x64.zip`，解压后打开 `AntiCheatSwitchboard.exe`。无需安装 Python。首次以普通权限只读扫描；需要切换时点击 **管理员模式**。程序尚未购买代码签名证书，Windows 可能提示发布者未知；请核对来源及 SHA256。

1. 先退出游戏及游戏平台。顶部状态条会显示权限、VirtualBox / VMware 进程线索、运行组件数量与最后扫描时间；Hyper-V 当前明确标为“扫描未提供结果”。
2. 在“全部组件”中搜索或按类型、状态、冲突线索筛选。点选组件后，所有单项启停入口只出现在右侧详情栏。
3. **临时停止**会请求正常停止普通服务或已核验的完美平台 `MessageTransfer`，启动设置不变，平台可能重新启动它。**停用启动**会先保存原状态，再禁用下次启动；普通服务与可正常停止的 `MessageTransfer` 同时尝试停止。
4. 使用“虚拟化共存”页时，只勾选与你的问题相关且当前可操作的冲突候选，再确认“进入兼容模式”。这里没有“一键全停”；每个内核驱动都必须在确认窗口显式知悉影响。
5. 重启后点击 **重新扫描**，同时核对“当前状态”和“启动设置”。`已禁用 + 运行中` 会显示为待重启核验，不会被当作已关闭。
6. 游戏前使用 **恢复游玩模式**恢复上次兼容批次，或在组件详情/审计区恢复上次单项状态。普通服务和已核验的 `MessageTransfer` 会尝试恢复原运行状态；其他驱动只恢复原启动设置，需重启并由平台加载。

**完美平台用法：** 退出完美平台和 CS2 → 切换管理员模式 → 搜索 `MessageTransfer` → 在详情栏选择“临时停止”或“停用启动”；也可在“虚拟化共存”中单独勾选它。当名称、文件名、驱动类型及有效签名发布者符合内置规则时，无需手动登记。显示“已停止”才代表正常停止已确认；如果仍运行或操作失败，请按结果提示处理。参见 [完美平台适配说明](docs/PERFECT_PLATFORM.md)。

界面默认深色，可切换浅色；支持 Tab、Enter、Esc、`Ctrl+F` 搜索和 `F5` 重新扫描。列宽、主题、详情栏显示状态和未完成的兼容批次保存在用户界面偏好文件中，不改变已有注册表配置与操作记录格式。改造说明、组件结构和场景自测见 [UI 重构记录](docs/UI_REFACTOR.md)。

独立反作弊进程显示名称、PID、路径及签名；服务进程随服务启停。对于不受服务控制的进程，请使用平台自己的退出菜单。本工具不强制终止受保护进程，不直接运行扫描到的程序。

## 覆盖范围与边界

| 厂商 | 本版识别候选 | 开关条件 |
| --- | --- | --- |
| 腾讯 ACE | AntiCheatExpert Service / Protection、ACE-BASE / ADVT / GAME | 精确名称、文件名、有效厂商签名；普通启动类型 |
| 完美平台 PAC | MessageTransfer、PWAService、PerfectWorldAntiCheat、PAC；perfectworld / pwautil / WmgpOptimizer 进程 | MessageTransfer 使用精确身份规则并支持标准启停；其他候选需本机登记且仍受类型限制；独立进程只读 |
| Easy Anti-Cheat | EasyAntiCheat、EasyAntiCheat_EOS | 同上，需通过内置厂商身份核验 |
| BattlEye | BEService、BEDaisy | 同上 |
| Riot Vanguard | vgc、vgk | 同上；引导/系统启动的 vgk 仅供查看 |
| FACEIT | FACEIT、FACEITService | 同上；引导/系统启动组件仅供查看 |

表中是候选识别目录，不是全部版本的兼容承诺。尚未在装有各厂商完整反作弊的测试机上逐一做启停验证。`MessageTransfer` 的内置规则来自参考项目线索和本机只读身份核验；发布者变化或不符合规则的文件系统驱动仍只读。对于允许本机登记的其他候选，不要仅凭名称登记；应核对官方安装包或平台文件属性。用户登记的文件升级后绑定失效，需要重新登记。

未知名称、无法读取、签名无效、共享进程、引导/系统启动或关键组件一律不操作。文件系统驱动仅对精确核验通过的 `MessageTransfer` 开放，其余仍只读。Microsoft 代签或新证书名称可能导致普通服务/内核驱动只读：在自行核对官方文件来源后，可通过“登记本机组件”绑定此特定文件；有效签名、精确名称、文件名及非关键配置检查始终保留。本机登记不能放开其他文件系统驱动。新版本服务名不在目录时不会自动发现。

反作弊与虚拟化的冲突取决于具体版本、驱动和系统配置；此工具不诊断或保证解决所有冲突。停用反作弊期间，相应游戏可能无法运行。不会修改 Hyper-V、VBS、Secure Boot、驱动签名策略或虚拟机配置。

## 恢复与故障

- 只使用 Windows Service Control Manager 的正常控制接口。不安装内核辅助驱动、不删除组件、不绕过自保护。访问被拒绝会原样报告，请使用厂商支持的退出/卸载/修复流程。
- 每次变更前，将原始启动方式、延迟自动启动、运行状态及文件身份写入并刷新到 `HKLM\SOFTWARE\AntiCheatSwitchboard`。记录继承管理员写入权限，与安装目录分离。
- 日志在失败时保留，不覆盖尚未恢复的快照。批量操作逐项执行，不具有全批原子性；部分成功时应按逐项结果恢复。
- 服务停用后文件更新、服务卸载或身份发生变化，自动恢复会拒绝继续。使用游戏平台官方修复功能，切勿手动套用旧记录到新组件。
- 对 MessageTransfer 以外的驱动，“restored”表示原启动配置已恢复，不代表驱动已经加载。对 MessageTransfer 会等待原运行状态恢复；失败则保留未恢复记录并报告原因。
- 已知游戏进程会阻止关闭操作，但游戏列表不是穷尽检测；操作确认时仍需主动退出所有游戏及平台。
- 工具本身无遥测、无联网更新；Windows 数字签名验证可能按系统策略访问证书服务。诊断导出主动省略完整路径、主机名、用户名、哈希及命令行。恢复记录保留完整本机路径，不应公开提交。

## 从源码运行与构建

运行依赖只有 Python 3.11+ 标准库和 Tk（Windows 官方 Python 安装包包含 Tk）：

```powershell
python run.py          # 本机只读扫描，操作时才请求管理员权限
python run.py --demo   # 完全隔离的内存演示，不访问或修改系统服务
python -m unittest discover -s tests -v
python scripts/smoke_ui.py
```

生成便携 EXE：

```powershell
python -m pip install -r requirements-build.txt
./scripts/build.ps1
```

产物在 `dist/`。GitHub Actions 在 Windows 上运行策略测试和界面交互检查，打包 ZIP 与校验和；推送 `v*` 标签后自动创建预发布 Release。构建时需网络下载 PyInstaller，运行时无需第三方 Python 包。

## 结构与贡献

`catalog.py` 管理候选与发布者；`core.py` 管理策略、快照、恢复；`windows.py` 包装 SCM / Toolhelp 与签名验证；`ui/` 定义统一实体、视图状态、主题、文案和组件；`app.py` 只负责界面编排；`demo.py` 用于隔离验证。

新增支持请提供服务名、启动类型、组件文件名及厂商签名的脱敏证据，并补充策略测试。禁止将宽泛字符串匹配作为启停授权。参考 [安全设计](docs/SAFETY.md) 和 [验证记录](docs/VALIDATION.md)。

## 参考资料

- [lsxll666/AntiCheatToggle](https://github.com/lsxll666/AntiCheatToggle) — 参考其 MessageTransfer 识别及标准服务接口启停思路；本项目独立实现，未分发该项目源码或二进制。未采纳其通用安全软件目标、模糊进程强杀和无备份时猜测恢复值的行为。
- [Microsoft：Stopping a Service](https://learn.microsoft.com/en-us/windows/win32/services/stopping-a-service) — 依赖服务可能使正常停止请求失败。
- [Microsoft：ChangeServiceConfigW](https://learn.microsoft.com/en-us/windows/win32/api/winsvc/nf-winsvc-changeserviceconfigw) — 启动类型与服务配置接口。
- [完美竞技平台：CPU 虚拟化相关功能](https://pvp.wanmei.com/csgo/question/detail?id=29&page=1) — 官方说明反作弊使用 CPU 虚拟化相关技术，并非所有环境都存在冲突。
- [Riot：Uninstall and Disable Vanguard](https://support.riotgames.com/en-us/riot/performance/uninstall-and-disable-vanguard/) — 官方退出与卸载流程。
- [BattlEye FAQ](https://www.battleye.com/support/faq/) — BEService / BEDaisy 与驱动兼容性说明。
- [Epic：Easy Anti-Cheat 安装帮助](https://www.epicgames.com/help/c-34254770/c-37371353/a20611857?lang=en-US) — EasyAntiCheat_EOS 组件说明。

本项目与各反作弊厂商无隶属关系，产品名及商标属于各自权利人。
