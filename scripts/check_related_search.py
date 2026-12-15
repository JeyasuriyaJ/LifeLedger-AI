"""Synthetic checks inside the configured worker. No account or database access."""
import subprocess


CHECK = """
from service import Question,answer
import os
if not os.getenv('EMBEDDING_MODEL'):
    raise SystemExit('Configure EMBEDDING_MODEL before running this check.')
records=[
    ('Electricity','Electricity bill due 2026-12-15 outstanding balance INR 3000'),
    ('Refrigerator','Refrigerator warranty reference RF-231'),
    ('Broadband','Broadband subscription invoice for December'),
    ('Washer','Washer warranty card repair coverage 2 years'),
    ('Phone','Phone bill prepaid mobile top up')]
sources=[dict(type='document',id=str(i),label=label,text=text) for i,(label,text) in enumerate(records)]
cases=[
    ('household power charges','Electricity'),
    ('kitchen appliance guarantee','Refrigerator'),
    ('mobile data recharge','Phone'),
    ('pension forecast',None),
    ('washing machine coverage','Washer'),
    ('home internet payment','Broadband'),
    ('RF-232',None)]
for question,expected in cases:
    result=answer(Question(owner='synthetic',question='Find related: '+question,sources=sources))
    labels=[item['label'] for item in result['citations']]
    if labels!=([expected] if expected else []):
        raise SystemExit(f'{question}: expected {expected}, received {labels}')
print(len(cases),'local related search checks passed')
"""


if __name__ == "__main__":
    subprocess.run(["docker","compose","exec","-T","worker","python","-"],
                   input=CHECK.encode(),check=True,timeout=300)
