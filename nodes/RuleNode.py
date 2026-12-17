"""2단계 노드: RuleNode"""
from core import Node, APPLY, REMOVE


class RuleNode(Node):
    """아직 다루지 않은 법칙 중 다음 것을 고른다.
    방향은 상태가 정한다: 지금 문장에 있으면 배제, 없으면 적용.
    준비된 법칙 수만큼 반복하므로, 결국 '순서'를 고르는 것과 같다 (n! 가지)."""
    name, label = "RuleNode", "법칙"

    def times(self, state):
        return len(state.rules_todo)

    def options(self, state):
        return [f"{r}:{REMOVE if r in state.rules_present else APPLY}" for r in state.rules_todo]

    def apply(self, state, choice):
        rule, op = choice.split(":")
        if op == REMOVE:
            state.rules_present.discard(rule)
        else:
            state.rules_present.add(rule)
        state.rules_todo.remove(rule)
        state.rule_ops.append((rule, op))
