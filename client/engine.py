import time
import threading
from logging import Logger

from client.config import Config
from client.network import NetworkManager, Channel, Transport, NetworkStopEvent
from client.tui.interface import tui_update_game_data, tui_update_chat_data
from common.logger import init_logger
from core.card import Cards, cards_str2value
from core.chat import TextMessage, VoiceMessage
from core.field_info import FieldInfo, GameOverType
from core.rule import check_cards_playable_error

class Client:
    def __init__(self, config: Config):
        self.config     : Config         = config           # 客户端配置文件
        self.game_lock  : threading.Lock = threading.Lock() # 牌局信息上锁
        self.field_info : FieldInfo      = FieldInfo()      # 牌局信息
    
    def init_network(self) -> bool:
        transport = Transport(self.config)
        self.network_mgr = NetworkManager(transport, self.config) # 对外网络对象
        return self.network_mgr.start()

    def init_engine(self):
        self.init_en = InitEngine(self.network_mgr)
        self.game_en = GameEngine(self.config, self.game_lock, self.field_info, self.network_mgr)
        self.chat_en = ChatEngine(self.config.user_name, self.network_mgr)

class InitEngine:
    def __init__(
        self,
        network_mgr: NetworkManager
    ):
        self.channel    : Channel = network_mgr.create_channel("init")
        self.logger     : Logger  = init_logger("client")
        self.channel.register_response_callback({
            "game_start": self._game_start_callback,
        })
        network_mgr.add_channel(self.channel) # 完成注册后才能加入

    """
    游戏开始的时候注册用户
    request 结构：
        node = "game_start"
    response 结构：
        node = "game_start"
        success
    """
    def game_start(self) -> bool:
        request = {
            'node': "game_start"
        }
        handle = self.channel.submit(request)
        if handle == -1: # 系统要shutdown
            return False
        res = self.channel.wait_response(handle)
        if isinstance(res, NetworkStopEvent): # 系统要shutdown
            return False
        return res

    def _game_start_callback(self, response: dict):
        assert isinstance(response, dict) and response['node'] == "game_start"
        return response['success']

