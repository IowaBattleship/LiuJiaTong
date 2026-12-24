import asyncio
import copy

from rich.cells import cell_len
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll, Container
from textual.events import Key, Paste
from textual.reactive import reactive
from textual.widget import Widget
from textual.widgets import Button, Input, Static

from client.tui.theme import COLORS
from client.tui.types import *
from core.auto_play.strategy import auto_select_cards
from core.card import Cards
from core.field_info import GameOverType, nxt_player
from core.sound import playsounds

class ScorePanel(Widget, ClientMixin):
    DEFAULT_CSS = """
    ScorePanel {
        layout: grid;
        grid-size: 3;
        grid-columns: 1fr 1fr 1fr;
        height: auto;
    }

    #field, #mine, #oppo {
        content-align: center middle;
    }

    #mine {
        color: $mine;
    }

    #oppo {
        color: $opponent;
    }
    """

    DEFAULT_CLASSES = "field-data-required"

    field_score = reactive(0)
    team_scores = reactive((0, 0))

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    def compose(self) -> ComposeResult:
        yield Static("", id="field")
        yield Static("", id="mine")
        yield Static("", id="oppo")
    
    def watch_field_score(self, field_score: int):
        if field_score == 0:
            color = COLORS["foreground"]
        elif field_score <= 30:
            color = COLORS["field_score_low"]
        elif field_score <= 80:
            color = COLORS["field_score_high"]
        else:
            color = f'bold blink {COLORS["field_score_high"]}'
        self.query_one("#field", Static).update(f"当前场上分数：[{color}]{field_score}[/]")
    
    def watch_team_scores(self, team_scores: tuple[int, int]):
        mine, oppo = team_scores[0], team_scores[1]
        self.query_one("#mine", Static).update(f"己方得分：{mine}")
        self.query_one("#oppo", Static).update(f"对方得分：{oppo}")
    
    def on_game_data_update(self, env: GameDataUpdate):
        with self.game_lock:
            self.field_score = self.field_info.field_score
            self.team_scores = self.field_info.team_scores
        env.stop()

class UserPanel(Widget, ClientMixin):
    DEFAULT_CSS = """
    UserPanel {
        height: auto;
    }

    #user_info {
        layout: grid;
        grid-size: 5;
        grid-columns: 1 1 1 1 1fr;
        grid-gutter: 0 1;
        height: auto;
    }

    #indicator, #user_name {
        content-align: left middle;
    }

    #cards_num, #user_score {
        content-align: right middle;
    }

    .cards {
        width: 100%;
        height: auto;
        content-align: left middle;
    }

    #user_cards {
        display: none;
    }
    """

    DEFAULT_CLASSES = "field-data-required"

    # indicator
    online_statu = reactive(True)
    first_out = reactive(False)
    now_player = reactive(False)
    last_player = reactive(False)
    user_name = reactive("")
    cards_num = reactive(0)
    score = reactive(0)
    field_cards = reactive(Cards())
    user_cards = reactive(Cards())

    def __init__(self, user_id: int, max_name_len: int, is_other_users: bool, **kwargs):
        super().__init__(**kwargs)
        self.user_id = user_id
        self.name_len = max_name_len
        self.info_prefix_len = 7 + 1 + max_name_len + 1 + 4 + 1 + 5 + 2
        self.is_other_users = is_other_users

    def compose(self) -> ComposeResult:
        with Container(id="user_info"):
            yield Static("", id="indicator")
            yield Static("", id="user_name")
            yield Static("", id="cards_num")
            yield Static("", id="user_score")
            yield Static("", id="field_cards", classes="cards")
        yield Static("", id="user_cards", classes="cards")

    def on_mount(self):
        self.query_one("#user_info", Container).styles.grid_columns = f"7 {self.name_len} 4 5 1fr"

    def _update_indicator(self):
        if self.online_statu:
            online = "🟢"
        else:
            online = "🔴"
        if self.first_out:
            content = "头科"
        elif self.now_player:
            content = "[blink bold]===>[/]"
        else:
            content = "    "
        self.query_one("#indicator", Static).update(content + " " + online)

    def _update_field_cards(self):
        if self.last_player:
            content = f"[underline]{self.field_cards}[/]"
        else:
            content = f"{self.field_cards}"
        self.query_one("#field_cards", Static).update(f"| {content}")

    def watch_online_statu(self, online_statu: bool):
        self._update_indicator()

    def watch_first_out(self, first_out: bool):
        self._update_indicator()
    
    def watch_now_player(self, now_player: bool):
        self._update_indicator()

    def watch_last_player(self, last_player: bool):
        self._update_field_cards()
    
    def watch_user_name(self, user_name: str):
        self.query_one("#user_name", Static).update(user_name)

    def watch_cards_num(self, cards_num: int):
        self.query_one("#cards_num", Static).update(f"{cards_num}张")
    
    def watch_score(self, score: int):
        self.query_one("#user_score", Static).update(f"{score}分")
    
    def watch_field_cards(self, field_cards: Cards):
        self._update_field_cards()

    def watch_user_cards(self, user_cards: Cards):
        if self.is_other_users:
            node = self.query_one("#user_cards", Static)
            prompt = "手牌 |"
            node.update(" " * (self.info_prefix_len - cell_len(prompt)) + 
                        f'[{COLORS["muted"]}]{prompt} {user_cards}[/]')
            if len(user_cards) > 0:
                node.styles.display = "block"
            else:
                node.styles.display = "none"

    def on_game_data_update(self, env: GameDataUpdate):
        with self.game_lock:
            self.online_statu = self.field_info.users_online_statu[self.user_id]
            self.first_out = (self.field_info.first_out == self.user_id)
            self.now_player = (self.field_info.now_player == self.user_id)
            self.last_player = (self.field_info.last_player == self.user_id)
            self.user_name = self.field_info.users_name[self.user_id]
            self.cards_num = self.field_info.users_cards_num[self.user_id]
            self.score = self.field_info.users_score[self.user_id]
            self.field_cards = self.field_info.field_cards[self.user_id]
            self.user_cards = self.field_info.users_cards[self.user_id]
        env.stop()

