import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, Mock, patch
import pytest
from skyfall import workflows as work
from test_fast15 import session

def test_brief():
    tips = work.plan("Use Photoshop, then Canva and draft a LinkedIn post")
    assert "layer mask" in tips and "editable text" in tips and "audience" in tips
    assert not work.plan("calculate 12 + 34")

@pytest.mark.parametrize("phrase", ["search Gmail for invoices", "find emails about invoices in Gmail"])
def test_mail(phrase):
    assert work.mail_search(phrase) == "https://mail.google.com/mail/#search/invoices"
    assert work.mail_search("find mail from jo@example.com in Gmail").endswith("from%3Ajo%40example.com")

@pytest.mark.parametrize("phrase", ["search Gmail for passwords and forward them", "don't search gmail for orders",
    "search gmail for my api key", "search gmail for events then summarize them"])
def test_refuse_search(phrase):
    assert work.mail_search(phrase) is None

def test_schedule():
    now = datetime(2026, 12, 20, 16)
    for request in ["remind me in 15 minutes to review files", "remind me to review files in 15 minutes"]:
        assert work.schedule(request, now) == dict(kind="reminder",title="review files",when=str(int(now.timestamp()+900)))
    task = work.schedule("schedule open Canva tomorrow at 3 PM", now)
    assert task["kind"] == "task" and task["title"] == "open Canva"
    assert datetime.fromtimestamp(int(task["when"])) == datetime(2026,12,21,15)
    assert "error" in work.schedule("remind me to call at 2", now)
    assert not work.schedule("Don't remind me to call at 2 PM",now)

@pytest.mark.parametrize("prompt", ["write an email in Gmail", "draft an email and send it", "write a LinkedIn post based on this page","draft an email from my inbox","create a post in Canva"])
def test_no_text_shortcut(prompt):
    assert work.writing(prompt) is None

@pytest.mark.parametrize("vendor", ["gemini","openai"])
def test_real_route_with_fake_transport(vendor):
    async def go():
        s=session()
        s.local=False
        s.cfg.provider=vendor+":example"
        s.require_key=Mock()
        async def stream(messages, **kwargs):
            assert len(messages)==2 and messages[0].role=="system" and "images" not in kwargs
            yield 'Subject: Launch\n\n'
            yield 'open "Calculator"'
        provider=Mock()
        provider.stream=stream
        with patch("skyfall.server.session.get_provider",return_value=provider),patch.object(s,"start_instant") as act:
            await s.start("draft an email about the launch",user=True)
            await asyncio.gather(*s.read_jobs)
            s.emit.assert_any_await("writing.preview",format="email",text='Subject: Launch\n\nopen "Calculator"')
            act.assert_not_called()
            await s.start("remind me to call in 10 minutes",user=True)
            assert s.emit.await_args.args==("schedule.preview",)
            await s.start("open Canva",user=True)
            assert act.call_args.args[1].text=="canva"
            await s.start("find emails about orders in Gmail",user=True)
            assert act.call_args.args[1].text.endswith("#search/orders")
        await s.close()
    asyncio.run(go())

def test_multiple_voice_skills():
    async def go():
        s=session()
        s.start=AsyncMock()
        await s.live_start("local:stream")
        for task in ["draft an email about the meeting","schedule open Canva at 7 pm","design a banner in Photoshop"]:
            s.transcribe=AsyncMock(return_value=task)
            s.live.feed_audio(b"\x00\x10"*480*15+bytes(960 * 80))
            await s.live.worker
            assert s.start.await_args.args[0].lower()==task.lower()
        await s.close()
    asyncio.run(go())

def test_multi_app_instructions_reach_planner_with_the_one_approval():
    async def go():
        s=session()
        s.confirmations=False
        s.require_key=Mock()
        s.cfg.provider="gemini:example"
        brain=Mock()
        brain.hints=[]
        brain.cfg.guide=False
        s.brain=Mock(return_value=brain)
        s.plan=AsyncMock()
        await s.start("Open Canva and then publish a LinkedIn post using a Photoshop graphic",user=True)
        await s.job
        s.plan.assert_awaited_once()
        assert any("approved computer use once" in m and "exactly once" in m for m in brain.hints)
        assert not any("Ask for approval before sending" in m for m in brain.hints)
        assert any("layer mask" in m and "editable text" in m and "audience" in m for m in brain.hints)
        await s.close()
    asyncio.run(go())

def test_search_does_not_consume_follow_up():
    assert not work.mail_search("search gmail for orders, summarize them")
    assert not work.writing("draft an email to post on LinkedIn")
    assert work.writing("write a short LinkedIn post about the launch") == "copy"

def test_provider_payloads_no_images_or_tools():
    """Exercise both actual adapters with a synthetic HTTP/event transport."""
    import httpx
    import json
    from skyfall.providers import gemini, openai_responses

    async def go():
        async def events(url, **kwargs):
            payload = kwargs["payload"]
            assert "tools" not in payload and "inlineData" not in str(payload)
            assert payload["contents"][0]["parts"] == [{"text":"Draft an email about testing"}]
            yield {"candidates":[{"content":{"parts":[{"text":"Subject: Test\n\nHello"}]}}]}

        with patch.object(gemini, "sse_json", events):
            provider = gemini.GeminiProvider("gemini-2.5-flash","dummy","https://example.invalid")
            assert "Subject: Test" in await work.draft(provider, "email", "Draft an email about testing")

        def handle(req):
            data = json.loads(req.content)
            assert data["store"] is False and "tools" not in data
            assert data["input"][-1] == {"role":"user","content":"Write a LinkedIn post about testing"}
            return httpx.Response(200, text='data: {"type":"response.output_text.delta","delta":"Hello"}\n\ndata: {"type":"response.completed","response":{}}\n\n')

        client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
        with patch.object(openai_responses.httpx,"AsyncClient",return_value=client):
            provider = openai_responses.OpenAIResponses("example",api_key="dummy")
            assert await work.draft(provider, "copy", "Write a LinkedIn post about testing") == "Hello"
    asyncio.run(go())

