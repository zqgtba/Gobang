# Gobang Studio 五子棋工作台

在浏览器里下五子棋。可以本地双人对弈、挑战三档电脑对手，或把一局保存下来逐手复盘。默认使用本地引擎，离线即可玩。需要时可切换到阿里云百炼对手。

[当前正式版 2.2.0](https://github.com/zqgtba/Gobang/releases/tag/v2.2.0) · [下载与启动](#下载与启动) · [对局演示](#一局怎么下) · [棋谱库](#棋谱库与旧档迁移)

## 2.2.0 新功能

- **开局和对弈**。切换浅色或深色外观，记住常用开局选项。「继续上局」会打开最近一盘未完成的棋。手机可开启「防误触」，选点后再点一次确认。
- **复盘分析**。拖动时间轴或从四档速度中选择播放速度。点「分析此局面」查看当前手的本地建议，遇到连续冲四时还能看到参考顺序。
- **整理棋谱**。通过棋盘缩略图辨认对局，搜索名称、对手或规则，筛选状态、收藏和重命名。用「导出全部」保存整个棋谱库的 JSON 压缩包。

![桌面人机对局，左侧是显示手数的 15 路棋盘，右侧是落子记录与复盘操作](docs/media/desktop-match.webp)

## 下载与启动

| 版本 | 适合谁 | 怎么启动 |
| --- | --- | --- |
| [Windows x64 便携包](https://github.com/zqgtba/Gobang/releases/download/v2.2.0/Gobang-Studio-2.2.0-windows-x64.zip) | 想双击开玩，电脑无需预装 Python | 解压整个 ZIP，双击 `GobangStudio.exe`。浏览器会打开棋盘，对弈时请保留程序窗口。 |
| [Web 运行包](https://github.com/zqgtba/Gobang/releases/download/v2.2.0/gobang-studio-2.2.0.pyz) | 有 Python 3.10+，想用命令行启动 | 在下载目录运行下面的命令，然后打开终端显示的本地地址。 |

```sh
python3 gobang-studio-2.2.0.pyz --browser
```

从 2.1.0 升级时可直接使用原棋谱库。建议先备份，退出旧版后将新版解压到单独目录。

Windows 命令行可将 `python3` 换成 `py -3`。常用地址为 `http://127.0.0.1:8765`。如果浏览器未自动打开，请使用终端显示的地址。Web 版可用 `--port 8766` 换端口。Windows 便携包未签名，系统可能显示 SmartScreen 提示。

两个下载包均有独立的 SHA-256 文件，可与本机计算的哈希对照。 [Windows 校验文件](https://github.com/zqgtba/Gobang/releases/download/v2.2.0/Gobang-Studio-2.2.0-windows-x64.zip.sha256) · [Web 校验文件](https://github.com/zqgtba/Gobang/releases/download/v2.2.0/gobang-studio-2.2.0.pyz.sha256)

## 一局怎么下

1. 进入「开局」，选择本地双人或人机对战。人机可执黑先手或执白后手，再选本地引擎的难度与胜负规则。
2. 点击棋盘交叉点落子。键盘可以用方向键移动，按 Enter 或空格落子。手机上可以启用「放大棋盘」。人机对战会先显示电脑思考，再单独落子。开启「防误触」后，可改点其他位置，按 Esc 取消预选。
3. 用「落子提示」查看建议、用「悔棋」撤回落子。「显示手数」便于对照右侧棋谱，音效可以从棋盘工具栏关闭。
4. 点任意一手进入复盘。可拖动进度条、逐手查看或以 0.5、1、1.5、2 倍速播放，再用「返回实战」或 Esc 继续。想试另一种走法，可以「从此手派生对局」，原棋谱仍在棋谱库中。
5. 终局后可以「再来一局」。人机模式还可「换色再战」，原局面会保留。右上角问号里有快捷键和规则说明。

<details>
<summary>展开 8 秒实录 · 玩家落子、电脑应手、提示与复盘</summary>

![人机对弈短演示，显示三轮落子、落子提示、回到上一手并返回实战](docs/media/quick-demo.gif)

</details>

| 开局设置 | 手机复盘 |
| --- | --- |
| <img src="docs/media/opening.webp" width="480" alt="开局面板，可设棋谱名称、对战模式、执子、难度和规则"> | <img src="docs/media/mobile-replay.webp" width="260" alt="手机复盘界面，棋盘下方可逐手查看、返回实战或派生对局"> |

<details>
<summary>查看深色复盘界面</summary>

![深色复盘，当前第 15 手，可返回实战或派生另一局](docs/media/dark-replay.webp)

</details>

所有截图和演示均取自实际运行的 2.2.0。

### 胜负规则

| 规则 | 怎么判胜 |
| --- | --- |
| 自由五子棋 | 双方在任一方向连成五子或更多即获胜。 |
| 恰好五连 | 双方只在任一方向恰好五连时获胜。长连仍是合法落子。 |
| 黑方禁手 | 黑方长连先判负，恰好五连优先于三三或四四。白方五连或长连均胜。这是项目自定的规则。 |

黑方禁手中，同一副四的两个胜点只算一副四。三须能扩充为双端可成五的四，扩充点排除长连、已赢和四四。本项目的禁手模式覆盖这些判定。正式连珠的开局协议与递归假活三仍待支持。 [旧版功能对照与迁移样例](docs/compatibility.md)

## 棋谱库与旧档迁移

![棋谱库页面，显示练习棋局、已下手数、规则、状态和导入入口](docs/media/game-library.webp)

每盘棋自动写入本机 SQLite。打开「棋谱库」可以继续旧局、导入文件或复盘。对弈页的「导出当前棋谱」会生成 JSON，便于备份或在另一台机器导入。两个窗口编辑同一局时，过期写入会提示载入最新版本或另存副本。

| 来源 | 导入或备份方式 |
| --- | --- |
| 2.2.0、2.1.0 或 2.0 JSON 棋谱 | 在「棋谱库」选择「导入棋谱」。旧 2.0 自动存档若保存在同一浏览器、同一地址，可用「找回 2.0 浏览器存档」。 |
| 原 WinForms TXT 棋谱 | 原始胜负和步序按只读棋谱保存，未知规则会单独标记。需要续下时，从复盘位置派生副本并选定规则。 |
| 批量导出 | 「导出全部」会包含所有对局，含当前筛选未显示的棋谱。解压 ZIP 后可逐份导入 JSON，收藏标记保留，每次导入生成独立对局。 |
| 完整数据库备份 | 退出所有 Gobang Studio 实例后备份 `games.sqlite3`。Windows 默认位于 `%LOCALAPPDATA%\GobangStudio\`，Linux 和 macOS 默认位于 `~/.local/share/gobang-studio/`，可用 `--data PATH` 指定其他位置。 |

导入失败或取消会保留当前对局。短时断连时仍可复盘、导出当前窗口的缓存，重连后继续落子。

## 可选阿里云百炼对手

1. 打开「百炼设置」，输入自己的 API Key，选 Key 所属地域。使用专属网关时再填工作空间 ID。
2. 选择或输入模型 ID。建议先试 `qwen-flash`，也可用 `qwen-plus` 或账号中已开通的其他模型。
3. 点击「测试连接」发送一次试走请求，成功后保存。开局时选择「电脑对手」中的「阿里云百炼」。

<img src="docs/media/bailian-settings.webp" width="480" alt="百炼设置对话框，含空白 API Key、模型名称、地域、工作空间 ID 及测试连接按钮">

本地引擎处理直接取胜与紧急封堵，百炼从本地筛出的合法候选中选点。缺少 Key、超时或返回无效坐标时，由本地引擎继续并说明原因。Key 只保留在当前页面内存，刷新后需重新填写。模型、地域和工作空间设置可以记住。 [阿里云 DashScope 配置文档](https://github.com/dashscope/dashscope-sdk-python/blob/main/docs/zh/guides/configuration.md)

## 从源码运行与测试

运行时使用 Python 3.10+ 标准库。开发环境默认只监听本机。

```sh
git clone --branch v2.2.0 https://github.com/zqgtba/Gobang.git
cd Gobang
python3 -m gobang_studio --browser
```

```sh
python3 -m unittest discover -s tests -v
python3 -m scripts.build_release
python3 -m scripts.benchmark_ai --output ai-report.json
```

要用 Playwright 验证刚构建的 Web 包，可以安装 Playwright 并调用已安装的 Chrome。

```sh
python3 -m pip install playwright==1.56.0
python3 scripts/browser_test.py dist/gobang-studio-2.2.0.pyz --channel chrome
```

| 路径 | 内容 |
| --- | --- |
| [gobang_studio](gobang_studio/) | 规则、搜索引擎、百炼客户端、SQLite 棋谱库和本地 HTTP 服务 |
| [gobang_studio/web](gobang_studio/web/) | 开局、交互棋盘、复盘、音效和设置界面 |
| [tests](tests/) · [scripts](scripts/) | 自动化测试、浏览器测试、棋力基准与 Windows、Web 打包 |
| [Gobang/Gobang.sln](Gobang/Gobang.sln) | 原 WinForms 项目 |

Windows CI 在独立 runner 上下载打包产物，校验 SHA-256，解压并启动，通过 Edge 验证从开局到导出棋谱的流程。百炼用模拟接口验证，正式调用需使用自己的 Key 和可访问的百炼网关。

[2.2.0 测试与 AI 基准](docs/validation-2.2.0.md) · [GitHub Actions](https://github.com/zqgtba/Gobang/actions/workflows/studio.yml) · [2.1.0 RC1 基准](docs/validation.md)

### 版本分支与主分支

新版本使用 `feature/studio-X.Y.Z` 分支，版本号与 `gobang_studio/__init__.py` 一致。GitHub Actions 在 Web、Windows 打包与启动测试通过后，检查该提交仍为分支最新提交，再将 `main` 快进到同一位置。旧版本、普通开发分支和预发布标签不会触发主分支回退。若两条分支已有不同提交，需要先合入主分支的改动并重新验证。

历史版本保留对应的分支和标签。原主分支的完整快照保存在 [backup/main-before-1.0](https://github.com/zqgtba/Gobang/tree/backup/main-before-1.0)。
