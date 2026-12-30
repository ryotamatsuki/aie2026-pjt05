"""RC4 conservative maintenance gate: a candidate is never an approval.
The caller must provide a permission-checked acquisition and independently
reviewed exact old/new scope; LLM agreement alone cannot authorize a patch.
"""
from copy import deepcopy
from datetime import date
from . import versioned
from .semantic import S,R,U

def select_route(standard, *, fresh=True, sufficient=True, critical=False):
    """Preserve the standard judgment; routing only requests extra review."""
    if standard not in (S,R,U): raise ValueError('invalid standard judgment')
    if not fresh: return 'version-review'
    if not sufficient or standard==U: return 'additional-research'
    if critical or standard==R: return 'independent-review'
    return 'standard'

def verified_source(rule,evidence,day):
    try:
        return (versioned.validate_rule(rule,day)==evidence['url']
          and evidence['blob_sha']==rule['blob_sha']
          and evidence['retrieved_text_sha256']==rule['content_sha256']
          and evidence['version']==rule['ref'] and evidence['notes']==rule['notes']
          and evidence['permission_reviewed']==rule['reviewed']
          and evidence['permission_expires']==rule['expires']
          and evidence['primary'] is True and evidence['mode']=='live')
    except (ValueError,KeyError,TypeError): return False

def agreed(row,status,source,note_count):
    return bool(row and row.get('adjudicated') and row.get('agreement')==status
      and all(row.get(k,{}).get('valid') and row[k]['status']==status and isinstance(row[k]['ids'],list) and row[k]['ids']
              and all(i in {f'{source}:{j}' for j in range(1,note_count+1)} for i in row[k]['ids']) for k in ('model_a','model_b')))

def decide(case,rule,evidence,audit,old_result,new_result,history_ok,day):
    """No change unless source, active version, semantics and reviewed scope pass."""
    if not verified_source(rule,evidence,day) or audit.get('state')!='retrieved' or audit.get('observed_stable')!=rule['ref']:
        return 'source-review',None
    if old_result.get('claim')!=case['old'] or old_result.get('sources')!=[case['source']]:
        return 'semantic-review',None
    if case['kind']!='change':
        return ('unchanged' if agreed(old_result,S,case['source'],len(evidence['notes'])) else 'review'),None
    if not (history_ok and case.get('basis') and new_result.get('claim')==case['new']
      and new_result.get('sources')==[case['source']] and agreed(old_result,R,case['source'],len(evidence['notes'])) and agreed(new_result,S,case['source'],len(evidence['notes']))
      and case['new'] in evidence['notes'] and case['old']!=case['new']):
        return 'semantic-review',None
    ev=deepcopy(evidence)
    ev['contradicts']=[case['old']]
    ev['operator_review_basis']=case['basis']
    return 'candidate',{'claim':case['new'],'evidence':ev}
