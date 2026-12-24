import asyncio
from logging import Logger

from textual import on, work
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Container
from textual.events import Key
from textual.message import Message
from textual.reactive import reactive
from textual.screen import Screen
from textual.widgets import Button, DataTable, Header, Footer, Input, Label, Static

from common.logger import init_logger
from client.config import Config
from client.engine import Client
from client.tui.chat import ChatPanel
from client.tui.game import GamePanel
from client.tui.theme import GAME_THEME
from client.tui.types import *
from client.tui.utilities import QuitConfirmModal, RuleModal

from core.field_info import GameOverType

class GameRoom(Screen, ClientMixin):
    DEFAULT_CSS = """
    #main_body {
        layout: grid;
        grid-size: 2;
        grid-columns: 6.5fr 3.5fr;
        height: 1fr;
    }

    #left_column, #right_column {
        width: 100%;
        height: 100%;
    }

    #right_column {
        border-left: panel $separator;
    }

    #bottom_bar {
        width: 100%;
        height: 1;
        background: $panel;
    }

    #net_info {
        width: auto;
        height: 1;
    }

    /* Footer 默认 dock 到 Screen 底部；嵌进 bottom_bar 后要取消 */
    #game_footer {
        dock: none;
        width: auto;
        height: 1;
    }
    """

    BINDINGS = [
        ("h", "help", "Help"),
        ("ctrl+a", "toggle_auto_play", "Toggle auto play"),
    ]
    DEFAULT_CLASSES = "field-data-required pause-app-required"

    net_info = reactive("")
    game_over = reactive(GameOverType.running)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.game_lock:
            self.is_player = self.field_info.is_player

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        
        with Container(id="main_body"):
            with Container(id="left_column"):
                yield GamePanel(id="game_panel")
            
            with Container(id="right_column"):
                yield ChatPanel(id="chat_panel")
        
        with Horizontal(id="bottom_bar"):
            yield Static("", id="net_info")
            yield Footer(id="game_footer")
    

    def watch_net_info(self, net_info: str):
        self.query_one("#net_info", Static).update(net_info)

    def watch_game_over(self, game_over: GameOverType):
        if game_over != GameOverType.running:
            self.query_one("#game_panel", GamePanel).game_over(game_over)
            self.query_one("#chat_panel", ChatPanel).game_over()
            self.client.network_mgr.stop(False)

    def on_pause_app(self, env: PauseApp):
        self.query_one("#game_panel", GamePanel).game_over(self.game_over)
        self.query_one("#chat_panel", ChatPanel).game_over()
        env.stop()

    def on_game_data_update(self, env: GameDataUpdate):
        with self.game_lock:
            self.net_info = self.client.network_mgr.status
            self.game_over = self.field_info.game_over
        env.stop()

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action == "toggle_auto_play" and self.is_player == False:
            return False
        return True
        
    def action_help(self):
        self.app.push_screen(RuleModal())

    def action_toggle_auto_play(self):
        self.query_one("#game_panel", GamePanel).toggle_auto_play()

class WaitingRoom(Screen, ClientMixin):
    DEFAULT_CSS = """
    WaitingRoom {
        align: center middle;
    }

    #waiting_wrapper {
        width: 100%;
        height: 100%;
        align: center middle;
    }

    #waiting_logo {
        margin-bottom: 1;
        content-align: center middle;
        color: $accent;
    }

    #waiting_form {
        width: 100%;
        height: auto;
        align: center middle;
    }

    #user_table {
        width: auto;
        height: auto;
        margin-bottom: 2;
        border: round $primary;
    }
    """

    DEFAULT_CLASSES = "field-data-required"

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        
        with Container(id="waiting_wrapper"):
            yield Static(ASCII_ART, id="waiting_logo")
            with Container(id="waiting_form"):
                yield DataTable(id="user_table", show_cursor=False)
                
        yield Footer()

    def on_mount(self):
        table = self.query_one("#user_table", DataTable)
        table.add_columns("用户名", "当前状态")
        self._wait_other_players()

    @work
    async def _wait_other_players(self):
        if self.pause:
            return
        await asyncio.to_thread(self.game_en.waiting_hall)
        await asyncio.to_thread(self.game_en.fetch_field_info)
        self.app.push_screen(GameRoom())

    def on_game_data_update(self, env: GameDataUpdate):
        table = self.query_one("#user_table", DataTable)

        with self.game_lock:
            users = []
            for i in range(6):
                users.append((
                    self.field_info.users_name[i],
                    ONLINE if self.field_info.users_online_statu[i] else OFFLINE
                ))
        
        table.clear()
        table.add_rows(users)
        env.stop()


