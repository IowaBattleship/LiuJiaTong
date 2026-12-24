from abc import ABC, abstractmethod
from enum import Enum, auto

class GameState(Enum):
    init = auto(),
    game_start = auto(),
    game_over = auto(),
    next_turn = auto(),
    # socket
    send_waiting_hall_info = auto(),
    send_field_info = auto(),
    send_turn_info = auto(),
    recv_player_info = auto(),
    # synchronize
    next_turn_sync = auto(),
class GameStateMachine(ABC):
    @abstractmethod
    def game_start(self): 
        pass
    @abstractmethod
    def game_over(self): 
        pass
    @abstractmethod
    def next_turn(self): 
        pass
    @abstractmethod
    def send_waiting_hall_info(self):
        pass
    @abstractmethod
    def send_field_info(self): 
        pass
    @abstractmethod
    def send_turn_info(self): 
        pass
    @abstractmethod
    def recv_player_info(self): 
        pass
    @abstractmethod
    def next_turn_sync(self): 
        pass
    
    def __init__(self):
        self.state = GameState.init
        self.__state_function_set = {
            GameState.game_start            : self.game_start,
            GameState.game_over             : self.game_over,
            GameState.next_turn             : self.next_turn,
            GameState.send_waiting_hall_info: self.send_waiting_hall_info,
            GameState.send_field_info       : self.send_field_info,
            GameState.send_turn_info        : self.send_turn_info,
            GameState.recv_player_info      : self.recv_player_info,
            GameState.next_turn_sync        : self.next_turn_sync,
        }

    @abstractmethod
    def get_next_state(self) -> bool:
        pass

    def run(self):
        while self.get_next_state():
            self.__state_function_set[self.state]()