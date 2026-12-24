import socket
import threading
from enum import Enum
from typing import Callable, Any, TypeAlias

from common.logger import init_logger
from core.network import send_data_to_socket, recv_data_from_socket
from server.game_vars import gvar

IOAttachCallback: TypeAlias = Callable[["IOHandler"], int | None]
IODetachCallback: TypeAlias = Callable[["IOHandler"], None]
IORecoveryCallback: TypeAlias = Callable[[], None]
IORequestCallback: TypeAlias = Callable[[dict], tuple[dict, bool]]
IOInstallCallback: TypeAlias = Callable[[tuple[IOAttachCallback, IODetachCallback, IORecoveryCallback, IORequestCallback]], None]

NetOnlineStatuCallback: TypeAlias = Callable[[bool], None]
NetRecoveryCallback: TypeAlias = Callable[[], None]
NetRequestCallback: TypeAlias = Callable[[list[dict]], list[dict]]

class HandlerState(Enum):
    need_recovery = 0
    need_reconnect = 1
    invalid_client = 2
    running = 3

class IOHandler:
    def __init__(self, 
        sock: socket.socket, 
        addr: str, 
        register_callback: Callable,
        timeout: float = 10.0
    ):
        self._sock = sock
        self._addr = addr
        self._register_callback = register_callback    
        self._timeout = timeout

        self._attach_callback:  IOAttachCallback = None # type: ignore
        self._detach_callback:  IODetachCallback = None # type: ignore
        self._recovery_callback: IORecoveryCallback = None # type: ignore
        self._request_callback: IORequestCallback = None # type: ignore

        self._logger = init_logger("server")

    def _recv_request(self, timeout: float | None = None) -> Any:
        timeout = self._timeout if timeout is None else timeout
        return recv_data_from_socket(self._sock, timeout)

    def _send_response(self, data: Any, timeout: float | None = None):
        timeout = self._timeout if timeout is None else timeout
        send_data_to_socket(data, self._sock, timeout)

    def _install_network_handlers(
        self,
        callbacks: tuple[
            IOAttachCallback,
            IODetachCallback,
            IORecoveryCallback,
            IORequestCallback
        ]
    ):
        self._attach_callback, \
        self._detach_callback, \
        self._recovery_callback, \
        self._request_callback = callbacks

    def _bind_IO_handler(self) -> HandlerState:
        req = self._recv_request()
        cli_cookie = req['cookie']
        cli_user_name = req['user_name']
        cli_msg_counter = req['msg_counter']
        cli_server_fingerprint = req['server_fingerprint']
        res = {}
        state = HandlerState.running
        success, ser_cookie = self._register_callback(
            self._install_network_handlers, 
            cli_server_fingerprint, cli_cookie, cli_user_name
        )
        if not success: # 要么暂停服务，要么fingerprint匹配不上
            res['state'] = "invalid"
            state = HandlerState.invalid_client
        elif (ser_msg_counter := self._attach_callback(self)) is None: # 这个NetworkHandler的IOHandler还没有解绑，目前绑不上去
            res['state'] = "connected"
            state = HandlerState.need_reconnect 
        elif cli_msg_counter == 0 and ser_msg_counter == 0: # 游戏刚开始，最常见的情况
            self._logger.info(f"IO handler({self._addr}) serves a new game")
            res['state'] = "start"
            res['cookie'] = ser_cookie
            res['server_fingerprint'] = gvar.server_fingerprint
        elif cli_msg_counter == 0 and ser_msg_counter > 0: # 客户端重启，没有任何msg相关的信息
            self._logger.info(f"IO handler({self._addr}) does a recovery from {cli_cookie}")
            res['state'] = "recovery"
            res['msg_counter'] = ser_msg_counter
            res['server_fingerprint'] = gvar.server_fingerprint
            state = HandlerState.need_recovery
        # 一般两种情况
        # 1. client端发出消息->server端接受消息这条通路失败，client端的counter会比server端的大1
        # 2. server端发出消息->client端接受消息这条通路失败，client端和server端counter一直
        elif cli_msg_counter - ser_msg_counter <= 1:
            res['state'] = "continue"
        else:
            raise ValueError(f"message counter misaligned: client({cli_msg_counter}), server({ser_msg_counter})")
        self._send_response(res)
        return state

    def run(self):
        try:
            state = self._bind_IO_handler()
            if state == HandlerState.invalid_client:
                raise RuntimeError("invalid client")
            elif state == HandlerState.need_reconnect:
                raise RuntimeError("require reconnect")
            elif state == HandlerState.need_recovery:
                self._recovery_callback()
            self._logger.info(f"IO handler({self._addr}) completes binding, start serving")

            while True:
                req = self._recv_request()
                assert isinstance(req, dict)
                self._logger.debug(f"request: {req}")
                res, game_end = self._request_callback(req)
                self._logger.debug(f"response: {res}")
                self._send_response(res)
                if game_end:
                    self._logger.info(f"IO handler({self._addr}) receives a game end signal")
                    break
        except Exception as e:
            self._logger.warning(f"IO handler({self._addr}) encounters an exception {e}, exiting")
            self._logger.exception("")
        finally:
            self._sock.close()
            if self._detach_callback:
                self._detach_callback(self)
            self._logger.info(f"IO handler({self._addr}) stopped")

    def stop(self):
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except: # socket 可能已经断开或被关闭
            pass
        finally:
            self._sock.close()

