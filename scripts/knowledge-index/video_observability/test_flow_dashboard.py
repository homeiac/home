"""Deterministic native Canvas topology and binding checks; no simulated progress."""

import base64
import xml.etree.ElementTree as ET
import json
import runpy
from pathlib import Path

from .flow_dashboard import build, NODES


def test_native_canvas_topology_matches_required_flow():
    dashboard = build(); panel = dashboard['panels'][0]
    assert dashboard == build()
    assert panel['type'] == 'canvas'
    opts = panel['options']
    assert all(opts[k] is False for k in ('inlineEditing','panZoom','infinitePan','showAdvancedTypes'))
    elements = {e['name']:e for e in opts['root']['elements']}
    background=opts['root']['background']
    assert background['size']=='fill'
    # Grafana12 getPublicOrAbsoluteUrl uses :/ to avoid public/ prefixing.
    assert background['image']['fixed'].index(':/') > 0
    assert background['image']['fixed'].endswith('#:/static-routes')
    svg=ET.fromstring(base64.b64decode(background['image']['fixed'].split(',',1)[1].split('#',1)[0]))
    assert svg.attrib['preserveAspectRatio']=='none'
    lines=svg.findall('{http://www.w3.org/2000/svg}line')
    edges={(line.attrib['data-source'],line.attrib['data-target']) for line in lines}
    for line in lines:
        source=elements[line.attrib['data-source']]['placement']
        target=elements[line.attrib['data-target']]['placement']
        assert float(line.attrib['x1'])==__import__('pytest').approx((100-source['right'])*14.4)
        assert float(line.attrib['x2'])==__import__('pytest').approx(target['left']*14.4)
        assert line.attrib['marker-end']=='url(#arrow)'
    assert not any(e.get('connections') for e in elements.values())
    required = {('library','preparation'),('preparation','ready-buffer'),('ready-buffer','compute-0'),
                ('library','remote-preparation'),('remote-preparation','remote-cache'),('publication','saved')}
    required |= {('remote-cache','compute-1'),('preparation','cache-upload')}
    required |= {('cache-upload',f'compute-{i}') for i in range(2,len(NODES))}
    required |= {('compute-0','publication'),('remote-adoption','saved')}
    required |= {(f'compute-{i}','remote-adoption') for i in range(1,len(NODES))}
    assert edges == required
    # Direct user requirement: split is visible INSIDE the main Prepare/copy stage.
    group=elements['prepare-backend-group']['placement']
    def inside(inner,outer):
        return all(inner[k]>=outer[k] for k in ('left','right','top','bottom'))
    for name in ('preparation','remote-preparation'):
        assert inside(elements[name]['placement'],group)
    assert elements['prepare-backend-heading']['config']['text']['fixed']=='Prepare & copy'
    assert elements['prepare-backend-subheading']['config']['text']['fixed']=='by backend'
    for above,below in [('prepare-backend-heading','prepare-backend-subheading'),
                        ('prepare-backend-subheading','prepare-original-source'),
                        ('prepare-original-source','preparation')]:
        assert 100-elements[above]['placement']['bottom'] <= elements[below]['placement']['top']
    assert elements['preparation-title']['config']['text']['fixed']=='Mac → Mac cache'
    assert elements['remote-preparation-title']['config']['text']['fixed']=='Still-fawn host'
    assert elements['remote-preparation-title']['config']['size']==14
    assert elements['still-preparation-destination']['config']['text']['fixed']=='→ local cache'
    assert not inside(elements['shared-input-rate']['placement'],group)
    assert inside(elements['Measured source bytes']['placement'],elements['shared-input-rate']['placement'])
    assert 'Pumped-piglet' in elements['prepare-original-source']['config']['text']['fixed']
    assert 'VM108' in elements['upload-destinations']['config']['text']['fixed']
    assert elements['library']['placement']['left'] < elements['preparation']['placement']['left'] < elements['ready-buffer']['placement']['left'] < elements['compute-0']['placement']['left'] < elements['publication']['placement']['left'] < elements['saved']['placement']['left']
    for e in elements.values():
        assert e['constraint'] == {'horizontal':'scale','vertical':'scale'}
        p=e['placement']; assert set(p)=={'left','right','top','bottom'}
        assert all(0 <= v <= 100 for v in p.values())
        assert p['left']+p['right'] < 100 and p['top']+p['bottom'] < 100
        for c in e.get('connections',[]):
            assert c['direction']=='forward' and c['size']=={'fixed':2}
            assert set(c['color'])=={'fixed'}  # Edges do not animate/rate-scale.
    assert 'Still-fawn · host' in json.dumps(panel,ensure_ascii=False) and 'Still-fawn · VM108' in json.dumps(panel,ensure_ascii=False)
    assert 'testdata' not in json.dumps(panel) and 'blink' not in json.dumps(panel)


