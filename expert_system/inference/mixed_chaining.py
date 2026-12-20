from dataclasses import dataclass
from expert_system.inference.forward_chaining import ForwardChainingStrategy
from expert_system.inference.backward_chaining import BackwardChainingStrategy


@dataclass(frozen=True)
class MixedProofResult:
    proved: bool
    goal: object
    forward_result: object
    backward_result: object


class MixedChainingStrategy:
    def __init__(self, max_iterations=1000, max_depth=100):
        self.forward = ForwardChainingStrategy(max_iterations)
        self.backward = BackwardChainingStrategy(max_depth)

    def prove(self, knowledge_base, goal):
        forward_result = self.forward.infer(knowledge_base)
        if goal in forward_result.derived_facts:
            from expert_system.inference.backward_chaining import BackwardProof
            backward_result = BackwardProof(True, goal, (), (), "Цель найдена при прямом выводе.")
            return MixedProofResult(True, goal, forward_result, backward_result)
        backward_result = self.backward.prove(knowledge_base, goal)
        return MixedProofResult(backward_result.proved, goal, forward_result, backward_result)
