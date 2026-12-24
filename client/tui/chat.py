import asyncio
import random

from textual import work, on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.suggester import Suggester
from textual.widget import Widget
from textual.widgets import Input, Static

from client.tui.types import *
from core.sound import playsounds

EXTENDID: dict[str, str] = {
    '1': '01',
    '2': '02',
    '3': '03',
    '4': '04',
    '5': '05',
    '6': '06',
    '7': '07',
    '8': '08',
    '9': '09',
}

ID2VOICE: dict[str, str] = {
    '01':'不好意思，我要离开会！',
    '02':'别吵，别吵，专心打牌吧！',
    '03':'不要走决战到天亮！',
    '04':'都是本地人交个朋友吧！',
    '05':'跟你搭档真倒霉！',
    '06':'坑爹啊，会玩吗？',
    '07':'快点吧，我等到花儿都谢了！',
    '08':'你快走，别管我！',
    '09':'你是MM还是GG？',
    '10':'牌不好！',
    '11':'让他出！',
    '12':'让我收拾他！',
    '13':'我要不起，你压住他！',
    '14':'我要走了，下次再玩吧！',
    '15':'小意思，这些赏你的！',
    '16':'要输了，你快走吧！',
    '17':'有炸弹没？',
    '18':'晕！打错牌了！',
    '19':'这牌打得也太给力了吧！',
    '20':'抓分啊！',
}

VOICE2FILE: dict[str, str] = {
    '不好意思，我要离开会！': 'away',
    '别吵，别吵，专心打牌吧！': 'quiet',
    '不要走决战到天亮！': 'stay',
    '都是本地人交个朋友吧！': 'friends',
    '跟你搭档真倒霉！': 'unlucky',
    '坑爹啊，会玩吗？': 'clueless',
    '快点吧，我等到花儿都谢了！': 'hurry',
    '你快走，别管我！': 'escape',
    '你是MM还是GG？': 'gender',
    '牌不好！': 'badhand',
    '让他出！': 'pass',
    '让我收拾他！': 'challenge',
    '我要不起，你压住他！': 'cover',
    '我要走了，下次再玩吧！': 'goodbye',
    '小意思，这些赏你的！': 'tip',
    '要输了，你快走吧！': 'rush',
    '有炸弹没？': 'bomb',
    '晕！打错牌了！': 'mistake',
    '这牌打得也太给力了吧！': 'bravo',
    '抓分啊！': 'score',
}

class ChatSuggester(Suggester):
    async def get_suggestion(self, value: str) -> str | None:
        elems = value.split()
        if len(elems) == 0:
            return None
        first = elems[0]
        if len(elems) == 1: # 命令的补全
            COMMANDS = {
                "/v": "/voice",
                "/l": "/list",
                "/p": "/played",
                "/h": "/help",
            }
            for prefix, command in COMMANDS.items():
                if first.startswith(prefix) and command.startswith(first):
                    # 如果在输完命令后空格之类的就不管
                    return command if value.endswith(first) else None
        if len(elems) == 2 and first in ['/v', '/voice']: # voice的补全
            voice = elems[1]
            if voice in EXTENDID:
                voice = EXTENDID[voice]
            if voice in ID2VOICE: # 如果给的是语音ID
                hint = value.replace(elems[1], ' ' * len(elems[1]))
                hint += ID2VOICE[voice]
                return hint
            for real_voice in VOICE2FILE.keys():
                if real_voice.startswith(voice):
                    return value.replace(elems[1], real_voice)
        return None

class ChatInput(Input):
    BINDINGS = [
        Binding("tab", "cursor_right", show=False, priority=True),
    ]

    def action_cursor_right(self, select: bool = False):
        before = self.value
        super().action_cursor_right(select)
        if self.value != before: # 单纯移动光标不会改变 value
            adjusted = self.after_completion(self.value)
            if adjusted is not None:
                self.value = adjusted
                self.cursor_position = len(self.value)

    def after_completion(self, value: str) -> str | None:
        elems = value.split()
        if len(elems) == 2 and elems[0] in ["/v", "/voice"]:
            return f"{elems[0]} {elems[1]}"
        return None

