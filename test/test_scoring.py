"""按六家统规则验证计分和胜负，不依赖服务端调度流程。

测试用例创建模型：GPT-6（Codex）。
"""

import pytest

from core.field_info import (
    FieldInfo,
    GameOverType,
    calculate_team_out,
    calculate_team_scores,
    check_game_over,
)


@pytest.mark.parametrize("player_id", range(6))
@pytest.mark.parametrize("first_out", [-1, 0, 1, 2, 3, 4, 5])
def test_display_scores_include_every_teammates_collected_score(player_id, first_out):
    scores = [5, 10, 15, 20, 25, 30]
    remaining = [0, 2, 3, 0, 5, 6]
    expected = (45, 60) if player_id % 2 == 0 else (60, 45)
    assert calculate_team_scores(first_out, player_id, remaining, scores, False) == expected


@pytest.mark.parametrize("player_id", range(6))
@pytest.mark.parametrize("first_out, expected_even_view", [
    (0, (45, 20)),
    (3, (5, 60)),
])
def test_settlement_counts_unfinished_players_only_on_first_out_team(
    player_id, first_out, expected_even_view
):
    remaining = [0, 2, 3, 0, 5, 6]
    scores = [5, 10, 15, 20, 25, 30]
    expected = expected_even_view if player_id % 2 == 0 else expected_even_view[::-1]
    assert calculate_team_scores(first_out, player_id, remaining, scores, True) == expected


# 每个场景以偶数座位队伍为己方，分数均不超过一局的 400 分。
@pytest.mark.parametrize("first_out, remaining, scores, expected", [
    pytest.param(-1, [1] * 6, [205, 0, 0, 0, 0, 0], GameOverType.running,
                 id="no-first-out"),
    pytest.param(0, [0, 0, 1, 1, 1, 1], [200, 0, 0, 0, 0, 0], GameOverType.running,
                 id="exactly-200-is-not-enough"),
    pytest.param(0, [0, 0, 1, 1, 1, 1], [200, 0, 5, 0, 0, 0], GameOverType.win,
                 id="205-with-opponent-out"),
    pytest.param(0, [0, 1, 1, 1, 1, 1], [200, 0, 5, 0, 0, 0], GameOverType.running,
                 id="205-waits-for-opponent-out"),
    pytest.param(0, [0, 1, 0, 1, 0, 1], [200, 0, 5, 0, 0, 0], GameOverType.double_win,
                 id="all-out-205-double-win"),
    pytest.param(0, [0, 1, 0, 1, 0, 1], [200, 0, 0, 0, 0, 0], GameOverType.win,
                 id="all-out-200-normal-win"),
    pytest.param(0, [0, 1, 0, 1, 0, 1], [0] * 6, GameOverType.win,
                 id="all-out-without-score"),
    pytest.param(0, [0, 0, 0, 1, 0, 1], [205, 0, 0, 0, 0, 0], GameOverType.win,
                 id="opponent-out-prevents-double-win"),
    pytest.param(0, [0, 1, 1, 1, 1, 1], [0, 205, 0, 0, 0, 0], GameOverType.running,
                 id="unfinished-opponent-score-is-excluded"),
    pytest.param(0, [0, 0, 1, 1, 1, 1], [0, 200, 0, 5, 0, 0], GameOverType.running,
                 id="opponent-visible-205-but-effective-200"),
    pytest.param(0, [0, 0, 1, 1, 1, 1], [0, 205, 0, 0, 0, 0], GameOverType.lose,
                 id="opponent-finished-score-205"),
    pytest.param(0, [0, 0, 1, 0, 1, 0], [0] * 6, GameOverType.lose,
                 id="opponent-all-out-without-score"),
])
def test_game_result_from_every_seat(first_out, remaining, scores, expected):
    # 旋转座位，让头科和队伍不固定在 0、1 号位置。
    for offset in range(6):
        rotated_remaining = remaining[-offset:] + remaining[:-offset] if offset else remaining[:]
        rotated_scores = scores[-offset:] + scores[:-offset] if offset else scores[:]
        rotated_first = (first_out + offset) % 6 if first_out != -1 else -1
        for player_id in range(6):
            same_team = (player_id - offset) % 2 == 0
            result = expected if same_team else GameOverType(-expected.value)
            assert check_game_over(
                rotated_first, player_id, rotated_remaining, rotated_scores
            ) == result, (offset, player_id)


@pytest.mark.parametrize("player_id", range(6))
def test_out_counts_follow_seat_teams(player_id):
    expected = (2, 1) if player_id % 2 == 0 else (1, 2)
    assert calculate_team_out(player_id, [0, 4, 0, 0, 1, 2]) == expected


def test_field_update_keeps_display_score_distinct_from_settlement_score():
    field = FieldInfo(
        player_id=0,
        first_out=0,
        users_cards_num=[0, 0, 1, 1, 1, 1],
        users_score=[0, 200, 0, 5, 0, 0],
    )
    field.update_team_scores_and_game_over()
    assert field.team_scores == (0, 205)
    assert field.game_over == GameOverType.running

    field.users_cards_num[3] = 0
    field.update_team_scores_and_game_over()
    assert field.team_scores == (0, 205)
    assert field.game_over == GameOverType.lose