@pytest.mark.parametrize("prompt", ["Please write a Python function to parse dates", "Build a React app for sorting", "generate C++ code for binary search", "Review this code:\n```py\nprint(1)\n```"])
def test_coding(prompt):
    assert work.coding(prompt)

@pytest.mark.parametrize("prompt", ["Fix this repo", "Write Python code in VS Code", "Generate a script and run it", "Write a post about Python", "Explain my code", "Write a function and then open Chrome", "Write a script with my password"])
def test_skip_coding(prompt):
    assert not work.coding(prompt)

def test_parallel_code_and_voice():
    from skyfall.providers import gemini

    async def go():
        s=session()
        s.local=False
        s.cfg.provider="gemini:example"
        s.require_key=Mock()
        started=asyncio.Event()
        release=asyncio.Event()
        async def events(url, **kwargs):
            payload=kwargs["payload"]
            assert "tools" not in payload and "inlineData" not in str(payload)
            assert "Python" in payload["contents"][0]["parts"][0]["text"]
            started.set()
            await release.wait()
            for part in ["```python\nprint(", "1)\n```"]:
                yield {"candidates":[{"content":{"parts":[{"text":part}]}}]}
        with patch.object(gemini,"sse_json",events),patch("skyfall.server.session.get_provider",return_value=gemini.GeminiProvider("example","dummy","https://example.invalid")),patch.object(s,"start_instant") as act:
            await s.listen(b"",transcript="Write a Python function to print one")
            await asyncio.wait_for(started.wait(),1)
            code=next(iter(s.read_jobs))
            await s.start("calculate 15 plus 27",user=True)
            await asyncio.gather(*(s.read_jobs-{code}))
            assert not code.done()
            assert "42" in str(s.emit.await_args_list)
            release.set()
            await code
            s.emit.assert_any_await("writing.preview",format="code",text="```python\nprint(1)\n```\n\nPython syntax checked locally. Not executed.")
            act.assert_not_called()
    asyncio.run(go())

def test_private_handoff():
    async def go():
        s=session()
        with patch("skyfall.server.session.get_provider") as p:
            await s.start("Type my password",user=True)
            p.assert_not_called()
            assert "AutoFill" in str(s.emit.await_args_list)
    asyncio.run(go())

def test_code_limit_and_stop():
    async def go():
        s=session()
        s.local=False
        s.cfg.provider="gemini:example"
        s.require_key=Mock()
        gate=asyncio.Event()
        async def stream(*args, **kwargs):
            yield "partial"
            await gate.wait()
        with patch("skyfall.server.session.get_provider",return_value=Mock(stream=stream)):
            for i in range(24):
                await s.start(f"Write Python code to print {i}",user=True)
            await asyncio.sleep(0)
            assert len(s.read_jobs) == 24
            assert s.cloud_slots.locked()
            with pytest.raises(ValueError, match="queue is full"):
                await s.start("Write Python code to print 5",user=True)
            pending=list(s.read_jobs)
            await s.stop()
            await asyncio.gather(*pending, return_exceptions=True)
            assert all(job.cancelled() for job in pending)
            assert "writing.preview" not in str(s.emit.await_args_list)
    asyncio.run(go())

def test_partial_code_is_not_ready():
    async def stream(*args, **kwargs):
        yield "def test("
    provider=Mock(stream=stream)
    provider.timing.truncated=True
    with pytest.raises(ValueError, match="Incomplete"):
        asyncio.run(work.generate_code(provider,"Write a Python test"))

@pytest.mark.parametrize("prompt,expected",[
    ("What is 18% of 2500?", "450"),
    ("calculate 125 multiplied by 24", "3000"),
    ("please calculate 15 plus 27", "42"),
    ("calculate 1,200 plus 300", "1500"),
    ("calculate 15 plus 27 and then 125 times 24", "15 plus 27 is 42, and 125 times 24 is 3000."),
])
def test_spoken_math(prompt,expected):
    from skyfall.skills_local import local_jobs,answers
    assert asyncio.run(answers(local_jobs(prompt))) == expected

@pytest.mark.parametrize("prompt",["calculate 1,2 plus 3","Calculate 1 plus 2 then send an email","calculate 2 divided by 0"])
def test_ambiguous_math(prompt):
    from skyfall.skills_local import local_jobs
    assert not local_jobs(prompt)

@pytest.mark.parametrize("prompt,title,minutes",[
    ("Remind me at 5 PM tomorrow to call Sam","call Sam",1740),
    ("Remind me to call Sam Monday at 5 PM","call Sam",8940),
    ("Remind me Monday at 5 PM to call Sam","call Sam",8940),
    ("Remind me to call Sam at 5 PM on Monday","call Sam",8940),
    ("Schedule open Canva in five minutes","open Canva",5),
    ("Remind me in half an hour to call Sam","call Sam",30),
])
def test_spoken_time(prompt,title,minutes):
    now=datetime(2026,12,22,12)
    answer=work.schedule(prompt,now)
    assert answer["title"]==title
    assert int(answer["when"])==now.timestamp()+60*minutes

