# Teaching Agents to Work Together—and Remember What They Learn

I asked an AI agent to help find cricket highlights.

The request sounded straightforward: find my son batting and bowling, identify useful moments, and make them easy to review. But the conversation soon exposed a harder problem than video analysis.

How do you get an agent to investigate the right problem, preserve what previous work has taught you, and improve its working methods as implementation reveals mistakes—without becoming its full-time memory and project manager?

We started building a working model with a manager, an implementation agent, mentors, and an architecture owner. The roles can overlap, but their responsibilities need to be explicit.

The implementation agent owns delivery. The mentor carries experience from earlier work. The architecture owner protects shared contracts. The manager checks whether the evidence justifies moving to the next stage.

That structure is useful because each role preserves a different kind of context.

The previous cricket chat knew the history: existing code, failed approaches, identity assumptions, correction behavior, and unfinished integration. A separate Knowledge Index chat understood shared data, native identities, publication and downstream consumers. A fresh implementation chat could investigate the problem without inheriting every previous assumption.

The fresh chat needed access to that knowledge. It also needed room to disagree with it.

That became our first important distinction: **mentoring should preserve experience while leaving discovery independent.**

If the mentor immediately tells the new agent which pipeline to build, we learn little about whether the playbook produces good reasoning. Instead, we asked an outcome researcher to decompose the problem and a separate challenger to develop an alternative framing before reading the researcher's proposal.

Only then did we reconcile their findings.

For cricket, that matters. Finding a bowling action, associating a person across frames, locating a delivery, recognizing a face, and determining whether a wicket counts against a bowler are different problems. Pose estimation may help with movement. Tracking may help with continuity. Neither, by itself, establishes identity or the result of a delivery.

The question is which evidence each outcome needs, and which established tools can provide it.

There is also a practical benefit: I should not have to explain the same constraints to every new chat.

I think of this as caching project context. The mentor retains history; the architecture documents retain contracts; the skill retains the repeatable workflow; the implementation record retains evidence and decisions.

This is different from a model provider's prompt caching. Reusing project knowledge does not automatically guarantee a billing or latency benefit. Its immediate value is that a new agent can recover the relevant decisions without making the user reconstruct them.

A useful handoff therefore needs more than a summary. It needs references to the actual artifacts, their revisions, what has been verified, what remains uncertain, and who owns the next decision.

“The tests passed” is weak context.

“These tests verified cache compatibility; semantic accuracy and production publication remain unverified” is much more useful.

We encountered exactly that distinction. A replay over saved cricket artifacts showed that context changes could reuse existing preparation without decoding video or calling a model again. That was valuable. It did not establish that the system found the right highlights.

The manager's job was to preserve the achievement while correcting its scope.

This is where checkpoints helped. Discovery needed an outcome register and an evidence inventory. The plan needed bounded work, dependencies, reviewers and decision rules. Architecture needed ownership and data boundaries. Detailed design needed executable invariants, observability and recovery behavior.

Approval meant permission to advance within a stated scope. Approving a discovery document did not mean a model had been selected. Approving a plan did not authorize changing production services.

These distinctions can sound bureaucratic until several capable agents are working concurrently. Then they prevent a reviewer's “looks reasonable” from becoming someone else's deployment permission.

The manager also needed correction.

At one point, I asked it to observe the implementation chat without steering it too early. That was interpreted too broadly, and useful communication stopped. I had to clarify that independent discovery should come first, followed by substantive review.

We turned that correction into a generic rule: preserve independent framing, then actively review the submitted work. Avoiding premature hints should not mean withholding management.

That is how reusable skills emerge.

A skill should capture a method that helps the next agent discover requirements. Copying every cricket example into a checklist would produce an increasingly long document that still fails on the next domain.

Consider the progression of questions we wanted to ask:

“Show me all bowling videos.”

“Show me the start and end of each bowling action.”

“Show me deliveries where my son bowled and took a wicket.”

“Show me where he went fishing outside off stump—and got out.”

“Show me highlights with lots of cheering.”

Each question adds attributes, relationships, timing and uncertainty. A wicket elsewhere in the video cannot satisfy the same-delivery query. Loud audio does not necessarily mean cheering. Reaching for the ball is observable; deciding that the batter should have left it requires a contextual judgment.

The generic lesson is to work backward from useful questions. Identify the claims and relationships required to answer them, the evidence that must be retained, the counterexamples that would expose a false answer, and the operating behavior the user expects.

That led directly to storage architecture.

If we want to query previously analyzed actions without running models again, the system must retain sufficient evidence and queryable results. Selected frames, pose observations, tracks, audio intervals, interpretations and corrections need explicit lineage and lifecycle rules. Application-specific stories should be able to reuse that evidence.

The expensive work should not be repeated merely because a different application asks a new question about an already represented fact.

The hardest part, however, is keeping the skill accurate as implementation proceeds.

One cache migration taught us that “zero video decoding” was an insufficient acceptance criterion. The preparation cache could be reused while a downstream worker still missed its model-answer cache. The reusable lesson was to verify cache reachability through the consumer path, not merely at the component being changed.

Another issue showed that changing an application's identity rule could affect the interpretation of historical model context. That became a requirement to preserve original inference subjects and anchor relationships independently of later application rules.

These are valuable updates because they come from concrete failure modes.

But every implementation finding requires judgment. Is it a local bug, a shared architectural contract, an operational constraint, or a reusable workflow improvement? Adding everything to the skill makes it unwieldy. Adding nothing ensures the next agent repeats the mistake.

Even hardware inventory demonstrated the problem. Documentation placed a Coral TPU on one machine. Read-only inspection and my physical verification placed it on another. Neither attachment nor enumeration established that it was available for a new workload.

Context needs provenance and freshness. Otherwise, preserved knowledge becomes preserved error.

Our most useful safeguard is a fresh-agent audit: give another agent the original request, the current playbook, the submitted artifacts and the evidence references, without supplying the expected verdict.

Can it reconstruct the task? Can it distinguish completed work from proposed work? Can it identify what the next approval actually permits?

If it needs private explanations from the manager, the handoff is incomplete.

This model has costs. More agents mean coordination work. Reviews can repeat each other. Documents can grow faster than implementation. Roles alone do not make reviews independent, and a manager can create delays as easily as it can prevent mistakes.

The test is whether the process reduces repeated explanation, catches consequential errors, and leaves the next implementation better equipped.

That is what I want from the manager–mentor–mentee model: an implementation agent with enough freedom to investigate, mentors that make experience available, and a manager that turns verified lessons into reusable practice.

The strongest evidence of learning will be the next agent anticipating a requirement I previously had to explain—then showing how it derived that requirement from the outcome.
