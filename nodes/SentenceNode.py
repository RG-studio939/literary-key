"""2단계 노드: SentenceNode"""
from core import Node


class SentenceNode(Node):
    """작품의 어떤 문장을 쓸지 고른다."""
    name, label = "SentenceNode", "문장"

    def options(self, state):
        return list(state.work()["문장"])             # 고른 작품의 문장들 ["L01", "L02", ...]

    def apply(self, state, choice):
        state.sentence_id = choice
