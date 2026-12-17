"""1단계 노드: BackgroundNode"""
from core import Node


class BackgroundNode(Node):
    """작가의 삶에서 나온 배경 해석 중 하나를 고른다. 작품 번호를 따라간다."""
    name, label = "BackgroundNode", "배경"

    def options(self, state):
        return list(state.options["배경해석"][state.work_id])

    def apply(self, state, choice):
        state.background = choice