class CardsPanel(Widget, ClientMixin):
    DEFAULT_CSS = """
    CardsPanel {
        height: auto;
    }
    """

    DEFAULT_CLASSES = "field-data-required"

    player_cards = reactive(Cards())

    def __init__(self, is_player: bool, **kwargs):
        super().__init__(**kwargs)
        self.is_player = is_player

    def compose(self) -> ComposeResult:
        yield Static(f"你的手牌{'' if self.is_player else '（旁观）'}：")
        yield Static("", id="player_cards")
    
    def watch_player_cards(self, player_cards: Cards):
        self.query_one("#player_cards", Static).update(str(player_cards))
    
    def on_game_data_update(self, env: GameDataUpdate):
        with self.game_lock:
            self.player_cards = self.field_info.player_cards
        env.stop()

class FieldInfoPanel(VerticalScroll):
    DEFAULT_CSS = """
    FieldInfoPanel {
        padding: 0 2;
        align: center middle;
    }

    .panel-block {
        height: auto;
        padding: 0 2;
        border: ascii $game-border;
    }

    .hidden-bottom {
        border-bottom: hidden;
    }
    """
    
    def __init__(self, player_id: int, is_player: bool, max_name_len: int, **kwargs):
        super().__init__(**kwargs)
        self.player_id = player_id
        self.is_player = is_player
        self.max_name_len = max_name_len

    def compose(self) -> ComposeResult:
        with Container(id="score_panel", classes="panel-block hidden-bottom"):
            yield ScorePanel()
        user_id = self.player_id
        with Container(id="others_panel", classes="panel-block hidden-bottom"):
            for _ in range(5):
                user_id = nxt_player(user_id)
                yield UserPanel(user_id, self.max_name_len, True)
        with Container(id="player_panel", classes="panel-block hidden-bottom"):
            yield UserPanel(self.player_id, self.max_name_len, False)
        with Container(id="player_cards_panel", classes="panel-block"):
            yield CardsPanel(self.is_player)

# 牌面
CARD_CHARS = ["3", "4", "5", "6", "7", "8", "9", "B", "b", "J", "j", "Q", "q", "K", "k", "A", "a", "2", "0", "1",]
# 牌局控制字符
CONTROL_CHARS = ["C", "c", "tab", "F", "f"]