class ChatPanel(Widget, ClientMixin):
    DEFAULT_CSS = """
    ChatPanel {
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

    #chat_content {
        width: 100%;
        height: 1fr;
        padding: 1 0 0 0;
    }

    #chat_input {
        width: 100%;
        height: 3;
        border: tall $primary;
        background: $panel;
    }
    
    .chat-box {
        width: 100%;
        height: auto;
        margin-bottom: 1;
        padding: 0 1;
        text-wrap: wrap;
    }
    """

    DEFAULT_CLASSES = "chat-data-required"

    def __init__(self, max_msgs: int = 100, **kwargs):
        super().__init__(**kwargs)
        self.max_msgs = max_msgs
        self.handling_voice_msgs = False
        self.msgs: list[Static] = []

    def compose(self) -> ComposeResult:
        yield Static("聊天室", id="panel_title")
        yield VerticalScroll(id="chat_content")
        yield ChatInput(placeholder="输入聊天内容", id="chat_input", suggester=ChatSuggester(case_sensitive=True))

    def _append_message(self, text: str):
        scroll = self.query_one("#chat_content", VerticalScroll)
        new_msg = Static(text, classes="chat-box", markup=False)
        scroll.mount(new_msg)
        new_msg.scroll_visible()
        self.msgs.append(new_msg)
        if len(self.msgs) > self.max_msgs:
            old_msg = self.msgs.pop(0)
            old_msg.remove()

    def _check_messages(self):
        self._async_handle_text_msgs()
        if not self.handling_voice_msgs:
            self._async_handle_voice_msgs()

    def _disable_input(self):
        chat_input = self.query_one("#chat_input", ChatInput)
        chat_input.disabled = True

    def _store_and_clear_chat_input(self):
        input = self.query_one("#chat_input", ChatInput)
        input.clear()

    def _gen_user_prefix(self, user_name: str):
        return "" if user_name == "" else f"{user_name}："

    @work
    async def _async_handle_text_msgs(self):
        if self.pause:
            return
        while msg := self.chat_en.pop_text_msg():
            text = self._gen_user_prefix(msg.user_name) + msg.text
            self._append_message(text)

    @work
    async def _async_handle_voice_msgs(self):
        if self.pause:
            return
        self.handling_voice_msgs = True
        while msg := self.chat_en.pop_voice_msg():
            text = self._gen_user_prefix(msg.user_name) + f"[{msg.voice}]"
            self._append_message(text)
            assert msg.voice in VOICE2FILE
            filename = f"{msg.gender}_{VOICE2FILE[msg.voice]}"
            await asyncio.to_thread(playsounds, [filename], False)
        self.handling_voice_msgs = False

    @work
    async def _async_submit_text_msg(self, text: str):
        if self.pause:
            return
        await asyncio.to_thread(self.chat_en.submit_text_msg, text)

    @work
    async def _async_submit_voice_msg(self, voice: str, gender: str):
        if self.pause:
            return
        await asyncio.to_thread(self.chat_en.submit_voice_msg, voice, gender)

    @on(Input.Submitted, "#chat_input")
    def on_chat_input_submit(self):
        input = self.query_one("#chat_input", ChatInput)
        if input.value == "": # 输入为空啥都不管
            return
        elems = input.value.split()
        if len(elems) == 0:
            self.notify(f"未知文本：{input.value}", markup=False)
        elif elems[0].startswith("/"): # 是命令行
            if elems[0] in ["/v", "/voice"]: # 发送语音
                if len(elems) == 1:
                    self.notify("语音ID/标签缺失", markup=False)
                elif len(elems) == 2:
                    voice = elems[1]
                    if voice in EXTENDID: # 如果输入没有前导零可以扩展
                        voice = EXTENDID[voice]
                    if voice in ID2VOICE: # 如果输入ID先映射成内容
                        voice = ID2VOICE[voice]
                    if voice in VOICE2FILE:
                        gender = "female" if random.randint(0, 1) == 0 else "male"
                        self._async_submit_voice_msg(voice, gender)
                        self._store_and_clear_chat_input()
                    else:
                        self.notify(f"未知语音：{elems[1]}", markup=False)
                else:
                    self.notify("格式不符：/v[oice] <语音ID/标签>", markup=False)
            elif elems[0] in ["/l", "/list"]: # 查看语音ID列表
                if len(elems) == 1:
                    text = "语音标签及其对应ID：\n"
                    text += "\n".join([
                        f"{id}：{voice}"
                        for id, voice in ID2VOICE.items()
                    ])
                    self._append_message(text)
                    self._store_and_clear_chat_input()
                else:
                    self.notify("格式不符：/l[ist]", markup=False)
            elif elems[0] in ["/p", "/played"]: # 查看记牌器
                if len(elems) == 1:
                    with self.game_lock:
                        text = self.game_en.fetch_played_score_cards()
                    self._append_message(text)
                    self._store_and_clear_chat_input()
                else:
                    self.notify("格式不符：/p[layed]", markup=False)
            elif elems[0] in ["/h", "/help"]: # 查看帮助
                if len(elems) == 1:
                    text = "可用命令：\n"
                    text += "/v[oice] <语音ID/标签>\n"
                    text += "/l[ist]\n"
                    text += "/p[layed]\n"
                    text += "/h[elp]"
                    self._append_message(text)
                    self._store_and_clear_chat_input()
                else:
                    self.notify("格式不符：/h[elp]", markup=False)
            else:
                self.notify(f"未知命令：{elems[0]}", markup=False)
        else: # 是普通文本
            text = input.value
            self._async_submit_text_msg(text)
            self._store_and_clear_chat_input()

    def on_mount(self):
        self._check_messages()

    def on_chat_data_update(self, env: ChatDataUpdate):
        self._check_messages()
        env.stop()

    def game_over(self):
        self._disable_input()
