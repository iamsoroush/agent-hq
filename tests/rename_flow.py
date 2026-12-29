"""End-to-end event and screen checks with isolated on-disk Claude and Codex fixtures."""
import asyncio,tempfile,json,time,uuid,socket,contextlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from host import SessionProcess
from playwright.async_api import async_playwright
from server import Service
async def run(tmp):
    project=tmp/'project';project.mkdir()
    c=tmp/'claude';d=tmp/'codex'
    d.mkdir()
    (c/'sessions').mkdir(parents=True)
    cf=c/'sessions/53.json'
    cd=d/'session_index.jsonl'
    claude,codex=str(uuid.uuid4()),str(uuid.uuid4())
    roster=c/'teams'/'session-example'/'config.json'
    roster.parent.mkdir(parents=True)
    def set_peer(on):
        people=[dict(name='team-lead')]
        if on:people.append(dict(name='peer',isActive=False,cwd=str(project)))
        tmp_config=roster.with_suffix('.new')
        tmp_config.write_text(json.dumps(dict(leadSessionId=claude,name='Test',members=people)))
        tmp_config.replace(roster)
    set_peer(False)
    def change(title,source):
        new=cf.with_suffix('.new')
        new.write_text(json.dumps(dict(sessionId=claude,name=title,nameSince=time.time()*1000,nameSource=source,cwd=str(project),procStart='1902')))
        new.replace(cf)
    def write_codex(title):
        with cd.open('a') as f:f.write(json.dumps(dict(id=codex,thread_name=title))+'\n')
    change('Search Lead','user');write_codex('Generated initial title')
    (d/'sessions').mkdir()
    transcript=d/'sessions'/('rollout-'+codex+'.jsonl')
    transcript.write_text(json.dumps({'type':'session_meta','payload':dict(id=codex,cwd=str(project),source='cli')})+'\n')
    def append_codex(kind,**fields):
        with transcript.open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(dict(type='response_item',payload=dict(type=kind,**fields)))+'\n')
    entities=[SessionProcess('53','claude',str(project),start_ticks='1902'),SessionProcess('54','codex',str(project),(transcript,))]
    with patch('observe.processes',return_value=entities),patch('observe.CLAUDE',[c]),patch('observe.CDX',d),patch('server.CDX',d),patch('server.ROOT',tmp):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        cfg=SimpleNamespace(projects=[str(project)],harness='none',model='default',effort='medium',tailscale=False,auto=False,port=port)
        app=Service(cfg)
        # Suppress the ephemeral browser sign-in link in test logs.
        async def start():
            with patch('server.print',lambda *args,**kwargs:None):
                await app.run()
        running=asyncio.create_task(start())
        try:
            async with async_playwright() as play:
                b=await play.chromium.launch(args=['--no-sandbox'])
                q=await b.new_page(viewport={'width':1280,'height':720})
                q.set_default_timeout(6000)
                await q.goto(app.local_url())
                await q.wait_for_selector('.node.imp .session-tag')
                assert await q.locator('.node.imp .session-tag').inner_text()=='Search Lead'
                assert not await q.locator('.node.drone .session-tag').count()
                assert await q.locator('.node.imp .label > :first-child').inner_text()=='Search Lead'
                assert (await q.locator('.node.imp').get_attribute('aria-label')).startswith('Search Lead,')
                assert await q.evaluate("parseFloat(getComputedStyle($('.node.imp .session-tag bdi')).fontSize)>parseFloat(getComputedStyle($('.node.imp .name')).fontSize)")
                assert await q.locator('#dispatch-items .session-tag').inner_text()=='Search Lead'
                names=await q.locator('.node .name').all_text_contents()
                assert not await q.locator('.base-camp.team,.tabard').count()
                for _ in range(2):
                    set_peer(True)
                    await q.wait_for_selector('.base-camp.team')
                    assert await q.locator('.tabard').count()==2
                    await q.locator('.base-camp.team button').click()
                    set_peer(False)
                    await q.wait_for_selector('.base-camp.team',state='detached')
                    assert not await q.locator('.node.leader,.tabard,.dispatch-team').count()
                    assert await q.locator('.node.imp').get_attribute('data-kind')=='solo'
                    assert await q.locator('.node .name').all_text_contents()==names
                print('Solo to team and back twice without refreshing or renaming')
                await q.locator('.node.imp .overhead').click()
                t=time.monotonic()
                change('Search launch','user')
                await q.locator('#panel .session-tag').get_by_text('Search launch',exact=True).wait_for(timeout=5500)
                assert await q.locator('#panel h2 .session-tag').inner_text()=='Search launch'
                print('Claude rename ready after',round((time.monotonic()-t)*1000),'ms')
                await q.click('#dismiss')
                await q.click('#find-live');await q.fill('#q','search launch')
                assert await q.locator('#dispatch-items>button').count()==1
                await q.fill('#q','')
                t=time.monotonic()
                write_codex('Review #19')
                await q.locator('.node.drone .session-tag').get_by_text('Review #19').wait_for(timeout=5500)
                print('Codex rename ready after',round((time.monotonic()-t)*1000),'ms')
                assert await q.locator('.node .name').all_text_contents()==names
                prompt='Use a separate index for each region?'
                append_codex('function_call',name='request_user_input_async',call_id='q1',
                             arguments=json.dumps(dict(questions=[dict(title=prompt)])))
                append_codex('function_call_output',call_id='q1',output='{"accepted":true}')
                append_codex('function_call',name='exec_command',call_id='cmd',
                             arguments=json.dumps(dict(cmd='git status')))
                await q.wait_for_selector('.node.drone[data-state=working] .open-question')
                assert await q.locator('[data-filter=waiting] b').inner_text()=='1'
                assert await q.locator('[data-filter=working] b').inner_text()=='1'
                assert prompt in await q.locator('#dispatch-items button:first-child').inner_text()
                for group in ('working','waiting'):
                    await q.click('[data-filter='+group+']')
                    assert await q.locator('.node.drone:not(.faded)').count()==1
                await q.click('[data-filter=all]')
                await q.locator('.node.drone .overhead').hover()
                await q.locator('#peek .pending-questions').get_by_text(prompt).wait_for()
                await q.locator('.node.drone .overhead').click()
                await q.locator('#panel .pending-questions').get_by_text(prompt).wait_for()
                item=json.dumps(['request_user_input_async','q1',0])
                reply=json.dumps([dict(questionItemId=item,question=prompt,answer='test reply')])
                append_codex('message',role='user',content=[dict(type='input_text',
                    text='<send_user_message_question_reply>'+reply+'</send_user_message_question_reply>')])
                await q.wait_for_selector('#panel .pending-questions,.open-question',state='detached')
                assert await q.locator('.node.drone[data-state=working]').count()==1
                assert await q.locator('[data-filter=waiting] b').inner_text()=='0'
                await q.click('#dismiss')
                print('Async prompt appears alongside work, then clears on the matched answer')
                change('Do not display','auto');write_codex('')
                await q.locator('.node .session-tag').first.wait_for(state='detached',timeout=5500)
                assert not await q.locator('.node .session-tag,.node.named').count()
                assert await q.locator('.node .label > .identity:first-child').count()==2
                assert await q.locator('.node .name').all_text_contents()==names
                assert not list(project.iterdir())
                print('Both cleared, identities stable')
                await b.close()
        finally:
            running.cancel()
            with contextlib.suppress(asyncio.CancelledError):await running
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:asyncio.run(run(Path(d)))