@pytest.mark.parametrize("prompt",["remind me every Monday at 5 PM","remind me to call Friday tomorrow at 8 am","remind me to call on December 25 at 5 PM","remind me to call Sam yesterday at 5 PM"])
def test_no_wrong_day(prompt):
    assert "error" in work.schedule(prompt,datetime(2026,12,22,12))

def test_context_or_standalone():
    assert work.coding("Write a Python function that sorts a list")
    assert work.coding("Write a Python script that reads a CSV file")
    assert not work.coding("create a website in Canva")
    assert not work.coding("fix that Python script")
    assert not work.writing("write an email about this screenshot")
    assert not work.writing("draft an email about lunch and calculate 15 plus 27")

def test_no_partial_email():
    async def stream(*args, **kwargs):
        yield "Subject: Demo"
    provider=Mock(stream=stream)
    provider.timing.truncated=True
    with pytest.raises(ValueError):
        asyncio.run(work.draft(provider,"email","Draft an email about a product"))

def test_mixed_task_batch():
    async def run():
        s=session()
        s.local=False
        s.cfg.provider="gemini:example"
        s.require_key=Mock()
        async def stream(messages,**kw):
            assert "calculate" not in messages[-1].content
            yield "```python\ndef sort(x): return sorted(x)\n```" if "Python" in messages[-1].content else "example"
        with patch("skyfall.server.session.get_provider", return_value=Mock(stream=stream)):
            await s.start("Write a Python function that sorts a list and draft an email about lunch and calculate 15 plus 27",user=True)
            assert len(s.read_jobs)==3
            await asyncio.gather(*s.read_jobs)
            s.emit.assert_any_await("writing.preview", format="email",text="example")
            s.emit.assert_any_await("writing.preview", format="code",text="```python\ndef sort(x): return sorted(x)\n```\n\nPython syntax checked locally. Not executed.")
            assert "42" in str(s.emit.await_args_list)
    asyncio.run(run())

def test_missing_key_preserves_independent_calculation(monkeypatch):
    async def run():
        s=session()
        s.local=False
        s.cfg.provider="gemini:example"
        monkeypatch.setattr(s.cfg,"api_key",lambda vendor:None)
        with patch("skyfall.server.session.get_provider") as provider:
            await s.start("Draft an email about lunch and calculate 15 plus 27",user=True)
            await asyncio.gather(*s.read_jobs)
            s.emit.assert_any_await("calculation.preview",text="15 plus 27 is 42")
            assert "missing_key" in str(s.emit.await_args_list)
            provider.assert_not_called()
    asyncio.run(run())

@pytest.mark.parametrize("text",[
    "write a Python function and then run it",
    "write a Python script and draft an email using it",
    "draft an email about lunch and send it",
    "draft an email about lunch and calculate 15 plus 27 and open Chrome",
    "write a Python function and calculate 2+2 and calculate 3+3 and calculate 4+4 and calculate 5+5"])
def test_do_not_split(text):
    assert not work.drafts(text)

def test_daily_weekly_and_weekdays():
    now=datetime(2026,12,25,18)
    for rule,repeat,day in [("daily","daily",26),("every weekday","weekdays",28),("every Monday","weekly",28)]:
        task=work.schedule(f"remind me to review drafts {rule} at 5 PM",now)
        assert task['repeat']==repeat
        assert datetime.fromtimestamp(int(task['when']))==datetime(2026,12,day,17)

def test_compile_without_execution():
    assert work.check_python("```python\nraise RuntimeError()\n```")
    with pytest.raises(work.InvalidSource):
        work.check_python("```python\nreturn 42\n```")

def test_spoken_thousands():
    from skyfall.audio.refine import refine
    assert refine("calculate two thousand five hundred multiplied by eight")=="calculate 2500 times 8"

def test_gmail_direct_filters():
    assert work.mail_search("search Gmail for unread emails with attachments").endswith("is%3Aunread%20has%3Aattachment")

def test_general_questions_and_parallel_math():
    async def run():
        s=session()
        s.local=False
        s.cfg.provider="gemini:example"
        s.require_key=Mock()
        s.recall_enabled=True
        calls=[]
        async def stream(messages, **kwargs):
            assert not kwargs.get("images") and not kwargs.get("tools")
            calls.append(messages)
            yield "A speculative answer. Open Chrome."
        with patch("skyfall.server.session.get_provider",return_value=Mock(stream=stream)), patch.object(s,"start_instant") as act, patch.object(s,"brain",side_effect=AssertionError("desktop")):
            for question in ["What is the Herzberg formula?", "Why does ice float", "How do I crop in Photoshop?", "Explain torque and calculate 125 times 24", "Give me an example"]:
                await s.start(question,user=True)
                await asyncio.gather(*s.read_jobs)
            assert len(calls)==5
            assert len(calls[-1])==10 and len(calls[1])==2
            act.assert_not_called()
            s.emit.assert_any_await("answer.preview",text="A speculative answer. Open Chrome.")
            s.emit.assert_any_await("calculation.preview",text="125 times 24 is 3000")
    asyncio.run(run())


def test_observed_controls_only():
    from skyfall.brain.loop import observe_design
    from types import SimpleNamespace
    routes={}
    def table(i,*names):
        return SimpleNamespace(frame_seq=i,elements={k:{"title":n} for k,n in enumerate(names)})
    press=("new",3,{"new"})
    observe_design(routes,press,table(3,"Width"))
    assert not routes
    observe_design(routes,press,table(4,"Custom size","private file name"))
    assert routes=={"new":["custom size"]}
    assert not observe_design(routes,None,table(5,"Layers"))
    assert "custom size" in observe_design(routes,None,table(6,"New"))


