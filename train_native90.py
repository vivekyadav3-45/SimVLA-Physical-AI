"""Fit an empirical slot success model from recorded simulation outcomes."""
from pathlib import Path
from ops90 import train,records,atomic
root=Path(__file__).resolve().parent/'reports'/'native90'
model=train(records(root))
output=root/'policy_model.json'
atomic(output,model)
print('Observed transfer samples:',model['samples'])
print('Cell cycle medians:',model['cycle_medians'])
print('Saved:',output)
print('Adaptive orders refit from the completed per-cell datasets at order start.')
if not model['samples']:print('Run production orders first to collect data.')
