# Seelen UI · macOS 风格 Dock 主题

给 [Seelen UI](https://github.com/eythaann/Seelen-UI) 的 Dock 加一套 macOS 风格效果，纯 CSS 主题，不改程序、不需要编译。

![preview](docs/preview.png)

## 效果

- **透明底板（无磨砂）**：去掉整条深色底和每个图标的方块，图标直接浮在壁纸上；不使用 `backdrop-filter`，动态壁纸下 GPU 占用 ≈ 0
- **悬停放大**：鼠标放上去，图标以中心为原点放大 1.5 倍并向上突出
- **邻居散开**：悬停时左右两侧的图标向两边平移让开（默认 48px）
- **弹簧缓动**：带回弹的 `cubic-bezier` 曲线 + GPU 合成层，接近 macOS 手感
- **不抖动**：空隙填充 + 悬停判定在容器 + 240ms 离开延迟，鼠标快速扫过不会闪

## 目录

```
theme/
  metadata.yml          # 主题声明
  styles/weg.scss       # 全部效果都在这一个文件里
install.ps1             # 一键安装（复制 + 加载）
settings.example.json   # 推荐的 Dock 设置
tools/dock-focus.py     # 修复“点图标不开窗/弹登录窗”的唤起助手
tools/preview-topmost.py # 修复“窗口预览被放大图标遮挡”
dist/                   # 打包好的免安装 exe
docs/preview.png        # 预览图
```

## 依赖

- Windows 10 / 11
- Seelen UI **2.8.x**（测试于 2.8.13，**强烈建议 ≥ 2.8.13**：2.8.12 在 Explorer 重启后会丢失 Dock 预留区）

## 安装

### 方式一：下载 exe（推荐，免编译）

**[⬇ 下载最新版本（Releases）](https://github.com/qichengyu3/Windows-/releases/latest)**

两个版本，按需选一个：

| 版本 | 大小 | 说明 |
|---|---|---|
| **离线全量版** `SeelenMacDock-Setup-Full-offline.exe` | ~45 MB | 内置 Seelen UI **2.8.13** 官方安装包，**无需联网**，双击一次装好 Seelen + 主题 |
| 轻量联网版 `SeelenMacDock-Setup.exe` | ~180 KB | 缺什么下什么（WebView2 / Seelen），**需要联网** |

两个版本做的事一样：

1. 检查并安装 **WebView2 运行时**（已装则跳过）
2. 没装 Seelen 时自动安装（全量版用内置包，轻量版从官方 release 下载）
3. 把主题复制到 `%APPDATA%\com.seelen.seelen-ui\themes\mac-hover`
4. 调用 `slu.exe` 加载主题并重启 Seelen

> 这是未签名的自解压包，Windows SmartScreen 可能提示“未知发布者”，点 **更多信息 → 仍要运行** 即可。

### 方式二：脚本

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

脚本会把 `theme/` 复制到 `%APPDATA%\com.seelen.seelen-ui\themes\mac-hover` 并调用 `slu.exe` 加载。

### 方式三：手动

1. 把 `theme/` 整个复制到
   `%APPDATA%\com.seelen.seelen-ui\themes\mac-hover`
2. 加载主题：

   ```powershell
   & "C:\Program Files\Seelen\Seelen UI\slu.exe" resource load theme "$env:APPDATA\com.seelen.seelen-ui\themes\mac-hover\metadata.yml"
   ```

3. 打开 Seelen 设置（`Win + K`）→ **主题** → 启用 **macOS 悬停放大**

## 推荐的 Dock 设置

编辑 `%APPDATA%\com.seelen.seelen-ui\settings.json`（**先退出 Seelen**，否则会被覆盖）：

```json
{
  "byWidget": {
    "@seelen/weg": {
      "enabled": true,
      "hideMode": "Never",
      "position": "Bottom",
      "size": 52,
      "margin": 8,
      "padding": 8,
      "spaceBetweenItems": 8
    },
    "@seelen/wallpaper-manager": { "enabled": false }
  }
}
```

- `hideMode: "Never"` → Dock 常驻，并且 Seelen 会向系统申请保留区，**最大化窗口会停在 Dock 上方**
- `size` → 图标大小；保留高度 = `size + padding*2 + margin*2`

### 只在主屏显示 Dock

在 `monitorsV3` 里给副屏关闭 `@seelen/weg`（和可选 `@seelen/fancy-toolbar`）：

```json
"monitorsV3": {
  "<副屏的 Seelen MonitorId>": {
    "byWidget": {
      "@seelen/weg": { "enabled": false },
      "@seelen/fancy-toolbar": { "enabled": false }
    }
  }
}
```

MonitorId 可在 Seelen 日志里看到，形如 `XMI30080_0D_07EA_50`。

## 性能优化（可选）

Seelen 基于 WebView2，默认每个站点一个进程。开启进程合并可以明显降低内存：

```powershell
[Environment]::SetEnvironmentVariable('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','--process-per-site','User')
```

重启 Seelen 后生效。实测：

| 指标 | 默认 | 开启后 |
|---|---|---|
| 进程数 | 14 | **8** |
| 内存（工作集） | 1123 MB | **635 MB** |
| GPU（动态壁纸） | 1.18% | **≈0%** |
| CPU | — | 0.45% 全机 |

> 该环境变量对其它 WebView2 应用也生效（如 Windows 小组件）；`--process-per-site` 是标准 Chromium 参数，一般安全。

另外建议关掉不用的模块（壁纸、平铺窗口管理等）并把 `pollingInterval` 设为 5，能再省一点。

## 可调参数

全部在 `theme/styles/weg.scss`：

| 想要 | 改哪里 |
|---|---|
| 放大倍数 | `.weg-item-drag-container:hover .weg-item` 的 `scale(1.5)` |
| 向上突出高度 | 同上的 `translateY(-12px)` |
| 邻居散开距离 | `translateX(±48px)` |
| 动画速度 | `transition: transform 520ms / 560ms` |
| 弹簧回弹 | `cubic-bezier(0.34, 1.56, 0.64, 1)` |
| 底板透明度 | `.taskbar` 的 `rgba(18,18,24,0.30)`（最后一位 0~1） |
| 图标统一底板 | `.weg-item-icon, .weg-item-canvas` 的 `background / border-radius` |

改完重新加载：

```powershell
& "C:\Program Files\Seelen\Seelen UI\slu.exe" resource load theme "$env:APPDATA\com.seelen.seelen-ui\themes\mac-hover\metadata.yml"
& "C:\Program Files\Seelen\Seelen UI\slu.exe" restart
```

## 常见问题

### 下载后双击没反应 / 提示“无法运行”？

1. **SmartScreen**：右键 exe → 属性 → 勾选 **解除锁定** → 确定；或双击后点“更多信息 → 仍要运行”。
2. **杀软误报**：IExpress 自解压包偶尔会被报毒，加白名单或临时关闭即可。
3. **需要联网**：安装器会自动下载 WebView2 和 Seelen（约 20~30 MB）；离线环境请先手动装好 Seelen。
4. **权限**：安装 Seelen 时会弹 UAC，点“是”。
5. 仍然不行的话，把 `%TEMP%` 里解压出来的 `install.cmd` 手动跑一遍，能看到具体报错。

### 点了 Dock 图标不打开窗口，右边还多出一个图标？

固定项和运行窗口没“对上号”。Seelen 的匹配规则是：

- 窗口有 `umid` → 只按 `umid` 比；
- 没有 `umid` → 按 exe 路径比（条目里的 `relaunch.command` 或 `path`）。

对不上时，Seelen 会给这个窗口另建一个**临时图标**（出现在右边），而固定项匹配不到任何窗口，点了自然没反应。

**修复**（先退出 Seelen）：编辑
`%APPDATA%\com.seelen.seelen-ui\data\seelen-weg\state.yml`，找到该应用条目，把错误的：

```yaml
umid: WorkBuddy.WorkBuddy        # 对不上窗口的值
path: ...\TaskBar\WorkBuddy.lnk  # 快捷方式 / 旧版本路径
```

改成：

```yaml
umid: null
path: D:\apps\WorkBuddy\versions\5.12.3\WorkBuddy-app.exe   # 实际运行的 exe
```

再重启 Seelen，临时图标就会消失，点固定项可正常最小化/还原。

### 微信点开弹登录窗、主窗口出不来？

微信关闭后会**隐藏**主窗口（`visible=False`，进程还在）。Seelen 只会 focus 隐藏窗口，不会 show，于是重新拉起 `Weixin.exe` 弹登录窗。

用 `tools/dock-focus.py` 接管点击：先找隐藏窗口并 `ShowWindow`，再置前；只有进程不存在时才启动。

```yaml
relaunch:
  command: C:\Users\你\AppData\Local\Programs\Python\Python311\pythonw.exe
  args: C:\path\to\tools\dock-focus.py C:\Program Files\Tencent\Weixin\Weixin.exe
  workingDir: C:\path\to\tools
```

> 需要 Python 3（自带 `pythonw.exe` 无控制台窗口）。脚本日志在 `%LOCALAPPDATA%\SeelenTools\dock-focus.log`。

### 悬停的窗口预览被放大的图标盖住？

预览（「应用预览」）是一个**独立窗口**，和 Dock 都是 topmost；Dock 被激活时 z 序会跑到预览上面，所以图标会压住预览。

`tools/preview-topmost.py` 每 150ms 检查一次，预览一出现就用 `SetWindowPos(HWND_TOPMOST)` 把它提到最顶层：

```powershell
"C:\Users\你\AppData\Local\Programs\Python\Python311\pythonw.exe" "C:\path\to\tools\preview-topmost.py"
```

需要常驻的话，把这条加到 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 即可。实测占用约 15 MB、0.05% CPU。

它同时负责**快速隐藏**：Seelen 原生在鼠标离开后约 **0.42s** 才收起预览，脚本会在鼠标离开 Dock 栏和预览区 **60ms** 后直接隐藏，实测 **0.42s → 0.10s**。外部隐藏不会影响再次触发（已验证）。

### 每次重启 / 双击图标都会弹出「Seelen UI 设置」？

有两种触发：

1. **重启 Seelen**（进程 PID 变化）；
2. **双击桌面/开始菜单的 Seelen 图标**——等于再启动一个实例，Tauri 会直接把设置窗口拉出来。

`tools/preview-topmost.py` 用 WinEvent 钩子在窗口**刚显示时**就关闭它：重启后 25 秒内、以及检测到第二个 `seelen-ui.exe` 时生效。实测二次启动时窗口只存在约 **15ms（一帧）**，基本不可见；正常手动打开设置不受影响。想改时间窗就改脚本顶部的 `SETTINGS_GRACE`（秒）。

## 已知限制

- CSS 主题只能在“进入 / 离开”两种状态之间插值，**做不到 macOS 那种逐帧跟随鼠标的鱼眼效果**；这里是接近的近似实现。
- Seelen 启动后约 **10~15 秒**才会把 Dock 的保留区注册到系统，刚登录时最大化窗口可能短暂盖住 Dock。
- 修改 `settings.json` 必须**先退出 Seelen**，否则退出时会被内存里的旧配置覆盖。

## 更新日志

### v1.2.2
- **修复 Explorer 重启后 Dock 被最大化窗口盖住**：离线全量版内置的 Seelen UI 升级到 **2.8.13**，该版本修复了 Explorer 重启后 Dock/顶栏的屏幕预留区丢失问题（Seelen-UI #2056），同时修复托盘图标恢复（#2057）和原生任务栏乱弹（#2043/#2066）
- 如果本机已装 2.8.12：重启一次 Seelen 可临时恢复预留区，但每次 Explorer 异常重启都会复发，建议升级到 2.8.13
- 唤醒助手 `dock-focus.py` 修复：
  - **微信**：不再强行 `ShowWindow`（会跟 Qt 状态机冲突导致假死），也不再重拉 exe（会弹新登录框）；改为发送微信官方全局唤起快捷键 `Ctrl+Alt+W`
  - **酷狗音乐**：排除 `AsyncDNSWindow` 等后台辅助窗口，锁定 `kugou_ui` 主窗，点 Dock 图标一次即可唤起主窗
- 守护脚本 `preview-topmost.py` 新增**看门狗**：Seelen 进程还在但 Dock/顶栏窗口消失超过 35 秒（例如显示器热插拔、显卡驱动更新后 webview 重建失败），自动重启 Seelen 恢复（冷却 90 秒，日志 `%LOCALAPPDATA%\SeelenTools\watchdog.log`）

### v1.2.1
- **供应链安全**：联网安装前校验 Seelen 安装包的 Windows 数字签名，签名无效直接中止
- 下载增加超时（清单 30s / 安装包 600s），网络异常不再无限挂起
- 守护进程加**单实例锁**，重复启动不会跑两份
- 微信假死自动重启前增加二次确认（1.5s 后仍无响应才重启），避免误杀忙碌进程
- 主题悬停 `z-index` 从 9999 降到 10，避免盖住其它浮层

### v1.2.0
- 新增**离线全量版** `SeelenMacDock-Setup-Full-offline.exe`（约 45 MB）：内置 Seelen UI 2.8.12 官方安装包，**无需联网**，双击一次装好 Seelen + 主题
- 轻量联网版保留（约 180 KB），两者行为一致

### v1.1.1
- 安装包改为**开箱即用**：自动检测并安装 **WebView2 运行时** + 最新版 **Seelen UI**，再应用主题
- 自动识别非默认安装路径（常见路径 / PATH / 运行中的 `seelen-ui` / 注册表）
- 找不到 Seelen 时给出明确提示，并可一键打开下载页
- 安装包内含 `find-seelen.ps1`、`install-seelen.ps1`

### v1.1.0

#### 性能
- 移除 `backdrop-filter` 磨砂：动态壁纸下 **GPU 占用 1.18% → ≈0%**（不再每帧重算模糊）
- 推荐开启 WebView2 进程合并 `--process-per-site`：**进程 14 → 8**，**内存 1123 MB → 635 MB**（工作集）
- 关闭用不到的模块（壁纸、平铺窗口管理）、关闭云备份同步、轮询 **3s → 5s**
- 实测（本机，6 个面板模块开启）：**8 进程 / 635 MB 工作集 / 0.45% CPU / 0% GPU**

#### 交互
- 悬停放大 1.32 → **1.5 倍**，改为绕图标中心放大并上浮 **12px**
- 邻居散开改用 `transform` 平移（**48px**），不再触发重排
- 修复鼠标扫过图标间隙时反复缩放/抖动：
  - 用伪元素填满图标间隙，悬停判定改到容器上
  - 增加 **240ms** 离开延迟（hover intent）
- 图标增加统一圆角底板

#### 故障修复
- **点了 Dock 图标不打开窗口、右边还多出一个重复图标**：固定项的 `umid`/`path` 和运行窗口对不上，Seelen 会把它当成新应用另建临时图标，固定项则匹配不到窗口。修复：`umid` 置空、`path` 改成实际运行的 exe，重启 Seelen。
- **微信点图标弹登录窗**：微信关闭后会隐藏主窗口（进程还在），Seelen 只 focus 不会 show，于是重新拉起进程。修复：`path` 对齐 `Weixin.exe`，并用 `tools/dock-focus.py` 接管「先显示隐藏窗口、再置前」。
- **微信从托盘唤出后卡死（点 X 没反应）**：隐藏太久的窗口被直接 `ShowWindow` 会呈现“假死”，托盘图标走的是微信自己的唤醒逻辑所以能救回来。`tools/dock-focus.py` 现在显示后做响应检测（`IsHungAppWindow` + `WM_NULL` 600ms），不响应就自动重启微信。
- **悬停抖动**：见上面「交互」里的间隙填充 + 240ms 离开延迟。
- **窗口预览被放大的图标遮挡**：预览是独立窗口，Dock 同为 topmost，Dock 被激活时会盖住它。用 `tools/preview-topmost.py` 在预览出现时把它提到最顶层（约 15 MB、0.05% CPU），见 FAQ。
- **预览移开后消失太慢**：原生约 0.42s，`tools/preview-topmost.py` 会在鼠标离开 Dock 栏和预览区后 **0.10s 内**隐藏它（实测 0.42s → 0.10s）。
- **重启/双击图标后「Seelen UI 设置」自己弹出来**：`tools/preview-topmost.py` 用 WinEvent 钩子，在窗口**刚显示时**就关闭——重启后的 25 秒内、以及检测到第二个 `seelen-ui.exe`（双击图标触发）时生效；之后你手动打开设置不受影响。

### v1.0.0
- 首个版本：透明 Dock、悬停放大、邻居散开

## License

Apache-2.0

> 全量离线版内置 Seelen UI 官方安装包。Seelen UI 使用 **GPL-3.0** 许可证，源码：https://github.com/eythaann/Seelen-UI
