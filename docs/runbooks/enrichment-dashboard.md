# Operating enrichment from Grafana

Open the [Knowledge Index dashboard](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index). Start with the executive summary and open the workload row whose queue, progress or resource signal needs a decision.

| What to look at | What to do |
|---|---|
| Progress report age and queue age | Check the reporting path first if a reading is stale. Record the observation time before using it to decide on more workers. |
| Queued work, useful results per minute and cumulative results | Compare the same workload and unit before and during a change. Count durable new or reused outputs once. Keep photos, face occurrences, video partitions and video source seconds distinct. |
| Physical CPU and GPU by node; desired, busy and waiting workers | Choose a backlogged workload whose ready inputs can use the available device. When workers wait for transfer or decode, examine that stage and pre-stage suitable inputs. Utilization alone does not identify a bottleneck. |
| Last capacity event and peer progress | Memory pressure and swap are warnings. Check output progress, allocation failures, crashes and effects on protected workloads. Keep existing baseline counts and request duty running. Change the workload under test and record any step-down reason. |
| Unresolved or withheld evidence | Inspect the missing actor, target, timing or joint evidence. Send only unresolved questions to the next stage. Keep reviewed corrections and abstentions intact. |
| ETA | Check the unit and rate window before interpreting the estimate. Queue drain at the current rate, time to finish useful outputs and full-library coverage may differ. |

Use the served dashboard for an operating decision. The following reader lists its current panel IDs and can evaluate their actual Prometheus expressions at a common cutoff. It queries Grafana's own datasource through the installed sidecar and prints the served dashboard version, expanded expressions, labels and samples. Pass an explicit variable override for scoped questions. It requires the existing cluster read access.

```sh
python3 scripts/knowledge-index/read-workload-dashboard.py
python3 scripts/knowledge-index/read-workload-dashboard.py \
  --panel 249 --panel 252 --panel 253 --panel 273 \
  --variable photo_stage=library-group-actions
```

For each scaling decision, record the panel link, cutoff time, workload, unit, baseline, number of workers actually doing work, useful output count, limiting evidence and the change made. Read the same panels after the change. If a cause has no stage measurement, report it as unknown and instrument the missing stage. A historical worker stop remains a dated event until new measurements show the same condition is current.

### Photo fleet coverage

Read panels 9141–9143 and 9150 at the same cutoff to compare the accepted fleet union with the current inventory, the base profile’s ready count and contributor overlap. Each eligible source/version contributes once. Panel 9149 breaks verified remote outputs down by backend, runtime profile and compatibility. Adding its lines can double-count photos. Panel 9148 preserves both base history and the fleet series beginning when the producer could verify the full union. The base throughput and nonzero drain estimate in 9147 and 9145 apply to the base queue. Verified fleet completion with an empty base backlog reports zero remaining time. Panel 9105 shows the household video producer’s provisional whole-library serial scenario when its estimate and exporter evidence are available.

Panel 9109 shows household video process occupancy from the last checked batch receipt. The producer checks live worker samples within 30 seconds or confirms the batch was fully reaped. Missing process evidence or an expired exporter observation displays **Unavailable**. The Cricket section retains the separate cached-partition trial.


### Reading the expanded workload rows

The six cards and two backend charts use the original Photo processing row as their layout template. Executive panels 9120 and 9121 show recent output per minute and cumulative output across workloads. Each trace identifies its workload, executor and unit. Both charts use one numeric axis. The legend and tooltip identify the unit for each independent trace, including photos, videos, linked mentions and batches. Panel 9130 lists the workload services, execution scopes and available observations, including workloads with no measured output. Panels 9107 and 9108 follow with completion and physical CPU/GPU history.

After the photo geometry fleet covers the entire current inventory and its base queue drains, panels 9120 and 9147 continue to show the base producer’s measured five-minute cold-save rate. Recent saves roll out of that window before it reaches zero. Missing scope, backlog or rate evidence leaves a gap when the worker heartbeat expires. Current worker counts still require a fresh process observation.

In panel 9130, **Combined library captions** reports the live count of exact media versions missing both captions under **Remainder unit**. **Remaining** counts versions eligible for dispatch. A fresh empty coverage gap proves zero eligible. A nonempty gap needs a native eligibility check. The dated check in **Output scope** applies only to the cohort reviewed at that time, even if a later cohort has the same size.

The November 30, 2026 review matched the 19:45–19:47 UTC catalog cohort to native availability at 19:47 UTC. Of 667 exact gaps, 112 had an existing caption under the library’s album-copy rule, 549 were trashed, one was health-excluded and five videos had recorded source errors with no matching current Immich row. The review found zero dispatchable versions. Catalog and native observations had separate cutoffs. The library’s copy rule uses name, size and annual-folder mapping.

The downstream action row (9284) counts distinct committed local projection batches. Panels 9291 and 9292 keep this all-worker measurement separate from library-wide action coverage. Panel 9293 shows how many sources and evidence rows the checkpoint retained. Library queue size, failures and ETA require their own execution ledger.
