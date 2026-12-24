"""牌型识别、比较及出牌合法性测试。

测试用例创建模型：GPT-6（Codex）。

运行：python -m pytest -q
"""

import pytest

from core.card import CardsType, cards_str2value
from core.rule import check_cards_playable_error, get_cards_result


def card_values(text):
    """将客户端牌面记号转换为规则接口要求的降序点数。"""
    return sorted(cards_str2value(text), reverse=True)


def result(text):
    return get_cards_result(card_values(text))


def test_empty_cards_are_pass():
    actual = get_cards_result([])
    assert actual.is_pass()
    assert actual.is_legal()
    assert actual.length == 0


@pytest.mark.parametrize("cards, expected_value", [
    ('1', 17),
    ('3', 3),
    ('0', 16),
])
def test_single_recognition(cards, expected_value):
    actual = result(cards)
    assert actual.type is CardsType.single
    assert actual.value == expected_value
    assert actual.length == len(cards)


@pytest.mark.parametrize("cards, expected_value", [
    ('21', 15),
    ('01', 16),
    ('11', 17),
])
def test_pair_recognition(cards, expected_value):
    actual = result(cards)
    assert actual.type is CardsType.pair
    assert actual.value == expected_value
    assert actual.length == len(cards)


@pytest.mark.parametrize("cards, expected_value", [
    ('221', 15),
    ('011', 16),
    ('111', 17),
])
def test_triple_recognition(cards, expected_value):
    actual = result(cards)
    assert actual.type is CardsType.triple
    assert actual.value == expected_value
    assert actual.length == len(cards)


@pytest.mark.parametrize("cards, expected_value", [
    ('45550', 5),
    ('44555', 5),
])
def test_triple_pair_recognition(cards, expected_value):
    actual = result(cards)
    assert actual.type is CardsType.triple_pair
    assert actual.value == expected_value
    assert actual.length == len(cards)


@pytest.mark.parametrize("cards, expected_value", [
    ('8BJ01', 8),
    ('A2345', 1),
    ('23456', 2),
    ('BJQKA', 10),
    ('34501', 3),
])
def test_straight_recognition(cards, expected_value):
    actual = result(cards)
    assert actual.type is CardsType.straight
    assert actual.value == expected_value
    assert actual.length == len(cards)


@pytest.mark.parametrize("cards, expected_value", [
    ('3340', 3),
    ('AA22', 1),
    ('2233', 2),
    ('KKAA', 13),
    ('AA2233445566778899BBJJQQ', 1),
    ('33445566778899BBJJQQKKAA', 3),
])
def test_straight_pairs_recognition(cards, expected_value):
    actual = result(cards)
    assert actual.type is CardsType.straight_pairs
    assert actual.value == expected_value
    assert actual.length == len(cards)


@pytest.mark.parametrize("cards, expected_value", [
    ('333400', 3),
    ('AAA222', 1),
    ('222333', 2),
    ('KKKAAA', 13),
    ('AAA222333444555666777888999BBBJJJQQQ', 1),
    ('333444555666777888999BBBJJJQQQKKKAAA', 3),
])
def test_straight_triples_recognition(cards, expected_value):
    actual = result(cards)
    assert actual.type is CardsType.straight_triples
    assert actual.value == expected_value
    assert actual.length == len(cards)


@pytest.mark.parametrize("cards, expected_value", [
    ('5566899901', 8),
    ('99BBJJJQQQ', 11),
    ('444555666JJQQKK', 4),
    ('AAA222333JJQQKK', 1),
    ('3333344444', 3),
    ('AAAKKKQQQ3322AA', 12),
])
def test_flight_recognition(cards, expected_value):
    actual = result(cards)
    assert actual.type is CardsType.flight
    assert actual.value == expected_value
    assert actual.length == len(cards)


@pytest.mark.parametrize("cards, expected_value", [
    ('2222', 15),
    ('0000', 16),
    ('1111', 17),
    ('44441', 4),
    ('88811', 8),
    ('0001', 16),
    ('00001111', 16),
    ('3011', 3),
    ('88800', 8),
])
def test_bomb_recognition(cards, expected_value):
    actual = result(cards)
    assert actual.type is CardsType.bomb
    assert actual.value == expected_value
    assert actual.length == len(cards)


@pytest.mark.parametrize("cards", [
    "34", "334", "3334", "3456", "345678", "JQKA2", "QKA23",
    "3346", "KKAA22", "3334445556", "KKKAAA222", "3334447789",
    "AA2233445566778899BBJJQQKK",  # 十三组连对不可绕一整圈。
    "AAA222333444555666777888999BBBJJJQQQKKK",
    "AA2233445566778899BBJJQQKKAA",  # 不可在两端重复使用 A。
])
def test_illegal_card_types(cards):
    assert not result(cards).is_legal()


@pytest.mark.parametrize("higher, lower", [
    ("1", "0"), ("0", "2"), ("2", "A"), ("A", "K"),
    ("44", "33"), ("444", "333"), ("44433", "33322"),
    ("23456", "A2345"), ("BJQKA", "9BJQK"),
    ("2233", "AA22"), ("333444", "222333"),
    ("4445557788", "333444KKAA"),  # 飞机按三张部分比较，不按带对比较。
    ("3333", "222"), ("3333", "BJQKA"),
    ("33333", "2222"), ("4444", "3333"),
    ("0000", "22222222"), ("1111", "0000"),
    ("1111", "00001111"), ("333333333", "1111"),
])
def test_strictly_stronger_cards(higher, lower):
    assert result(higher) > result(lower)
    assert not result(lower) > result(higher)


@pytest.mark.parametrize("left, right", [
    ("3330", "3331"),  # 王补普通牌时不区分大小王。
    ("0000", "00001111"),  # 纯王炸不按实际张数增加权重。
    ("333", "333"),
    ("33344", "333AA"),  # 三带二的对子不参与比较。
    ("3334445566", "333444KKAA"),
    ("3344", "445566"),  # 连续牌型长度不同不能互压。
    ("333444", "444555666"),
    ("3334445566", "444555666778899"),
    ("33344", "45678"),  # 同张数、不同非炸弹牌型不能互压。
])
def test_equal_or_incomparable_cards(left, right):
    assert not result(left) > result(right)
    assert not result(right) > result(left)


@pytest.mark.parametrize("played, previous, error", [
    ("", "", "不允许空过"),
    ("", "3333", None),
    ("3", "", None),
    ("34", "", "输入牌型不合法"),
    ("34", "33", "输入牌型不合法"),
    ("44", "33", None),
    ("33", "33", "输入牌型没有大过场上的牌"),
    ("33", "44", "输入牌型没有大过场上的牌"),
    ("45678", "33344", "输入牌型没有大过场上的牌"),
    ("3333", "222", None),
    ("222", "3333", "输入牌型没有大过场上的牌"),
    ("22222", "44441", None),
    ("456789KB01", "", "输入牌型不合法"),
])
def test_check_cards_playable(played, previous, error):
    assert check_cards_playable_error(card_values(played), card_values(previous)) == error


def test_card_values_must_be_sorted_before_rule_evaluation():
    with pytest.raises(AssertionError):
        get_cards_result([3, 4])
