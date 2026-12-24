
import importlib
import os
import sys

from common.console import success

def _try_to_import(package_info: tuple[str, str]) -> bool:
    package, install = package_info
    try:
        importlib.import_module(package)
        return False
    except ImportError:
        os.system(f"pip3 install {package if install is None else install}")
        return True

def check_packages(packages: dict) -> None:
    need_restart = False
    for package_info in packages.get(os.name, []):
        need_restart |= _try_to_import(package_info)
    for package_info in packages.get("default", []):
        need_restart |= _try_to_import(package_info)
    if need_restart:
        success("Packages are installed, please restart program to update system enviroment")
        sys.exit(0)