def test_every_field_has_one_scalar_alias_and_display_only_unknown():
    panel=build()['panels'][0]
    targets={t['legendFormat']:t for t in panel['targets']}
    assert len(targets)==len(panel['targets'])
    assert len({t['refId'] for t in targets.values()})==len(targets)
    fields=[e['config']['text']['field'] for e in panel['options']['root']['elements'] if e['type']=='metric-value']
    assert set(fields)==set(targets) and len(fields)==len(set(fields))
    for t in targets.values():
        assert t['instant'] and not t['range'] and t['format']=='time_series'
        assert t['expr'].endswith('or on() vector(-1)')
        assert t['expr'].count('vector(-1)')==1
        assert 'vector(0)' not in t['expr']
        assert 'configured_workers' not in t['expr']
    assert panel['fieldConfig']['defaults']['mappings'][0]['options']['-1']['text']=='Missing'


def test_counts_rates_and_phase_do_not_infer_activity_or_starvation():
    targets={t['legendFormat']:t['expr'] for t in build()['panels'][0]['targets']}
    ready=targets['Runnable chunks']
    assert 'kind="runnable_chunks"' in ready and 'source_checkpoint_ready_candidates' not in ready
    assert ' - 30)' in ready and 'time() - 55' in ready and 'time() - 40' in ready and 'reason="fresh"' in ready
    for node in NODES:
        kind='active_processes' if node=='mac-cpu' else 'observed_services'
        assert any(f'node="{node}"' in expr and kind in expr for expr in targets.values())
    for name,expr in targets.items():
        if name.endswith(' processes') or name in ('Preparation processes','Publication processes'):
            assert 'completed_by_backend' not in expr and 'configured' not in expr
        if name.endswith('useful rate') or name=='All useful rate':
            assert 'saved_outputs_per_second' in expr and 'accepted_window' in expr
            assert 'deriv(' not in expr and 'window_seconds="900"' in expr
    assert 'source_policy' not in targets['Measured source bytes']
    assert 'source_budget' not in targets['Measured source bytes']
    assert 'unit="bytes"' in targets['Measured source bytes']
    assert not any('starv' in expr for expr in targets.values())
    assert 'backend="unknown"' in targets['Unattributed useful rate']
    assert 'backend=' not in targets['All useful rate']  # One sum of components.


def test_size_and_links_are_native_and_discoverable():
    dashboard=build(); assert len(json.dumps(dashboard,indent=2).encode()) < 1024*1024
    assert dashboard['links'][0]['url'].endswith('panel-302')
    assert dashboard['links'][1]['url'].endswith('panel-9130')
    assert dashboard['templating']['list'][0]['label']=='Reporter target'
    assert 'local journal only' in json.dumps(dashboard)
    assert '/explore' not in json.dumps(dashboard)  # No unverified Tempo link.


def test_gitops_resource_generator_and_main_discovery_links():
    import yaml
    root=Path(__file__).resolve().parents[3]
    generated=build()
    manifest=yaml.safe_load((root/'gitops/clusters/homelab/apps/photo-enrichment/household-video-flow-dashboard.yaml').read_text())
    assert json.loads(manifest['data']['household-video-flow.json'])==generated
    assert sum(len(k.encode())+len(v.encode()) for k,v in manifest['data'].items())<900000
    assert manifest['metadata']['labels']['grafana_dashboard']=='1'
    kube=yaml.safe_load((root/'gitops/clusters/homelab/apps/photo-enrichment/kustomization.yaml').read_text())
    assert 'household-video-flow-dashboard.yaml' in kube['resources']
    main=json.loads(yaml.safe_load((root/'gitops/clusters/homelab/apps/photo-enrichment/knowledge-index-dashboard.yaml').read_text())['data']['knowledge-index.json'])
    assert any(x['url']=='/d/household-video-flow' for x in main['links'])
    panel={p['id']:p for p in main['panels']}
    assert any(x['url']=='/d/household-video-flow' for x in panel[302]['links'])
    assert panel[9130]['targets'][0]['expr'].count('"pipeline_url","/d/household-video-flow"')==1