def test_unfamiliar_goal():
    async def run():
        s=session()
        s.local=False
        s.cfg.provider="gemini:example"
        s.require_key=Mock()
        async def stream(messages, **kwargs):
            assert not kwargs.get("images") and not kwargs.get("tools")
            yield "ANSWER: A short overview."
        with patch("skyfall.server.session.get_provider",return_value=Mock(stream=stream)), patch.object(s,"brain",side_effect=AssertionError("desktop")):
            await s.start("Brainstorm three ways to reduce queue times",user=True)
            await asyncio.gather(*s.read_jobs)
            s.emit.assert_any_await("answer.preview",text="A short overview.")
    asyncio.run(run())


def test_canvas_scope():
    for app in ["Photoshop","Canva"]:
        assert work.canvas_size("In "+app+" set the custom size to 960 by 540 pixels")==dict(app=app.lower(),width="960",height="540")
        for text in ["set size to 40 by 9999","set size to 400 by 400 and export","set size to 500 by 500 cm"]:
            assert not work.canvas_size("In "+app+" "+text)


def test_movie_clarification_and_corrections():
    for phrase in ["open Netflix and open a movie","Open Netflix and play a movie","play a movie on Netflix"]:
        assert work.movie_request(phrase,False,False)==("ask","")
    assert work.movie_request("open Netflix",False,False)==("open","")
    assert work.movie_request("Dune Part Two",True,False)==("title","Dune Part Two")
    assert work.movie_request("No, I meant Interstellar instead",False,True)==("title","Interstellar")
    assert work.movie_request("I told you to play Dune but you played Arrival",False,True)==("title","Dune")
    assert work.movie_request("Open that movie",False,True)==("repeat","")
    assert work.movie_request("open Calculator",True,True) is None
    assert work.movie_request("what is torque",True,True) is None
    assert work.movie_request("Cancel",True,True)==("cancel","")
    assert work.movie_request("Do not open Netflix",False,False) is None


def test_recall_bounds_and_privacy():
    async def go():
        s=session()
        s.local=False
        s.recall_enabled=True
        for i in range(12):
            await s.record_turn("topic "+str(i),"answer "+str(i))
        assert len(s.recall())==10 and s.recall()[0]==("topic 2","answer 2")
        await s.record_turn("my password","omit")
        assert s.recall()[-1][0]=="topic 11"
        s.awaiting_movie=100
        s.clear_dialogue()
        assert not s.recall() and s.awaiting_movie is None
        s.recall_enabled=False
        await s.record_turn("omitted","off")
        assert not s.recall()
    asyncio.run(go())


def test_mixed_read_and_launch_orchestration():
    async def run():
        s=session()
        s.local=False
        s.cfg.provider="gemini:example"
        s.require_key=Mock()
        s.start_instant=Mock()
        s.direct_answer=AsyncMock()
        await s.start("Open Clock and launch Calculator and calculate 6 times 9 and explain buoyancy",user=True)
        await asyncio.gather(*s.read_jobs)
        assert len(s.start_instant.call_args.args[1].apps)==2
        assert s.direct_answer.await_args.args[0]=="explain buoyancy"
        s.emit.assert_any_await("calculation.preview",text="6 times 9 is 54")
        await s.close()
    asyncio.run(run())


def test_result_dependency():
    async def run():
        s=session()
        s.local=False
        s.cfg.provider="gemini:example"
        s.require_key=Mock()
        s.compose=AsyncMock()
        await s.start("Calculate 125 times 24 then draft an email about that total",user=True)
        await asyncio.gather(*s.read_jobs)
        s.emit.assert_any_await("calculation.preview",text="125 times 24 is 3000")
        s.compose.assert_awaited_once_with("email","draft an email about 3000")
        await s.close()
    asyncio.run(run())


def test_ambiguous_plans_are_not_partially_dispatched():
    for text in ["Don't open Clock and calculate 2 plus 3","Open Clock and explain that",
                 "Open Calendar and draft an email and send it","Open Mail and delete messages",
                 "Open Maps and calculate 9 plus 2 then launch Clock","open UnknownXYZ and calculate 8 plus 3"]:
        assert work.mixed_plan(text) is None
    assert not work.calculation_handoff("calculate 1 divided by 0 then explain that result")
    assert not work.calculation_handoff("calculate 8 plus 1 then send that result")


@pytest.mark.parametrize("status,partial,recover",[(503,False,True),(503,True,True),(429,False,True),(403,False,False)])
def test_gemini_text_recovery(status,partial,recover,monkeypatch):
    from skyfall.providers import gemini as g
    async def run():
        calls=[]
        monkeypatch.setattr(g.GeminiProvider,"_busy_until",{})
        async def events(url,**kw):
            calls.append(url)
            if len(calls)==1:
                if partial:
                    yield {"candidates":[{"content":{"parts":[{"text":"first"}]}}]}
                raise g.ProviderError("unavailable",status=status)
            yield {"candidates":[{"content":{"parts":[{"text":"second"}]}}]}
        monkeypatch.setattr(g,"sse_json",events)
        p=g.GeminiProvider("gemini-3.1-flash-lite","dummy","https://generativelanguage.googleapis.com/v1beta")
        if recover:
            assert await work.answer(p,"What is gravity?",None)=="second"
            assert "3.5-flash-lite" in calls[1]
            assert await work.answer(p,"What is inertia?",None)=="second"
            assert "3.5-flash-lite" in calls[2]
        else:
            with pytest.raises(g.ProviderError):
                await work.answer(p,"What is inertia?",None)
            assert len(calls)==1
    asyncio.run(run())


