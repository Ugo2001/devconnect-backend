from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Count


class Command(BaseCommand):
    help = (
        "Reconcile User follow counters against Follow relationships. "
        "Defaults to a dry run; pass --apply to save corrections."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Persist corrected counters. Without this flag, report only.",
        )

    def handle(self, *args, **options):
        user_model = get_user_model()
        apply_changes = options["apply"]

        users = user_model.objects.annotate(
            actual_following=Count("following", distinct=True),
            actual_followers=Count("followers", distinct=True),
        )

        scanned = 0
        mismatched = 0
        updates = []

        for user in users.iterator(chunk_size=1000):
            scanned += 1
            if (
                user.following_count != user.actual_following
                or user.followers_count != user.actual_followers
            ):
                mismatched += 1
                self.stdout.write(
                    "User {pk}: following_count {old_following} -> "
                    "{new_following}; followers_count {old_followers} -> "
                    "{new_followers}".format(
                        pk=user.pk,
                        old_following=user.following_count,
                        new_following=user.actual_following,
                        old_followers=user.followers_count,
                        new_followers=user.actual_followers,
                    )
                )
                user.following_count = user.actual_following
                user.followers_count = user.actual_followers
                updates.append(user)

        if apply_changes and updates:
            with transaction.atomic():
                user_model.objects.bulk_update(
                    updates,
                    ["following_count", "followers_count"],
                    batch_size=500,
                )

        if apply_changes:
            self.stdout.write(
                self.style.SUCCESS(
                    "Scanned {scanned} users; found {mismatched} mismatches; "
                    "updated {updated} users.".format(
                        scanned=scanned,
                        mismatched=mismatched,
                        updated=len(updates),
                    )
                )
            )
        else:
            self.stdout.write(
                "DRY RUN: scanned {scanned} users; found {mismatched} "
                "mismatches; no records changed. Run with --apply to save "
                "corrections.".format(
                    scanned=scanned,
                    mismatched=mismatched,
                )
            )
