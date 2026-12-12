"""Run the versioned synthetic lexical and citation evaluation."""

import json
import math
from pathlib import Path
from uuid import UUID

from app.research.evidence import Claim, Evidence, ModelAnswer, rank_lexically, verify


def main() -> None:
    fixture = Path(__file__).resolve().parents[2] / 'data' / 'fixtures' / 'evaluation-v1.json'
    dataset = json.loads(fixture.read_text(encoding='utf-8'))
    candidates = [Evidence(id=UUID(int=item['id']), document_id=UUID(int=item['id']), title=item['title'],
                           page=1, text=item['text']) for item in dataset['passages']]
    recalls, reciprocal_ranks, ndcgs = [], [], []
    absent = abstentions = 0
    for case in dataset['queries']:
        predicted = rank_lexically(case['text'], candidates)[:3]
        relevant = set(case['relevant'])
        if not relevant:
            absent += 1
            abstentions += not predicted
            continue
        hits = [position for position, item in enumerate(predicted, 1) if item.id.int in relevant]
        recalls.append(len(hits) / len(relevant))
        reciprocal_ranks.append(1 / hits[0] if hits else 0)
        ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(len(relevant), 3) + 1))
        ndcgs.append(sum(1 / math.log2(rank + 1) for rank in hits) / ideal)
    example = candidates[3]
    result = verify(ModelAnswer(claims=[
        Claim(text='The battery retained 92% of its initial capacity.', source=1,
              quote='The battery retained 92% of its initial capacity'),
        Claim(text='The battery retained 99% of its initial capacity.', source=1,
              quote='The battery retained 92% of its initial capacity'),
    ]), [example])
    print(json.dumps({
        'dataset': fixture.name, 'queries': len(dataset['queries']), 'recall_at_3': sum(recalls) / len(recalls),
        'mrr_at_3': sum(reciprocal_ranks) / len(reciprocal_ranks), 'ndcg_at_3': sum(ndcgs) / len(ndcgs),
        'no_evidence_abstention': abstentions / absent, 'numeric_mismatches_rejected': result.dropped_claims,
    }, indent=2))


if __name__ == '__main__':
    main()