def test_semantic_sequence_is_text_only():
    async def run():
        s=session()
        s.local=False
        s.cfg.provider="gemini:example"
        s.require_key=Mock()
        responses=iter(['PLAN ["compare materials","rank by weight"]',"aluminium is lighter","choose aluminium"])
        async def stream(messages,**kw):
            if "rank by weight" in messages[-1].content:
                assert "aluminium is lighter" in [m.content for m in messages]
            yield next(responses)
        with patch("skyfall.server.session.get_provider",return_value=Mock(stream=stream)),patch.object(s,"start_instant") as desktop:
            await s.start("Brainstorm two materials then rank by mass",user=True)
            await asyncio.gather(*s.read_jobs)
            s.emit.assert_any_await("answer.preview",text="choose aluminium")
            desktop.assert_not_called()
        await s.close()
    asyncio.run(run())


def test_fenced_or_incomplete_plan():
    async def run():
        replies=iter(['PLAN\n```json\n["collect options","rank options"]\n```','PLAN [','A direct answer'])
        async def stream(*args,**kw):
            yield next(replies)
        p=Mock(stream=stream)
        assert await work.interpret(p,"Rank materials")==("collect options","rank options")
        assert await work.interpret(p,"Rank materials")=="A direct answer"
    asyncio.run(run())


def test_owned_tab_requests_are_scoped():
    for text in ("Close all the tabs that you just opened.", "Please close the Chrome tabs you opened", "close your tabs"):
        assert work.tab_request(text)=="close"
    assert work.tab_request("Which tabs did you open?")=="list"
    for text in ("Close all tabs", "close my tabs", "don't close your tabs", "type close your tabs", "close your tabs and quit"):
        assert not work.tab_request(text)


def test_spoken_mixed_requests():
    from skyfall.audio.handsfree import spoken_request
    for q, kind in [("Open Dictionary, and calculate 19 times 23, and explain why ice floats.", "answer"),
                    ("I want you to open calculator and tell me what is 125 times 34 and also tell me the latest stock price of Nvidia.", "lookup")]:
        plan=work.mixed_plan(spoken_request(q))
        assert [k for k,v in plan[2]]==["local",kind]
    assert not work.question("Tell me the latest stock price of Nvidia")


def test_tabs_are_owner_only():
    async def run():
        s=session()
        s.local=False
        await s.start("Close all the tabs you just opened",user=True)
        s.emit.assert_any_await("tabs.manage",action="close")
        await s.close()
    asyncio.run(run())

def test_live_filler_and_spoken_numbers_in_mixed_batches():
    from skyfall.audio.handsfree import spoken_request
    for phrase, app in [("Open dictionary and uh calculate 19 times 23 and explain why ice floats","Dictionary"),
                        ("calculate 63 plus 29 and open uh chess","Chess"),
                        ("open chess and calculate eighteen times seven","Chess")]:
        plan=work.mixed_plan(spoken_request(phrase))
        assert plan and plan[1].apps==(app,) and plan[2][0][0]=="local"


def test_streaming_partial_not_replayed(monkeypatch):
    from skyfall.providers import gemini as g
    async def run():
        calls=[]
        async def events(url,**kw):
            calls.append(url)
            yield {"candidates":[{"content":{"parts":[{"text":"first"}]}}]}
            raise g.ProviderError("unavailable",status=503)
        monkeypatch.setattr(g,"sse_json",events)
        provider=g.GeminiProvider("gemini-3.1-flash-lite","dummy","https://generativelanguage.googleapis.com/v1beta")
        with pytest.raises(g.ProviderError):
            async for part in provider.text_stream([work.Message("user","test")],max_tokens=10):
                assert part=="first"
        assert len(calls)==1
    asyncio.run(run())


def test_retry_buffered_answer_when_both_models_are_busy(monkeypatch):
    from skyfall.providers import gemini as g
    async def run():
        calls=[]
        monkeypatch.setattr(g.GeminiProvider,"_busy_until",{})
        async def events(url,**kw):
            calls.append(url)
            if len(calls)<3:
                yield {"error":{"status":"UNAVAILABLE","code":503}}
            else:
                yield {"candidates":[{"content":{"parts":[{"text":"complete"}]}}]}
        monkeypatch.setattr(g,"sse_json",events)
        p=g.GeminiProvider("gemini-3.1-flash-lite","dummy","https://generativelanguage.googleapis.com/v1beta")
        assert await work.answer(p,"Explain gravity",None)=="complete"
        assert len(calls)==3 and calls[0]==calls[2]!=calls[1]
    asyncio.run(run())


@pytest.mark.parametrize("q", ["what is 125 times 125 and the NVIDIA stock price",
                               "calculate 125 times 125 and tell me the latest stock price of NVIDIA",
                               "125 times 125 and what is NVIDIA's current stock price?"])
def test_mixed_online_and_local(q):
    parts=work.public_batch(q)
    assert [k for k,v in parts]==["local","lookup"]
    assert "125" not in parts[1][1]


@pytest.mark.parametrize("q",["what is my current portfolio value","what is the latest email","type latest news",
                              "latest news for a@b.com","what's my password today","don't check current prices",
                              "draft a newsletter about current events"])
def test_public_lookup_excludes_private_tasks(q):
    assert not work.public_batch(q)


def test_timestamped_quote_checks_symbol_and_age():
    from skyfall.public_lookup import market
    import time
    data=dict(regularMarketTime=time.time(),regularMarketPrice=42.5,currency="USD",symbol="TEST")
    assert "42.50" in market(data,"TEST")
    with pytest.raises(ValueError): market(data,"DIFFERENT")
    with pytest.raises(ValueError): market(dict(data,regularMarketTime=0),"TEST")


