# Change plan: update payments

Deploy the new payments image and update the ConfigMap values and the
feature flag at the same time. This also runs the database migration
to drop the legacy column.

If something goes wrong we can rollback to the previous version.
