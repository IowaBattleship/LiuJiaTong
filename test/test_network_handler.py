"""通过公开注册的回调验证会话行为，不创建真实 socket 或访问私有字段。

测试用例创建模型：GPT-6（Codex）。
"""

from concurrent.futures import Future
from threading import Barrier, Thread

import pytest

from server.network import NetChannel, NetworkHandler


@pytest.mark.parametrize("game_end", [False, True])
def test_retried_batch_returns_response_without_repeating_business_request(game_end):
    handler = NetworkHandler()
    received = []

    def request(messages):
        received.append(messages)
        return [{"accepted": len(received)}]

    handler.add_channel("game", NetChannel(lambda: None, request))
    _, _, _, send = handler.IO_handler_callbacks()
    batch = {"message_id": 1, "game_end": game_end, "game": [{"card": "5"}]}
    expected = ({"game": [{"accepted": 1}]}, game_end)
    assert send(batch) == expected
    # 重连后重发的是重新解码的数据，不要求请求对象身份相同。
    assert send({"message_id": 1, "game_end": game_end, "game": [{"card": "5"}]}) == expected
    assert received == [[{"card": "5"}]]


def test_old_batch_is_rejected_without_repeating_business_request():
    handler = NetworkHandler()
    received = []
    handler.add_channel("game", NetChannel(lambda: None, lambda messages: received.append(messages) or []))
    _, _, _, send = handler.IO_handler_callbacks()
    send({"message_id": 1, "game_end": False, "game": ["first"]})
    expected = send({"message_id": 2, "game_end": False, "game": ["second"]})
    with pytest.raises(ValueError):
        send({"message_id": 1, "game_end": False, "game": ["first"]})
    assert send({"message_id": 2, "game_end": False, "game": ["second"]}) == expected
    assert received == [["first"], ["second"]]


def test_stale_connection_cleanup_does_not_detach_replacement():
    handler = NetworkHandler()
    online = []
    handler.install_online_statu_callback(online.append)
    attach, detach, _, _ = handler.IO_handler_callbacks()
    old, new, other = object(), object(), object()
    assert attach(old) == 0
    detach(old)
    assert attach(new) == 0
    detach(old)
    assert attach(other) is None
    assert online == [False, True, False, True]
    detach(new)
    assert online == [False, True, False, True, False]


def test_competing_connections_cannot_both_attach():
    handler = NetworkHandler()
    attach, detach, _, _ = handler.IO_handler_callbacks()
    connections = [object(), object()]
    start = Barrier(3)
    results = [Future(), Future()]

    def connect(index):
        try:
            start.wait(timeout=5)
            results[index].set_result(attach(connections[index]))
        except BaseException as exc:
            results[index].set_exception(exc)

    threads = [Thread(target=connect, args=(i,), daemon=True) for i in range(2)]
    try:
        for thread in threads:
            thread.start()
        start.wait(timeout=5)
        outcomes = [result.result(timeout=5) for result in results]
        assert outcomes.count(0) == 1
        assert outcomes.count(None) == 1
        winner = outcomes.index(0)
        loser = 1 - winner
        detach(connections[loser])
        assert attach(connections[loser]) is None
        detach(connections[winner])
        assert attach(connections[loser]) == 0
        detach(connections[loser])
    finally:
        start.abort()
        for thread in threads:
            thread.join(timeout=5)
        assert all(not thread.is_alive() for thread in threads)


def test_reconnected_session_preserves_retry_response_and_counter():
    handler = NetworkHandler()
    received = []
    handler.add_channel("game", NetChannel(lambda: None, lambda messages: received.append(messages) or ["ok"]))
    attach, detach, _, send = handler.IO_handler_callbacks()
    old, new = object(), object()
    assert attach(old) == 0
    batch = {"message_id": 1, "game_end": False, "game": ["play"]}
    response = send(batch)
    detach(old)
    assert attach(new) == 1
    assert send(batch) == response
    assert received == [["play"]]
    detach(new)


def test_stopped_session_rejects_connections_and_repeated_stop_returns():
    handler = NetworkHandler()
    attach, _, _, _ = handler.IO_handler_callbacks()
    handler.stop()
    assert attach(object()) is None
    handler.stop()
