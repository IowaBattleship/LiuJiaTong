"""手牌选择、移除和分牌计分的行为测试。

测试用例创建模型：GPT-6（Codex）。
"""

import pytest

from core.card import Card, Cards, CardsType, Suits


@pytest.mark.parametrize("values, expected_score, expected_counts", [
    ([5, 10, 13], 25, [1, 1, 1]),
    ([5, 16, 17], 5, [1, 0, 0]),
    ([16, 17], 0, [0, 0, 0]),
    ([5, 5, 10, 13, 13], 40, [2, 1, 2]),
    ([], 0, [0, 0, 0]),
])
def test_score_counts_actual_cards(values, expected_score, expected_counts):
    cards = Cards([Card(value=value) for value in values])
    assert cards.score() == expected_score
    assert cards.score_cards() == expected_counts


@pytest.fixture
def hand():
    return Cards([
        Card(Suits.spade, 3),
        Card(Suits.heart, 3),
        Card(Suits.club, 5),
    ])


def test_select_matches_requested_multiplicity_without_changing_hand(hand):
    original = tuple(hand)
    selected = hand.select([3, 3])
    assert selected is not None
    assert list(selected) == [Card(Suits.spade, 3), Card(Suits.heart, 3)]
    assert tuple(hand) == original


@pytest.mark.parametrize("requested", [[3, 3, 3], [17], [5, 5]])
def test_select_unavailable_cards_returns_none_without_changing_hand(hand, requested):
    original = tuple(hand)
    assert hand.select(requested) is None
    assert tuple(hand) == original


def test_select_empty_cards_returns_pass_without_changing_hand(hand):
    original = tuple(hand)
    selected = hand.select([])
    assert selected is not None
    assert selected.is_empty()
    assert tuple(hand) == original


def test_remove_distinguishes_suits_without_changing_hand(hand):
    original = tuple(hand)
    remaining = hand - Cards([Card(Suits.spade, 3)])
    assert list(remaining) == [Card(Suits.club, 5), Card(Suits.heart, 3)]
    assert tuple(hand) == original


def test_remove_selected_cards_keeps_only_unplayed_cards(hand):
    selected = hand.select([3, 3])
    assert selected is not None
    assert list(hand - selected) == [Card(Suits.club, 5)]


def test_cards_result_sorts_input_before_recognition():
    cards = Cards([Card(value=value) for value in [3, 4, 3, 4]])
    assert cards.to_values() == [4, 4, 3, 3]
    actual = cards.result()
    assert actual.type is CardsType.straight_pairs
    assert actual.value == 3
    assert actual.length == 4