def test_actual_render_regressions():
    dashboard=build()
    assert dashboard['refresh'] in dashboard['timepicker']['refresh_intervals']
    panel=dashboard['panels'][0]
    assert panel['gridPos']['h']==14
    overrides={x['matcher']['options']:{p['id']:p['value'] for p in x['properties']} for x in panel['fieldConfig']['overrides']}
    assert all(overrides[k]['unit']=='locale' for k in ('Registered videos','Accepted evidence'))
    names={e['name'] for e in panel['options']['root']['elements']}
    assert {'prep-phase-label','prep-alive-label','shared-rate-basis','publication-phase-label','publication-alive-label','publication-pending-label'} <= names


def test_preparation_routes_are_separate_from_compute_only_roles():
    dashboard=build();detail=dashboard['panels'][1]
    assert detail['id']==2 and detail['gridPos']['y']==14
    fields={t['legendFormat']:t['expr'] for t in detail['targets']}
    assert 'Staged bytes mac-cpu' in fields and 'Staged bytes still-fawn-host/cpu' in fields
    assert 'Verified bytes mac-cpu' in fields and 'post_access_pending_sources' in fields['Verified bytes mac-cpu']
    assert not any('chief-horse' in k for k in fields)
    assert 'preparation_control' in fields['Route phase still-fawn-host/cpu']
    assert 'source_budget' not in str(fields) and 'settlement_rate' not in str(fields)
    assert 'Pumped-piglet originals' in json.dumps(detail)


def test_real_grafana_formats_byte_fields_as_iec_units():
    import os,subprocess
    import pytest
    modules=os.environ.get('GRAFANA_TEST_NODE_MODULES')
    if not modules:pytest.skip('Pinned Grafana12 frontend engine required')
    fields=[]
    for panel in build()['panels']:
        for override in panel['fieldConfig']['overrides']:
            name=override['matcher']['options']
            if name.startswith(('Staged bytes ','Target bytes ','Verified bytes ')) or name=='Still host staged bytes' or name.endswith(('lane retained bytes','lane planned size')):
                fields.append(next(p['value'] for p in override['properties'] if p['id']=='unit'))
    verify="""
const assert=require('node:assert/strict'),fs=require('node:fs');
global.window={location:{origin:'http://localhost'},addEventListener(){}};
const g=require('@grafana/data');assert.equal(require('@grafana/data/package.json').version,'12.0.1');
const units=JSON.parse(fs.readFileSync(0,'utf8'));assert.ok(units.length>=5);
for(const unit of units){const formatted=g.getValueFormat(unit)(1048576,1);assert.ok((formatted.suffix||'').includes('MiB'),JSON.stringify({unit,formatted}));}
"""
    subprocess.run(['node','-e',verify],input=json.dumps(fields),text=True,check=True,env={**os.environ,'NODE_PATH':modules},timeout=30)


def test_source_rate_unit_and_remote_service_scope_are_explicit():
    dashboard=build();targets={t['legendFormat']:t['expr'] for t in dashboard['panels'][0]['targets']}
    assert 'unit="sources"' in targets['Ready arrivals']
    assert 'component="prepared_source_arrivals"' in targets['Ready arrivals']
    assert 'component="ready"' not in targets['Ready arrivals']
    assert 'unit="chunks"' not in targets['Ready arrivals']
    assert 'component="remote_service"' in targets['Chief-horse processes']
    assert 'kind="observed_services"' in targets['Chief-horse processes']
    assert 'component="remote_adoption"' in targets['Remote adoption children']
    assert 'Bytes complete' in json.dumps(dashboard)


def test_field_specific_mapping_precedes_generic_fault_and_footer_fits():
    panel=build()['panels'][0]
    overrides={o['matcher']['options']:o['properties'] for o in panel['fieldConfig']['overrides']}
    maps=next(p['value'] for p in overrides['Still-fawn · VM108 processes'] if p['id']=='mappings')
    assert maps[0]['options']['-1']['text']=='Missing'
    assert maps[0]['options']['-1']['color']=='#e02f44'
    phase_maps=next(p['value'] for p in overrides['Preparation phase'] if p['id']=='mappings')
    assert '0' in phase_maps[0]['options'] and '-1' not in phase_maps[0]['options']
    assert '-1' in phase_maps[-1]['options']
    footer=next(e for e in panel['options']['root']['elements'] if e['name']=='readiness-label')
    assert 100-footer['placement']['left']-footer['placement']['right']>=1000/14.4
