class Message:
    def __init__(self, user_name: str):
        self.user_name = user_name

class TextMessage(Message):
    def __init__(self, user_name: str, text: str):
        super().__init__(user_name)
        self.text = text

class VoiceMessage(Message):
    def __init__(self, user_name: str, voice: str, gender: str):
        super().__init__(user_name)
        self.voice = voice
        self.gender = gender