class GameEngine:
    def __init__(
        self,
        config: Config,
        game_lock: threading.Lock,
        field_info: FieldInfo,
        network_mgr: NetworkManager,
    ):
        self.config     : Config         = config       # 客户端配置文件
        self.lock       : threading.Lock = game_lock    # 上锁
        self.field_info : FieldInfo      = field_info   # 牌局信息
        self.channel    : Channel        = network_mgr.create_channel("game")
        self.logger     : Logger         = init_logger("client")
        self.channel.register_response_callback({
            "send_online_statu": self._fetch_online_statu_callback,
            "send_waiting_hall_info": self._waiting_hall_callback,
            "send_field_info": self._fetch_field_info_callback,
            "send_turn_info": self._fetch_turn_info_callback,
            "recv_player_info": self._submit_played_cards_callback,
            "next_turn_sync": self._next_turn_sync_callback,
        })
        network_mgr.add_channel(self.channel) # 完成注册后才能加入

    # 检查卡牌输入是否超过手牌上限
    def check_input_holdable(self, card_str: str) -> bool:
        assert self.lock.locked(), "game lock is not locked"
        played_values = cards_str2value(card_str)
        return self.field_info.player_cards.select(played_values) is not None

    # 自动补全牌，返回补全字符串
    def auto_fill(self, card_str: str, cur_pos: int) -> str:
        assert self.lock.locked(), "game lock is not locked"
        if card_str == "":
            return ""
        fill = ""
        fill_ch = card_str[-1] if cur_pos == len(card_str) else card_str[cur_pos]
        while self.check_input_holdable(card_str + fill + fill_ch):
            fill += fill_ch
        return fill

    # 检查卡牌输入是否符合符合牌型
    def check_input_playable(self, card_str: str) -> Cards | str:
        assert self.lock.locked(), "game lock is not locked"
        assert card_str != "", "card_str is empty"
        if card_str == "F": # 过牌
            card_str = ""
        played_values = cards_str2value(card_str)
        played_cards = self.field_info.player_cards.select(played_values)
        assert played_cards is not None, "card_str is unholdable"
        played_values = played_cards.to_values()
        last_played_values = self.field_info.last_field_cards.to_values()
        res = check_cards_playable_error(played_values, last_played_values)
        return played_cards if res is None else res
    
    # 获取记牌器信息
    def fetch_played_score_cards(self) -> str:
        assert self.lock.locked(), "game lock is not locked"
        res = "打过的分牌：\n"
        res += f"5：{self.field_info.played_score_cards[0]}\n"
        res += f"B：{self.field_info.played_score_cards[1]}\n"
        res += f"K：{self.field_info.played_score_cards[2]}"
        return res

    """
    如果有用户掉线，会通知客户端更新用户状态
    response 结构：
        node = "send_online_statu"
        users_online_statu
    """
    def _fetch_online_statu_callback(self, response: dict):
        assert isinstance(response, dict) and response['node'] == "send_online_statu"
        with self.lock:
            self.field_info.users_online_statu = response['users_online_statu']
        tui_update_game_data()

    """
    当client端的turn信息与server端的turn信息不一致的时候会出现不同步的问题
    但是实际上这种情况不可能出现
    1. client端在send_turn_info后会马上next_turn_sync，会同步turn，并且继续send_turn_info保证数据一致性
    2. client端在send_turn_info后需要打牌，在设计上只有它打完牌后才会下一turn，不可能出现两端不一致的情况
    即不会出现client端要打牌，但是server端认为client端打完牌的情况
    """

    """
    等待大厅网络交互，每0.5秒一次
    request 结构：
        node = "send_waiting_hall_info"
    response 结构：
        node = "send_waiting_hall_info"
        users_name
        users_online_statu
    """
    def waiting_hall(self):
        while True:
            request = {
                'node': "send_waiting_hall_info"
            }
            handle = self.channel.submit(request)
            if handle == -1: # 系统要shutdown
                return
            res = self.channel.wait_response(handle)
            if isinstance(res, NetworkStopEvent): # 系统要shutdown
                return

            if sum(name != "" for name in self.field_info.users_name) == 6:
                break
            time.sleep(0.5)

    def _waiting_hall_callback(self, response: dict):
        assert isinstance(response, dict) and response['node'] == "send_waiting_hall_info"
        with self.lock:
            for key in ['users_name', 'users_online_statu']:
                setattr(self.field_info, key, response[key])
        tui_update_game_data()

    """
    获取牌局全局信息
    request 结构：
        node = "send_field_info"
    response 结构：
        node = "send_field_info"
        is_player
        player_id
        users_name
    """
    def fetch_field_info(self):
        request = {
            'node': "send_field_info"
        }
        handle = self.channel.submit(request)
        if handle == -1: # 系统要shutdown
            return
        self.channel.wait_response(handle)
        

    def _fetch_field_info_callback(self, response: dict):
        assert isinstance(response, dict) and response['node'] == "send_field_info"
        with self.lock:
            for key in ['is_player', 'player_id', 'users_name']:
                setattr(self.field_info, key, response[key])
        assert self.field_info.player_id >= 0

    """
    获取牌桌场上信息
    request 结构：
        node = "send_turn_info"
    response 结构：
        node = "send_turn_info"
        player_cards

        users_score
        users_cards_num
        field_cards

        turn
        first_out
        now_player
        last_player
        last_field_cards
        
        field_score
        played_score_cards
        player_scored
        player_passed
        ------
        自行计算team_scores以及game_over
        [users_cards] 如果game_over不为running会传输
    """
    def fetch_turn_info(self):
        request = {
            'node': "send_turn_info"
        }
        handle = self.channel.submit(request)
        if handle == -1: # 系统要shutdown
            return
        self.channel.wait_response(handle)

    def _fetch_turn_info_callback(self, response: dict):
        assert isinstance(response, dict) and response['node'] == "send_turn_info"
        with self.lock:
            for key in [
                'player_cards', 
                'users_score', 'users_cards_num', 'field_cards',
                'turn', 'first_out', 'now_player', 'last_player', 'last_field_cards',
                'field_score', 'played_score_cards', 'player_scored', 'player_passed'
            ]:
                setattr(self.field_info, key, response[key])
            assert self.field_info.now_player >= 0
            self.field_info.update_team_scores_and_game_over()
            if self.field_info.game_over != GameOverType.running:
                self.field_info.users_cards = response['users_cards']
        tui_update_game_data()

    """
    提交用户打牌的信息
    request 结构：
        node = 'recv_player_info'
        turn
        player_id
        player_cards
        player_field_cards
    response 结构：
        node = "recv_player_info"
        success = True/False
    """
    def submit_played_cards(self, _request: dict) -> bool:
        request = {
            'node': "recv_player_info",
        }
        for key in ['turn', 'player_id', 'player_cards', 'player_field_cards']:
            request[key] = _request[key]
        handle = self.channel.submit(request)
        if handle == -1: # 系统要shutdown
            return False
        success = self.channel.wait_response(handle)
        if isinstance(success, NetworkStopEvent): # 系统要shutdown
            return False
        assert isinstance(success, bool)
        return success

    def _submit_played_cards_callback(self, response: dict) -> bool:
        assert isinstance(response, dict) and response['node'] == "recv_player_info"
        return response['success']

    """
    在每轮(每次有用户出牌)后，server会通知client可以获取新一轮数据了
    request 结构：
        node = "next_turn_sync"
        turn
    response 结构
        node = "next_turn_sync"
    """
    def next_turn_sync(self, _request: dict):
        request = {
            'node': "next_turn_sync",
            'turn': _request['turn'],
        }
        handle = self.channel.submit(request)
        if handle == -1: # 系统要shutdown
            return
        self.channel.wait_response(handle)

    def _next_turn_sync_callback(self, response: dict):
        assert isinstance(response, dict) and response['node'] == "next_turn_sync"

