"""New action/face completion section for the existing household-video dashboard."""


def panels(panel):
    fresh = '(max(household_mmaction_observed_timestamp_seconds) > time()-120 and max(household_mmaction_observed_timestamp_seconds) <= time()+5)'
    def q(expression): return '('+expression+') and on() '+fresh
    def coverage(component): return q('max(household_mmaction_coverage{component="'+component+'"})')
    total = q('max(household_mmaction_total)')
    done = coverage('pipeline_evidence_complete')
    attention = q('sum(household_mmaction_sources{state=~"blocked_.*|failed"})')
    output = [{'id': 100, 'type': 'text', 'title': 'NEW · actor actions and native faces',
        'gridPos': {'x': 0, 'y': 0, 'w': 24, 'h': 3}, 'options': {'mode': 'markdown', 'content':
        '**Done** requires current PostgreSQL/OpenLABEL receipts, complete retained-frame face indexing with actual Immich IDs, '
        'and retained samples covering the video extent without gaps over 750 ms. This is sampled evidence, not every frame. '
        'Model scores are **unreviewed candidates**, not verified actions, cricket roles or people. '
        'All videos remain in Total, including withheld metadata and missing custody. Historical extraction is shown separately below.'}}]
    cards = [('All videos', total, 'short'), ('Done · sampled evidence', done, 'short'),
        ('Remaining', '('+total+') - ('+done+')', 'short'), ('Blocked / failed', attention, 'short'),
        ('Action receipts', coverage('action_evidence_persisted'), 'short'),
        ('Observation age', 'time()-max(household_mmaction_observed_timestamp_seconds)', 's')]
    for i, (title, expr, unit) in enumerate(cards):
        output.append(panel(101+i, title, [(expr, title)], i*4, 3, 4, 4, 'stat', unit))
    output.append(panel(107, 'New pipeline · persisted components', [(coverage(c), title) for c, title in
        [('action_evidence_persisted', 'Action receipts'), ('native_faces_complete', 'Native face coverage complete'),
         ('sample_extent_complete', 'Sample extent complete'), ('pipeline_evidence_complete', 'Done')]], 0, 7,
        description='Unique current source receipts; explicit active result pointer prevents revision/retry duplication.'))
    output.append(panel(108, 'New pipeline · queue and blocked states',
        [(q('max by(state)(household_mmaction_sources)'), 'Actions · {{state}}'),
         (q('max by(state)(household_mmaction_face_sources)'), 'Faces · {{state}}')], 12, 7))
    worker = panel(109, 'Live work · backend, worker, stage and source',
        [('(household_mmaction_worker_active > 0) and on(worker,backend,stage,asset) '
          '(household_mmaction_worker_observed_timestamp_seconds > time()-120)', '')], 0, 15, 24, 7, 'table',
        description='Worker-generated progress or actual native face registry updates. Stale activity is excluded; an empty table is not proof the service is healthy. Observation age and export errors remain visible.')
    worker['targets'][0].update(instant=True, range=False, format='table')
    worker['options'] = {'showHeader': True, 'cellHeight': 'sm'}
    worker['transformations'] = [{'id': 'organize', 'options': {'excludeByName': {'Time': True, 'Value': True},
        'indexByName': {'backend': 0, 'worker': 1, 'stage': 2, 'asset': 3}}}]
    output.append(worker)
    output.append(panel(110, 'Action receipt throughput · trailing hour',
        [(coverage('published_last_hour'), 'Published source receipts / trailing hour')], 0, 22,
        description='First persisted publication of each current action execution in the trailing hour. Later face indexing does not count as another action execution.'))
    output.append(panel(111, 'Stage cost · mean of retained execution evidence',
        [(q('max by(stage)(household_mmaction_stage_mean_seconds)'), '{{stage}}')], 12, 22, unit='s',
        description='Queue wait and pose/track are per source; NTU/UCF are per actor window. Different denominators are intentional; these are historical means over current receipts.'))
    output.append(panel(112, 'Oldest pending source wait', [(q('max(household_mmaction_oldest_pending_seconds)'), 'Pending wait')], 0, 30, 6, 4, 'stat', 's'))
    output.append(panel(113, 'Actual Immich faces indexed', [(coverage('native_faces'), 'Native face IDs')], 6, 30, 6, 4, 'stat'))
    output.append(panel(114, 'Native face frames indexed', [(coverage('native_face_frames'), 'Frames including zero faces')], 12, 30, 6, 4, 'stat'))
    output.append(panel(115, 'Telemetry export errors', [('max(household_mmaction_export_errors)', 'Errors')], 18, 30, 6, 4, 'stat'))
    return output
