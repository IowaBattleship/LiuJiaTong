import copy
import threading
from typing import TypeAlias

from core.chat import Message, VoiceMessage, TextMessage

UserMessagesType: TypeAlias = tuple[list[TextMessage], list[VoiceMessage]]

class UserMessages:
    def __init__(self):
        self.text_msgs: list[TextMessage] = []
        self.voice_msgs: list[VoiceMessage] = []

    def publish(self, msg: Message):
        if isinstance(msg, TextMessage):
            self.text_msgs.append(msg)
        elif isinstance(msg, VoiceMessage):
            self.voice_msgs.append(msg)
        else:
            raise NotImplementedError

    def fetch_all(self) -> UserMessagesType:
        texts, voices = self.text_msgs, self.voice_msgs
        self.__init__()
        return texts, voices

class ChatRoom:
    def __init__(self):
        self.lock       : threading.Lock          = threading.Lock()
        self.subscribers: dict[str, UserMessages] = {}

    def subscribe(self, id: str):
        with self.lock:
            if id in self.subscribers:
                raise ValueError("name duplicated")
            self.subscribers[id] = UserMessages()

    def unsubscribe(self, id: str):
        with self.lock:
            self.subscribers.pop(id)

    def publish(self, msg: Message):
        with self.lock:
            for msgs in self.subscribers.values():
                msgs.publish(copy.deepcopy(msg))

    def fetch_all(self, id: str) -> UserMessagesType:
        with self.lock:
            return self.subscribers[id].fetch_all()
