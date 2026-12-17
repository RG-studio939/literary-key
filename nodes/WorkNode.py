"""1단계 노드: WorkNode"""
from core import Node


class WorkNode(Node):
    """어떤 작품을 쓸지 고른다."""
    name, label = "WorkNode", "작품"

    def options(self, state):
        return list(state.works)                      # ["W001", "W002", "W003"]

    def apply(self, state, choice):
        state.work_id = choice