class LoggingRoom(Screen, ClientMixin):
    DEFAULT_CSS = """
    LoggingRoom {
        align: center middle;
    }

    #login_wrapper {
        width: 100%;
        height: 100%;
        align: center middle;
    }

    #login_logo {
        margin-bottom: 1;
        content-align: center middle;
        color: $accent;
    }

    #login_form {
        width: 100%;
        height: auto;
        align: center middle;
    }

    .login-ele {
        width: 50;
        height: auto;
        margin-bottom: 1;
    }
    
    .login-label {
        width: 10;
        height: 3;
        content-align: right middle;
    }
    
    .login-input {
        width: 1fr;
        height: 3;
    }
    """

    DEFAULT_CLASSES = "pause-app-required"

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)

        with Container(id="login_wrapper"):
            yield Static(ASCII_ART, id="login_logo")
            with Container(id="login_form"):
                with Horizontal(classes="login-ele"):
                    yield Label("服务器 IP", classes="login-label")
                    yield Input(id="login_ip", classes="login-input")
                with Horizontal(classes="login-ele"):
                    yield Label("服务器端口", classes="login-label")
                    yield Input(id="login_port", classes="login-input")
                with Horizontal(classes="login-ele"):
                    yield Label("用户名", classes="login-label")
                    yield Input(id="login_username", classes="login-input")
                yield Button("确认登录", variant="primary", id="login_btn", classes="login-ele")
            
        yield Footer()

    def on_mount(self):
        config: Config = self.client.config # type: ignore
        self.query_one("#login_ip", Input).value = "" if config.ip is None else config.ip
        self.query_one("#login_port", Input).value = "" if config.port is None else str(config.port)
        self.query_one("#login_username", Input).value = "" if config.user_name is None else config.user_name
        
        self.query_one("#login_btn", Button).focus()

    @on(Button.Pressed, "#login_btn")
    def on_try_login(self):
        ip = self.query_one("#login_ip", Input).value
        port = self.query_one("#login_port", Input).value
        user_name = self.query_one("#login_username", Input).value
        if ip == "":
            self.notify("请输入服务器 IP")
            return
        try:
            port = int(port)
        except:
            self.notify("请输入服务器端口号")
            return
        if user_name == "":
            self.notify("请输入用户名")
            return

        self.client.config.update_config(ip, port, user_name)
        
        self.query_one("#login_btn", Button).disabled = True
        self._init_network(self.client)

    @work
    async def _init_network(self, client: Client):
        if self.pause:
            return
        success = await asyncio.to_thread(client.init_network)

        if success:
            self.notify("与服务器连接成功")
            client.init_engine()
            success = await asyncio.to_thread(client.init_en.game_start)
            if success:
                self.app.push_screen(WaitingRoom())
            else:
                self.notify("遇上罕见的并发错误导致加入游戏失败，关游戏重开吧", timeout=360)
        else:
            self.notify("与服务器连接失败，请检查配置信息")
            self.query_one("#login_btn", Button).disabled = False

    def on_key(self, env: Key):
        if env.key == "escape":
            self.set_focus(None)

    def on_pause_app(self, env: PauseApp):
        self.query_one("#login_btn", Button).disabled = True
        env.stop()

class GameApp(App):

    CSS = """
    Button {
        background: $button-default;
        border-top: tall $button-default;
        border-bottom: tall $button-default;
    }

    Button.-primary {
        background: $button-primary;
        color: $button-primary-foreground;
        border-top: tall $button-primary;
        border-bottom: tall $button-primary;
    }

    Button.-error {
        background: $button-error;
        color: $button-error-foreground;
        border-top: tall $button-error;
        border-bottom: tall $button-error;
    }

    Input {
        background: $panel;
    }

    #textual-toastrack {
        dock: top;
        margin-top: 1;
        margin-bottom: 0;
        align: right top;
    }
    """
    
    BINDINGS = [
        ("ctrl+q", "none", ""),
        ("q", "ask_quit", "Quit")
    ]

    TITLE="温岭六家统"
    ENABLE_COMMAND_PALETTE = False

    def __init__(self, client: Client, **kwargs):
        super().__init__(**kwargs)
        self.register_theme(GAME_THEME)
        self.theme = GAME_THEME.name
        self.client: Client = client
        self.logger: Logger = init_logger("client")
        self.pause : bool   = False 

    def on_mount(self):
        self.push_screen(LoggingRoom())

    def action_ask_quit(self):
        self.push_screen(QuitConfirmModal(), callback=self.handle_quit_result)

    def pause_app(self):
        self.pause = True
        self.logger.info("stop all workers")
        self.workers.cancel_all() # 取消所有的async worker将来的执行
        with self.client.game_lock:
            force_exit = self.client.field_info.game_over == GameOverType.running
        if hasattr(self.client, "network_mgr"):
            self.logger.info("stop network manager")
            self.client.network_mgr.stop(force_exit)

    def handle_quit_result(self, should_quit: bool | None):
        assert should_quit is not None
        if should_quit:
            self.pause_app()
            self.exit()

    def _send_event_msg(self, class_name: str, env: Message):
        for screen in self.screen_stack:
            if screen.has_class(class_name):
                screen.post_message(env)

            for widget in screen.query(f".{class_name}"):
                widget.post_message(env)
    
    def on_game_data_update(self, env: GameDataUpdate):
        if self.pause:
            return
        self._send_event_msg("field-data-required", GameDataUpdate())
        env.stop()

    def on_chat_data_update(self, env: ChatDataUpdate):
        if self.pause:
            return
        self._send_event_msg("chat-data-required", ChatDataUpdate())
        env.stop()

    def on_network_fail(self, env: NetworkFail):
        if self.pause:
            return
        self.notify("重连失败，关程序重开吧，懒得修了_(:з」∠)_", timeout=360)
        self.pause_app()
        self._send_event_msg("pause-app-required", PauseApp())
        env.stop()

    def on_notify_message(self, env: NotifyMessage):
        if self.pause:
            return
        self.notify(env.msg, timeout=env.timeout)
        env.stop()