class NetChannel:
    def __init__(
        self,
        recovery: NetRecoveryCallback,
        request: NetRequestCallback, 
    ):
        self.recovery = recovery
        self.request = request

class NetworkHandler:
    def __init__(self):
        self.stop_event  : threading.Event       = threading.Event()

        self._lock       : threading.Lock        = threading.Lock()
        self._stop       : bool                  = False
        self._IO_handler : IOHandler | None      = None
        self._online_statu_callback              = None

        self._msg_counter: int                   = 0
        self._game_end   : bool                  = False
        self._last_res   : dict | None           = None
        self._channels   : dict[str, NetChannel] = {}
    
    def _update_online_statu(self, statu: bool):
        if self._online_statu_callback:
            self._online_statu_callback(statu)

    def _attach_IO_handler(self, handler: IOHandler) -> int | None:
        with self._lock:
            if self._stop: # 如果暂停，之后的重连是不允许的
                return None
            if self._IO_handler is None:
                self._IO_handler = handler
                self._update_online_statu(True)
                return self._msg_counter
            else:
                return None

    def _detach_IO_handler(self, handler: IOHandler):
        with self._lock:
            if self._IO_handler is not handler:
                return
            self._IO_handler = None
            if self._stop:
                self.stop_event.set()
            else:
                self._update_online_statu(False)

    def _on_recovery(self):
        for ch in self._channels.values():
            ch.recovery()

    # 数据结构在client端(client.network)有写
    def _on_request(self, req: dict) -> tuple[dict, bool]:
        if self._msg_counter == req['message_id']:
            assert isinstance(self._last_res, dict)
            return self._last_res, self._game_end
        if self._msg_counter > req['message_id']:
            raise ValueError(f"message counter misaligned: client({req['message_id']}), server({self._msg_counter})")
        res = {}
        for k in list(self._channels.keys()):
            if k not in req:
                continue # 当网络刚开始初始化时，可能并没有启动game和chat engine，导致可能会缺失
            res[k] = self._channels[k].request(req[k])
        self._msg_counter = req['message_id']
        self._game_end = req['game_end']
        self._last_res = res
        return self._last_res, self._game_end

    def stop(self):
        with self._lock:
            self._stop = True
            IO_handler = self._IO_handler
            if IO_handler is None:
                return
        if self.stop_event.wait(5):
            return
        IO_handler.stop()
        self.stop_event.wait()
    
    def install_online_statu_callback(
        self,
        online_statu_callback: NetOnlineStatuCallback
    ):
        with self._lock:
            self._online_statu_callback = online_statu_callback
            self._update_online_statu(self._IO_handler is not None)

    def IO_handler_callbacks(self):
        return (
            self._attach_IO_handler,
            self._detach_IO_handler,
            self._on_recovery,
            self._on_request
        )

    def add_channel(self, name: str, channel: NetChannel):
        if name in self._channels:
            raise ValueError(f"channel already exists: {name}")
        self._channels[name] = channel

    def remove_channel(self, name: str):
        self._channels.pop(name, None)