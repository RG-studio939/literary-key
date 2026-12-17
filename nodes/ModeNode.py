"""2단계 노드: ModeNode"""
from core import Node, FORWARD, BACKWARD, MIXED


class ModeNode(Node):
    """법칙을 어느 방향으로 다룰지 정하고, 시작 문장과 다룰 법칙 목록을 준비한다.
    실험에서는 fixed로 모드를 고정한다. (선택지 1개 = 0비트)"""
    name, label = "ModeNode", "모드"

    def __init__(self, fixed=None):
        self.fixed = fixed

    def options(self, state):
        return [self.fixed] if self.fixed else list(state.options["모드"])

    def apply(self, state, choice):
        s = state.sentence()
        state.mode = choice
        if choice == FORWARD:        # 평범한 문장에서 출발, 문장의 법칙을 전부 '적용'
            state.start_text = s["평범한 문장"]
            state.rules_present = set()
            state.rules_todo = list(s["들어있는 법칙"])
        elif choice == BACKWARD:     # 원문에서 출발, 문장의 법칙을 전부 '배제'
            state.start_text = s["원문"]
            state.rules_present = set(s["들어있는 법칙"])
            state.rules_todo = list(s["들어있는 법칙"])
        elif choice == MIXED:        # 원문에서 출발, [실험용 임시 규칙] 고정된 혼합 묶음을 다룸
            state.start_text = s["원문"]
            state.rules_present = set(s["들어있는 법칙"])
            state.rules_todo = list(s["혼합 법칙"]["배제"]) + list(s["혼합 법칙"]["적용"])
        else:
            raise ValueError(choice)
        state.rule_ops = []
