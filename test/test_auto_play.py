"""验证托管的出牌行为，不依赖候选生成和评分的内部实现。

测试用例创建模型：GPT-6（Codex）。
"""

from collections import Counter
from random import Random

import pytest

from core.auto_play.strategy import auto_select_cards
from core.card import Card, Cards, CardsType, Suits, cards_str2value
from core.field_info import FieldInfo
from core.rule import check_cards_playable_error


def cards(text):
    return Cards([Card(value=value) for value in cards_str2value(text)])


def position(hand, last="", player_id=0, last_player=1):
    return FieldInfo(
        player_id=player_id,
        now_player=player_id,
        last_player=last_player if last else -1,
        player_cards=cards(hand),
        last_field_cards=cards(last),
    )


@pytest.mark.parametrize("hand", [
    "3", "33", "333", "33344", "34567", "A2345", "23456",
    "334455", "AA2233", "333444", "AAA222333", "3334447788",
    "3333344444", "3333", "33333333", "0001", "011",
    "34560", "33300", "333000",
])
def test_play_entire_hand_when_it_is_a_legal_lead(hand):
    info = position(hand)
    selected = auto_select_cards(info)
    assert selected.to_values() == info.player_cards.to_values()


@pytest.mark.parametrize("hand, expected_type, expected_length", [
    ("3344559", CardsType.straight_pairs, 6),
    ("AA22339", CardsType.straight_pairs, 6),
    ("333449", CardsType.triple_pair, 5),
    ("345679", CardsType.straight, 5),
    ("A23459", CardsType.straight, 5),
    ("234569", CardsType.straight, 5),
    ("3334449", CardsType.straight_triples, 6),
    ("33344477889", CardsType.flight, 10),
    ("345609", CardsType.straight, 5),
    ("345009", CardsType.straight, 5),
    ("3344509", CardsType.straight_pairs, 6),
    ("33344477009", CardsType.flight, 10),
])
def test_lead_combinations_instead_of_always_playing_a_single(hand, expected_type, expected_length):
    selected = auto_select_cards(position(hand))
    assert selected.result().type is expected_type
    assert len(selected) == expected_length


@pytest.mark.parametrize("player_id", range(6))
@pytest.mark.parametrize("distance", [2, 4])
def test_pass_on_teammate_even_when_hand_could_finish(player_id, distance):
    info = position("44", "33", player_id, (player_id + distance) % 6)
    assert auto_select_cards(info).is_empty()


def test_old_teammate_identity_does_not_prevent_leading_after_trick_ends():
    info = position("334455")
    info.last_player = 2
    assert len(auto_select_cards(info)) == 6


@pytest.mark.parametrize("hand, last", [
    ("44", "33"),
    ("45678", "34567"),
    ("444440", "3333"),
    ("0001", "22222222"),
])
def test_finish_if_whole_hand_beats_opponent(hand, last):
    info = position(hand, last)
    assert auto_select_cards(info).to_values() == info.player_cards.to_values()


@pytest.mark.parametrize("hand, last", [
    ("3", "4"),
    ("33", "33"),
    ("345678", "22"),
    ("3333", "4444"),
    ("0001", "1111"),
])
def test_pass_when_no_cards_can_beat_opponent(hand, last):
    assert auto_select_cards(position(hand, last)).is_empty()


@pytest.mark.parametrize("hand, last, expected_type", [
    ("44559", "3344", CardsType.straight_pairs),
    ("444559", "33344", CardsType.triple_pair),
    ("456789", "34567", CardsType.straight),
    ("4445559", "333444", CardsType.straight_triples),
    ("44455577889", "3334445566", CardsType.flight),
    ("456709", "34567", CardsType.straight),
    ("4444459", "33333", CardsType.bomb),
    ("33309", "22", CardsType.bomb),
])
def test_follow_with_available_combinations(hand, last, expected_type):
    info = position(hand, last)
    selected = auto_select_cards(info)
    assert not selected.is_empty()
    assert selected.result().type is expected_type
    assert check_cards_playable_error(selected.to_values(), info.last_field_cards.to_values()) is None


@pytest.mark.parametrize("hand, expected", [
    ("333344", "44"),
    ("555500009", "9"),
    ("3333009", "9"),
])
def test_keep_bomb_intact_when_other_cards_can_be_led(hand, expected):
    assert auto_select_cards(position(hand)).to_values() == cards(expected).to_values()


def test_do_not_use_joker_when_natural_straight_can_finish_in_same_number_of_turns():
    selected = auto_select_cards(position("345670"))
    assert selected.to_values() == cards("34567").to_values()


def test_decision_does_not_depend_on_global_scores_or_other_hands():
    info = position("3344559")
    expected = auto_select_cards(info).to_values()
    info.users_score = [205, 0, 0, 0, 0, 0]
    info.team_scores = (205, 0)
    info.field_score = 150
    info.first_out = 2
    info.played_score_cards = [16, 16, 16]
    info.users_cards = [cards("1111") for _ in range(6)]
    assert auto_select_cards(info).to_values() == expected


@pytest.mark.parametrize("seed", range(12))
def test_dealt_hand_produces_legal_owned_cards_without_changing_game_state(seed):
    deck = [Card(suit, value) for _ in range(4)
            for suit in Suits if suit is not Suits.empty
            for value in range(3, 16)]
    deck += [Card(value=value) for _ in range(4) for value in (16, 17)]
    Random(seed).shuffle(deck)
    info = FieldInfo(player_id=0, now_player=0, player_cards=Cards(deck[:36]))
    for last in ("", "33", "34567", "3334445566", "44444"):
        info.last_field_cards = cards(last)
        info.last_player = 1 if last else -1
        original_hand = info.player_cards
        original_last = info.last_field_cards
        before = [(card.suit, card.value) for card in original_hand]
        selected = auto_select_cards(info)
        owned = Counter(before)
        used = Counter((card.suit, card.value) for card in selected)
        assert not used - owned
        assert check_cards_playable_error(selected.to_values(), original_last.to_values()) is None
        assert info.player_cards is original_hand
        assert [(card.suit, card.value) for card in original_hand] == before
        assert info.last_field_cards is original_last
        assert info.now_player == 0


def test_empty_hand_returns_no_cards():
    assert auto_select_cards(position("")).is_empty()
