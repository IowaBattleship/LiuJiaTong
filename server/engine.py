import copy
import random
from typing import Callable, TypeAlias

from common.console import success
from common.logger import init_logger
from core.chat import VoiceMessage, TextMessage
from core.field_info import GameOverType
from server.game_vars import gvar

InitCallback: TypeAlias = Callable[[bool, int], None]

class InitEngine:
    def __init__(self, user_name: str, init_callback: InitCallback):
        self.inited = False
        self.user_name = user_name
        self.init_callback = init_callback
        self.request_callback = {
            "game_start": self._on_game_start,
        }

    def on_recovery(self):
        pass

    def on_request(self, reqs: list[dict]) -> list[dict]:
        reses = []
        for req in reqs:
            reses.extend(self.request_callback[req['node']](req))
        for res in reses:
            assert 'node' in res
            assert 'future' in res
        return copy.deepcopy(reses)

    def _on_game_start(self, req: dict) -> list[dict]:
        assert isinstance(req, dict) and req['node'] == "game_start"
        init_success = True
        if not self.inited:
            with gvar.users_register_lock:
                if not gvar.serving_new_users:
                    init_success = False
                else:
                    if gvar.users_num < 6: # player
                        is_player = True
                        player_id = gvar.users_player_id[gvar.users_num]
                        with gvar.game_lock:
                            gvar.field_info.users_name[player_id] = self.user_name
                            success(f"New player {self.user_name} registered (player id: {player_id})")
                    else: # onlooker
                        is_player = False
                        player_id = random.randint(0, 5)
                        with gvar.game_lock:
                            text = f"{self.user_name}正在偷窥{gvar.field_info.users_name[player_id]}的视角"
                            success(f"New onlooker {self.user_name} registered, viewing {gvar.field_info.users_name[player_id]} ({player_id})")
                        gvar.chat_room.publish(TextMessage("", text))
                    gvar.users_num += 1
                    if gvar.users_num == 6:
                        gvar.user_register_ready_event.set()
                    # 注册完需要初始化其他引擎
                    self.init_callback(is_player, player_id)
                    self.inited = True
        res = []
        res.append({
            'node': "game_start",
            'success': init_success,
            'future': req['future'],
        })
        return res

class GameEngine:
    def __init__(self, is_player: bool, player_id: int):
        self.is_player = is_player
        self.player_id = player_id
        self.users_online_statu = [False] * 6
        # 记录客户端/服务券engine目前的turn，用于User比较进度
        # 需要受到gvar.game_lock的保护
        self.client_turn = 0
        self.server_turn = 0
        self.next_turn_sync_future: int | None = None
        self.request_callback = {
            "next_turn_sync": self._on_next_turn_sync,
            "send_waiting_hall_info": self._on_send_waiting_hall_info,
            "send_field_info": self._on_send_field_info,
            "send_turn_info": self._on_send_turn_info,
            "recv_player_info": self._on_recv_player_info,
        }
        self.logger = init_logger("server")

    def update_online_statu(self, statu: bool):
        if self.is_player:
            with gvar.game_lock:
                gvar.field_info.users_online_statu[self.player_id] = statu
                if statu:
                    text = ""
                else:
                    text = f"{gvar.field_info.users_name[self.player_id]}掉线了"
            if text != "":
                gvar.chat_room.publish(TextMessage("", text))

    def on_recovery(self):
        self.next_turn_sync_future = None # 由于断线重连，之前提交的异步请求就作废了

    # 数据结构在client端(client.engine)有写
    def on_request(self, reqs: list[dict]) -> list[dict]:
        with gvar.game_lock:
            reses = []
            for req in reqs:
                reses.extend(self.request_callback[req['node']](req))
            reses.extend(self._on_send_online_statu())
            reses.extend(self._check_next_turn_sync())
            for res in reses:
                assert 'node' in res
                assert 'future' in res
            return copy.deepcopy(reses)

    def _on_send_online_statu(self) -> list[dict]:
        assert gvar.game_lock.locked()
        res = []
        if self.users_online_statu != gvar.field_info.users_online_statu:
            self.users_online_statu = gvar.field_info.users_online_statu.copy()
            res.append({
                'node': "send_online_statu",
                'users_online_statu': self.users_online_statu,
                'future': 0,
            })
        return res

    def _on_send_waiting_hall_info(self, req: dict) -> list[dict]:
        assert isinstance(req, dict) and req['node'] == "send_waiting_hall_info"
        assert gvar.game_lock.locked()
        res = []
        res.append({
            'node': "send_waiting_hall_info",
            'users_name': gvar.field_info.users_name,
            'users_online_statu': gvar.field_info.users_online_statu,
            'future': req['future'],
        })
        return res

    def _on_send_field_info(self, req: dict) -> list[dict]:
        assert isinstance(req, dict) and req['node'] == "send_field_info"
        assert gvar.game_lock.locked()
        res = []
        res.append({
            'node': "send_field_info",
            'is_player': self.is_player,
            'player_id': self.player_id,
            'users_name': gvar.field_info.users_name,
            'future': req['future'],
        })
        return res

    def _on_send_turn_info(self, req: dict) -> list[dict]:
        assert isinstance(req, dict) and req['node'] == "send_turn_info"
        assert gvar.game_lock.locked()
        while gvar.inconsistent_field_info:
            gvar.consist_field_info_cond.wait()
        res = []
        field_info = gvar.field_info
        _res: dict = {'node': "send_turn_info", 'future': req['future'],}
        _res['player_cards'] = field_info.users_cards[self.player_id]
        for key in [
            'users_score', 'users_cards_num', 'field_cards',
            'turn', 'first_out', 'now_player', 'last_player', 'last_field_cards',
            'field_score', 'played_score_cards', 'player_scored', 'player_passed'
        ]:
            _res[key] = getattr(field_info, key)
        if field_info.game_over != GameOverType.running:
            _res['users_cards'] = field_info.users_cards
        res.append(_res)
        return res

    def _on_recv_player_info(self, req: dict) -> list[dict]:
        assert isinstance(req, dict) and req['node'] == "recv_player_info"
        assert gvar.game_lock.locked()
        field_info = gvar.field_info
        res = []
        if req['turn'] == field_info.turn:
            # 需要标注目前的field info是不一致，在Manager(next_turn)中解锁
            gvar.inconsistent_field_info = True
            player_id: int = req['player_id']
            assert field_info.now_player == player_id
            field_info.users_cards[player_id] = req['player_cards']
            field_info.users_cards_num[player_id] = len(field_info.users_cards[player_id])
            field_info.field_cards[player_id] = req['player_field_cards']
            field_info.field_score += field_info.field_cards[player_id].score()
            field_info.played_score_cards = [x + y for x, y in zip(
                field_info.played_score_cards,
                field_info.field_cards[player_id].score_cards()
            )]
            # 在同步完数据后，触发event通知User继续流程
            gvar.recv_player_info_user_ready_event.set()
            res.append({
                'node': "recv_player_info",
                'success': True,
                'future': req['future'],
            })
        else: # 信息不一致，但是实际上不会触发，但是防止意外情况留着
            self.logger.error("how can you get there? this branch should not be invoked")
            res.append({
                'node': "recv_player_info",
                'success': False,
                'future': req['future'],
            })
        return res

    def _check_next_turn_sync(self) -> list[dict]:
        assert gvar.game_lock.locked()
        # 一旦两边turn不一致就相当于可以通知client进行下一轮
        res = []
        if self.next_turn_sync_future is not None and \
            self.server_turn > self.client_turn:
            res.append({
                'node': "next_turn_sync",
                'future': self.next_turn_sync_future
            })
            self.next_turn_sync_future = None
        return res

    def _on_next_turn_sync(self, req: dict) -> list[dict]:
        assert isinstance(req, dict) and req['node'] == "next_turn_sync"
        assert self.next_turn_sync_future is None

        self.client_turn = req['turn']
        self.next_turn_sync_future = req['future']
        return []

