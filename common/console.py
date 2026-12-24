import os
import threading

def verbose(string: str) -> None:
    print(f"\x1b[30m\x1b[1m{string}\x1b[0m")

def success(string: str) -> None:
    print(f"\x1b[32m\x1b[1m{string}\x1b[0m")

def warn(string: str) -> None:
    print(f"\x1b[33m\x1b[1m{string}\x1b[0m")

def error(string: str) -> None:
    print(f"\x1b[31m\x1b[1m{string}\x1b[0m")

def fatal(string: str) -> None:
    error(string)
    os._exit(1)

def user_confirm(prompt: str, default: bool) -> bool:
    while True:
        print(prompt, end="")
        print("[Y/n]" if default is True else "[y/N]", end="")
        print(": ", end="")
        while True:
            try:
                resp = input().upper()
            except EOFError:
                pass
            else:
                break
        if resp == "":
            return default
        elif resp == "Y":
            return True
        elif resp == "N":
            return False
        else:
            print("非法输入，", end="")

def register_signal_handler(ctrl_c_handler) -> None:
    if os.name == "posix":
        import signal

        def console_ctrl_handler(sig, frame):
            threading.Thread(target=ctrl_c_handler).start()

        signal.signal(signal.SIGINT, console_ctrl_handler)
    elif os.name == "nt":
        import win32api  # type: ignore
        import win32con  # type: ignore

        def console_ctrl_handler(ctrl_type: int):
            if ctrl_type == win32con.CTRL_C_EVENT:
                threading.Thread(target=ctrl_c_handler).start()
                return True
            return False

        win32api.SetConsoleCtrlHandler(console_ctrl_handler, True)
    else:
        raise RuntimeError("Unknown os")