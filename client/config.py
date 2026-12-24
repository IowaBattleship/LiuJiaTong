import json

CONFIG_NAME = 'LiuJiaTong.json'

class Config:
    def __init__(self,
        ip       : str | None, 
        port     : int | None, 
        username : str | None, 
        no_cookie: bool,
        auto_play: bool
    ):
        self.ip       : str  = ip        # type: ignore ip地址(url也是可以的)
        self.port     : int  = port      # type: ignore 端口
        self.username : str  = username  # type: ignore 用户名
        self.cookie   : str  = ""        # 使用cookie实现断线重连
        self.no_cookie: bool = no_cookie # 是否禁止cookie
        self.auto_play: bool = auto_play  # 是否启用托管
        if self._is_invalid():
            self._load()
    
    def _is_invalid(self) -> bool:
        return  self.ip is None or self.port is None or self.username is None 
    
    def _clear(self):
        self.ip = self.port = self.username = None # type: ignore
        self.cookie = ""

    def _load(self):
        try:
            with open(CONFIG_NAME, "r") as file:
                data = json.load(file)
                self.ip = data["ip"]
                self.port = data["port"]
                self.username = data["name"]
                if self.no_cookie == False:
                    self.cookie = data["cookie"]
        except:
            self._clear()
    
    def _dump(self):
        with open(CONFIG_NAME, "w") as file:
            data = {
                "ip": self.ip,
                "port": self.port,
                "name": self.username,
                "cookie": self.cookie,
            }
            json.dump(data, file)

    def update_config(self, ip: str, port: int, name: str):
        self.ip = ip
        self.port = port
        self.name = name
        self._dump()
    
    def update_cookie(self, cookie: str):
        self.cookie = cookie
        self._dump()