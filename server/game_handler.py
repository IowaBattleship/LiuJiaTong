import random
import secrets
import socket
import string
import threading
from socketserver import BaseRequestHandler

from common.console import success, error, warn
from common.logger import init_logger
from core.chat import TextMessage
from server.engine import ChatEngine, GameEngine
from server.game_vars import gvar
from server.network import NetworkHandler, NetChannel, IOHandler, IOInstallCallback

def generate_cookie(length=8):
    # 可以使用的字符集合
    characters = string.ascii_letters + string.digits
    # 使用 secrets 模块生成安全的随机字符串
    cookie = ''.join(secrets.choice(characters) for _ in range(length))
    return cookie

class GameHandler:
    def __init__(self, is_player: bool, player_id: int, pid: int) -> None:
        self.game_en = GameEngine(is_player, player_id, pid)
        self.chat_en = ChatEngine(is_player, player_id, pid)
        self.net_hd = NetworkHandler(self.game_en.update_online_statu)

        ch = NetChannel(self.game_en.on_recovery, self.game_en.on_request)
        self.net_hd.add_channel("game", ch)
        ch = NetChannel(self.chat_en.on_recovery, self.chat_en.on_request)
        self.net_hd.add_channel("chat", ch)
        
        self.thread = threading.Thread(target=self.start_new_user_thread)
        self.logger = init_logger("server")

        self.thread.start()

    def join(self):
        self.thread.join()
        self.chat_en.close()
        
    def start_new_user_thread(self):
        from server.user import User
        user = User(self)
        user.run()

class GameSocketHandler(BaseRequestHandler):
    def __init__(self, request, client_address, server):
        assert isinstance(request, socket.socket)
        self.sock = request
        self.client_address = client_address
        
        super().__init__(request, client_address, server)

    def handle(self):
        address, pid = self.client_address
        print(f"{address}({pid}) connected")
        IOHandler(self.sock, pid, register_game_handler).run()

def register_game_handler(
    install_callback: IOInstallCallback, 
    server_fingerprint: str,
    cookie: str, 
    pid: int,
    user_name: str
):
    with gvar.users_register_lock:
        if cookie in gvar.users_cookie:
            game_hd = gvar.users_cookie[cookie]
            warn(f"Recovery connection with cookie ({cookie})")
        else:
            if not gvar.serving_new_users:
                error(f"Stop serving new users")
                return False, "", 0
            if server_fingerprint != "" and server_fingerprint != gvar.server_fingerprint:
                error(f"Client fingerprint ({server_fingerprint}) does not match "
                      f"expected server fingerprint ({gvar.server_fingerprint})")
                return False, "", 0
            if gvar.users_num < 6: # player
                is_player = True
                player_id = gvar.users_player_id[gvar.users_num]
                with gvar.game_lock:
                    gvar.field_info.users_name[player_id] = user_name
                    success(f"New player {user_name} registered (player id: {player_id})")
            else: # onlooker
                is_player = False
                player_id = random.randint(0, 5)
                with gvar.game_lock:
                    text = f"{user_name}正在偷窥{gvar.field_info.users_name[player_id]}的视角"
                    success(f"New onlooker {user_name} registered, viewing {gvar.field_info.users_name[player_id]} ({player_id})")
                gvar.chat_room.publish(TextMessage("", text))
            gvar.users_num += 1
            if gvar.users_num == 6:
                gvar.user_register_ready_event.set()
            game_hd = GameHandler(is_player, player_id, pid)
            while True:
                cookie = generate_cookie()
                if gvar.users_cookie.get(cookie) is None:
                    break
            gvar.users_cookie[cookie] = game_hd
        install_callback(game_hd.net_hd.IO_handler_callbacks())
        return True, cookie, game_hd.net_hd.get_message_counter()