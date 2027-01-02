# Failed deployment

Incident type: deployment
Service: deployment
Document version: 1

## Symptoms

Rollout stalls, new replicas fail readiness or errors begin after a release.

## Possible causes

Incompatible image, schema mismatch, missing migration or a regression in the new build.

## Required evidence

Capture image digest, previous healthy revision, migration exit code, rollout events and first failing request time.

## Investigation steps

Compare the old and new revision on identical synthetic requests. Check migration compatibility before considering rollback.

## Permitted remediation options

Pause the lab rollout. Request an approved return to a known compatible image after verifying data compatibility.

## Recovery verification

Verify the expected version on every target, successful readiness and stable checkout errors across a fresh window.

## Escalation conditions

Escalate irreversible migrations, mixed incompatible revisions or unsuccessful rollback.
