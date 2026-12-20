"""Permanent, named starting forces. Never immediate receipt spawns or counters."""
from .reinforcement_catalog import CATALOG
from .production import GENERAL_KEYS, validate_starter_generals

MODEL = 'generalszh-foundry-starting-reinforcements-v1'
ROWS = tuple(CATALOG['rows'])
BY_KEY = {r['key']: r for r in ROWS}
BY_NAME = {r['name']: r for r in ROWS}


def identity(counts):
    return 'reinforcements-v1:'+CATALOG['catalogHash']+':'+''.join(map(str, counts))


def policy(generals, budget=0):
    selected=set(validate_starter_generals(generals))
    maximum=sum(r['copies'] for r in ROWS if r['general'] in selected)
    if type(budget) is not int or not 0 <= budget <= maximum:
        raise ValueError('Reinforcement count exceeds the selected generals\' useful limits')
    counts=[0]*len(ROWS); remaining=budget or maximum
    # Give each eligible unit one copy before extra infantry/vehicle copies.
    # Interleave generals so a smaller explicit pool cannot favor the first army.
    for level in range(1,5):
        buckets=[[i for i,r in enumerate(ROWS) if r['general']==g and r['copies']>=level]
                 for g in sorted(selected)]
        for position in range(max(map(len,buckets),default=0)):
            for bucket in buckets:
                if position<len(bucket) and remaining:
                    counts[bucket[position]]+=1;remaining-=1
    return dict(schemaVersion=1,catalogHash=CATALOG['catalogHash'],counts=counts,id=identity(counts))


def validate(value, generals=None):
    if (not isinstance(value,dict) or set(value)!={'schemaVersion','catalogHash','counts','id'}
            or type(value['schemaVersion']) is not int or value['schemaVersion']!=1
            or value['catalogHash']!=CATALOG['catalogHash'] or not isinstance(value['counts'],list)
            or len(value['counts'])!=len(ROWS) or not any(value['counts'])
            or any(type(n) is not int or not 0<=n<=r['copies'] for n,r in zip(value['counts'],ROWS))
            or value['id']!=identity(value['counts'])):
        raise ValueError('Unsupported starting-reinforcement policy/catalog')
    if generals is not None:
        selected=set(validate_starter_generals(generals))
        if any(n and r['general'] not in selected for n,r in zip(value['counts'],ROWS)):
            raise ValueError('Reinforcement outside the seed\'s selected generals')
    return value


def selected(options, generals):
    mode=getattr(getattr(options,'starting_reinforcements',None),'value',0)
    budget=getattr(getattr(options,'reinforcement_item_count',None),'value',0)
    if type(mode) is not int or mode not in (0,1) or type(budget) is not int:
        raise ValueError('Unknown starting-reinforcement option')
    if not mode:
        if budget:raise ValueError('Reinforcement count requires starting reinforcements enabled')
        return None
    return policy(generals,budget)


def items(value):
    validate(value)
    return [r['name'] for r,n in zip(ROWS,value['counts']) for _ in range(n)]


def limit(value,key):
    validate(value)
    return next((n for r,n in zip(ROWS,value['counts']) if r['key']==key),0)


def eligible(row, general, can_field, by_engine):
    """Use existing full purchase permission checks, including separate sciences."""
    if row['general']!=general:return False
    labels=[row['engine'],*row['children']]
    return all(label in by_engine and can_field(by_engine[label]['unitId']) for label in labels)


def receipt_history(value, history, generals):
    validate(value,generals); rows={r['id']:r for r in ROWS}; counts={};out=[];last=-1
    for sequence,item_id in history:
        if type(sequence) is not int or not last < sequence <= 2147483647 or type(item_id) is not int:
            raise ValueError('Invalid original reinforcement receipt sequence')
        last=sequence; row=rows.get(item_id)
        if row is None or not limit(value,row['key']):raise ValueError('Reinforcement not offered by this seed')
        counts[item_id]=counts.get(item_id,0)+1
        if counts[item_id]<=limit(value,row['key']):
            out.append(dict(sequence=sequence,kind='grant_reinforcement',groupId=row['key'],apItemId=item_id))
    return out
