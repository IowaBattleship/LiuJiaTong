import logging
import socket
import time
import threading
from concurrent.futures import Future, TimeoutError
from typing import Any, Callable, Dict, Tuple

from client.config import Config
from client.tui.interface import tui_notify_msg, tui_update_game_data, tui_network_fail
from common.logger import init_logger
from core.network import send_data_to_socket, recv_data_from_socket

class NetworkStopEvent:
    pass

class Transport:
    def __init__(self, 
        config       : Config,
        reconnect_int: float = 1.0,
        retry_limit  : int   = 10, 
    ):
        self._socket       : socket.socket   = None   # type: ignore
        self._address      : Tuple[str, int] = config.ip, config.port
        self._reconnect_int: float           = reconnect_int # 重连间隔 
        self._retry_limit  : int             = retry_limit # 重试次数
        self._logger       : logging.Logger  = init_logger("client")
    
    def connect(self, one_shot: bool = False) -> bool:
        RETRIABLE_ERRORS = (
            ConnectionRefusedError,
            TimeoutError,
            socket.timeout,
            ConnectionResetError,
            OSError,
        )
        def _cleanup_socket():
            try:
                self._socket.close()
            except Exception:
                pass

        retries = 0
        max_retries = 1 if one_shot else self._retry_limit

        while retries < max_retries:
            try:
                self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                self._socket.settimeout(0.5)

                retries += 1
                self._logger.info(f"try to connect with server: {self._address} (attempt {retries}/{max_retries})")
                if retries > 1:
                    tui_notify_msg(f"正在与服务器连接({retries}/{max_retries})")
                self._socket.connect(self._address)
                
                self._socket.settimeout(None)
                return True
            except RETRIABLE_ERRORS as e:
                self._logger.warning(f"connection attempt {retries} failed: {e}")
                _cleanup_socket()
                if retries < max_retries:
                    time.sleep(self._reconnect_int)
            except Exception as e:
                self._logger.error(f"fatal error: {e}")
                _cleanup_socket()
                return False

        self._logger.error(f"failed to connect to {self._address} after {max_retries} retries.")
        return False
    
    def close(self):
        self._socket.close()
    
    def reconnect(self, one_shot: bool = False) -> bool:
        self.close()
        return self.connect(one_shot)

    def request(self, payload: Any, timeout: float | None = None):
        send_data_to_socket(payload, self._socket, timeout)
        return recv_data_from_socket(self._socket, timeout)

class Channel:
    def __init__(self, name: str, wakeup_callback: Callable[[], None]) -> None:
        self.name              : str                = name
        self._lock             : threading.Lock     = threading.Lock()
        self._stop             : bool               = False
        self._pending          : list[dict]         = []
        self._wakeup_callback  : Callable[[], None] = wakeup_callback
        self._response_callback: Dict[str, Callable[[dict], Any]] = {}
        self._future_counter   : int                = 0
        self._future_manager   : Dict[int, Future]  = {}
        self._logger           : logging.Logger     = init_logger("client")

    def register_response_callback(self, callback: Dict[str, Callable[[dict], Any]]):
        self._response_callback = callback

    def stop(self):
        with self._lock:
            self._stop = True
            self._pending.clear() # 清空所有请求
            # 所有的future的返回值都设置为NetworkStopEvent
            for fut in self._future_manager.values():
                if not fut.done():
                    fut.set_result(NetworkStopEvent())

    """
    如果future为真，需要给一个handle用于同步结果
    如果future为假，handle返回0
    如果Network模块要停止，拒绝所有的请求并handle返回-1
    """
    def submit(self, data: dict, future: bool = True) -> int:
        assert 'node' in data.keys() and 'future' not in data.keys()
        with self._lock:
            if self._stop:
                return -1
            if future:
                self._future_counter += 1
                handle = self._future_counter
                data['future'] = handle
                self._future_manager[handle] = Future()
            self._pending.append(data)
        self._wakeup_callback()
        return handle if future else 0

    def drain_outbound(self) -> list[dict]:
        with self._lock:
            data = self._pending.copy()
            self._pending.clear()
        return data

    def apply_inbound(self, data: list[dict] | dict) -> None:
        with self._lock:
            def handle_response(data: dict):
                assert 'node' in data and 'future' in data
                res = self._response_callback[data['node']](data)
                handle = data['future']
                if handle > 0:
                    future = self._future_manager.get(handle)
                    if future:
                        future.set_result(res)
                    else:
                        self._logger.warning(f"future {handle} has been handled")
            if isinstance(data, list):
                for _data in data:
                    handle_response(_data)
            else:
                handle_response(data)

    def wait_response(self, handle: int) -> Any:
        assert handle > 0
        with self._lock:
            future = self._future_manager[handle]
        result = future.result()
        with self._lock:
            self._future_manager.pop(handle, None)
        return result

