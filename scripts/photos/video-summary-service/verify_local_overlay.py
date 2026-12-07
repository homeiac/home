"""Exercise a generated local overlay HTML in an isolated headless browser.

Uses an already installed Playwright/browser; creates no server and fetches no
remote media. Optional screenshots and the compact report are local only.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path


def verify(path: Path, screenshot: Path | None = None, channel: str | None = None,
           required_names: list[str] | None = None, expectations: dict | None = None) -> dict:
    """Check real decode/playback, seek synchronization, names, and controls."""
    from playwright.sync_api import sync_playwright

    errors, external = [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, channel=channel)
        try:
            page = browser.new_page(viewport={'width':1440, 'height':1050})
            page.add_init_script('''
                const clear = CanvasRenderingContext2D.prototype.clearRect;
                CanvasRenderingContext2D.prototype.clearRect = function(...args) {
                    this.canvas.drawnLabels = []; return clear.apply(this,args);
                };
                const text = CanvasRenderingContext2D.prototype.fillText;
                CanvasRenderingContext2D.prototype.fillText = function(label,...args) {
                    (this.canvas.drawnLabels ||= []).push(String(label));
                    return text.call(this,label,...args);
                };
            ''')
            page.set_default_timeout(10000)
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('request', lambda req: external.append(req.url) if req.url.startswith(('http:', 'https:')) else None)
            page.goto(path.resolve().as_uri())
            page.wait_for_function('document.querySelector("video").readyState >= 2')
            assert not page.locator('video').evaluate('(v) => Boolean(v.error)'), 'Video decode error'
            result = page.locator('video').evaluate('(v) => ({width:v.videoWidth,height:v.videoHeight,duration:v.duration})')
            try:
                page.wait_for_function('document.querySelector("canvas").dataset.sample !== ""')
            except Exception as exc:
                if screenshot:
                    page.screenshot(path=str(screenshot), full_page=True)
                raise AssertionError({'video':result,'status':page.locator('#status').inner_text(),'errors':errors}) from exc
            result['initial_named_faces'] = int(page.locator('canvas').get_attribute('data-faces'))
            # Pose pixels alone previously let a nameless/boxless artifact pass.
            # Check every saved face sample and actual canvas label draw calls.
            seen_names, face_count = set(), 0
            samples = page.evaluate('window.SHOWCASE.clips[0].frames.map(f=>({time:f.time,sample:f.sample,names:f.faces.map(face=>face.name)}))')
            for sample in samples:
                page.locator('video').evaluate('(v,t)=>{v.currentTime=t+.001;}', sample['time'])
                page.wait_for_function('(id)=>!document.querySelector("video").seeking && document.querySelector("canvas").dataset.sample===id', arg=sample['sample'])
                drawn = page.locator('canvas').evaluate('(c)=>({faces:Number(c.dataset.faces),labels:c.drawnLabels||[]})')
                assert drawn['faces'] == len(sample['names']), (sample['sample'],drawn)
                assert all(name in drawn['labels'] for name in sample['names']), (sample['sample'],drawn)
                seen_names.update(sample['names']); face_count += drawn['faces']
            assert set(required_names or []) <= seen_names, 'Required face names were not drawn'
            result['verified_face_boxes'] = face_count
            result['verified_face_names'] = sorted(seen_names)
            page.locator('video').evaluate('(v,t)=>{v.currentTime=t+.001;}', samples[0]['time'])
            page.wait_for_function('(id)=>!document.querySelector("video").seeking && document.querySelector("canvas").dataset.sample===id', arg=samples[0]['sample'])
            first_sample = page.locator('canvas').get_attribute('data-sample')
            page.get_by_role('button', name='Saved sample →', exact=True).click()
            page.wait_for_function('(first) => document.querySelector("canvas").dataset.sample && document.querySelector("canvas").dataset.sample !== first', arg=first_sample)
            next_sample = page.locator('canvas').get_attribute('data-sample')
            page.get_by_role('button', name='← Saved sample', exact=True).click()
            page.wait_for_function('(first) => document.querySelector("canvas").dataset.sample === first', arg=first_sample)
            page.locator('video').evaluate('(v) => {v.muted=true;return v.play();}')
            page.wait_for_function('document.querySelector("video").currentTime > 1')
            page.locator('video').evaluate('(v) => v.pause()')
            result['playback_advanced'] = True
            result['forward_and_backward_seek'] = next_sample != first_sample
            page.locator('video').evaluate('(v) => {v.currentTime=window.SHOWCASE.clips[0].frames[5].time+.001;}')
            try:
                page.wait_for_function('!document.querySelector("video").seeking && document.querySelector("canvas").dataset.sample === window.SHOWCASE.clips[0].frames[5].sample')
            except Exception as exc:
                raise AssertionError(page.evaluate('({time:document.querySelector("video").currentTime,status:document.querySelector("#status").textContent,expected:window.SHOWCASE.clips[0].frames[5].time,errors:document.querySelector("video").error})')) from exc
            result['overlay_status'] = page.locator('#status').inner_text()
            result['drawn_pixels'] = page.locator('canvas').evaluate('(c) => {const a=c.getContext("2d").getImageData(0,0,c.width,c.height).data;let n=0;for(let i=3;i<a.length;i+=4)if(a[i])n++;return n;}')
            assert result['drawn_pixels'] > 0, 'No saved geometry drawn'
            if screenshot:
                page.screenshot(path=str(screenshot), full_page=True)
            page.get_by_label('Tracking', exact=True).uncheck()
            assert page.locator('canvas').get_attribute('data-sample') == ''
            result['tracking_toggle'] = True
            page.get_by_label('Tracking', exact=True).check()
            page.get_by_text('Saved audio and provenance', exact=True).click()
            result['audio_status'] = page.locator('#audio-status').inner_text()
            result['transcript_matches_saved_summary'] = page.locator('#transcript').evaluate('(e) => window.SHOWCASE.clips[0].audio.segments.every(s=>e.textContent.includes(s.text))')
            # A forced gap exercises the same original with sparse saved evidence.
            page.evaluate('window.SHOWCASE.max_sample_age=0')
            page.locator('video').evaluate('(v) => {v.currentTime=1.11;}')
            page.wait_for_function('!document.querySelector("video").seeking && document.querySelector("canvas").dataset.sample === ""')
            assert page.locator('#status').inner_text() == 'No nearby saved observation'
            result['gap_hides_overlays'] = True
            page.set_viewport_size({'width':390, 'height':844})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Mobile horizontal overflow'
            result['mobile_layout'] = True
            # Verify every selected original, including MOV containers and
            # transcript-bearing clips, rather than qualifying only scene one.
            page.set_viewport_size({'width':1440, 'height':1050})
            page.evaluate('window.SHOWCASE.max_sample_age=0.5')
            result['clips'] = []
            for index in range(page.locator('#collection button').count()):
                page.locator('#collection button').nth(index).click()
                page.wait_for_function('document.querySelector("video").readyState>=2')
                decoded = page.locator('video').evaluate('(v)=>({width:v.videoWidth,height:v.videoHeight,error:!!v.error})')
                assert decoded['width'] > 0 and not decoded['error'], (index, decoded)
                page.wait_for_function('document.querySelector("canvas").dataset.sample!==""')
                page.locator('video').evaluate('(v)=>{v.muted=true;return v.play();}')
                page.wait_for_function('document.querySelector("video").currentTime>0.5')
                page.locator('video').evaluate('(v)=>v.pause()')
                saved = page.evaluate('(i)=>({audio:window.SHOWCASE.clips[i].audio.status,segments:(window.SHOWCASE.clips[i].audio.segments||[]).length,transcriptMatches:(window.SHOWCASE.clips[i].audio.segments||[]).every(s=>document.querySelector("#transcript").textContent.includes(s.text))})', index)
                assert saved['transcriptMatches']
                narrative = page.evaluate('(i)=>({matches:document.querySelector("#narrative").textContent===window.SHOWCASE.clips[i].narrative,namedActions:(window.SHOWCASE.clips[i].named_actions||[]).map(a=>a.value),text:document.querySelector("#narrative").textContent})',index)
                assert narrative['matches'], 'Displayed narrative differs from saved summary'
                assert all(value in narrative['text'] for value in narrative['namedActions']), 'Named actions are absent from displayed summary'
                assert all(re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',narrative['text']) for name in required_names or []), 'Required names are absent from visible story'
                assert not re.match(r'(?i)^(?:two|three|a) (?:people|person)\b',narrative['text']), 'Visible story still substitutes generic people for saved identities'
                asset=page.evaluate('(i)=>window.SHOWCASE.clips[i].asset',index)
                expected=(expectations or {}).get(asset,{})
                assert all(value in narrative['text'] for value in expected.get('required',[])), 'Expected named action missing from visible narrative'
                assert all(value not in narrative['text'] for value in expected.get('forbidden',[])), 'Rejected generic wording remains in visible narrative'
                saved['displayed_named_actions']=len(narrative['namedActions'])
                backfill=page.evaluate('(i)=>window.SHOWCASE.clips[i].face_backfill||{status:"unknown"}',index)
                status_text='Face backfill: '+backfill['status']
                if backfill['status']!='unknown':
                    status_text+=f" · {backfill['completed_frames']}/{backfill['retained_frames']} frames complete · {backfill['remaining_frames']} remaining"
                assert page.locator('#face-status').inner_text()==status_text, 'Face backfill status is not visibly preserved'
                saved['face_backfill']=backfill
                gaps=page.evaluate('(i)=>(window.SHOWCASE.clips[i].action_gaps||[]).map(p=>p.name)',index)
                gap_text='No individually linked action is saved for '+', '.join(gaps)+'.' if gaps else ''
                assert page.locator('#action-gaps').inner_text()==gap_text, 'Missing actor-action links are not visible'
                saved['people_without_individually_bound_actions']=gaps

                clip_names,clip_boxes=set(),0
                samples=page.evaluate('(i)=>window.SHOWCASE.clips[i].frames.map(f=>({time:f.time,sample:f.sample,names:f.faces.map(face=>face.name)}))',index)
                for sample in samples:
                    page.locator('video').evaluate('(v,t)=>{v.currentTime=t+.001;}',sample['time'])
                    page.wait_for_function('(id)=>!document.querySelector("video").seeking && document.querySelector("canvas").dataset.sample===id',arg=sample['sample'])
                    drawn=page.locator('canvas').evaluate('(c)=>({faces:Number(c.dataset.faces),labels:c.drawnLabels||[]})')
                    assert drawn['faces']==len(sample['names'])
                    assert all(name in drawn['labels'] for name in sample['names'])
                    clip_names.update(sample['names']);clip_boxes+=drawn['faces']
                assert set(required_names or [])<=clip_names, 'Required face names were not drawn in every clip'
                saved.update(verified_face_names=sorted(clip_names),verified_face_boxes=clip_boxes)
                result['clips'].append({'clip':index+1, **decoded, **saved})
                if screenshot and index:
                    page.screenshot(path=str(screenshot.with_name(f'{screenshot.stem}-{index+1}.png')), full_page=True)
            assert not errors, errors
            assert not external, 'Unexpected remote request'
            result.update(javascript_errors=errors, remote_requests=len(external))
            return result
        finally:
            browser.close()


def main() -> None:
    """Print compact validation, optionally saving a local screenshot."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('html', type=Path)
    parser.add_argument('--screenshot', type=Path)
    parser.add_argument('--channel', choices=['chrome', 'chromium'], help='Use an installed full browser for original-media codecs')
    parser.add_argument('--require-name', action='append', default=[], help='Fail unless this saved face label is actually drawn')
    parser.add_argument('--expectations',type=Path,help='Private JSON keyed by asset with required/forbidden visible narrative phrases')
    parser.add_argument('--refresh-player', action='store_true', help='Rebuild UI assets around this local saved snapshot before testing; no media fetch')
    args = parser.parse_args()
    if args.refresh_player:
        from video_summary_service.video_overlay import build_page
        snapshot = json.loads(args.html.read_text().split('window.SHOWCASE=', 1)[1].split(';</script>', 1)[0])
        receipt_path = args.html.with_name('receipt.json')
        receipt = json.loads(receipt_path.read_text())
        assert receipt['html_sha256'] == hashlib.sha256(args.html.read_bytes()).hexdigest(), 'Changed local artifact'
        page = build_page(snapshot)
        args.html.write_text(page)
        receipt['html_sha256'] = hashlib.sha256(page.encode()).hexdigest()
        receipt_path.write_text(json.dumps(receipt, indent=2))
    print(json.dumps(verify(args.html, args.screenshot, args.channel, args.require_name,
                           json.loads(args.expectations.read_text()) if args.expectations else None), indent=2))


if __name__ == '__main__':
    main()
