import math
from collections import Counter, defaultdict

from .metrics import coverage


def played_intervals(events):
    intervals = []
    for event in events:
        if event.event_type != 'heartbeat':
            continue
        a, b = event.payload.get('from_seconds'), event.payload.get('to_seconds')
        if all(type(v) in (int, float) and math.isfinite(v) for v in (a, b)) and 0 <= a < b:
            intervals.append((a, b))
    return intervals


def learner_metrics(events, duration):
    intervals = played_intervals(events)
    result = coverage(intervals, duration)
    played = sum(max(0, min(b, duration) - max(a, 0)) for a, b in intervals)
    manual = [e for e in events if e.event_type == 'seek' and e.payload.get('reason') != 'resume']
    return {**result, 'played_seconds': played, 'replayed_seconds': max(0, played - result['covered_seconds']), 'completed': result['coverage'] >= .9, 'resume_seeks': sum(e.event_type == 'seek' and e.payload.get('reason') == 'resume' for e in events), 'backward_seeks': sum(e.payload.get('to_seconds', 0) < e.payload.get('from_seconds', 0) for e in manual), 'forward_seeks': sum(e.payload.get('to_seconds', 0) > e.payload.get('from_seconds', 0) for e in manual), 'event_count': len(events)}


def video_summary(resource, events, sessions):
    grouped = defaultdict(list)
    for event in events:
        grouped[event.user_id].append(event)
    people = set(grouped) | {s.user_id for s in sessions}
    metrics = [learner_metrics(grouped[id_], resource.duration) for id_ in people]
    count = len(metrics)
    return {'resource_id': resource.id, 'title': resource.title, 'duration': resource.duration, 'archived': resource.archived, 'opens': len({s.id for s in sessions} | {e.session_id for e in events}), 'learners': count, 'average_coverage': sum(m['coverage'] for m in metrics) / count if count else 0, 'completion_rate': sum(m['completed'] for m in metrics) / count if count else 0, 'replayed_seconds': sum(m['replayed_seconds'] for m in metrics), 'backward_seeks': sum(m['backward_seeks'] for m in metrics), 'forward_seeks': sum(m['forward_seeks'] for m in metrics), 'events': len(events)}


def heatmap(events, duration):
    width = max(10, math.ceil(duration / 300 / 10) * 10)
    grouped = defaultdict(list)
    for event in events:
        grouped[event.user_id].append(event)
    bins = [dict(start=a,end=min(duration,a+width),viewed_learners=0,replayed_learners=0,skipped_learners=0)
            for a in range(0,math.ceil(duration),width)]
    def affected(a,b):
        return range(max(0,int(a//width)),min(len(bins),math.ceil(b/width)))
    for learner_events in grouped.values():
        intervals=defaultdict(list)
        for a,b in played_intervals(learner_events):
            for index in affected(a,b):
                slot=bins[index]
                intervals[index].append((max(slot['start'],a),min(slot['end'],b)))
        for index,clips in intervals.items():
            distinct=coverage(clips,duration)['covered_seconds']
            bins[index]['viewed_learners']+=int(distinct>0)
            bins[index]['replayed_learners']+=int(sum(b-a for a,b in clips)-distinct>.01)
        skipped=set()
        for event in learner_events:
            if event.event_type=='seek' and event.payload.get('reason')!='resume':
                a,b=event.payload.get('from_seconds',0),event.payload.get('to_seconds',0)
                if b>a:
                    skipped.update(affected(a,b))
        for index in skipped:
            bins[index]['skipped_learners']+=1
    return {'bin_seconds': width, 'bins': bins}


def quality(events, receipts):
    sequences = Counter((e.session_id, e.sequence) for e in events)
    from datetime import timezone
    return {'accepted': sum(r.accepted for r in receipts), 'duplicate': sum(r.duplicate for r in receipts), 'rejected': sum(r.rejected for r in receipts), 'duplicate_sequences': sum(n - 1 for n in sequences.values() if n > 1), 'clock_skew_events': sum(abs((e.occurred_at.replace(tzinfo=timezone.utc) - e.received_at.replace(tzinfo=timezone.utc)).total_seconds()) > 300 for e in events), 'retained_events': len(events)}