CONNECTION_OK = "🟢 连接正常"
CONNECTION_RETRY = "🟡 连接中断，重试中"
CONNECTION_FAIL = "🔴 连接失败，累了，不想修了，重开吧"

class NetworkManager:
    def __init__(
        self,
        transport    : Transport,
        config       : Config,
        loop         : float = 1.0,
        timeout      : float = 10.0,
        reconnect_int: float = 3.0,
        retry_limit  : int   = 10,
    ):
        self.status        : str                     = CONNECTION_OK
        self._transport    : Transport               = transport            # 服务器通信对象
        self._config       : Config                  = config               # 用于断线重连识别
        self._channels     : Dict[str, Channel]      = {}                   # 组件之间通信通道
        self._channels_lock: threading.Lock          = threading.Lock()
        self._loop         : float                   = loop                 # heartbeat循环时间
        self._timeout      : float                   = timeout              # socket通信超时时间
        self._reconnect_int: float                   = reconnect_int        # 重连间隔
        self._retry_limit  : int                     = retry_limit          # 重连尝试最大次数
        self._force_exit   : bool                    = False                # 是否是强制退出？（强制退出=强制跟服务器断连）
        self._ready_event  : threading.Event         = threading.Event()    # 通知外界已经准备就绪(如果网络异常也会“就绪”)
        self._wakeup_event : threading.Event         = threading.Event()    # 允许channel提早触发heartbeat
        self._stop_event   : threading.Event         = threading.Event()    # 允许外界中止该线程
        self._thread       : threading.Thread | None = None
        self._server_fingerprint: str                = ""                   # 判断重连后是否连的是同一个server
        self._msg_counter  : int                     = 0                    # 通信id累加器，消息不保证幂等性，服务端需要去重
        self._last_payload : Any                     = None                 # 如果出现问题，重连时该变量保存还未完成的payload
        self._last_error   : Exception | None        = None
        self._logger       : logging.Logger          = init_logger("client")
    
    def create_channel(self, name: str) -> Channel:
        channel = Channel(name, self.wakeup)
        self.add_channel(channel)
        return channel

    def add_channel(self, channel: Channel):
        with self._channels_lock:
            if self._stop_event.is_set():
                raise RuntimeError("network is stopped!")
            elif channel.name in self._channels:
                raise ValueError(f"channel already exists: {channel.name}")
            elif channel.name in ["message_id"]:
                raise ValueError(f"invalid channel name: {channel.name}")
            self._channels[channel.name] = channel

    def remove_channel(self, name: str):
        with self._channels_lock:
            if self._stop_event.is_set():
                raise RuntimeError("network is stopped!")
            self._channels.pop(name, None)

    def wakeup(self):
        self._wakeup_event.set()

    def start(self) -> bool:
        if self._thread is not None and self._thread.is_alive():
            return True
        self._wakeup_event.set()
        self._ready_event.clear()
        self._stop_event.clear()
        self._last_error = None
        self._thread = threading.Thread(target=self._run, name="NetworkManager", daemon=True)
        self._thread.start()
        self._ready_event.wait()
        return self._last_error is None

    def stop(self, force_exit: bool):
        self._logger.info(f"stop network with force exit={force_exit}")
        self._force_exit = force_exit
        self._stop_event.set()
        self._wakeup_event.set()

    def join(self, timeout: float | None = None):
        if self._thread is not None:
            self._thread.join(timeout)

    """
    消息组织结构
        message_id (单调递增，用于判断通信进度)
        game_end (保证通信顺利结束)
        channel名称
            消息list
                node (用于识别消息类型)
                event (用于response时提供对应的同步原语索引)
                消息数据
    """
    def _run(self):
        try:
            if not self._transport.connect():
                raise RuntimeError("failed to connect to server")

            self._sync_with_server()
            self._ready_event.set()

            while not self._stop_event.is_set():
                self._wakeup_event.wait(self._loop)
                self._wakeup_event.clear()
                self._handle_requests(game_end=False)
            self._logger.info("network stopped")
            # 无论是正常结束还是强制结束
            # 需要禁止新的request进来的同时，给已有的request做最简单的处理
            for ch in self._channels.values():
                ch.stop() # 所有的response都设置NetworkStopEvent
            # 游戏结束的时候需要发一个信号给server端
            # 而且不需要处理server发来的response
            # 如果是强制退出就不发，主动关闭socket让server端报错
            if self._force_exit:
                self._logger.info("network force exit without a game end signal")
            else:
                self._handle_requests(game_end=True)
        except Exception as e:
            self._logger.error(f"NetworkManager encounters an exception: {e}")
            self._logger.exception("")
            self._last_error = e
        finally:
            self._transport.close()
            self._ready_event.set()

    def _handle_requests(self, game_end: bool):
        while True:
            if self._last_payload is not None:
                payload = self._last_payload
            else:
                payload = self._collect_payload(game_end)
            try:
                self._last_payload = payload
                self._logger.debug(f"request: {payload}")
                response = self._transport.request(payload, self._timeout)
                self._logger.debug(f"response: {response}")
                self._last_payload = None
                if not game_end:
                    self._dispatch_response(response)
                return
            except Exception as e:
                self.status = CONNECTION_RETRY
                tui_update_game_data()
                tui_notify_msg("网络连接异常，尝试重连")
                self._logger.error(f"request error: {e}")
                self._logger.exception(f"")
                if self._reconnect():
                    self.status = CONNECTION_OK
                    tui_update_game_data()
                    tui_notify_msg("网络重连成功")
                else:
                    self.status = CONNECTION_FAIL
                    tui_update_game_data()
                    tui_network_fail()
                    self._stop_event.wait() # 等待network_fail的stop
                    return # 这里不建议raise，因为需要处理后续清理工作
    
    def _sync_with_server(self):
        # 刚开游戏初始化cookie/断线重连
        # 提供相应的cookie， msg counter 判断走的正常/恢复路线
        # 四种路线：
        # 0. 发现链接的时候server端还留有连接，过段时间重连
        # 1. 刚开始游戏，同步一下 cookie
        # 2. 游戏中途断线重连，判断 counter，确认payload的一致性后继续传输
        # 3. 游戏重开后的断线重连，提供 msg counter，确保之后的传输正确
        cookie = self._config.cookie
        if cookie == "":
            self._logger.info("connect to server without cookie")
        payload: Dict[str, Any] = {
            "cookie": cookie,
            "user_name": self._config.username,
            "msg_counter": self._msg_counter,
            "server_fingerprint": self._server_fingerprint,
        }
        res = self._transport.request(payload, self._timeout)
        if res['state'] == "invalid":
            raise RuntimeError("invalid server")
        elif res['state'] == "connected":
            raise RuntimeError("require reconnect")
        elif res['state'] == "start":
            self._config.update_cookie(res['cookie'])
            self._server_fingerprint = res['server_fingerprint']
        elif res['state'] == "recovery":
            self._msg_counter = res['msg_counter']
            self._server_fingerprint = res['server_fingerprint']
        elif res['state'] == "continue":
            pass # 没啥要同步的，重传即可
        else:
            raise ValueError(f"unknown state {res['state']}")

    def _collect_payload(self, game_end: bool) -> Dict[str, Any]:
        self._msg_counter += 1
        payload: Dict[str, Any] = {
            "message_id": self._msg_counter,
            "game_end": game_end,
        }

        with self._channels_lock:
            channels = list(self._channels.values())
            for channel in channels:
                outbound = channel.drain_outbound()
                payload[channel.name] = outbound

        return payload

    def _dispatch_response(self, response: Any):
        if not isinstance(response, dict):
            raise ValueError("response must be a dict keyed by channel name")

        with self._channels_lock:
            channels = dict(self._channels)
            for name, data in response.items():
                channel = channels.get(name)
                if channel is None:
                    continue
                channel.apply_inbound(data)

    def _reconnect(self) -> bool:
        retries = 0
        max_retries = self._retry_limit
        while retries < max_retries and not self._stop_event.is_set():
            retries += 1
            try:
                tui_notify_msg(f"正在与服务器重连({retries}/{max_retries})")
                if self._transport.reconnect(one_shot=True):
                    self._sync_with_server()
                    return True
            except Exception as e:
                self._logger.error(f"reconnecting error {e}")
            self._stop_event.wait(self._reconnect_int)
        return False