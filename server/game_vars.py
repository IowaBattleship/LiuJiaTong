import random
import time
import threading
from typing import Dict

from core.field_info import FieldInfo
from server.chat_room import ChatRoom

class Game_Var:
    def init_game_env(self):
        assert self.game_lock.locked()
        self.field_info = FieldInfo(now_player=0, player_id=0)
    
    def init_global_env(self, static_user_order: bool = False):
        from server.game_handler import GameHandler
        assert self.users_register_lock.locked()
        self.serving_game_round += 1
        self.serving_new_users = False
        self.server_fingerprint = str(time.time())
        self.users_cookie: Dict[str, GameHandler] = {}
        self.users_num = 0
        self.users_player_id = [i for i in range(6)]
        if static_user_order == False:
            random.shuffle(self.users_player_id)
        self.user_register_ready_event.clear()
        self.game_over_finished_event.clear()
    
    def __init__(self) -> None:
        # 用户登录
        self.users_register_lock = threading.Lock()
        self.serving_game_round = 0
        # 允不允许新的用户加入
        self.serving_new_users = False
        # 服务端的指纹，判断是否是相同对局，只允许Manager修改
        self.server_fingerprint = ""
        self.users_cookie = {}
        # 在游戏结束的时候，每个User会经过锁让users_register_lock递减
        # 直到为0时，会调用game_over_finished_event
        self.users_num = 0
        self.users_player_id = [0] * 6
        # 聊天室
        self.chat_room = ChatRoom()
        # 牌局变量
        self.game_lock = threading.Lock()
        with self.game_lock:
            self.init_game_env()
        # 由于一个牌局轮次的更新会出现多个阶段，中间可能会读到不一致的数据，所以用一个条件变量控制
        self.inconsistent_field_info = False
        self.consist_field_info_cond = threading.Condition(self.game_lock)
        # 当凑满6个人的时候，最后一名玩家会通知Manager准备游戏
        self.user_register_ready_event = threading.Event()
        # 打牌的玩家跟Manager通信(request 唤醒 User 然后再由 User 唤醒 Manager)
        # 照理应该是用barrier防止event重复set，但是由于有next_turn_sync
        # 打牌的玩家会阻塞等待，除非Manager去主动唤醒
        # 所以这里用event没啥问题
        self.recv_player_info_user_ready_event = threading.Event()
        self.recv_player_info_manager_ready_event = threading.Event()
        # 由Manager给所有玩家/旁观者信号，通知他们能够进行下一轮send turn info
        self.next_turn_sync_cond = threading.Condition(self.game_lock)
        # 当最后一名玩家/旁观者退出时，会通知Manager准备新一轮的游戏
        self.game_over_finished_event = threading.Event()

gvar = Game_Var()