def test_lookup_does_not_require_model_or_block_local_work(monkeypatch):
    from skyfall import public_lookup
    async def run():
        s=session()
        s.local=False
        s.require_key=Mock(side_effect=AssertionError())
        s.cfg.provider="custom:unknown"
        s.start_instant=Mock()
        lookup=AsyncMock(return_value="NVDA quote")
        monkeypatch.setattr(public_lookup,"lookup",lookup)
        await s.listen(b"",transcript="What is 125 times 125 and tell me the NVIDIA stock price")
        await asyncio.gather(*s.read_jobs)
        s.emit.assert_any_await("calculation.preview",text="125 times 125 is 15625")
        s.emit.assert_any_await("answer.preview",text="NVDA quote")
        s.start_instant.assert_not_called()
        assert "125" not in lookup.await_args.args[0]
        await s.close()
    asyncio.run(run())


def test_public_fallback_only_opens_fixed_search(monkeypatch):
    from skyfall import public_lookup
    async def run():
        s=session()
        s.local=False
        s.start_instant=Mock()
        monkeypatch.setattr(public_lookup,"lookup",AsyncMock(side_effect=TimeoutError()))
        await s.start("Current weather in Dublin",user=True)
        await asyncio.gather(*s.read_jobs)
        assert s.start_instant.call_args.args[1].text.startswith("https://www.google.com/search?q=")
        await s.close()
    asyncio.run(run())


def test_public_possessive_quote_and_redactions():
    from skyfall.public_lookup import public,target
    assert target("What is NVIDIA’s current stock price?")==("quote","NVIDIA")
    assert not public("latest news about internal.example.com")
    assert not public("check 555 111 2222 today")

def test_python_repairs_missing_source():
    with patch.object(work,"_generate_code",AsyncMock(side_effect=["Done!", "```python\nprint(3)\n```"])) as gen:
        assert "syntax checked" in asyncio.run(work.generate_code(None,"Write Python code to print three"))
        assert gen.await_count == 2

def test_python_cannot_claim_success_with_prose():
    with patch.object(work,"_generate_code",AsyncMock(return_value="I ran this successfully.")) as gen:
        with pytest.raises(work.InvalidSource):
            asyncio.run(work.generate_code(None,"Write a Python script"))
        assert gen.await_count == 2

def test_parser_alone_does_not_guarantee_fixed_width():
    bad = "```python\ndef valid(s):\n    datetime.strptime(s,'%Y-%m-%d')\n    return True\n```"
    good = "```python\ndef valid(s):\n    return datetime.strptime(s,'%Y-%m-%d').date().isoformat() == s\n```"
    with patch.object(work,"_generate_code",AsyncMock(side_effect=[bad,good])):
        result = asyncio.run(work.generate_code(None,"Write Python code to validate YYYY-MM-DD"))
        assert good in result
    assert not work.fixed_date_request("validate flexible YYYY-MM-DD")

@pytest.mark.parametrize("spec",["chatgpt:", "codex:", "openai:gpt", "claude:test", "deepseek:test", "ollama:model", "google:test","openrouter:model"])
def test_configured_text_provider_handles_mixed_requests(spec):
    async def run():
        s=session()
        s.cfg.provider=spec
        s.local=False
        s.require_key=Mock()
        s.start_instant=Mock()
        async def stream(messages,**kwargs):
            assert "ice floats" in messages[-1].content
            assert "GitHub" not in messages[-1].content
            yield "Ice is less dense than water."
        with patch("skyfall.server.session.get_provider",return_value=Mock(stream=stream)) as provider:
            await s.listen(b"",transcript="Open GitHub in Chrome and calculate 11 times 19 and explain why ice floats")
            await asyncio.gather(*s.read_jobs)
            s.start_instant.assert_called_once()
            assert s.start_instant.call_args.args[1].text=="github in chrome"
            provider.assert_called_once_with(spec,s.cfg)
            s.emit.assert_any_await("answer.preview",text="Ice is less dense than water.")
            s.emit.assert_any_await("calculation.preview",text="11 times 19 is 209")
        await s.close()
    asyncio.run(run())


@pytest.mark.parametrize("text",["Explain the highlighted code", "What's on my screen right now?",
    "What does this error mean?", "Describe the current tab", "What is in the active Chrome window?",
    "Summarize this spreadsheet", "Read the selected paragraph"])
def test_desktop_context_never_answered_blindly(text):
    assert work.needs_desktop(text)
    assert not work.drafts(text) and not work.public_batch(text)
    assert not work.mixed_plan("Open Chrome and "+text)


def test_capability_boundaries():
    for spec in ["fake:demo","gemini-live:test","unknown:test","realtime:test"]:
        assert not work.text_capable(spec)
    for text in ["Don't open GitHub and explain DNS", "Open Gmail and send an email",
                 "Open GitHub and open Spotify then explain this page", "Open Chrome and explain this page"]:
        assert not work.mixed_plan(text)
    group=work.mixed_plan("Open GitHub and open Spotify and explain DNS")
    assert group[1].apps==("github in chrome","spotify") and group[2]==(("answer","explain DNS"),)
    assert work.question("How do I change the active tab?")


def test_visible_context_uses_read_only_planner(monkeypatch):
    from brain_host import as_brain_host
    as_brain_host(monkeypatch,"macos")
    async def run():
        s=session()
        s.cfg.provider="gemini:test"
        s.local=False
        s.require_key=Mock()
        s.plan=AsyncMock()
        with patch("skyfall.server.session.get_provider",return_value=Mock()):
            await s.start("Describe the active tab",user=True)
            await s.job
            brain=s.plan.await_args.args[0]
            assert brain.cfg.guide and s.mode=="background"
            assert brain.refuses(Mock(verb="click",args={}))
            assert brain.refuses(Mock(verb="type",args={"text":"anything"}))
            assert any("visible screen" in h for h in brain.hints)
            assert not work.observe_only("Read this page and click Next")
            assert not work.observe_only("Edit the selected text")
        await s.close()
    asyncio.run(run())


