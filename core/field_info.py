from dataclasses import dataclass, field
from enum import IntEnum

from core.card import Cards, init_cards

class GameOverType(IntEnum):
    double_win = 2    # 赢家双统
    win = 1           # 赢家
    running = 0       # 平局（游戏还未结束）
    lose = -1         # 输家
    double_lose = -2  # 输家被双统

@dataclass
class FieldInfo:
    # 玩家信息
    is_player: bool = False  # 当前用户是否是玩家
    player_id: int = -1  # 当前玩家的ID
    player_cards: Cards = field(default_factory=Cards)  # 当前玩家的手牌
    player_field_cards: Cards = field(default_factory=Cards) # 当前轮玩家打出的手牌

    # 场面信息
    users_name: list[str] = field(
        default_factory=lambda: [""] * 6
    )  # 所有玩家的名字
    users_online_statu: list[bool] = field(
        default_factory=lambda: [False] * 6
    )  # 所有玩家的在线情况
    users_score: list[int] = field(
        default_factory=lambda: [0] * 6
    )  # 所有玩家的分数
    users_cards_num: list[int] = field(
        default_factory=lambda: [36] * 6
    )  # 所有玩家手中的牌数
    users_cards: list[Cards] = field(
        default_factory=lambda: [Cards() for _ in range(6)]
    )  # 所有玩家手中的牌
    field_cards: list[Cards] = field(
        default_factory=lambda: [Cards() for _ in range(6)]
    )  # 所有玩家牌桌上的牌
    played_score_cards: list[int] = field(
        default_factory=lambda: [0, 0, 0]
    )  # 记牌器：场上打出过的分牌数量(5/10(B)/K)

    turn: int = 0 # 轮次
    first_out: int = -1 # 头科
    now_player: int = -1 # 当前出牌的玩家
    last_player: int = -1 # 上一打出过牌的玩家
    last_field_cards: Cards = field(default_factory=Cards) # 上一打出过的牌
    field_score: int = 0 # 场面分数
    player_scored: bool = False # 是否有玩家得分
    player_passed: bool = False # 是否有玩家过牌

    team_scores: tuple[int, int] = (0, 0) # 团队实际分数
    game_over: GameOverType = GameOverType.running # 游戏结束类型

    # server端用
    def init_cards(self):
        self.users_cards = init_cards()

    def if_run_out(self, player_id: int | None = None) -> bool:
        if player_id is None:
            player_id = self.now_player
        return self.users_cards_num[player_id] == 0

    def need_calculate_score(self) -> bool:
        # 只有轮完一圈后发现自己就是上一个出牌的，这就意味着要计算分数了
        return self.now_player == self.last_player

    def get_now_field_cards(self) -> Cards:
        return self.field_cards[self.now_player]

    def set_next_now_player(self):
        self.now_player = nxt_player(self.now_player)
        self.field_cards[self.now_player] = Cards()

    def set_last_player(self, player_id: int | None = None):
        if player_id is None:
            player_id = self.now_player
        self.last_player = player_id
        if self.last_player == -1:
            self.last_field_cards = Cards()
        else:
            self.last_field_cards = self.field_cards[self.last_player]

    # 通用（因为client端的情况会不太一样）
    def update_team_scores_and_game_over(self):
        self.team_scores = calculate_team_scores(
            self.first_out,
            self.player_id,
            self.users_cards_num,
            self.users_score,
            False
        )
        self.game_over = check_game_over(
            self.first_out,
            self.player_id,
            self.users_cards_num,
            self.users_score
        )

def nxt_player(player_id: int) -> int:
    """返回下一个玩家下标"""
    return (player_id + 1) % 6

def pre_player(player_id: int) -> int:
    """返回上一个玩家下标"""
    return (player_id + 5) % 6

def calculate_team_scores(
    first_out: int,
    player_id: int,
    users_cards_num: list[int],
    users_score: list[int],
    check_game_over: bool
) -> tuple[int, int]:
    assert player_id >= 0
    def first_out_in_team(first_out: int, player_id: int) -> bool:
        # 还没分出头科
        if first_out == -1:
            return False
        return first_out % 2 == player_id % 2

    def calculate_team_score(id: int):
        team_score = 0
        first_out_team = first_out_in_team(first_out, id)
        for _ in range(3):
            id = (id + 2) % 6
            # 显示给UI的是不需要考虑结算
            if not check_game_over:
                team_score += users_score[id]
            # 用于game over结算的需要严格判断
            elif first_out_team or users_cards_num[id] == 0:
                team_score += users_score[id]
        return team_score

    opposing_player_id = (player_id + 1) % 6
    return calculate_team_score(player_id), calculate_team_score(opposing_player_id)

def calculate_team_out(
    player_id: int,
    users_cards_num: list[int]
) -> tuple[int, int]:
    assert player_id >= 0
    my_team_out = 0
    op_team_out = 0
    for i in range(6):
        if users_cards_num[i] != 0:
            continue
        if player_id % 2 == i % 2:
            my_team_out += 1
        else:
            op_team_out += 1
    return my_team_out, op_team_out

def check_game_over(
    first_out: int,
    player_id: int,
    users_cards_num: list[int],
    users_score: list[int],   
) -> GameOverType:
    assert player_id >= 0
    # 没有头科肯定没有结束
    if first_out == -1:
        return GameOverType.running
    # 根据各队分数以及逃出人数判断
    my_team_score, op_team_score = calculate_team_scores(
        first_out, player_id, users_cards_num, users_score, True
    )
    my_team_out, op_team_out = calculate_team_out(player_id, users_cards_num)
    if my_team_score > 200 and my_team_out == 3 and op_team_out == 0:
        return GameOverType.double_win
    if op_team_score > 200 and op_team_out == 3 and my_team_out == 0:
        return GameOverType.double_lose
    if (my_team_score > 200 and op_team_out > 0) or my_team_out == 3:
        return GameOverType.win
    if (op_team_score > 200 and my_team_out > 0) or op_team_out == 3:
        return GameOverType.lose
    return GameOverType.running
    