"""只看当前手牌和牌权的托管策略，不记牌或推演其他玩家的手牌。"""

from collections import Counter
from dataclasses import dataclass
from functools import cached_property, lru_cache

from core.card import Cards, CardsResult
from core.field_info import FieldInfo
from core.rule import get_cards_result


@dataclass(frozen=True)
class _Candidate:
    counts: tuple[int, ...]  # 点数 3～大王的实际用牌数量
    values: tuple[int, ...]

    @cached_property
    def result(self) -> CardsResult:
        return get_cards_result(list(self.values))

    @cached_property
    def is_bomb(self) -> bool:
        return len(self.values) >= 4 and sum(count > 0 for count in self.counts[:13]) <= 1


@lru_cache(maxsize=36)
def _patterns(hand_size: int) -> tuple[tuple[tuple[int, int], ...], ...]:
    """枚举牌型需要的点数，不枚举手牌子集；A、2 可以出现在连续牌型低位。"""
    patterns = []

    def add(ranks):
        patterns.append(tuple(Counter(ranks).items()))

    def sequences(groups):
        return [
            tuple(14 if rank == 1 else 15 if rank == 2 else rank
                  for rank in range(start, start + groups))
            for start in range(1, 16 - groups)
        ]

    for rank in range(3, 16):
        for count in range(1, min(3, hand_size) + 1):
            add([rank] * count)
        if hand_size >= 5:
            for pair_rank in range(3, 16):
                if pair_rank != rank:
                    add([rank] * 3 + [pair_rank] * 2)

    if hand_size >= 5:
        for ranks in sequences(5):
            add(ranks)
    for count in (2, 3):
        for groups in range(2, min(12, hand_size // count) + 1):
            for ranks in sequences(groups):
                add(ranks * count)
    for groups in range(2, hand_size // 5 + 1):
        runs = sequences(groups)
        for body in runs:
            for pairs in runs:
                # 与规则一致：飞机的对子也要连续，且允许和三张部分重叠。
                add(body * 3 + pairs * 2)
    return tuple(patterns)


def _candidates(counts: tuple[int, ...]) -> list[_Candidate]:
    hand_size = sum(counts)
    candidates = []
    seen = set()

    def add(used):
        used = tuple(used)
        if used in seen:
            return
        seen.add(used)
        values = tuple(rank for rank in range(17, 2, -1)
                       for _ in range(used[rank - 3]))
        candidates.append(_Candidate(used, values))

    def fill(used, needed):
        # 普通牌型最多用两张王补缺。分别尝试大小王，避免无谓拆掉纯王炸。
        for small in range(max(0, needed - counts[14]), min(needed, counts[13]) + 1):
            add(used[:13] + [small, needed - small])

    for pattern in _patterns(hand_size):
        used = [0] * 15
        needed = 0
        for rank, count in pattern:
            used[rank - 3] = min(counts[rank - 3], count)
            needed += count - used[rank - 3]
        if needed <= min(2, counts[13] + counts[14]):
            fill(used, needed)

    # 炸弹可以超过四张，也可以使用更多王。优先使用现成的普通牌。
    for index in range(13):
        if not counts[index]:
            continue
        for length in range(4, counts[index] + counts[13] + counts[14] + 1):
            used = [0] * 15
            used[index] = min(length, counts[index])
            fill(used, length - used[index])
    for small in range(counts[13] + 1):
        for big in range(counts[14] + 1):
            if small + big:
                add([0] * 13 + [small, big])
    return candidates


def _subtract(counts, used):
    return tuple(count - take for count, take in zip(counts, used))


def _broken_bombs(before, after):
    return sum(count >= 4 and 0 < left < 4
               for count, left in zip(before[:13], after[:13]))


def _estimate_turns(remaining, candidates):
    """贪心拆一次剩余手牌，估计还要出几手，不递归搜索。"""
    turns = 0
    while any(remaining):
        best = None
        best_key = None
        for candidate in candidates:
            if any(take > count for take, count in zip(candidate.counts, remaining)):
                continue
            after = _subtract(remaining, candidate.counts)
            key = (len(candidate.values) - 3 * _broken_bombs(remaining, after),
                   len(candidate.values))
            if best_key is None or key > best_key:
                best, best_key = after, key
        # 候选里有每一种单张，因此总能继续拆分。
        assert best is not None
        remaining = best
        turns += 1
    return turns


def auto_select_cards(info: FieldInfo) -> Cards:
    """优先少留几手牌；不压队友，普通牌型少量用王，避免无谓拆炸弹。"""
    hand = info.player_cards
    if hand.is_empty():
        return Cards()
    last = info.last_field_cards.result()
    if (not last.is_pass() and info.last_player >= 0
            and info.last_player != info.player_id
            and info.last_player % 2 == info.player_id % 2):
        return Cards()

    # 能一手走完时不用拆牌，也不受普通牌型补王数量的限制。
    whole = hand.result()
    if whole.is_legal() and (last.is_pass() or whole > last):
        return Cards(list(hand))

    counts_by_rank = Counter(card.value for card in hand)
    counts = tuple(counts_by_rank[rank] for rank in range(3, 18))
    candidates = _candidates(counts)

    def penalties(candidate, remaining):
        broken = _broken_bombs(counts, remaining) * 60
        joker_bomb = 60 if sum(counts[13:]) >= 4 and 0 < sum(remaining[13:]) < 4 else 0
        bomb_use = 20 if candidate.is_bomb and not last.is_bomb() else 0
        return broken + joker_bomb + bomb_use

    def rough_key(candidate):
        remaining = _subtract(counts, candidate.counts)
        groups = sum(count > 0 for count in remaining[:13]) + bool(sum(remaining[13:]))
        return (groups * 100 + penalties(candidate, remaining), -len(candidate.values))

    # 只对粗选后的 12 手估算剩余出牌次数，限制计算量。
    shortlist = []
    for candidate in sorted(candidates, key=rough_key):
        if not last.is_pass():
            if len(candidate.values) != last.length and not candidate.is_bomb:
                continue
            if not candidate.result > last:
                continue
        shortlist.append(candidate)
        if len(shortlist) == 12:
            break
    if not shortlist:
        return Cards()

    def key(candidate):
        remaining = _subtract(counts, candidate.counts)
        cost = _estimate_turns(remaining, candidates) * 100 + penalties(candidate, remaining)
        # 同样几手能走完时，别为了多出两张王，把剩下的大炸变小。
        joker_left = sum(remaining[13:])
        largest_bomb = max((count + joker_left for count in remaining[:13] if count >= 4), default=0)
        bomb_reserve = max(largest_bomb, 8 if joker_left >= 4 else 0)
        jokers = sum(candidate.counts[13:])
        return cost, -bomb_reserve, -len(candidate.values), jokers, candidate.result.value, candidate.values

    selected = min(shortlist, key=key)
    cards = hand.select(list(selected.values))
    assert cards is not None
    return cards
