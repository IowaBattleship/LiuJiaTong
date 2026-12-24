from enum import Enum
from random import shuffle

from core.card_const import *

'''
3 ~ 15 -> 3 ~ 10 + J Q K A 2
16, 17 -> Joker
关键牌即用于比较俩出牌的大小
'''

_value2str = {
    CARD_3: "3", CARD_4: "4", CARD_5: "5", CARD_6: "6",
    CARD_7: "7", CARD_8: "8", CARD_9: "9", CARD_10: "B",
    CARD_J: "J", CARD_Q: "Q", CARD_K: "K", CARD_A: "A",
    CARD_2: "2", CARD_BJOKER: "0", CARD_RJOKER: "1"
}

_str2value = {v: k for k, v in _value2str.items()}

class Suits(Enum): # 花色
    spade   = "Spade" # 黑桃
    heart   = "Heart" # 红心
    club    = "Club" # 梅花
    diamond = "Diamond" # 方块
    empty   = "" # 空，大小王没有花色

class Card:
    # 3~10为数字牌, 11~13为JQK, 14为2, 15为小王, 16为大王
    def __init__(self, suit: Suits = Suits.empty, value: int = 0):
        self.suit  = suit  # 花色
        self.value = value # 牌面

    def __le__(self, other):
        if isinstance(other, Card):
            return self.value <= other.value
        raise NotImplementedError
    
    def __ge__(self, other):
        if isinstance(other, Card):
            return self.value >= other.value
        raise NotImplementedError
    
    def __lt__(self, other):
        if isinstance(other, Card):
            return self.value < other.value
        raise NotImplementedError
    
    def __gt__(self, other):
        if isinstance(other, Card):
            return self.value > other.value
        raise NotImplementedError
    
    def __eq__(self, other):
        if isinstance(other, Card):
            return self.value == other.value and self.suit == other.suit
        if isinstance(other, int):
            return self.value == other
        raise NotImplementedError
    
    def __ne__(self, other):
        if isinstance(other, Card):
            return self.value != other.value or self.suit != other.suit
        if isinstance(other, int):
            return self.value != other
        raise NotImplementedError
    
    def __str__(self):
        return f"{_value2str[self.value]}"

    def __repr__(self):
        return self.__str__()

    def score(self):
        if self.value == CARD_5:
            return 5
        elif self.value == CARD_10 or self.value == CARD_K:
            return 10
        else:
            return 0

    def add_score_card(self, score_cards: list[int]):
        assert len(score_cards) == 3
        if self.value == CARD_5:
            score_cards[0] += 1
        elif self.value == CARD_10:
            score_cards[1] += 1
        elif self.value == CARD_K:
            score_cards[2] += 1

# 出牌类型
class CardsType(Enum):
    illegal_type     = 0 # 非法牌型
    pass_type        = 1 # 过牌
    bomb             = 2 # 炸弹
    straight         = 3 # 顺子
    straight_pairs   = 4 # 连对
    straight_triples = 5 # 连三张
    flight           = 6 # 飞机
    single           = 7 # 单牌
    pair             = 8 # 对子
    triple           = 9 # 三张
    triple_pair      = 10 # 三带二