class CardInput(Input, ClientMixin):

    BINDINGS = [
        Binding("tab", "auto_fill",   show=False, priority=True),
        Binding("c,C", "clear_cards", show=False, priority=True),
        Binding("f,F", "pass_cards",  show=False, priority=True),
    ]

    def on_key(self, event: Key) -> None:
        if not event.is_printable:
            return  # 方向键、删除、回车等保留 Input 的默认处理

        # 处理普通字符
        event.prevent_default()
        event.stop()

        ch = event.character
        if ch not in CARD_CHARS:
            self.notify("检测到非法字符输入")
            return
        ch = ch.upper()

        if self.value == "F":
            candidate = ch
        else:
            candidate = self.value + ch
        with self.game_lock:
            if not self.game_en.check_input_holdable(candidate):
                self.notify("输入牌型超过手牌上限")
                return

        if self.value == "F":
            self.clear()
        self.insert_text_at_cursor(ch)

    def on_paste(self, env: Paste):
        env.prevent_default()
        env.stop()

    def action_auto_fill(self):
        if self.value == "F" or self.value == "":
            return
        with self.game_lock:
            fill = self.game_en.auto_fill(self.value, self.cursor_position)
        self.insert_text_at_cursor(fill)

    def action_clear_cards(self):
        self.clear()

    def action_pass_cards(self):
        self.clear()
        self.insert_text_at_cursor("F")

