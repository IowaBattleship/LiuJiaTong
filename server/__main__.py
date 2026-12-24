import os
import sys
import argparse
import threading

if sys.version_info < (3, 10):
    sys.exit("服务端需要 Python 3.10 或更高版本")

_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _project_root)

from common.module_check import check_modules
check_modules({
    "nt": [
        ("win32api", "pypiwin32"),
        ("win32con", "pypiwin32"),
    ],
})

from common.console import user_confirm, fatal, register_signal_handler
from common.logger import init_logger_env
from core.network import ReusableTCPServer
from server.game_handler import GameSocketHandler
from server.manager import Manager

manager_barrier = threading.Barrier(2)
def manager_thread(static_user_order):
    manager = Manager(static_user_order)
    manager_barrier.wait()
    manager.run()

ctrl_c_handler_lock = threading.Lock()
def ctrl_c_handler():
    if ctrl_c_handler_lock.locked():
        return
    with ctrl_c_handler_lock:
        if user_confirm(prompt="是否强退服务端？",default=False) is True:
            fatal("Keyboard Interrupt")

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='启动六家统服务端')
    parser.add_argument('--ip', type=str, default='0.0.0.0', help='listening ip (default: %(default)s)')
    parser.add_argument('--port', type=int, default=8080, help='port (default: %(default)s)')
    parser.add_argument('-d', '--debug', action='store_true', default=False, help='enable debug output')
    parser.add_argument('-s', '--static', action='store_true', default=False, help='disable reorder users')
    args = parser.parse_args()

    init_logger_env(args.debug)
    register_signal_handler(ctrl_c_handler)
    threading.Thread(target=manager_thread,args=(args.static,)).start()
    try:
        server = ReusableTCPServer((args.ip, args.port), GameSocketHandler)
        manager_barrier.wait()
        print("Listening")
        from server.game_vars import gvar
        server.serve_forever()
    except Exception as e:
        fatal(f"server error: {e}")
