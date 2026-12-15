# Scheduled-widget v2 driver

Same frozen scenario, core grant, real scheduler/chat entry points and fake responses
as v1. The isolated dormant at-job is scheduled seven days from the UTC capture
clock rather than a fixed December 20 date. cron.run(force) remains the exercised
entry point. v1 and its retained raw evidence stay immutable; the offline auditor
recognizes the exact v1 or v2 driver hash. No serving scheduler is touched.