class GamePanel(Widget, ClientMixin):

    DEFAULT_CSS = """
    GamePanel {
        layout: vertical;
        width: 100%;
        height: 100%;
    }

    #panel_title {
        width: 100%;
        height: 1;
        background: $panel;
        color: $accent;
        text-style: bold
    }

    #field_info {
        width: 100%;
        height: 1fr;
    }

    #card_input {
        width: 100%;
        height: 3;
        border: tall $primary;
        background: $panel;
    }

    #exit_container {
        width: 100%;
        height: auto;
        align: center middle;
    }

    #exit_btn {
        display: none;
        width: 30;
        height: auto;
        content-align: center middle;
    }
    """

    DEFAULT_CLASSES = "field-data-required"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.game_start: bool = False # 游戏开始，用于判断音效
        with self.game_lock:
            self.player_id = self.field_info.player_id
            self.is_player = self.field_info.is_player
            self.max_name_len = max([cell_len(name) for name in self.field_info.users_name])
        self.prompt_worker = None

    def compose(self) -> ComposeResult:
        yield Static("棋牌室", id="panel_title")
        yield FieldInfoPanel(self.player_id, self.is_player, self.max_name_len, id="field_info")
        yield CardInput(placeholder="输入要打的牌", id="card_input")
        with Container(id="exit_container"):
            yield Button("退出游戏", variant="primary", id="exit_btn")

    def _handle_card_play(self, cards: Cards):
        assert self.game_lock.locked()
        self.field_info.player_cards -= cards
        self.field_info.player_field_cards = cards
        req = {}
        for key in ['turn', 'player_id', 'player_cards', 'player_field_cards']:
            req[key] = copy.deepcopy(getattr(self.field_info, key))
        self._async_submit_played_cards(req)

    def _handle_auto_play(self):
        assert self.game_lock.locked()
        res = auto_select_cards(self.field_info)
        self._handle_card_play(res)

    def _handle_auto_play_placeholder(self, auto_play: bool, init: bool = False):
        input = self.query_one("#card_input", CardInput)
        if auto_play:
            # 还要考虑一种情况，就是如果input可以输入，那么开启auto play的时候就自动出牌
            # 关闭auto play的情况不用管，因为async io的特性只可能会在自动出完牌后才可能关
            if input.disabled == False:
                input.clear()
                input.disabled = True
                # 锁状态必须继承到发送完打牌命令结束后
                with self.game_lock:
                    self._handle_auto_play()
                if self.prompt_worker is not None:
                    self.prompt_worker.cancel()
                    self.prompt_worker = None
            input.placeholder = "系统代理出牌"
            self.notify("开启自动出牌")
        else:
            input.placeholder = "等待其他玩家出牌"
            if not init:
                self.notify("关闭自动出牌")

    def _show_exit_button(self, label: str):
        input = self.query_one("#card_input", CardInput)
        input.display = "none"
        btn = self.query_one("#exit_btn", Button)
        btn.label = label
        btn.display = "block"
        btn.focus()

    @work
    async def _async_fetch_turn_info(self):
        if self.pause:
            return
        await asyncio.to_thread(self.game_en.fetch_turn_info)
        with self.game_lock:
            sounds = []
            if not self.game_start:
                sounds.extend(["start", "open"])
                self.game_start = True
            elif self.field_info.player_scored:
                sounds.append("fen")
            elif self.field_info.player_passed:
                sounds.append("pass")
            else:
                res = self.field_info.last_field_cards.result()
                assert res.is_legal()
                if res.is_bomb():
                    if res.length >= 10:
                        sounds.append("bomb5")
                    elif res.length >= 8 or res.is_jocker_bomb():
                        sounds.append("bomb4")
                    elif res.length >= 6:
                        sounds.append("bomb3")
                    elif res.length >= 5:
                        sounds.append("bomb2")
                    else:
                        sounds.append("bomb1")
                else:
                    if res.length >= 5:
                        sounds.append("throw2")
                    else:
                        sounds.append("throw1")
            if self.field_info.game_over != GameOverType.running:
                sounds.append("clap")
            playsounds(sounds, True)
            # 牌打完了
            if self.field_info.game_over != GameOverType.running:
                return
            # 如果是当前打牌的玩家，会等待用户完成输入
            # 如果是旁观或非当前轮打牌的玩家，就继续循环
            input = self.query_one("#card_input", CardInput)
            if self.is_player and self.field_info.now_player == self.field_info.player_id:
                if self.client.config.auto_play:
                    self._handle_auto_play()
                else:
                    input.disabled = False
                    input.placeholder = "输入要打的牌"
                    self.prompt_worker = self._async_prompt_user_play()
            else:
                self._async_sync_turn({'turn': self.field_info.turn})

    @work
    async def _async_prompt_user_play(self):
        if self.pause:
            return
        await asyncio.sleep(20)
        playsounds(["ahoo"], True)

    @work
    async def _async_submit_played_cards(self, req: dict):
        if self.pause:
            return
        success = await asyncio.to_thread(self.game_en.submit_played_cards, req)
        # 提交的时候可能会因为turn不一致，导致出现强制sync的情况
        # 这个情况在仔细推理后发现是不可能存在的，如果存在属于是让我开大眼了
        if success:
            with self.game_lock:
                req = {'turn': self.field_info.turn}
            self._async_sync_turn(req)
        else:
            self.notify("因为与服务器端数据不一致，我也不知道怎么解决了，设计上不该触发，重开吧", timeout=360)
            playsounds(["ahoo"], True)

    @work
    async def _async_sync_turn(self, req: dict):
        if self.pause:
            return
        await asyncio.to_thread(self.game_en.next_turn_sync, req)
        self._async_fetch_turn_info()

    def on_mount(self):
        input = self.query_one("#card_input", CardInput)
        input.disabled = True
        if self.is_player:
            input.placeholder = "等待其他玩家出牌"
            self._handle_auto_play_placeholder(self.client.config.auto_play, init=True)
        else:
            input.display = "none" # 旁观者出个锤子牌
        self._async_fetch_turn_info()

    @on(Button.Pressed, "#exit_btn")
    def on_exit(self):
        self.app.exit()

    @on(Input.Submitted, "#card_input")
    def on_played_card_submit(self):
        input = self.query_one("#card_input", CardInput)
        if input.value == "":
            self.notify("过牌需要输入“F”")
            return
        with self.game_lock:
            res = self.game_en.check_input_playable(input.value)
            if isinstance(res, str):
                self.notify(res)
            else:
                # 一旦成功输入，就清空所有内容并且封住输入
                input.clear()
                input.disabled = True
                input.placeholder = "等待其他玩家出牌"
                if self.prompt_worker is not None:
                    self.prompt_worker.cancel()
                    self.prompt_worker = None
                self._handle_card_play(res)

    def game_over(self, game_over: GameOverType):
        messages = {
            GameOverType.double_win: "游戏结束，你的队伍获得胜利并双统（退出游戏）",
            GameOverType.win: "游戏结束，你的队伍获得胜利（退出游戏）",
            GameOverType.running: "退出游戏",
            GameOverType.lose: "游戏结束，你的队伍未能获胜（退出游戏）",
            GameOverType.double_lose: "游戏结束，你的队伍未能获胜并被双统（退出游戏）",
        }
        label = messages.get(game_over, "游戏结束（退出游戏）")
        self._show_exit_button(label)

    def toggle_auto_play(self):
        config = self.client.config
        config.auto_play = not config.auto_play
        self._handle_auto_play_placeholder(config.auto_play)
