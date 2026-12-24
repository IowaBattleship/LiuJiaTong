
import importlib
import os
import subprocess
import sys

from common.console import fatal, success

def _try_to_import(module_info: tuple[str, str | None]) -> bool:
    module, install = module_info
    try:
        importlib.import_module(module)
        return False
    except ModuleNotFoundError as exc:
        if exc.name != module.split(".")[0]:
            raise
        try:
            subprocess.run(
                [sys.executable, "-m", "pip", "install", module if install is None else install],
                check=True,
            )
        except subprocess.CalledProcessError:
            fatal(f"模块 {module} 的依赖安装失败，请根据上方报错处理后重试")
        return True

def check_modules(modules: dict[str, list[tuple[str, str | None]]]) -> None:
    need_restart = False
    for module_info in modules.get(os.name, []):
        need_restart |= _try_to_import(module_info)
    for module_info in modules.get("default", []):
        need_restart |= _try_to_import(module_info)
    if need_restart:
        success("依赖已安装，请重新启动程序")
        sys.exit(0)
