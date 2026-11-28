# Photo stack merge and deployment verification

Integrate #214, #216, #218, #237–#242 and #294 using an isolated checkout. Keep dirty worktrees intact. Preserve current photo/RAW/deduplication behavior, native identities, album actions and stable Grafana panel IDs. CPU canary stays disabled; production remains four Mac Metal and three RTX lanes.

Prepare and test the complete tree before the final master merge. Merge the leaf album PRs into their parents, reconcile the updated photo branch with the tested integration tree, then merge #218 into #216, #216 into #214 and #214 into master. This prevents master Flux from deploying older intermediate stack versions.

Retain the existing photo Flux Kustomization name and inventory. Have master manage its GitRepository and Kustomization objects and move the source to master. The root must include only this controller wrapper, not directly include the photo app as a second owner. Do not deploy the obsolete Qwen experiment pull Job. Preserve all existing credentials by reference and ciphertext only.

Validate generated manifests, dashboard identity/contents, photo SQLite/native PostgreSQL/album tests, CPU default-off fencing and the shared workload regression suite. Capture private baseline and post-deployment receipts using the reusable verifier. Check Flux source/applied revisions, worker process and slot counts, queue progress without duplicate identities, ready photo services, and Grafana-served panels 294–300. Record external check failures separately from test failures. No capacity tuning is part of this merge.

GitHub has automatic merged-branch deletion enabled. Retain/recreate the existing stack references after each merge, because installed agents still read policy or code from some of those references. Do not change global repository deletion settings. Flux's authoritative photo source moves to master; compatibility references prevent an unrelated runtime restart or cold-boot failure during this promotion.
