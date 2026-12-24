import secrets
import socket
import string
import threading
from socketserver import BaseRequestHandler

from common.console import error, warn
from common.logger import init_logger
from server.engine import InitEngine, ChatEngine, GameEngine
from server.game_vars import gvar
from server.network import NetworkHandler, NetChannel, IOHandler, IOInstallCallback

def generate_cookie(length=8):
    # 可以使用的字符集合
    characters = string.ascii_letters + string.digits
    # 使用 secrets 模块生成安全的随机字符串
    cookie = ''.join(secrets.choice(characters) for _ in range(length))
    return cookie

class GameHandler:
    def __init__(self, user_name: str, cookie: str) -> None:
        self.user_name = user_name
        self.cookie = cookie
        self.net_hd = NetworkHandler()
        self.thread = None
        self.logger = init_logger("server")

        self.init_en = InitEngine(self.user_name, self.init_engine)
        ch = NetChannel(self.init_en.on_recovery, self.init_en.on_request)
        self.net_hd.add_channel("init", ch)

    def init_engine(self, is_player: bool, player_id: int):
        self.game_en = GameEngine(is_player, player_id)
        ch = NetChannel(self.game_en.on_recovery, self.game_en.on_request)
        self.net_hd.add_channel("game", ch)
        self.net_hd.install_online_statu_callback(self.game_en.update_online_statu)

        self.chat_en = ChatEngine(is_player, player_id, self.cookie)
        ch = NetChannel(self.chat_en.on_recovery, self.chat_en.on_request)
        self.net_hd.add_channel("chat", ch)

        self.thread = threading.Thread(target=self.start_new_user_thread)
        self.thread.start()

    def is_inited(self) -> bool:
        return self.thread is not None

    def join(self):
        # 这里的stop是为了保证如果有线程还没有start_game时链接也得全断掉
        self.net_hd.stop()
        if self.thread:
            self.thread.join()
            self.chat_en.close()
        
    def start_new_user_thread(self):
        from server.user import User
        User(self).run()

class GameSocketHandler(BaseRequestHandler):
    def __init__(self, request, client_address, server):
        assert isinstance(request, socket.socket)
        self.sock = request
        self.client_address = client_address
        
        super().__init__(request, client_address, server)

    def handle(self):
        address, port = self.client_address
        print(f"{address}({port}) connected")
        addr = f"{address}:{port}"
        IOHandler(self.sock, addr, register_game_handler).run()

def register_game_handler(
    install_callback: IOInstallCallback, 
    server_fingerprint: str,
    cookie: str, 
    user_name: str
):
    with gvar.users_register_lock:
        if cookie in gvar.users_cookie:
            game_hd = gvar.users_cookie[cookie]
            if not game_hd.is_inited() and not gvar.serving_new_users: # 可能会有新用户加入牌局
                error(f"Stop serving new users")
                return False, ""
            else:
                warn(f"Recovery connection with cookie ({cookie})")
        else:
            if not gvar.serving_new_users:
                error(f"Stop serving new users")
                return False, ""
            if server_fingerprint != "" and server_fingerprint != gvar.server_fingerprint:
                error(f"Client fingerprint ({server_fingerprint}) does not match "
                      f"expected server fingerprint ({gvar.server_fingerprint})")
                return False, ""
            while True:
                cookie = generate_cookie()
                if gvar.users_cookie.get(cookie) is None:
                    break
            game_hd = GameHandler(user_name, cookie)
            gvar.users_cookie[cookie] = game_hd
        install_callback(game_hd.net_hd.IO_handler_callbacks())
        return True, cookie