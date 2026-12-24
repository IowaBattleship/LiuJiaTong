from common.logger import init_logger
from core.field_info import GameOverType
from server.game_vars import gvar
from server.state_machine import GameState, GameStateMachine

class Manager(GameStateMachine):
    # 抽象类方法
    def game_start(self): 
        self.logger.info(f"Manager: New game --- Round {gvar.serving_game_round}")
        with gvar.game_lock:
            gvar.init_game_env()
            gvar.field_info.init_cards()  # 初始化牌并发牌

        # 允许其他用户注册，并且等待注册完成的信号
        with gvar.users_register_lock:
            gvar.serving_new_users = True
        gvar.user_register_ready_event.wait()

    def game_over(self): 
        # 禁止其他用户继续注册，直到本局游戏彻底完成
        with gvar.users_register_lock:
            gvar.serving_new_users = False
        gvar.game_over_finished_event.wait()
        with gvar.users_register_lock:
            handlers = list(gvar.users_cookie.values())
        for handler in handlers:
            handler.join()
        with gvar.users_register_lock:
            gvar.users_cookie.clear()
            gvar.init_global_env(self.static_user_order)
    
    def next_turn(self): 
        with gvar.game_lock:
            field_info = gvar.field_info
            # 初始化
            field_info.player_scored = False
            field_info.player_passed = True
            # 判断该轮是否打出有效牌
            if not field_info.get_now_field_cards().is_empty():
                field_info.set_last_player()
                field_info.player_passed = False
            # 就算过牌起码也得有last_player
            assert field_info.last_player != -1
            # 判断头科
            if field_info.if_run_out() and field_info.first_out == -1:
                field_info.first_out = field_info.now_player
            # 寻找下一个打牌的人，直到可以分数结算
            field_info.set_next_now_player()
            while field_info.if_run_out() and not field_info.need_calculate_score():
                field_info.set_next_now_player()
            # 判断是否可以分数结算
            if field_info.need_calculate_score():
                # 统计用户分数
                field_info.users_score[field_info.now_player] += field_info.field_score
                # 有人得过分
                if field_info.field_score > 0:
                    field_info.player_scored = True
                # 初始化场上分数
                field_info.field_score = 0
                # 初始化last_player
                field_info.set_last_player(-1)
                # 如果刚好在此轮逃出，第一个出牌的人就要改变
                while field_info.if_run_out():
                    field_info.set_next_now_player()
            # 最后更新场上的信息
            field_info.update_team_scores_and_game_over()
            # 这一轮已经结束了
            field_info.turn += 1
            gvar.inconsistent_field_info = False
            gvar.consist_field_info_cond.notify_all()
            # 打印日志
            self.logger.info(
                "Manager: now_player=%s, team_scores=%s, user_cards_num=%s, game_over=%s",
                field_info.now_player,
                field_info.team_scores,
                field_info.users_cards_num,
                field_info.game_over,
            )

    def send_waiting_hall_info(self):
        raise RuntimeError("Unsupport state")
    
    def send_field_info(self): 
        raise RuntimeError("Unsupport state")
    
    def send_turn_info(self): 
        with gvar.game_lock:
            self.__game_over = gvar.field_info.game_over

    # 仅由打牌的玩家的节点状态中将这个event置位
    def recv_player_info(self): 
        gvar.recv_player_info_manager_ready_event.wait()
        gvar.recv_player_info_manager_ready_event.clear()

    # 全部 User 同步轮次信息
    def next_turn_sync(self): 
        with gvar.game_lock:
            gvar.next_turn_sync_cond.notify_all()
    
    # 这个代码太tm抽象了，看我画的drawio的图(async version)
    def get_next_state(self) -> bool:
        if self.state == GameState.init:
            self.state = GameState.game_start
        elif self.state == GameState.game_start:
            self.state = GameState.send_turn_info
        elif self.state == GameState.send_turn_info:
            if self.__game_over != GameOverType.running:
                self.state = GameState.game_over
            else:
                self.state = GameState.recv_player_info
        elif self.state == GameState.recv_player_info:
            self.state = GameState.next_turn
        elif self.state == GameState.next_turn:
            self.state = GameState.next_turn_sync
        elif self.state == GameState.next_turn_sync:
            self.state = GameState.send_turn_info
        elif self.state == GameState.game_over:
            self.state = GameState.game_start
        else:
            raise RuntimeError("Unsupport state")
        self.logger.info(f"Manager: {self.state}")
        return True

    def __init__(self, static_user_order: bool):
        super().__init__()
        self.static_user_order = static_user_order
        self.logger = init_logger("server")
        self.__game_over = GameOverType.running
        # 禁止其他用户继续注册
        with gvar.users_register_lock:
            gvar.init_global_env(self.static_user_order)
