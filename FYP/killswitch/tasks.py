import logging
import os
import uuid
from datetime import timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from FYP_app.emails import send_legacy_warning_email
from FYP_app.models import NomineeRole, UserProfile

from .legacy_release import send_witness_verification_requests
from .services import check_scheduled_releases

logger = logging.getLogger(__name__)
scheduler = BackgroundScheduler()


def check_all_heartbeats():
    now = timezone.now()
    profile_ids = UserProfile.objects.filter(
        status__in=['active', 'warning'],
    ).values_list('id', flat=True)

    for profile_id in profile_ids:
        with transaction.atomic():
            profile = UserProfile.objects.select_for_update().select_related(
                'user',
            ).filter(id=profile_id).first()
            if profile is None:
                continue

            if profile.status == 'active':
                inactive_days = (now - profile.last_seen).days
                uses_test_timer = (
                    settings.TEST_RELEASE_TIMER_ENABLED
                    and profile.timeout_seconds == 10
                )
                if uses_test_timer:
                    if (now - profile.last_seen).total_seconds() < profile.timeout_seconds:
                        continue
                elif inactive_days < profile.timeout_days:
                    continue

                profile.status = 'warning'
                profile.warning_start = now
                profile.release_quorum_snapshot = (
                    profile.witness_quorum
                    if uses_test_timer
                    else max(profile.witness_quorum, 2)
                )
                profile.save(update_fields=[
                    'status',
                    'warning_start',
                    'release_quorum_snapshot',
                ])
                witness_roles = NomineeRole.objects.filter(
                    nominee__user=profile.user,
                    role='witness',
                )
                witness_roles.update(
                    vote=None,
                    voted_at=None,
                    verification_sent_at=None,
                )
                for role in witness_roles:
                    role.vote_token = uuid.uuid4()
                    role.save(update_fields=['vote_token'])

                missed_time = (
                    profile.timeout_seconds
                    if uses_test_timer
                    else inactive_days
                )
                missed_unit = 'seconds' if uses_test_timer else 'days'
                warning_period = '10 seconds' if uses_test_timer else '7 days'
                transaction.on_commit(
                    lambda email=profile.user.email, name=(
                        profile.user.get_full_name() or profile.user.username
                    ), elapsed=missed_time, unit=missed_unit, period=warning_period: send_legacy_warning_email(
                        email,
                        name,
                        elapsed,
                        missed_unit=unit,
                        warning_period=period,
                    )
                )
                logger.warning(
                    "User profile %s entered warning; witness quorum frozen at %s",
                    profile.id,
                    profile.release_quorum_snapshot,
                )
                continue

            if profile.warning_start is None:
                logger.error(
                    "Warning profile %s has no warning_start; leaving assets locked",
                    profile.id,
                )
                continue

            warning_delay = (
                timedelta(seconds=10)
                if settings.TEST_RELEASE_TIMER_ENABLED and profile.timeout_seconds is not None
                else timedelta(days=7)
            )
            if now - profile.warning_start >= warning_delay:
                transaction.on_commit(
                    lambda current_profile=profile: send_witness_verification_requests(
                        current_profile
                    )
                )


def start_scheduler():
    if scheduler.running:
        logger.info("Killswitch scheduler already running")
        return
    if os.environ.get('RUN_MAIN') != 'true':
        return

    if settings.TEST_RELEASE_TIMER_ENABLED:
        scheduler.add_job(
            check_all_heartbeats,
            trigger='interval',
            seconds=1,
            id='daily_heartbeat_check',
            replace_existing=True,
        )
    else:
        scheduler.add_job(
            check_all_heartbeats,
            trigger='interval',
            days=1,
            id='daily_heartbeat_check',
            replace_existing=True,
        )
    scheduler.add_job(
        check_scheduled_releases,
        trigger='interval',
        days=1,
        id='daily_scheduled_release_check',
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Killswitch scheduler started")
