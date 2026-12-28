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
                names=await q.locator('.node .name').all_text_contents()
                await q.locator('.node.imp .overhead').click()
                t=time.monotonic()
                change('Search launch','user')
                await q.locator('#panel .session-tag').get_by_text('Search launch',exact=True).wait_for(timeout=5500)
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
                change('Do not display','auto');write_codex('')
                await q.locator('.node .session-tag').first.wait_for(state='detached',timeout=5500)
                assert not await q.locator('.node .session-tag').count()
                assert await q.locator('.node .name').all_text_contents()==names
                assert not list(project.iterdir())
                print('Both cleared, identities stable')
                await b.close()
        finally:
            running.cancel()
            with contextlib.suppress(asyncio.CancelledError):await running
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:asyncio.run(run(Path(d)))
