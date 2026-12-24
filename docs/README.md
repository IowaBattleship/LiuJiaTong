# 温岭六家统

本仓库为「温岭六家统」游戏的**服务端**与**命令行（CLI）客户端**实现。六家统流行于台州温岭一带，六人游戏、四副牌共 216 张，三人一队为独家庄。

本仓库同时作为协议与逻辑核心，**支持第三方 GUI 客户端**接入；GUI 客户端项目与使用说明见另一仓库：
**[GUI 客户端仓库](https://github.com/BoysBoysForward/LiuJiaTong-Client)**

## 仓库内容概览

- 服务端：一桌六人，支持旁观和断线重连，本局结束后可继续下一局。
- 终端客户端：使用 Textual，提供登录页、等待大厅、牌桌和聊天室，支持自动出牌、音效和预设方言语音。
- 核心与协议：牌型识别、计分、自动出牌策略和通信协议，供客户端复用。

## 环境要求

- Python：3.10 或更高版本。
- Python 依赖：客户端需要 `textual`；Windows 客户端和服务端还需要 `pypiwin32`。首次运行会自动安装缺少的依赖，安装后需重新启动。
- 终端：需要支持中文和彩色显示。Windows 可使用 [Windows Terminal](https://apps.microsoft.com/store/detail/windows-terminal/9N0DX20HK701)；Linux、macOS 使用支持这些功能的终端即可。客户端默认使用 RGB 真彩色，macOS 下若需闪烁效果，可在终端设置中开启「Blinking text」。
- 音效：Windows 使用标准库 `winsound`，macOS 需要 `afplay`，Linux 需要 `aplay`。缺少播放器时客户端会报错退出，可安装相应工具，或用 `-m/--mute` 静音运行。

## 如何使用

以下命令均在项目根目录执行。

### 启动服务端

```bash
# 默认监听 0.0.0.0:8080
python ./server

# 指定监听地址和端口
python ./server --ip 0.0.0.0 --port 8081

# 按加入顺序安排座位，不在每局随机打乱（-s/--static）
python ./server -s
```

每个服务端进程维护一桌牌局；需要同时开多桌时，分别使用不同端口启动。

### 启动 CLI 客户端

```bash
python ./client

# 静音运行（-m/--mute）
python ./client -m

# 开启自动出牌（-a/--auto-play）
python ./client -a

# 不读取之前保存的 cookie，以新会话连接（-n/--no-cookie）
python ./client -n
```

启动后在登录页填写服务器地址、端口和用户名。本机连接使用 `127.0.0.1`，默认端口为 `8080`。前六名入局的用户参与游戏，之后加入的用户旁观。

连接信息和 cookie 保存在当前目录的 `LiuJiaTong.json` 中，下次启动会自动读取。运行中断线会尝试重连；重启客户端后，服务端仍保留会话时可以恢复对局。`-n` 不读取旧 cookie。

## 项目结构

```text
LiuJiaTong/
├── core/           # 扑克牌、规则、计分、网络帧、音效与自动出牌策略
├── common/         # 依赖检查、日志、终端输出等公共工具
├── server/         # 对局管理、会话、玩家与旁观者、状态机
├── client/         # 客户端配置、网络、业务逻辑与 Textual 界面
├── test/           # pytest 测试用例
├── docs/           # 游戏规则、通信协议与状态机图
└── LICENSE         # MIT 许可证
```

## 测试

在项目根目录运行：

```bash
python -m pip install pytest
python -m pytest -q
```

用例放在 `test/`，包括牌型、手牌操作、计分和部分网络会话测试。

## 文档与许可证

- [游戏规则](gamerules.md)
- [通信协议](protocol.md)
- [MIT 许可证](../LICENSE)
