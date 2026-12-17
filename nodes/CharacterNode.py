"""3단계 노드: CharacterNode"""
from core import Node


class CharacterNode(Node):
    """문장을 바라볼 인물을 고른다. 작품 번호를 따라가고, 이미 나온 인물은 다시 고르지 않는다."""
    name, label = "CharacterNode", "인물"

    def options(self, state):
        used = {v["인물"] for v in state.views}
        return [c for c in state.options["인물"][state.work_id] if c not in used]

    def apply(self, state, choice):
        state.views.append({"인물": choice})
