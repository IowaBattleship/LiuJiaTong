from collections import Counter
from typing import Dict

from core.card import CardsResult
from core.card_const import *

'''
3 ~ 15 -> 3 ~ 10 + J Q K A 2
16, 17 -> Joker
关键牌即用于比较俩出牌的大小
'''

# 调整牌的需求，比如2 3 4 5 6是合法的，但是2(CARD_2_LOW)可能会无法被正确识别成2(CARD_2)
def adjust_target_counts(target_counts: Dict[int, int], mapping: Dict[int, int]):
    keys = list(target_counts.keys())
    for k in keys:
        if k not in mapping:
            continue
        v = target_counts.pop(k)
        target_counts[mapping[k]] = v

ADJUST_MAPPING = {CARD_A_LOW: CARD_A, CARD_2_LOW: CARD_2}

# 尝试凑牌，看看当前的card能不能凑到target
def try_match(card_counts: Dict[int, int], target_counts: Dict[int, int], joker_num: int) -> bool:
    assert sum(card_counts.values()) == sum(target_counts.values())
    for k, v in target_counts.items():
        exist = card_counts.get(k, 0)
        if exist > v:
            return False
        joker_num -= v - exist
        if joker_num < 0:
            return False
    assert joker_num == 0
    return True

# 判断是否为炸弹，返回（出牌类型，关键牌）
def if_bomb(
    cards: list[int], 
    card_counts: Dict[int, int], 
    joker_num: int
) -> CardsResult:
    length = len(cards)
    if length < 4:
        return CardsResult.illegal()

    # 统计组成炸弹的牌（除大小王外），判断是否只有 1 or 0 种
    sp_type_num = sum([1 for k in card_counts.keys() if CARD_3 <= k <= CARD_2])
    if sp_type_num > 1:
        return CardsResult.illegal()
    else:
        # 1. 纯大小王炸
        # 2. 普通牌+大小王凑出炸弹
        # 无论哪种情况，牌型的值由最小值决定
        return CardsResult.bomb(cards[-1], length)


# 判断是否为顺子
def if_straight(
    cards: list[int], 
    card_counts: Dict[int, int], 
    joker_num: int
) -> CardsResult:
    length = len(cards)
    # 保证为5张牌，且非5单张时有王可替
    if length != 5:
        return CardsResult.illegal()

    # 从大到小遍历所有可能的顺子组合
    for max_value in range(CARD_A, CARD_5 - 1, -1):
        target_counts = dict(Counter(range(max_value, max_value - 5, -1)))
        # max_value <= 6 时，目标顺子可能包含 A_LOW / 2_LOW，
        if max_value <= CARD_6:
            adjust_target_counts(target_counts, ADJUST_MAPPING)
        if try_match(card_counts, target_counts, joker_num):
            return CardsResult.straight(max_value - 4, length) # 按照最小牌算值

    # 所有组合都失败了，视为非法牌型
    return CardsResult.illegal()

