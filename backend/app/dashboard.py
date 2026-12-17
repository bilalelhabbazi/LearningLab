"""Lot 8 : tableau de bord analytique global (cartes statistiques et séries pour graphiques)."""
from collections import Counter, defaultdict
from datetime import timedelta

from fastapi import Depends, HTTPException, Query
from sqlalchemy import func, select

from .analytics_metrics import heatmap
from .db import Course, Event, Feedback, LearningSession, Resource, UiEvent, User, now
from .signals import collect


def install_dashboard(app, db_session, current_user):
    def admin(user=Depends(current_user)):
        if user.role != 'admin':
            raise HTTPException(403, 'Accès administrateur requis')
        return user

    @app.get('/admin/dashboard')
    def dashboard(days: int = Query(30, ge=1, le=3650), user=Depends(admin), db=Depends(db_session)):
        end = now()
        start = end - timedelta(days=days)
        resources = {r.id: r for r in db.scalars(select(Resource))}
        courses = {c.id: c for c in db.scalars(select(Course))}
        signals = collect(db, since=start)
        video_pairs = [s for (u, r), s in signals.items() if s.kind == 'video' and s.coverage > 0]
        sessions = list(db.execute(select(LearningSession.user_id, LearningSession.resource_id, LearningSession.created_at).where(LearningSession.created_at >= start)))
        clicks = list(db.execute(select(UiEvent.resource_id, UiEvent.context, UiEvent.algorithm, UiEvent.event_type, UiEvent.created_at).where(UiEvent.created_at >= start)))
        ratings = [r for r in db.scalars(select(Feedback.rating).where(Feedback.rating.is_not(None)))]
        favorites = db.scalar(select(func.count()).select_from(Feedback).where(Feedback.favorite.is_(True)))
        learners = db.scalar(select(func.count()).select_from(User).where(User.role == 'learner'))
        simulated = db.scalar(select(func.count()).select_from(User).where(User.simulated.is_(True)))
        events_count = db.scalar(select(func.count()).select_from(Event).where(Event.received_at >= start))

        # Popularité : utilisateurs distincts, favoris et notes par ressource
        users_by_resource = defaultdict(set)
        for (u, r) in signals:
            users_by_resource[r].add(u)
        fav_by_resource = Counter(db.scalars(select(Feedback.resource_id).where(Feedback.favorite.is_(True))))
        rating_by_resource = defaultdict(list)
        for r, value in db.execute(select(Feedback.resource_id, Feedback.rating).where(Feedback.rating.is_not(None))):
            rating_by_resource[r].append(value)
        popular = sorted(users_by_resource, key=lambda r: (-len(users_by_resource[r]), -fav_by_resource[r], r))[:10]
        popular_resources = [{'resource_id': r, 'title': resources[r].title, 'kind': resources[r].kind, 'learners': len(users_by_resource[r]), 'favorites': fav_by_resource[r], 'average_rating': round(sum(rating_by_resource[r]) / len(rating_by_resource[r]), 2) if rating_by_resource[r] else None} for r in popular if r in resources]

        course_sessions = Counter(resources[r].course_id for _, r, _ in sessions if r in resources and resources[r].course_id)
        course_learners = defaultdict(set)
        for u, r, _ in sessions:
            if r in resources and resources[r].course_id:
                course_learners[resources[r].course_id].add(u)
        top_courses = [{'course_id': c, 'title': courses[c].title, 'category': courses[c].category, 'consultations': n, 'learners': len(course_learners[c])} for c, n in course_sessions.most_common(10) if c in courses]

        # Passages les plus consultés / revus : segments de toutes les vidéos actives
        segments = []
        video_events = defaultdict(list)
        for e in db.scalars(select(Event).where(Event.received_at >= start, Event.event_type.in_(('heartbeat', 'seek'))).limit(200000)):
            video_events[e.resource_id].append(e)
        for r, rows in video_events.items():
            resource = resources.get(r)
            if not resource or resource.kind != 'video' or not resource.duration:
                continue
            for b in heatmap(rows, resource.duration)['bins']:
                segments.append({'resource_id': r, 'title': resource.title, **b})
        top_viewed = sorted((s for s in segments if s['viewed_learners']), key=lambda s: (-s['viewed_learners'], s['title'], s['start']))[:8]
        top_replayed = sorted((s for s in segments if s['replayed_learners']), key=lambda s: (-s['replayed_learners'], s['title'], s['start']))[:8]

        # Activité quotidienne (limitée aux 90 derniers jours pour le graphique)
        chart_start = max(start, end - timedelta(days=90))
        per_day = defaultdict(lambda: {'events': 0, 'sessions': 0, 'clicks': 0, 'learners': set()})
        for user_id, received in db.execute(select(Event.user_id, Event.received_at).where(Event.received_at >= chart_start)):
            day = per_day[received.date().isoformat()]
            day['events'] += 1
            day['learners'].add(user_id)
        for user_id, _, created in sessions:
            if created and created.replace(tzinfo=None) >= chart_start.replace(tzinfo=None):
                per_day[created.date().isoformat()]['sessions'] += 1
        for _, _, _, kind, created in clicks:
            if kind == 'click' and created.replace(tzinfo=None) >= chart_start.replace(tzinfo=None):
                per_day[created.date().isoformat()]['clicks'] += 1
        activity = []
        cursor = chart_start.date()
        while cursor <= end.date():
            day = per_day.get(cursor.isoformat(), {'events': 0, 'sessions': 0, 'clicks': 0, 'learners': set()})
            activity.append({'date': cursor.isoformat(), 'events': day['events'], 'sessions': day['sessions'], 'clicks': day['clicks'], 'learners': len(day['learners'])})
            cursor += timedelta(days=1)

        recommendation = defaultdict(lambda: {'impressions': 0, 'clicks': 0})
        for _, context, algorithm, kind, _ in clicks:
            if context == 'recommendations':
                recommendation[algorithm or 'inconnu']['impressions' if kind == 'impression' else 'clicks'] += 1
        click_contexts = Counter(context for _, context, _, kind, _ in clicks if kind == 'click')

        return {
            'from': start.isoformat(), 'to': end.isoformat(),
            'totals': {
                'learners': learners, 'simulated_learners': simulated,
                'courses': sum(not c.archived for c in courses.values()),
                'resources': sum(not r.archived and bool(r.url or r.object_key) for r in resources.values()),
                'videos': sum(not r.archived and r.kind == 'video' and bool(r.url or r.object_key) for r in resources.values()),
                'documents': sum(not r.archived and r.kind == 'file' and bool(r.url or r.object_key) for r in resources.values()),
                'consultations': len(sessions), 'clicks': sum(click_contexts.values()), 'events': events_count,
                'favorites': favorites, 'ratings': len(ratings), 'average_rating': round(sum(ratings) / len(ratings), 2) if ratings else None,
                'videos_viewed': len(video_pairs),
                'average_progress': round(sum(s.coverage for s in video_pairs) / len(video_pairs), 4) if video_pairs else 0,
                'average_watch_seconds': round(sum(s.played_seconds for s in video_pairs) / len(video_pairs), 1) if video_pairs else 0,
                'completion_rate': round(sum(s.coverage >= .9 for s in video_pairs) / len(video_pairs), 4) if video_pairs else 0,
                'active_learners': len({u for u, _ in signals}),
            },
            'rating_distribution': [{'stars': n, 'count': ratings.count(n)} for n in range(1, 6)],
            'click_contexts': dict(click_contexts),
            'recommendation_ctr': [{'algorithm': a, **v, 'ctr': round(v['clicks'] / v['impressions'], 4) if v['impressions'] else None} for a, v in sorted(recommendation.items())],
            'popular_resources': popular_resources,
            'top_courses': top_courses,
            'top_viewed_segments': top_viewed,
            'top_replayed_segments': top_replayed,
            'activity': activity,
            'definitions': {'favorites_ratings': 'État actuel (non borné par la période)', 'progress': 'Couverture distincte moyenne des couples (participant, vidéo) avec au moins une portion vue', 'watch_time': 'Secondes de média jouées (revisionnages compris), moyenne par couple'},
        }
