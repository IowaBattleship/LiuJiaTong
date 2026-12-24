from enum import Enum

from core.card import Card, Cards, Suits
from core.chat import TextMessage, VoiceMessage

OBJECTS = {
    "Card": (Card, ("suit", "value")),
    "Cards": (Cards, ("cards",)),
    "TextMessage": (TextMessage, ("user_name", "text")),
    "VoiceMessage": (VoiceMessage, ("user_name", "voice", "gender")),
}

def serialize(obj):
    """将 Python 对象转换为 JSON 可序列化形式。"""
    if isinstance(obj, (bool, int, str)):
        return obj
    if isinstance(obj, Enum):
        return serialize(obj.value)
    if isinstance(obj, (list, tuple)):
        return [serialize(item) for item in obj]
    if isinstance(obj, dict):
        assert "type" not in obj
        return {
            "type": "Dict",
            **{key: serialize(value) for key, value in obj.items()},
        }
    for type_name, (cls, fields) in OBJECTS.items():
        if not isinstance(obj, cls):
            continue
        return {
            "type": type_name,
            **{name: serialize(getattr(obj, name)) for name in fields},
        }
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
        type_name = obj["type"]
        if type_name in OBJECTS:
            cls, fields = OBJECTS[type_name]
            kwargs = {name: deserialize(obj[name]) for name in fields}
            if cls is Card:
                kwargs["suit"] = Suits(kwargs["suit"])
            return cls(**kwargs)
    raise NotImplementedError