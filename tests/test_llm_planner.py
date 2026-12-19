import pytest
from simvla.language.llm_planner import decode_plan
from simvla.language.parser import InstructionError

def test_multiple():
    plan=decode_plan({'steps':[{'object':'red','target':'blue'},{'object':'green','target':'red'}]})
    assert len(plan.steps)==2 and plan.steps[1].depends_on==('task_1',)

@pytest.mark.parametrize('steps',[[{'object':'purple','target':'red'}],[{'object':'red','target':'green'}],[{'object':'red','target':'blue'}]*2,[]])
def test_reject(steps):
    with pytest.raises(InstructionError): decode_plan({'steps':steps})
