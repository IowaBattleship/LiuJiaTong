import os
import platform
import subprocess
import threading

class SoundEnvironmentError(RuntimeError):
    """音效环境不可用时由 check_sound_player 抛出，由调用方决定是否退出。"""
    pass

ENABLE_SOUNDS = True

def check_sound_player(mute: bool) -> None:
    """
    检查当前平台是否具备播放音效的能力。
    - macOS: 需要 afplay
    - Linux: 需要 aplay
    - Windows: 使用标准库 winsound，无需额外依赖

    若环境不满足则抛出 SoundEnvironmentError，由调用方捕获后决定退出或提示。
    """

    if mute:
        global ENABLE_SOUNDS
        ENABLE_SOUNDS = False
        return

    def __checker(cmd: list[str], obj: str) -> None:
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).wait()
        except Exception:
            raise SoundEnvironmentError(f'This game needs "{obj}" to play sound, please install it')

    system = platform.system()
    if system == "Darwin":
        __checker(["afplay"], "afplay")
    elif system == "Linux":
        __checker(["aplay"], "aplay")
    elif system == "Windows":
        try:
            import winsound  # noqa: F401
        except Exception:
            raise SoundEnvironmentError(
                'This game needs "winsound" (Python standard lib) to play sound on Windows.'
            )
    else:
        raise RuntimeError("Unknown os")


def __playsound(paths: list[str]):
    system = platform.system()

    # Windows: 使用 winsound，避免频繁启动 powershell 进程导致内存/句柄占用
    if system == "Windows":
        import winsound

        for path in paths:
            assert os.path.isabs(path), path
            try:
                winsound.PlaySound(path, winsound.SND_FILENAME)
            except Exception:
                # 播放失败时忽略，避免影响游戏逻辑
                continue
        return

    # 其他平台仍然通过外部播放器播放
    for path in paths:
        assert os.path.isabs(path), path
        if system == "Darwin":
            cmd = ["afplay", path]
        elif system == "Linux":
            cmd = ["aplay", "-q", path]
        else:
            raise RuntimeError("Unknown os")

        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).wait()
    
def playsounds(basenames: list[str], async_flow: bool):
    if not ENABLE_SOUNDS:
        return
    paths = []
    for basename in basenames:
        path = os.path.join(os.path.dirname(__file__), basename + ".wav")
        paths.append(path)
    if async_flow:
        thread = threading.Thread(target=__playsound, args=(paths, ))
        thread.start()
    else:
        __playsound(paths)