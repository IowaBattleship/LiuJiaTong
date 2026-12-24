from common.logger import init_logger
from core.field_info import GameOverType
from server.game_handler import GameHandler
from server.game_vars import gvar
from server.state_machine import GameState, GameStateMachine

class User(GameStateMachine): 
    def game_start(self): 
        # 这部分由Network模块代工，这个节点仅用于hint用
        pass
    
    def game_over(self): 
        # 每个用户按照次序退出，所有退出完后通知Manager进行最后的清理工作
        self.game_hd.net_hd.stop()
        with gvar.users_register_lock:
            player_prefix = "Player" if self.is_player else "Onlooker"
            print(f"{player_prefix} {self.user_name} ({self.player_id}) exits")
            gvar.users_num -= 1
            if gvar.users_num == 0:
                gvar.game_over_finished_event.set()

    def next_turn(self): 
        raise RuntimeError("Unsupport state")
    
    def send_waiting_hall_info(self):
        # 这部分由Network模块代工，这个节点仅用于hint用
        pass

    def send_field_info(self): 
        # 这部分由Network模块代工，这个节点仅用于hint用
        pass

    def send_turn_info(self): 
        # 这部分由Network模块代工，这个节点仅用于hint用
        with gvar.game_lock:
            self.__game_over = gvar.field_info.game_over
    
    def recv_player_info(self): 
        # 这部分由Network模块代工，这个节点仅用于hint用
        # 判断是否是当前打牌玩家
        if not self.is_player:
            return
        with gvar.game_lock:
            # 确保是当前轮，当并发非常高的情况下会出现在当轮读到下一轮的数据（因为没有等待）
            # 然而下一轮的数据可能刚好需要等待用户出牌
            if self.game_hd.game_en.server_turn != gvar.field_info.turn:
                return
            if self.game_hd.game_en.player_id != gvar.field_info.now_player:
                return
        # 确定是当前打牌玩家后等待request传回信号
        gvar.recv_player_info_user_ready_event.wait()
        gvar.recv_player_info_user_ready_event.clear()
        # 打印用户日志
        with gvar.game_lock:
            field_info = gvar.field_info
            player_id = field_info.now_player
            print(f"Player {self.user_name} ({player_id}) played cards: {field_info.field_cards[player_id]}")
        # 打印完后通知Manager
        gvar.recv_player_info_manager_ready_event.set()
    
    def next_turn_sync(self): 
        with gvar.game_lock:
            while self.game_hd.game_en.server_turn == gvar.field_info.turn:
                gvar.next_turn_sync_cond.wait()
            self.game_hd.game_en.server_turn = gvar.field_info.turn
    
    # 这个代码太tm抽象了，看我画的drawio的图(async version)
    def get_next_state(self) -> bool:
        if self.state == GameState.init:
            self.state = GameState.game_start
        elif self.state == GameState.game_start:
            self.state = GameState.send_waiting_hall_info
        elif self.state == GameState.send_waiting_hall_info:
            self.state = GameState.send_field_info
        elif self.state == GameState.send_field_info:
            self.state = GameState.send_turn_info
        elif self.state == GameState.send_turn_info:
            if self.__game_over != GameOverType.running:
                self.state = GameState.game_over
            else:
                self.state = GameState.recv_player_info
        elif self.state == GameState.recv_player_info:
            self.state = GameState.next_turn_sync
        elif self.state == GameState.next_turn_sync:
            self.state = GameState.send_turn_info
        elif self.state == GameState.game_over:
            return False
        else:
            raise RuntimeError("Unsupport state")
        self.logger.info(
            "%s (%s, %s): %s",
            "Player" if self.is_player else "Onlooker",
            self.player_id,
            self.user_name,
            self.state
        )
        return True

    def __init__(
        self,
        game_hd: GameHandler
    ):
        super().__init__()
        self.game_hd = game_hd
        self.is_player = self.game_hd.game_en.is_player
        self.player_id = self.game_hd.game_en.player_id
        with gvar.game_lock:
            self.user_name = gvar.field_info.users_name[self.player_id]
        self.logger = init_logger("server")
        self.__game_over = GameOverType.running