# 判断是否为连对
def if_straight_pairs(
    cards: list[int], 
    card_counts: Dict[int, int], 
    joker_num: int
) -> CardsResult:
    length = len(cards)
    # 至少4张牌，且为偶数
    if length < 4 or length % 2 == 1:
        return CardsResult.illegal()

    pairs_num = int(len(cards) // 2)
    # 连对数不超过12次
    if pairs_num > 12:
        return CardsResult.illegal()

    # 从大到小遍历所有可能的情况
    for max_value in range(CARD_A, CARD_A_LOW + pairs_num - 2, -1):
        target_counts = dict(Counter(
            list(range(max_value, max_value - pairs_num, -1)) * 2
        ))
        if max_value < CARD_A:
            adjust_target_counts(target_counts, ADJUST_MAPPING)
        if try_match(card_counts, target_counts, joker_num):
            return CardsResult.straight_pairs(max_value - pairs_num + 1, length) # 按照最小牌算值

    # 所有组合都失败了，视为非法牌型
    return CardsResult.illegal()


# 判断是否为连三张
def if_straight_triples(
    cards: list[int], 
    card_counts: Dict[int, int], 
    joker_num: int
) -> CardsResult:
    length = len(cards)
    # 至少6张牌，且为3的倍数
    if length < 6 or length % 3 != 0:
        return CardsResult.illegal()

    triples_num = int(len(cards) // 3)
    # 连三张数不超过12次
    if triples_num > 12:
        return CardsResult.illegal()

    # 从大到小遍历所有可能的情况
    for max_value in range(CARD_A, CARD_A_LOW + triples_num - 2, -1):
        target_counts = dict(Counter(
            list(range(max_value, max_value - triples_num, -1)) * 3
        ))
        if max_value < CARD_A:
            adjust_target_counts(target_counts, ADJUST_MAPPING)
        if try_match(card_counts, target_counts, joker_num):
            return CardsResult.straight_triples(max_value - triples_num + 1, length)

    # 所有组合都失败了，视为非法牌型
    return CardsResult.illegal()


# 判断是否为飞机
def if_flight(
    cards: list[int], 
    card_counts: Dict[int, int], 
    joker_num: int
) -> CardsResult:
    length = len(cards)
    # 至少10张牌，且为5的倍数
    if length < 10 or length % 5 != 0:
        return CardsResult.illegal()

    # 从大到小遍历所有可能的情况
    flights_num = int(len(cards) // 5)
    for max_triple_value in range(CARD_A, CARD_A_LOW + flights_num - 2, -1):
        triple_counts = dict(Counter(
            list(range(max_triple_value, max_triple_value - flights_num, -1)) * 3
        ))
        if max_triple_value < CARD_A:
            adjust_target_counts(triple_counts, ADJUST_MAPPING)
        for max_pair_value in range(CARD_A, CARD_A_LOW + flights_num - 2, -1):
            pair_counts = dict(Counter(
                list(range(max_pair_value, max_pair_value - flights_num, -1)) * 2
            ))
            if max_pair_value < CARD_A:
                adjust_target_counts(pair_counts, ADJUST_MAPPING)
            target_counts = dict(Counter(triple_counts) + Counter(pair_counts))
            if try_match(card_counts, target_counts, joker_num):
                return CardsResult.flight(max_triple_value - flights_num + 1, length)

    # 所有组合都失败了，视为非法牌型
    return CardsResult.illegal()


# 判断是否为单张
def if_single(
    cards: list[int], 
    card_counts: Dict[int, int], 
    joker_num: int
) -> CardsResult:
    if len(cards) == 1:
        return CardsResult.single(cards[-1], 1)
    else:
        return CardsResult.illegal()


# 判断是否为对子
def if_pair(
    cards: list[int], 
    card_counts: Dict[int, int], 
    joker_num: int
) -> CardsResult:
    if len(cards) != 2:
        return CardsResult.illegal()

    # 先判断纯大小王组成的对子
    if joker_num == 2:
        return CardsResult.pair(cards[-1], 2)

    # 从大到小遍历所有可能情况，反正不差这么点复杂度
    for value in range(CARD_2, CARD_3 - 1, -1):
        target_counts = dict(Counter([value] * 2))
        if try_match(card_counts, target_counts, joker_num):
            return CardsResult.pair(value, 2)

    # 所有组合都失败了，视为非法牌型
    return CardsResult.illegal()


# 判断是否为三张
def if_triple(
    cards: list[int], 
    card_counts: Dict[int, int], 
    joker_num: int
) -> CardsResult:
    if len(cards) != 3:
        return CardsResult.illegal()

    # 先判断纯大小王组成的三张
    if joker_num == 3:
        return CardsResult.triple(cards[-1], 3)

    # 从大到小遍历所有可能情况，反正不差这么点复杂度
    for value in range(CARD_2, CARD_3 - 1, -1):
        target_counts = dict(Counter([value] * 3))
        if try_match(card_counts, target_counts, joker_num):
            return CardsResult.triple(value, 3)

    # 所有组合都失败了，视为非法牌型
    return CardsResult.illegal()


# 判断是否为三带二，返回（出牌类型，关键牌，转换后牌）
def if_triple_pair(
    cards: list[int], 
    card_counts: Dict[int, int], 
    joker_num: int
) -> CardsResult:
    if len(cards) != 5:
        return CardsResult.illegal()

    # 纯大小王组成的5张肯定是炸弹，所以不用重复检查
    # 从大到小遍历所有可能情况，反正不差这么点复杂度
    for value in range(CARD_2, CARD_3 - 1, -1):
        for pair_value in range(CARD_2, CARD_3 - 1, -1):
            target_counts = dict(Counter([value] * 3 + [pair_value] * 2))
            if try_match(card_counts, target_counts, joker_num):
                return CardsResult.triple_pair(value, 5)

    # 所有组合都失败了，视为非法牌型
    return CardsResult.illegal()


# 判断出牌类型以及结果
def get_cards_result(cards: list[int]) -> CardsResult:
    assert sorted(cards, reverse=True) == cards, cards # 输入的cards必须是排好序的

    if cards == []: # 过牌
        return CardsResult.pass_type()
    
    card_counts = dict(Counter(cards))  # 统计每种牌有多少张
    joker_num = card_counts.get(CARD_BJOKER, 0) + card_counts.get(CARD_RJOKER, 0)

    checkers = [
        if_bomb, # 炸弹
        if_single, # 单张
        if_pair, # 对子
        if_triple, # 三张
        if_triple_pair, # 三带二
        if_straight, # 顺子
        if_straight_pairs, # 连对
        if_straight_triples, # 连三张
        if_flight, # 飞机
    ]
    for checker in checkers:
        res = checker(cards, card_counts, joker_num)
        if res.is_legal():
            return res
    return CardsResult.illegal()

# 判断当前牌是否能够打出，如果是当前轮第一个打牌的，last_field_cards会为空，相当于过牌
def check_cards_playable_error(input_cards: list[int], last_field_cards: list[int]) -> str | None:
    input_res = get_cards_result(input_cards)
    last_res = get_cards_result(last_field_cards)
    assert last_res.is_legal()
    if not input_res.is_legal():
        return "输入牌型不合法"
    if input_res.is_pass():
        # 当前轮第一个打牌的不允许过牌
        if last_res.is_pass():
            return "不允许空过"
        else:
            return None
    elif last_res.is_pass():
        # 如果当前是第一轮打牌，那么什么牌都行
        return None
    else:
        # 必须比上一个打牌的人出的牌大
        if input_res > last_res:
            return None
        else:
            return "输入牌型没有大过场上的牌"
