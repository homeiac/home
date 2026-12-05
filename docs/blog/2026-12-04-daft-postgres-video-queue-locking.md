# How Daft and PostgreSQL Share a Video Queue

We had a video indexing pipeline running on more than one machine. Daft could retry a failed computation. We still needed the workers to agree on who owned each clip, whether a model had already been called, and which result was safe to save.

The design gives each job a durable identity and each attempt a separate claim. Daft runs the work. PostgreSQL records ownership and commits the result.

## Keep claim transactions short

A job identifies a source revision, a clip or video scope, and the processing profile. A worker asks PostgreSQL for one ready job. PostgreSQL can skip rows another worker is claiming, so independent clips can proceed in parallel. The worker commits its claim and lease before opening images, calling a model or doing any other slow work. [PostgreSQL locking clauses](https://www.postgresql.org/docs/15/sql-select.html#SQL-FOR-UPDATE-SHARE)

This simplified SQL illustrates the claim. In the pipeline, the same transaction also records the durable attempt and checks the source revision.

~~~sql
WITH next_job AS (
    SELECT id
    FROM jobs
    WHERE state = 'pending'
    ORDER BY queued_at, id
    LIMIT 1
    FOR UPDATE SKIP LOCKED
)
UPDATE jobs
SET state = 'running',
    attempt_id = $1,
    lease_until = $2
FROM next_job
WHERE jobs.id = next_job.id
RETURNING jobs.id, jobs.attempt_id, jobs.lease_until;
~~~

A stable claim ID matters if a worker sends this request and loses the reply. Sending the same claim ID again recovers the original attempt. A worker holding an older attempt cannot save over a newer owner. A transaction-scoped advisory lock can serialize two simultaneous requests with the same claim ID while independent claims continue. [PostgreSQL advisory locks](https://www.postgresql.org/docs/15/explicit-locking.html#ADVISORY-LOCKS)

## Give each retry a clear boundary

We configure Daft's native retry handling for the worker function. An invocation can run again after a compute failure, so it carries the same claim ID and uses the same input. [Daft function retries](https://docs.daft.ai/en/stable/custom-code/func/)

A model request can still finish after its client loses the connection. We record the intended request before sending it. A retry uses a saved reply if one exists. A request with an unknown outcome goes to reconciliation. When a provider supports an idempotency key or a status lookup, those mechanisms can help resolve the outcome. A lease expiry tells us that the worker did not check in. It cannot tell us what the remote model did.

| What failed | How the pipeline proceeds |
| --- | --- |
| Claim reply lost | Send the same claim ID and recover the attempt |
| Local computation failed | Let Daft retry with the same immutable input |
| Model request outcome unknown | Reconcile the saved reply or provider status before another call |
| Save reply lost | Replay the same operation and return its committed receipt |
| Source changed or attempt was superseded | Withhold the stale output and let the current revision proceed |

## Save work and mark it complete together

The final transaction checks the source revision, scope and current attempt. It writes the linked result under a unique operation ID and marks the job complete. The video and clip keys keep the links attached to the correct source. If a worker loses the reply, replaying the same operation returns the saved receipt. Sending changed content under that operation ID is a conflict.

Each video summary waits for its own required clips. A slow clip in one video leaves other videos free to finish.

## Trace the step that stopped

On one slowdown, a healthy whole-video trace took 46.2 seconds. The model call accounted for 38.8 seconds. During the slowdown, a trace failed at the claim step in 77 milliseconds and never reached the model. A recovered whole-video save later spent 37.8 seconds on the model and 0.69 seconds saving its result. These are individual trace examples. The save rate needs its own rolling measurement and a count of distinct completed videos.

Separate spans for claim, input preparation, provider request, and commit let us tell a failed claim from a slow model. The next tuning decision is different in each case. The [scaling playbook](https://github.com/homeiac/home/blob/master/docs/methodology/distributed-ai-performance.md#separate-execution-retries-from-durable-ownership) records the checks we use before adding workers.