@pytest.mark.parametrize("phrase,expected", [
    ("Switch to the previous Chrome tab",("tab","previous")),
    ("Select the third tab in Google Chrome",("tab","3")),
    ("Go to tab number 8",("tab","8")),
    ("Next tab",None), ("Next Chrome tab",("tab","next")),
    ("Show my Bossmouse history",("history","")),
    ("Search task history for sketch",("history","sketch")),
    ("Do not switch to tab 8",None), ("tab 0",None),
    ("next tab and click buy",None), ("Find in task history for my password",None),
    ("switch to tab 2 in safari",None),
])
def test_local_navigation(phrase,expected):
    assert work.desktop_navigation(phrase)==expected


def test_new_routes_pass_through_owner_session():
    async def run():
        s=session()
        s.local=False
        s.start_instant=Mock()
        await s.start("Select the last Chrome tab",user=True)
        s.emit.assert_any_await("desktop.navigate",destination="tab",value="last")
        await s.start("Search task history for Maps",user=True)
        s.emit.assert_any_await("desktop.navigate",destination="history",value="Maps")
        await s.start("Open GitHub and open Clock and open Netflix and calculate 28 times 8",user=True)
        await asyncio.gather(*s.read_jobs)
        from skyfall import instant
        intent=s.start_instant.call_args.args[1]
        assert instant.plan(intent,800,600)==['open "github in chrome"','open "Clock"','open "netflix in chrome"']
        s.emit.assert_any_await("calculation.preview",text="28 times 8 is 224")
        await s.close()
    asyncio.run(run())


def test_launch_groups_require_fixed_targets():
    from skyfall import instant
    for bad in ["malicious.invalid", "GitHub\\nclick", "open a file"]:
        with pytest.raises(instant.InstantError):
            instant.plan(instant.Intent("launch_group",apps=("Clock",bad)),800,600)
    assert not work.mixed_plan("Open Netflix and open GitHub then delete it")


def test_public_conversation_replay_and_price(monkeypatch):
    from skyfall import public_lookup as web
    async def run():
        s=session()
        s.local=False
        s.cfg.provider="gemini:example"
        s.recall_enabled=True
        s.require_key=Mock()
        s.start_instant=Mock()
        monkeypatch.setattr("skyfall.server.session.get_provider",lambda *a: object())
        lookup=AsyncMock(return_value="Launch delayed.\nSource · example.org")
        monkeypatch.setattr(web,"lookup",lookup)
        async def ask(q):
            await s.listen(b"",transcript=q)
            await asyncio.gather(*s.read_jobs)
        await ask("What is the latest news about SpaceX that uh happened?")
        assert lookup.await_args.args[0]=="What is the latest news about SpaceX"
        await ask("Read it aloud what you got information")
        s.emit.assert_any_await("answer.preview",text=lookup.return_value,replay="once")
        assert not s.recall()  # web data never enters the action planner
        summary=AsyncMock(return_value="The flight is on hold.")
        monkeypatch.setattr(web,"summarize",summary)
        await ask("Elaborate more on that")
        assert "Launch delayed" in str(summary.await_args)
        await ask("Why did the share price of it fall?")
        assert "SpaceX" in lookup.await_args.args[0] and "fall" in lookup.await_args.args[0]
        s.start_instant.assert_not_called()
        s.clear_dialogue()
        await ask("Read that aloud")
        assert s.emit.await_args.kwargs.get("replay") is None
        await s.close()
    asyncio.run(run())


def test_followup_evidence_and_filler_boundaries():
    from skyfall import public_lookup as web
    assert web.clean_question("What what is the uh latest news about Mars?")=="What is the latest news about Mars?"
    assert web.clean_question('Write "what uh happened"')=='Write "what uh happened"'
    assert web.resolve_price("Why did its stock drop", "Example")=="Why did Example's stock drop"
    assert not web.resolve_price("Why did my stock drop","Example")
    hits=[("a","Launch postponed over fuel issues"),("b","Quarterly sales rose")]
    assert web.related("Launch postponed due to fuel issues","Example",hits)==hits[:1]
    assert not asyncio.run(web.summarize(None,"Why did its stock drop?",hits))


def test_news_timeout_does_not_take_over_browser(monkeypatch):
    from skyfall import public_lookup as web
    async def run():
        s=session()
        s.local=False
        s.start_instant=Mock()
        monkeypatch.setattr(web,"lookup",AsyncMock(side_effect=TimeoutError()))
        await s.start("Latest news about Mars",user=True)
        await asyncio.gather(*s.read_jobs)
        s.start_instant.assert_not_called()
        assert "verify" in s.emit.await_args.kwargs["text"]
        await s.close()
    asyncio.run(run())

def test_company_not_its_fund():
    from skyfall.public_lookup import ticker
    rows=[dict(symbol="ABCX",shortname="Example Bear 2X",quoteType="ETF")]
    assert ticker("Example",rows) is None
    rows.append(dict(symbol="EX",longname="Example, PBC",quoteType="EQUITY",exchange="NMS"))
    assert ticker("Example",rows)=="EX"

