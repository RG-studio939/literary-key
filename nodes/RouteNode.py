"""3단계 노드: RouteNode"""
from core import Node


class RouteNode(Node):
    """방금 고른 인물이 작품의 정서를 아는지(정규) 모르는지(이탈) 고른다.
    지금은 생성기에 주는 지시로만 쓴다. (발전 사항: 왜곡 루트, ExtraRuleNode)"""
    name, label = "RouteNode", "루트"

    def options(self, state):
        return list(state.options["루트"])

    def apply(self, state, choice):
        state.views[-1]["루트"] = choice
