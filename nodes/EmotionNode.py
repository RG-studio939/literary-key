"""3단계 노드: EmotionNode"""
from core import Node


class EmotionNode(Node):
    """방금 고른 인물의 정서를 고른다. 이미 나온 정서는 다시 고르지 않는다."""
    name, label = "EmotionNode", "정서"

    def options(self, state):
        used = {v["정서"] for v in state.views if "정서" in v}
        return [e for e in state.options["정서"] if e not in used]

    def apply(self, state, choice):
        state.views[-1]["정서"] = choice