# 出牌结果
class CardsResult:
    def __init__(self, type: CardsType, value: int, length: int):
        self.type = type
        self.value = value
        self.length = length # 像炸弹/连对/连三张/飞机这些变长的需要额外判断

    @classmethod
    def illegal(cls):
        return cls(CardsType.illegal_type, 0, 0)

    @classmethod
    def pass_type(cls):
        return cls(CardsType.pass_type, 0, 0)

    @classmethod
    def bomb(cls, value: int, length: int):
        assert length >= 4
        return cls(CardsType.bomb, value, length)

    @classmethod
    def straight(cls, value: int, length: int):
        assert length == 5
        return cls(CardsType.straight, value, length)

    @classmethod
    def straight_pairs(cls, value: int, length: int):
        assert length % 2 == 0
        return cls(CardsType.straight_pairs, value, length)

    @classmethod
    def straight_triples(cls, value: int, length: int):
        assert length % 3 == 0
        return cls(CardsType.straight_triples, value, length)

    @classmethod
    def flight(cls, value: int, length: int):
        assert length % 5 == 0
        return cls(CardsType.flight, value, length)

    @classmethod
    def single(cls, value: int, length: int):
        assert length == 1
        return cls(CardsType.single, value, length)

    @classmethod
    def pair(cls, value: int, length: int):
        assert length == 2
        return cls(CardsType.pair, value, length)

    @classmethod
    def triple(cls, value: int, length: int):
        assert length == 3
        return cls(CardsType.triple, value, length)

    @classmethod
    def triple_pair(cls, value: int, length: int):
        assert length == 5
        return cls(CardsType.triple_pair, value, length)

    def __gt__(self, other: 'CardsResult') -> bool:
        assert self.is_legal() and other.is_legal()
        assert not self.is_pass() and not other.is_pass()
        if self.is_bomb() and other.is_bomb():
            # 先判断大小王组成的炸弹，它等效于8张小王/大王组成的炸弹
            self_length = 8 if self.is_jocker_bomb() else self.length
            other_length = 8 if other.is_jocker_bomb() else other.length
            if self_length > other_length:
                return True
            elif self_length == other_length:
                return self.value > other.value
            else:
                return False
        elif self.is_bomb() and not other.is_bomb():
            return True
        elif not self.is_bomb() and other.is_bomb():
            return False
        else:
            if self.type != other.type:
                return False
            if self.length != other.length:
                return False
            return self.value > other.value

    def is_bomb(self) -> bool:
        return self.type == CardsType.bomb

    def is_jocker_bomb(self) -> bool:
        return self.type == CardsType.bomb and self.value >= CARD_BJOKER

    def is_legal(self) -> bool:
        return self.type != CardsType.illegal_type

    def is_pass(self) -> bool:
        return self.type == CardsType.pass_type
    
class Cards():
    def __init__(self, cards: list[Card] = []):
        self.cards = tuple(sorted(cards, reverse=True))
    
    def __getitem__(self, index):
        if isinstance(index, slice):
            return Cards(list(self.cards[index]))
        return self.cards[index]

    def __len__(self):
        return len(self.cards)

    def __iter__(self):
        return iter(self.cards)

    def __sub__(self, other: 'Cards') -> 'Cards':
        return self.remove(other)
    
    def __str__(self):
        res = ""
        for card in self.cards:
            nxt = str(card)
            assert len(nxt) == 1
            if res == "" or nxt == res[-1]:
                res += nxt
            else:
                res += " " + nxt
        return res

    def __repr__(self):
        return self.__str__()

    def is_empty(self) -> bool:
        return len(self.cards) == 0

    def result(self) -> CardsResult:
        from core.rule import get_cards_result
        values = [c.value for c in self.cards]
        return get_cards_result(values)
    
    def score(self) -> int:
        score = 0
        for card in self.cards:
            score += card.score()
        return score

    def score_cards(self) -> list[int]:
        score_cards = [0, 0, 0]
        for card in self.cards:
            card.add_score_card(score_cards)
        return score_cards

    def to_values(self) -> list[int]:
        return [c.value for c in self.cards]
    
    def select(self, played_values: list[int]) -> 'Cards | None':
        cards_list = list(self.cards)
        select_list = []
        for value in played_values:
            index = next(
                (i for i, card in enumerate(cards_list) if card == value),
                None
            )
            if index is None:
                return None
            select_list.append(cards_list.pop(index))
        return Cards(select_list)
    
    def remove(self, played_cards: 'Cards') -> 'Cards':
        assert isinstance(played_cards, Cards)
        new_list = list(self.cards)
        for card in played_cards:
            new_list.remove(card)
        return Cards(new_list)
        

def cards_str2value(cards: str) -> list[int]:
    values = []
    for ch in cards:
        values.append(_str2value[ch])
    return values

def init_cards() -> list[Cards]:
    cards = []
    for _ in range(4): # 六家统使用四副牌
        # 洗入普通牌
        for value in range(3, 16): # 3~15
            for suit in Suits: # 4种花色
                if suit == Suits.empty:
                    continue
                cards.append(Card(suit, value))
        # 洗入大小王
        for value in range(16, 18): # 16~17
            cards.append(Card(Suits.empty, value))
    assert len(cards) == 216
    shuffle(cards)
    return [Cards(cards[i:i + 36]) for i in range(0, 216, 36)]