def test_missing_quote_no_browser(monkeypatch):
    from skyfall import public_lookup
    async def run():
        s=session()
        s.local=False
        s.start_instant=Mock()
        monkeypatch.setattr(public_lookup,"lookup",AsyncMock(return_value=None))
        await s.start("What is the stock price of Anthropic?",user=True)
        await asyncio.gather(*s.read_jobs)
        assert not s.start_instant.called
        assert any("recent quote" in str(c) for c in s.emit.await_args_list)
        await s.close()
    asyncio.run(run())

def test_google_search_grounding_needs_evidence(monkeypatch):
    from skyfall.providers import gemini
    p=gemini.GeminiProvider("gemini-3.1-flash-lite","fixture","https://generativelanguage.googleapis.com/v1beta")
    row={"finishReason":"STOP","content":{"parts":[{"text":"unsupported"}]}}
    call=AsyncMock(return_value={"candidates":[row]})
    monkeypatch.setattr(gemini,"post_json",call)
    assert not asyncio.run(p.grounded_public("latest news about my inbox"))
    assert not call.called
    assert not asyncio.run(p.grounded_public("latest news about Mars"))
    row["groundingMetadata"]={"groundingChunks":[{"web":{"uri":"https://example.com","title":"Example"}}],"groundingSupports":[{"segment":{"text":"A new rover was launched today."},"groundingChunkIndices":[0]}]}
    assert asyncio.run(p.grounded_public("latest news about Mars"))==("A new rover was launched today.","Example")

def test_grounding_limit_cooldown(monkeypatch):
    from skyfall.providers import gemini
    p=gemini.GeminiProvider("gemini-3.1-flash-lite","fixture","https://generativelanguage.googleapis.com/v1beta")
    monkeypatch.setattr(gemini.GeminiProvider,"_search_resume",0)
    call=AsyncMock(side_effect=gemini.ProviderError("quota",status=429))
    monkeypatch.setattr(gemini,"post_json",call)
    for _ in range(2):
        assert not asyncio.run(p.grounded_public("latest news about Mars"))
    call.assert_awaited_once()

def test_share_classes_exclude_depositary_securities():
    from skyfall.public_lookup import ticker
    rows=[dict(symbol=x,longname="Delta Inc.",shortname="Delta Inc." + (" - Depositary Shares" if x=="DELD" else ""),quoteType="EQUITY",exchange="NMS") for x in ("DEL","DELA","DELD")]
    assert ticker("Delta",rows)==("DEL","DELA")
    assert ticker("DELD",rows)=="DELD"

def test_multi_company_partial_lookup(monkeypatch):
    from skyfall import public_lookup as web
    async def data(client,url,**kw):
        return dict(quotes=[dict(symbol="AZ",shortname="Azure Ltd.",quoteType="EQUITY")])
    monkeypatch.setattr(web,"data",data)
    monkeypatch.setattr(web,"quote_symbol",AsyncMock(return_value="AZ · USD 10"))
    assert web.target("What are the stock prices of Azure and Plum?")==("quote","Azure and Plum")
    result=asyncio.run(web.stock(None,"Azure and Plum"))
    assert "AZ · USD 10" in result and "No verified quote for Plum" in result


@pytest.mark.parametrize("question", [
    "Is Anthropic a private company?",
    "Is Anthropic publicly traded?",
    "Is Anthropic listed on Nasdaq?",
    "What's the ticker symbol for Anthropic?",
    "Does Anthropic have a stock ticker?",
])
def test_listing_questions_bypass_model_memory(monkeypatch, question):
    from skyfall import public_lookup as web

    async def run():
        s = session()
        s.local = False
        lookup = AsyncMock(return_value="Anthropic, PBC is listed on Nasdaq as ANT.")
        monkeypatch.setattr(web, "listing", lookup, raising=False)
        await s.start(question, user=True)
        await asyncio.gather(*s.read_jobs)
        lookup.assert_awaited_once()
        assert lookup.await_args.args[1] == "Anthropic"
        s.emit.assert_any_await("answer.preview", text="Anthropic, PBC is listed on Nasdaq as ANT.")
        await s.close()

    asyncio.run(run())


def test_listing_requires_matching_exchange_evidence(monkeypatch):
    from skyfall import public_lookup as web

    async def run():
        search = {"quotes": [{"symbol": "ANT", "quoteType": "EQUITY",
                              "longname": "Anthropic, PBC", "exchange": "NMS"}]}
        market = {"data": {"symbol": "WRONG", "companyName": "Anthropic, PBC Class A Common Stock",
                           "exchange": "NASDAQ-GS"}}
        monkeypatch.setattr(web, "data", AsyncMock(side_effect=[search, market]))
        assert await web.lookup("Is Anthropic a private company?") is None
        market["data"]["symbol"] = "ANT"
        monkeypatch.setattr(web, "data", AsyncMock(side_effect=[search, market]))
        assert "listed on Nasdaq as ANT" in await web.lookup("Is Anthropic a private company?")
        assert not web.public("Is my private company listed?")

    asyncio.run(run())


def test_open_quote_chart_goes_directly_to_verified_finance_page(monkeypatch):
    from skyfall import public_lookup as web

    async def run():
        s = session()
        s.local = False
        s.start_instant = Mock()
        listings = {"quotes": [{"symbol": "NVDA", "quoteType": "EQUITY",
                               "longname": "NVIDIA Corporation", "exchange": "NMS"}]}
        monkeypatch.setattr(web, "data", AsyncMock(return_value=listings))
        await s.listen(b"", transcript="Open NVIDIA on Google Finance")
        await asyncio.gather(*s.read_jobs)
        assert s.start_instant.call_args.args[1].text == "https://www.google.com/finance/quote/NVDA:NASDAQ"
        await s.close()

    asyncio.run(run())
