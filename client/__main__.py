import os
import sys
import argparse

_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _project_root)

from client.engine import Client
from client.config import Config
from client.tui.interface import tui_start
from common.console import fatal
from common.logger import init_logger_env
from common.module_check import check_packages
check_packages({
    "default": [
        ("textual", None)
    ],
    "nt": [
        ("win32api", "pypiwin32"),
        ("win32con", "pypiwin32"),
    ],
})

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="启动六家统客户端")
    parser.add_argument("--ip", type=str, help="ip address")
    parser.add_argument("--port", type=int, help="port")
    parser.add_argument("--user-name", type=str, help="user name")
    parser.add_argument("-n", "--no-cookie", action="store_true", default=False, help="disable cookies")
    parser.add_argument('-d', '--debug', action='store_true', default=False, help='enable debug output')
    parser.add_argument("-a", "--auto-play", action="store_true", default=False, help="enable auto play")
    parser.add_argument("-m", "--mute", action="store_true", default=False, help="disable sounds")
    args = parser.parse_args()

    try:
        from core import sound
        sound.check_sound_player(args.mute)
    except sound.SoundEnvironmentError as e:
        fatal(str(e))
    init_logger_env(args.debug)
    config = Config(args.ip, args.port, args.user_name, args.no_cookie, args.auto_play)
    client = Client(config)
    tui_start(client)