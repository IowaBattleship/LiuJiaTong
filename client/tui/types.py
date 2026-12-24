import threading
from textual.message import Message

from client.engine import Client, InitEngine, GameEngine, ChatEngine
from core.field_info import FieldInfo
from client.tui.theme import COLORS

class ClientMixin:
    @property
    def client(self) -> Client:
        return self.app.client # type: ignore
    @property
    def pause(self) -> bool:
        return self.app.pause # type: ignore
    @property
    def field_info(self) -> FieldInfo:
        return self.app.client.field_info # type: ignore
    @property
    def init_en(self) -> InitEngine:
        return self.app.client.init_en # type: ignore
    @property
    def game_lock(self) -> threading.Lock:
        return self.app.client.game_lock # type: ignore
    @property
    def game_en(self) -> GameEngine:
        return self.app.client.game_en # type: ignore
    @property
    def chat_en(self) -> ChatEngine:
        return self.app.client.chat_en # type: ignore

class ChatDataUpdate(Message):
    pass

class GameDataUpdate(Message):
    pass

class NetworkFail(Message):
    pass

class NotifyMessage(Message):
    def __init__(self, msg: str, timeout: float | None) -> None:
        super().__init__()
        self.msg = msg
        self.timeout = timeout

class PauseApp(Message):
    pass

ASCII_ART = r'''
    __    _              ___          ______
   / /   (_)_  __       / (_)___ _   /_  __/___  ____  ____ _
  / /   / / / / /  __  / / / __ `/    / / / __ \/ __ \/ __ `/
 / /___/ / /_/ /  / /_/ / / /_/ /    / / / /_/ / / / / /_/ /
/_____/_/\__,_/   \____/_/\__,_/    /_/  \____/_/ /_/\__, /
                                                    /____/
'''

ONLINE = f'🟢 [{COLORS["mine"]}]在线[/]'
OFFLINE = f'🔴 [{COLORS["opponent"]}]离线[/]'
