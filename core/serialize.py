from core.card import Card, Cards, Suits
from core.chat import TextMessage, VoiceMessage

def serialize(obj):
    """将 Python 对象转换为 JSON 可序列化形式。"""
    if isinstance(obj, (bool, int, str)):
        return obj
    if isinstance(obj, list):
        return [serialize(item) for item in obj]
    if isinstance(obj, dict):
        ret = {k: serialize(v) for k, v in obj.items()}
        assert "type" not in ret.keys()
        ret['type'] = "Dict"
        return ret
    if isinstance(obj, Card):
        return {'type': "Card", 'suit': obj.suit.value, 'value': obj.value}
    if isinstance(obj, Cards):
        return {'type': "Cards", 'cards': serialize(list(obj.cards))}
    if isinstance(obj, TextMessage):
        return {'type': "TextMessage", 'user_name': obj.user_name, 'text': obj.text}
    if isinstance(obj, VoiceMessage):
        return {'type': "VoiceMessage", 'user_name': obj.user_name, 'voice': obj.voice, 'gender': obj.gender}
    raise NotImplementedError


def deserialize(obj):
    """将 JSON 解析后的对象转换回 Python 原生对象。"""
    if isinstance(obj, (bool, int, str)):
        return obj
    if isinstance(obj, list):
        return [deserialize(item) for item in obj]
    if isinstance(obj, dict):
        assert obj['type'] is not None
        if obj['type'] == "Dict":
            return {k: deserialize(v) for k, v in obj.items() if k != "type"}
        if obj['type'] == "Card":
            return Card(Suits(obj['suit']), obj['value'])
        if obj['type'] == "Cards":
            return Cards(deserialize(obj['cards']))
        if obj['type'] == "TextMessage":
            return TextMessage(obj['user_name'], obj['text'])
        if obj['type'] == "VoiceMessage":
            return VoiceMessage(obj['user_name'], obj['voice'], obj['gender'])

    raise NotImplementedError