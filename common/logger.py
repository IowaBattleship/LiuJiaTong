import logging
import os
import time
from datetime import datetime

LOGGER_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'log')
LOGGER_LEVEL = logging.INFO

def _check_logger_dir():
    if not os.access(LOGGER_DIR, os.F_OK):
        os.mkdir(LOGGER_DIR)

    for filename in os.listdir(LOGGER_DIR):
        filepath = os.path.join(LOGGER_DIR, filename)
        try:
            stat = os.stat(filepath)
            if time.time() - stat.st_atime > 600:
                os.remove(filepath)
        except (PermissionError, OSError):
            pass

def init_logger_env(debug: bool):
    _check_logger_dir()
    if debug:
        global LOGGER_LEVEL
        LOGGER_LEVEL = logging.DEBUG

def init_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(LOGGER_LEVEL)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_path = os.path.join(LOGGER_DIR, f"{timestamp}_{name}_{os.getpid()}.log")
        
        file_handler = logging.FileHandler(log_path)
        file_handler.setLevel(LOGGER_LEVEL)

        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - '
            '%(filename)s:%(lineno)d - %(message)s'
        )
        file_handler.setFormatter(formatter)

        logger.addHandler(file_handler)
    return logger