class ChatEngine:
    def __init__(self, is_player: bool, player_id: int, id: str):
        self.player_prefix = "Player" if is_player else "Onlooker"
        self.player_id = player_id
        self.id = id

        self.request_callback = {
            'recv_user_text': self._on_recv_user_text,
            'recv_user_voice': self._on_recv_user_voice,
        }
        self.logger = init_logger("server")

        gvar.chat_room.subscribe(self.id)

    def close(self):
        gvar.chat_room.unsubscribe(self.id)

    def on_recovery(self):
        # 获取全部数据并不使用达成clear的目的
        gvar.chat_room.fetch_all(self.id)

    # 数据结构在client端(client.engine)有写
    def on_request(self, reqs: list[dict]) -> list[dict]:
        res = []
        for req in reqs:
            res.extend(self.request_callback[req['node']](req))
        res.extend(self._on_send_user_msgs())
        return res # 由于所有数据都是本地数据，不需要深拷贝

    def _on_send_user_msgs(self) -> list[dict]:
        texts, voices = gvar.chat_room.fetch_all(self.id)
        res = []
        if texts != [] or voices != []:
            res.append({
                'node': "send_user_msgs",
                'texts': texts,
                'voices': voices,
                'future': 0,
            })
        return res

    def _on_recv_user_text(self, req: dict) -> list[dict]:
        assert isinstance(req, dict) and req['node'] == "recv_user_text"
        res = []
        msg = req['text']
        assert isinstance(msg, TextMessage)
        gvar.chat_room.publish(msg)
        res.append({
            'node': "recv_user_text",
            'future': req['future'],
        })
        log = f"{self.player_prefix} {msg.user_name} ({self.player_id}) publishes a text message: {msg.text}"
        print(log)
        self.logger.info(log)
        return res

    def _on_recv_user_voice(self, req: dict) -> list[dict]:
        assert isinstance(req, dict) and req['node'] == "recv_user_voice"
        res = []
        msg = req['voice']
        assert isinstance(msg, VoiceMessage)
        gvar.chat_room.publish(msg)
        res.append({
            'node': "recv_user_voice",
            'future': req['future'],
        })
        log = f"{self.player_prefix} {msg.user_name} ({self.player_id}) publishes a voice message: {msg.voice} ({msg.gender})"
        print(log)
        self.logger.info(log)
        return res