class ChatEngine:
    def __init__(
        self,
        user_name: str,
        network_mgr: NetworkManager,
    ):
        self.user_name  : str                = user_name # 用户名
        self.lock       : threading.Lock     = threading.Lock() # 上锁
        self.text_msgs  : list[TextMessage]  = [] # 还未处理的消息
        self.voice_msgs : list[VoiceMessage] = [] # 还未处理的语音
        self.channel    : Channel            = network_mgr.create_channel("chat")
        self.channel.register_response_callback({
            "send_user_msgs": self._fetch_user_msgs_callback,
            "recv_user_text": self._submit_text_msg_callback,
            "recv_user_voice": self._submit_voice_msg_callback,
        })
        network_mgr.add_channel(self.channel) # 完成注册后才能加入

    def pop_text_msg(self) -> TextMessage | None:
        with self.lock:
            if len(self.text_msgs) > 0:
                return self.text_msgs.pop(0)
            else:
                return None

    def pop_voice_msg(self) -> VoiceMessage | None:
        with self.lock:
            if len(self.voice_msgs) > 0:
                return self.voice_msgs.pop(0)
            else:
                return None

    """
    当聊天室的新消息进来的时候会发给client
    response 结构：
        send_user_msgs
        texts
        voices
    """
    def _fetch_user_msgs_callback(self, response: dict):
        assert isinstance(response, dict) and response['node'] == "send_user_msgs"
        with self.lock:
            self.text_msgs.extend(response['texts'])
            self.voice_msgs.extend(response['voices'])
        tui_update_chat_data()
    
    """
    把用户输入的消息传给server
    request 结构：
        recv_user_text
        text
    response 结构：
        recv_user_msg
    """
    def submit_text_msg(self, text: str):
        msg = TextMessage(self.user_name, text)
        request = {
            'node': "recv_user_text",
            'text': msg
        }
        handle = self.channel.submit(request)
        if handle == -1: # 系统要shutdown
            return
        self.channel.wait_response(handle)

    def _submit_text_msg_callback(self, response: dict):
        assert isinstance(response, dict) and response['node'] == "recv_user_text"

    """
    把用户输入的语音（方言）传给server
    request 结构：
        recv_user_voice
        voice
    response 结构：
        recv_user_voice
    """
    def submit_voice_msg(self, voice: str, gender: str):
        msg = VoiceMessage(self.user_name, voice, gender)
        request = {
            'node': "recv_user_voice",
            'voice': msg
        }
        handle = self.channel.submit(request)
        if handle == -1: # 系统要shutdown
            return
        self.channel.wait_response(handle)

    def _submit_voice_msg_callback(self, response: dict):
        assert isinstance(response, dict) and response['node'] == "recv_user_voice"
