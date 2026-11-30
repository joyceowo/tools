"""Compute coverage from explicit search events; partial results are never complete."""


def summarize(events, grid_ids, categories):
    grids, kinds = set(grid_ids), set(categories)
    completed, partial = {}, set()
    area_events = 0
    seen = set()
    for event in events:
        key = event.get('id')
        if not key or key in seen:
            raise ValueError('Coverage events need unique IDs')
        seen.add(key)
        if not event.get('checked_at') or not event.get('query') or not event.get('source_urls'):
            raise ValueError(f'Coverage event lacks audit evidence: {key}')
        if event.get('kind') != 'grid_category':
            if event.get('complete'):
                raise ValueError('An area search cannot complete a grid/category task')
            area_events += 1
            continue
        pair = (event.get('grid_id'), event.get('category'))
        if pair[0] not in grids or pair[1] not in kinds:
            raise ValueError(f'Unknown grid/category: {key}')
        if event.get('complete'):
            required = ('all_results_reviewed', 'result_limit_resolved', 'root_reviewed')
            if not all(event.get(field) is True for field in required):
                raise ValueError(f'Incomplete result-limit/review evidence: {key}')
            completed[pair] = event
            partial.discard(pair)
        else:
            # A later incomplete attempt invalidates a prior completion claim.
            completed.pop(pair, None)
            partial.add(pair)
    full_grids = {g for g in grids if all((g,c) in completed for c in kinds)} if kinds else set()
    return dict(completed=completed, partial=partial, full_grids=full_grids,
                event_count=len(seen), area_search_events=area_events)
