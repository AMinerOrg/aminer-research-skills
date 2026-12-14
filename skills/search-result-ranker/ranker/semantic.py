"""Keep the agent's semantic order; apply only deterministic eligibility/dedup."""
from .deduplicate import deduplicate
from .filters import filter_candidates
from .normalize import normalize
from .util import ValidationError,digest
from .validation import load_config,validate_config,validate_request,validate_schema


def apply_semantic_order(request,ranking,config=None):
    config=load_config() if config is None else config
    validate_config(config)
    request=validate_request(request,config)
    ids=ranking.get('ranked_ids')
    if not isinstance(ids,list) or any(not isinstance(identity,str) for identity in ids):
        raise ValidationError('ranked_ids must be a list of candidate IDs')
    known={item['id'] for item in request['candidates']}
    if set(ids)-known:
        raise ValidationError('Semantic ranking contains an unknown candidate ID')
    passed,excluded,review,filter_audit=filter_candidates(normalize(request['candidates']),request.get('constraints',[]))
    options={**config['ranking'],'near_duplicate_enabled':False}
    representatives,duplicate_audit=deduplicate(passed,options)
    by_id={item['id']:item for item in representatives}
    mapping={identity:item['id'] for item in representatives for identity in item['_input_ids']}
    chosen=[]
    for identity in ids:
        representative=mapping.get(identity)
        if representative and representative not in chosen:
            chosen.append(representative)
    unranked=sorted(set(by_id)-set(chosen))
    selected=chosen[:request.get('top_k',5)]
    output={'schema_version':'semantic-1.0','request_id':request['request_id'],'mode':'semantic_postprocess',
            'ranked_results':[{'rank':position+1,'id':identity,'title':by_id[identity]['title'],
                               'url':by_id[identity].get('url'),
                               'merged_candidate_ids':[item for item in by_id[identity]['_input_ids'] if item!=identity]}
                              for position,identity in enumerate(selected)],
            'review_required':review,'excluded_results':excluded,
            'recommendation_reason':ranking.get('reason',''),
            'warnings':['Eligible candidates omitted by the agent were not filled using heuristic scores.'] if unranked else [],
            'audit':{'request_hash':digest(request),'agent_ranking_hash':digest(ranking),
                     'filters':filter_audit,'deduplication':duplicate_audit,'unranked_eligible_ids':unranked,
                     'agent_order_representatives':chosen,'heuristic_reranking_applied':False}}
    validate_schema(output,'semantic-output')
    return output
