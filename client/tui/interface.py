from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from client.tui.app import GameApp
    from client.engine import Client

app: GameApp = None # type: ignore

def tui_start(client: Client):
    global app
    from client.tui.app import GameApp
    app = GameApp(client)
    app.run()

def tui_update_game_data():
    from client.tui.types import GameDataUpdate
    app.post_message(GameDataUpdate())

def tui_update_chat_data():
    from client.tui.types import ChatDataUpdate
    app.post_message(ChatDataUpdate())

def tui_network_fail():
    from client.tui.types import NetworkFail
    app.post_message(NetworkFail())

def tui_notify_msg(msg: str, timeout: float | None = None):
    from client.tui.types import NotifyMessage
    app.post_message(NotifyMessage(msg, timeout))