import asyncio
from unittest.mock import AsyncMock, Mock
from test_fast15 import session


def test_two_utterances_with_steady_noise_and_no_commands_after_stop():
    async def run():
        s = session()
        s.transcribe = AsyncMock(side_effect=["Can you open Clock?", "Could you describe my screen?"])
        s.start = AsyncMock()
        await s.live_start("local:stream")
        live = s.live
        for _ in range(2):
            live.feed_audio(b"\x00\x08" * 480 * 14)
            live.feed_audio(b"\xc8\x00" * 480 * 68)
            await live.worker
        assert [c.args[0].lower() for c in s.start.await_args_list] == ["open clock", "describe my screen"]
        await s.live_stop()
        live.feed_audio(b"\x00\x08" * 480 * 14 + bytes(960 * 32))
        await asyncio.sleep(0)
        assert s.start.await_count == 2
        await s.close()
    asyncio.run(run())


def test_local_live_reply_and_settings_without_planner():
    async def run():
        s = session()
        s.transcribe = AsyncMock(side_effect=["Hey Skyfall, calculate 125 times 24", "Can you use a Gemini voice?"])
        await s.live_start("local:stream")
        for _ in range(2):
            s.live.feed_audio(b"\x00\x08" * 480 * 15 + bytes(960 * 32))
            await s.live.worker
            await asyncio.gather(*s.read_jobs)
        s.emit.assert_any_await("say", text="3000")
        s.emit.assert_any_await("settings.request", action="sulafat")
        await s.live_stop()
        await s.close()
    asyncio.run(run())


def test_live_websocket_screen_action_and_followup(monkeypatch):
    from brain_host import as_brain_host
    from test_server import client, send, until, frame, ack, HEADER
    as_brain_host(monkeypatch, "macos")

    async def run():
        async with client("background", platform="macos") as (ws, s):
            s.cfg.stt = "parakeet:v3"
            s.transcribe = AsyncMock(side_effect=["Can you open Clock?"] + [f"Calculate {n} plus 27" for n in range(15,24)])
            await send(ws, "live.start", provider="local:stream", speak=True)
            await until(ws, "live.state", on=True)
            for i in range(10):
                img = frame(18+i, ("blue", "red")[i%2])
                await ws.send(img)
                await send(ws, "media.frame.meta", seq=18+i, display=7)
                await ws.send(HEADER.pack(2, 1+i, i)+b"\x00\x10"*480*16+bytes(960*32))
                await until(ws, "live.transcript", role="user")
                assert s.ring.newest().jpeg == img[HEADER.size:]
                if i == 0:
                    cmd = (await until(ws, "computer.commands"))["cmds"][0]
                    assert "Clock" in cmd["line"]
                    await ack(ws,cmd)
                    assert "Clock" in (await until(ws, "say"))["text"]
                else:
                    assert (await until(ws, "calculation.preview"))["text"] == f"{14+i} plus 27 is {41+i}"
                assert s.live is not None
            await send(ws,"live.stop")
            await until(ws,"live.state",on=False)
            assert s.live is None
    asyncio.run(run())


async def speak_turn(s):
    s.live.feed_audio(b"\x00\x10" * 480 * 15 + bytes(960 * 32))
    await s.live.worker


def test_live_slow_task_and_two_more_requests():
    async def run():
        s = session()
        s.transcribe = AsyncMock(side_effect=["Open Clock", "Open Dictionary", "Open Netflix"])
        s.start = AsyncMock()
        await s.live_start("local:stream")
        await speak_turn(s)
        s.job = asyncio.create_task(asyncio.sleep(2.2))
        await speak_turn(s)
        await speak_turn(s)
        assert len(s.live.pending) == 2
        await asyncio.wait_for(s.live.dispatcher, 4)
        assert [c.args[0].lower() for c in s.start.await_args_list] == ["open clock","open dictionary","open netflix"]
        await s.close()
    asyncio.run(run())


def test_live_netflix_correction_replaces_waiting_task_and_continues():
    async def run():
        s = session()
        s.transcribe = AsyncMock(side_effect=["open Dictionary", "open Netflix actually", "open Calculator"])
        s.start = AsyncMock()
        await s.live_start("local:stream")
        s.job = asyncio.create_task(asyncio.sleep(90))
        for _ in range(3):
            await speak_turn(s)
        assert not s.live.pending and s.job.cancelled()
        assert [c.args[0].lower() for c in s.start.await_args_list] == ["open netflix","open calculator"]
        await s.close()
    asyncio.run(run())


def test_live_stop_clears_waiting_task():
    async def run():
        s = session()
        s.transcribe = AsyncMock(return_value="open Netflix")
        s.start = AsyncMock()
        await s.live_start("local:stream")
        s.job = asyncio.create_task(asyncio.sleep(90))
        await speak_turn(s)
        live = s.live
        await s.live_stop()
        assert not live.pending and live.dispatcher.done()
        s.start.assert_not_awaited()
        await s.close()
    asyncio.run(run())


def test_netflix_routing():
    from skyfall import skills_local, instant
    for request in ("open Netflix actually","open Net flix, instead", "go to Netflix"):
        assert instant.match(skills_local.correct(request), platform="macos").text.lower() == "netflix"
    assert skills_local.correct("open Netflix in Google Chrome") == "Open Netflix in Chrome"
    for request in ("don't open Netflix", "type open Netflix actually", "open Netflix and buy a plan"):
        assert skills_local.correct(request) == request


def test_websocket_failed_open_then_netflix_then_another_action(monkeypatch):
    from brain_host import as_brain_host
    from test_server import client, send, until, frame, ack, HEADER
    as_brain_host(monkeypatch, "macos")

    async def run():
        async with client("background", platform="macos") as (ws, s):
            s.cfg.stt = "parakeet:v3"
            s.transcribe = AsyncMock(side_effect=["Open MissingApp", "open Netflix actually", "open Clock", "calculate 15 plus 27"])
            await send(ws, "live.start", provider="local:stream", speak=True)
            await until(ws, "live.state", on=True)
            for i, name in enumerate(["missingapp","netflix","clock",None]):
                await ws.send(frame(50+i, "blue"))
                await send(ws, "media.frame.meta", seq=50+i, display=7)
                await ws.send(HEADER.pack(2, 1+i, i)+b"\x00\x10"*480*16+bytes(960*32))
                await until(ws, "live.transcript", role="user")
                if name:
                    cmd = (await until(ws, "computer.commands"))["cmds"][0]
                    assert name in cmd["line"].lower() and "actually" not in cmd["line"].lower()
                    await send(ws, "computer.command.results", results=[dict(cmd_id=cmd["cmd_id"], at=1, ok=i!=0, error="" if i else "open_not_found")])
                    await until(ws, "say" if i else "error")
                else:
                    assert (await until(ws, "calculation.preview"))["text"] == "15 plus 27 is 42"
                assert s.live is not None
            await send(ws, "live.stop")
            await until(ws, "live.state", on=False)
    asyncio.run(run())


def test_ten_live_commands_immediately_after_spoken_replies():
    async def run():
        s = session()
        s.start = AsyncMock()
        commands = ["Open Clock", "Open Dictionary", "Open Calculator", "Open Chess",
                    "Open Calendar", "Open Safari", "Open Notes", "Open Maps", "Open Music", "Open Mail"]
        s.transcribe = AsyncMock(side_effect=[t for cmd in commands for t in ["Open FakeEcho",cmd]])
        await s.live_start("local:stream")
        live = s.live
        for cmd in commands:
            live.reply_active = True
            live.feed_audio(b"\x00\x10"*480*12)
            live.reply_active = False
            live.feed_audio(b"\x00\x10"*480*14+bytes(960*32))
            await live.worker
            assert s.live is live
        assert [call.args[0] for call in s.start.await_args_list] == commands
        await s.live_stop()
        await s.close()
    asyncio.run(run())


def test_live_movie_answer_and_unrelated_speech():
    async def run():
        s = session()
        s.listen = AsyncMock()
        s.transcribe = AsyncMock(side_effect=["Dune Part Two", "Dune Part Two"])
        await s.live_start("local:stream")
        for waiting in [False,True]:
            if waiting:
                s.awaiting_movie = s.clock.now()+120
            s.live.feed_audio(b"\x00\x10"*480*14+bytes(960*32))
            await s.live.worker
        s.listen.assert_awaited_once_with(b"",transcript="Dune Part Two")
        await s.live_stop()
        await s.close()
    asyncio.run(run())


def test_live_joined_read_only_requests():
    from skyfall.audio.handsfree import spoken_request
    from skyfall.workflows import drafts
    for gap in [". ", " then ", " ", ", and then "]:
        text = spoken_request(gap.join(["Calculate 14 times 6", "Explain why boats float", "Calculate 33 plus 12"]))
        assert [k for k,_ in drafts(text)] == ["local","answer","local"]
    quoted = 'Write a note "Explain why boats float. Calculate 33 plus 12"'
    assert spoken_request(quoted) == quoted


def test_live_short_requests_only_one_preview_and_one_final():
    async def run():
        s = session()
        s.transcribe = AsyncMock(return_value="Calculate 5 plus 7")
        await s.live_start("local:stream")
        for _ in range(6):
            s.live.feed_audio(b"\x00\x10"*480*60)
            await asyncio.sleep(.01)
            s.live.feed_audio(bytes(960*30))
            await s.live.worker
        assert s.transcribe.await_count == 12
        await s.close()
    asyncio.run(run())


def test_conflicting_noisy_subjects_do_not_reach_planner(monkeypatch):
    from skyfall.audio import local_speech, clarity
    from skyfall.audio.refine import UnclearSpeech
    from unittest.mock import Mock
    import pytest
    model = Mock()
    model.spec = "parakeet:v3"
    model.transcribe.side_effect = ["Explain why salt melts", "Explain how boats float"]
    monkeypatch.setattr(local_speech, "_model", model)
    monkeypatch.setattr(clarity, "noisy", lambda *_: True)
    with pytest.raises(UnclearSpeech):
        local_speech._run(model.spec, bytes(48000))


def test_wake_requires_explicit_phrase_and_manual_stop():
    async def run():
        s = session()
        s.transcribe = AsyncMock(side_effect=["Open Clock", "Skyfall open Clock",
            "They said hey Skyfall", "Hey Skyfalling", "Hey, Sky Fall!", "Calculate 8 plus 4"])
        s.listen = AsyncMock()
        await s.live_start("local:wake")
        live = s.live
        audio = b"\x00\x10"*480*60 + bytes(960*30)
        for i in range(6):
            live.feed_audio(audio)
            await live.worker
            assert live.waiting == (i < 4)
            if i < 5:
                s.listen.assert_not_awaited()
                assert not any(c.args[0]=="live.transcript" for c in s.emit.await_args_list)
        s.listen.assert_awaited_once()
        await s.live_stop()
        live.feed_audio(audio)
        await asyncio.sleep(.01)
        assert s.live is None and s.transcribe.await_count == 6
        await s.close()
    asyncio.run(run())


def test_wake_and_command_then_continuous_websocket(monkeypatch):
    from brain_host import as_brain_host
    from test_server import client, send, until, HEADER
    as_brain_host(monkeypatch, "macos")

    async def run():
        async with client("background", platform="macos") as (ws, s):
            s.cfg.stt = "parakeet:v3"
            s.transcribe = AsyncMock(side_effect=["Hey Skyfall, calculate 15 plus 27"] +
                                     [f"Calculate {n} plus 27" for n in range(16,25)])
            await send(ws, "live.start", provider="local:wake", speak=True)
            await until(ws, "live.state", on=True, provider="local:wake")
            for i in range(10):
                await ws.send(HEADER.pack(2, 1+i, i)+b"\x00\x10"*480*16+bytes(960*32))
                if not i:
                    await until(ws, "live.state", on=True, provider="local:stream")
                assert (await until(ws, "calculation.preview"))["text"] == f"{15+i} plus 27 is {42+i}"
            await send(ws,"live.stop")
            await until(ws,"live.state", on=False)
            assert s.live is None
    asyncio.run(run())


def test_wake_never_uses_remote_speech():
    async def run():
        s = session()
        s.cfg.stt = "openai:whisper-1"
        await s.live_start("local:wake")
        assert s.live is None
        await s.close()
    asyncio.run(run())


def test_named_app_close_in_live():
    async def run():
        s = session()
        s.transcribe = AsyncMock(side_effect=["Quit Calculator", "Please close Clock and Dictionary", "Exit Spotify"])
        await s.live_start("local:stream")
        for names in ("Calculator","Clock\nDictionary","Spotify"):
            s.live.feed_audio(b"\x00\x10"*480*15+bytes(960*30))
            await s.live.worker
            s.emit.assert_any_await("apps.close",action="quit",names=names)
        await s.close()
    asyncio.run(run())


def test_close_app_target_boundaries():
    from skyfall.workflows import app_close
    assert app_close("Could you close the Chrome window?") == ("window", "Google Chrome")
    assert app_close("Close the Calculator app, please.") == ("quit","Calculator")
    assert app_close("Quit Chrome, Google Chrome and Text Edit") == ("quit","Google Chrome\nTextEdit")
    for text in ["close your tabs","close the tabs you just opened","do not quit Safari",
                 "close the document","quit Clock and then launch Notes","force quit Calendar"]:
        assert app_close(text) is None


def test_named_website_is_never_a_browser_quit():
    from skyfall.workflows import site_close
    for text in ["Close Netflix", "Could you close the Netflix tab?", "Quit Netflix in Chrome", "close netflix please"]:
        assert site_close(text) == "netflix"
    for text in ["don't close netflix", "why can't you close Netflix?", "close netflix and GitHub","close all tabs"]:
        assert site_close(text) is None


def test_site_command_and_capability_question_are_separate():
    async def run():
        s = session()
        await s.listen(b"", transcript="Close Netflix")
        s.emit.assert_any_await("apps.close",action="tab",names="netflix")
        s.emit.reset_mock()
        await s.listen(b"",transcript="Why can't you close Netflix like Freefall?")
        assert any(c.args[0]=="answer.preview" for c in s.emit.await_args_list)
        assert not any(c.args[0]=="apps.close" for c in s.emit.await_args_list)
        await s.close()
    asyncio.run(run())


def test_voice_stop_and_replacement_language():
    from skyfall.audio.utterance import is_stop
    from skyfall.audio.handsfree import spoken_request, replacement
    from skyfall.workflows import independent_site
    stops=["stop","stop that","cancel","actually don't do that","never mind","forget that","scratch that","abort the task","cancel the previous command","please stop right now","stop what you're doing","no stop","hold on","wait","stop everything","cancel all tasks","Skyfall please stop","actually, never mind","actually do not do that","no, cancel that","don't do it","stop doing that","that's enough"]
    negative=["don't stop","stop the timer","cancel my subscription","wait five minutes","write stop","don't cancel","tell me what to stop","open the stop sign","stop playing music","cancel my order","stop recording a video"]
    changes=["actually open GitHub","instead open Calculator","no, open Clock instead","change that to open Dictionary","actually don't do that, open Netflix instead","scratch that and open Notes","cancel that and open Clock","no wait, open Maps"]
    sites=["open Netflix","launch GitHub","go to Git Hub","take me to YouTube","open up Netflix","bring up Gmail","show me GitHub","open netflix in a new tab","switch to GitHub","open You Tube","please open Netflix in Chrome","open GitHub please"]
    assert all(is_stop(q) for q in stops)
    assert not any(is_stop(q) for q in negative)
    assert all(replacement(spoken_request(q)) for q in changes)
    assert all(independent_site(spoken_request(q)).text.endswith(" in chrome") for q in sites)
    assert independent_site("open netflix in the background").text == "netflix"
    assert independent_site("open github in a new tab").text == "github in new tab in chrome"


def test_queued_open_and_spoken_cancel():
    async def run():
        s = session()
        s.job = asyncio.create_task(asyncio.sleep(30))
        s.start_instant = Mock()
        await s.listen(b"",transcript="Open GitHub")
        assert s.spoken_queue
        await s.listen(b"",transcript="Actually, don't do that")
        assert not s.spoken_queue and s.job.cancelled()
        s.emit.assert_any_await("speech.cancel")
        s.start_instant.assert_not_called()
        s.job = asyncio.create_task(asyncio.sleep(.025))
        await s.listen(b"", transcript="Open Netflix")
        await s.listen(b"", transcript="Open GitHub")
        await asyncio.wait_for(s.spoken_runner,1)
        assert [call.args[1].text for call in s.start_instant.call_args_list]==["netflix in chrome","github in chrome"]
        await s.close()
    asyncio.run(run())


def test_live_pause_reuses_only_unchanged_speech():
    async def run():
        s = session()
        s.transcribe = AsyncMock(side_effect=["Open Clock","Open Maps","Open Calculator"])
        s.listen = AsyncMock()
        await s.live_start("local:stream")
        pcm = b"\x00\x10"*480*15
        for resume in (False,True):
            s.live.feed_audio(pcm+bytes(960*8))
            await s.live.worker
            assert s.listen.await_count == int(resume)
            s.live.feed_audio((pcm if resume else b"")+bytes(960*26))
            await s.live.worker
        assert s.transcribe.await_count == 3
        assert [c.kwargs["transcript"].lower() for c in s.listen.await_args_list]==["open clock","open calculator"]
        await s.close()
    asyncio.run(run())


def test_live_two_named_sites_while_first_waits_for_ack(monkeypatch):
    from brain_host import as_brain_host
    from test_server import client, send, until, frame, ack, HEADER
    as_brain_host(monkeypatch, "macos")

    async def run():
        async with client("background", platform="macos") as (ws, s):
            s.cfg.stt = "parakeet:v3"
            s.transcribe = AsyncMock(side_effect=["Open Netflix","Open GitHub"])
            await send(ws,"live.start",provider="local:stream")
            await until(ws,"live.state",on=True)
            await ws.send(frame(41,"blue"))
            await send(ws,"media.frame.meta",seq=41,display=7)
            for i in range(2):
                await ws.send(HEADER.pack(2,i+1,i)+b"\x00\x10"*480*16+bytes(960*32))
                await until(ws,"live.transcript",role="user")
                if i==0:
                    first=(await until(ws,"computer.commands"))["cmds"][0]
                    assert first["line"]=='open "netflix in chrome"'
            await ack(ws,first)
            second=(await until(ws,"computer.commands"))["cmds"][0]
            assert second["line"]=='open "github in chrome"'
            await ack(ws,second)
            await send(ws,"live.stop")
            await until(ws,"live.state",on=False)
    asyncio.run(run())


def test_correction_cancels_background_answer_and_runs_replacement():
    async def run():
        s=session()
        answer = asyncio.create_task(asyncio.sleep(60))
        s.read_jobs.add(answer)
        s.start=AsyncMock()
        await s.listen(b"",transcript="Actually don't do that, open Dictionary instead")
        assert answer.cancelled()
        s.start.assert_awaited_once_with("open Dictionary",user=True)
        await s.close()
    asyncio.run(run())


def test_streaming_partials_do_not_dispatch_and_final_wins():
    async def run():
        s = session()
        s.emit = AsyncMock()
        s.listen = AsyncMock()
        s.transcribe = AsyncMock(side_effect=["Explain", "Explain lunar tides", "Explain lunar tides", "Explain lunar eclipses"])
        await s.live_start("local:stream")
        live = s.live
        for frames in (55, 30, 33):
            live.feed_audio(b"\x00\x10"*480*frames)
            await live.worker
            s.listen.assert_not_awaited()
        live.feed_audio(bytes(960*20))
        await live.worker
        assert [(c.kwargs["text"], c.kwargs["final"]) for c in s.emit.await_args_list
                if c.args[0]=="live.transcript"] == [("Explain",False),("Explain lunar tides",False),("Explain lunar eclipses",True)]
        s.listen.assert_awaited_once_with(b"",transcript="Explain lunar eclipses")
        await s.close()
    asyncio.run(run())


def test_barge_in_cuts_voice_before_endpoint_then_resumes():
    async def run():
        for final in ("Stop", "Stop the timer", "Stop talking"):
            s = session()
            s.emit = AsyncMock()
            s.listen = AsyncMock()
            s.transcribe = AsyncMock(side_effect=["Stop", final, "Open Maps"])
            await s.live_start("local:stream")
            live = s.live
            live.reply_active = True
            live.feed_audio(b"\x00\x10"*480*14)
            await live.worker
            assert any(c.args[0]=="speech.interrupt" for c in s.emit.await_args_list)
            live.reply_active = False
            live.feed_audio(bytes(960*20))
            await live.worker
            assert sum(c.args[0]=="speech.interrupt" for c in s.emit.await_args_list) == 1
            assert any(c.args[0]=="speech.cancel" for c in s.emit.await_args_list) == (final=="Stop")
            live.feed_audio(b"\x00\x10"*480*15+bytes(960*24))
            await live.worker
            s.listen.assert_awaited_once_with(b"",transcript="Open Maps")
            await s.close()
    asyncio.run(run())


def test_launch_group_waits_for_each_desktop_ack(monkeypatch):
    from brain_host import as_brain_host
    from test_server import client, send, until, frame, ack
    as_brain_host(monkeypatch, "macos")

    async def run():
        async with client("background", platform="macos") as (ws, s):
            await ws.send(frame(41,"blue"))
            await send(ws,"media.frame.meta",seq=41,display=7)
            await send(ws,"input.text.append",text="Open GitHub and open Clock and open Netflix")
            for name in ("github in chrome", "Clock", "netflix in chrome"):
                commands=(await until(ws,"computer.commands"))["cmds"]
                assert len(commands)==1 and commands[0]["line"]==f'open "{name}"'
                await ack(ws, commands[0])
            await until(ws,"task.updated",state="done")
    asyncio.run(run())


def test_browser_feedback_uses_only_matching_client_observations(monkeypatch):
    from brain_host import as_brain_host
    from test_server import client, send, until, frame
    as_brain_host(monkeypatch, "macos")

    async def run():
        async with client("background", platform="macos") as (ws,s):
            await ws.send(frame(41,"blue"))
            await send(ws,"media.frame.meta",seq=41,display=7)
            for value, expected in [("finished","GitHub is open in Chrome."),
                                    ("loading","GitHub is loading in Chrome."),
                                    ("selected","The GitHub tab is selected in Chrome."),
                                    ("unexpected","I asked Chrome to open GitHub."),
                                    (None,"I asked Chrome to open GitHub.")]:
                await send(ws,"input.text.append",text="Open GitHub in Chrome")
                c=(await until(ws,"computer.commands"))["cmds"][0]
                obs={"open":"url"}
                if value:
                    obs["chrome_status"]=value
                await send(ws,"computer.command.results",results=[dict(cmd_id=c["cmd_id"],at=1,ok=True,error="",observed=obs)])
                assert (await until(ws,"say"))["text"]==expected
                await until(ws,"task.updated",state="done")
    asyncio.run(run())

def test_inspect_active_controls_and_partial_isolation():
    from skyfall.audio.local_speech import display_partial
    async def run():
        s = session()
        s.local = False
        await s.start("inspect visible controls", user=True)
        s.emit.assert_any_await("browser.inspect", action="controls",field="0")
        flags=[]
        async def decode(pcm):
            flags.append(display_partial.get())
            return "Calculate 3 plus 4"
        s.transcribe=decode
        s.listen=AsyncMock()
        await s.live_start("local:stream")
        live=s.live
        live.feed_audio(b"\x00\x10"*480*55)
        await live.worker
        live.feed_audio(bytes(960*20))
        await live.worker
        assert flags == [True,False] and not display_partial.get()
        s.listen.assert_awaited_once()
        await s.close()
    asyncio.run(run())

def test_spoken_site_and_browser_combination():
    from skyfall.workflows import spoken_browser, mixed_plan
    for site in ("Canva","Photoshop","GitHub","Netflix"):
        line = f"Open {site} and Chrome and calculate 29 times 31."
        plan = mixed_plan(spoken_browser(line))
        assert plan[1].text == site.lower() + " in chrome"
        assert plan[2] == (("local", (("29","times","31"),)),)
    for line in ("Open Canva and Chrome","Open Chess and Chrome and calculate 2 plus 3",
                 "Type Open Canva and Chrome and calculate 29 times 31", "Don't open Canva and Chrome and calculate 5 times 6"):
        assert spoken_browser(line) == line

def test_unfamiliar_launch_does_not_own_calculation():
    from skyfall.workflows import split_launch_math
    assert split_launch_math("Open Feather Studio and calculate 19 times 31.") == ("Open Feather Studio", (("19","times","31"),))
    for line in ("Open Notes then type this and calculate 9 plus 2","Open Mail and calculate the total", "Open Notes if safe and calculate 2 plus 2"):
        assert not split_launch_math(line)

def test_gemini_silent_stream_deadline_and_cleanup():
    from skyfall.providers.gemini import _bounded_events, ProviderError
    async def run():
        closed = asyncio.Event()
        async def idle():
            try:
                yield "first"
                await asyncio.sleep(4)
            finally:
                closed.set()
        it = _bounded_events(idle(), seconds=.01)
        assert await anext(it)=="first"
        try:
            await anext(it)
        except ProviderError as exc:
            assert exc.status==504 and closed.is_set()
        else:
            raise AssertionError
    asyncio.run(run())

def test_named_background_tab_beats_search_and_recall():
    async def run():
        for line,label in [("Close the Anthropic tab.","anthropic"),("Could you close the tab named Anthropic stock price in Chrome?", "anthropic stock price"),("Please close the Home Canva tab","home canva"),("Close the github.com tab","github.com")]:
            s=session()
            s.local=False
            await s.listen(b"",transcript=line)
            s.emit.assert_any_await("apps.close",action="namedTab",names=label)
            assert not s.read_jobs and not s.turn_busy()
            await s.close()
    asyncio.run(run())

def test_no_broad_tab_target():
    from skyfall.workflows import named_tab_close
    for line in ["close all tabs","why can't you close the Anthropic tab","don't close the github tab","close the current tab","close the tabs you opened","close the Canva tab and the GitHub tab","close the tab if prompted","close the other tab","type close the Anthropic tab"]:
        assert not named_tab_close(line),line

def test_local_tab_operations_while_busy():
    async def run():
        s=session()
        s.local=False
        s.job=asyncio.create_task(asyncio.sleep(8))
        for line,action in [("Switch to the Anthropic tab","focusTab"),("Close the Anthropic tab","namedTab")]:
            await s.listen(b"",transcript=line)
            s.emit.assert_any_await("apps.close",action=action,names="anthropic")
        await s.listen(b"",transcript="List my Chrome tabs")
        s.emit.assert_any_await("browser.inspect",action="tabs",field="0")
        assert not s.spoken_queue
        await s.close()
    asyncio.run(run())

def test_busy_mixed_launch_once_and_independent_math():
    async def run():
        s=session()
        s.local=False
        s.start_instant=Mock()
        event=asyncio.Event()
        s.job=asyncio.create_task(event.wait())
        await s.listen(b"",transcript="Open Canva in Chrome and calculate 29 times 31")
        await asyncio.gather(*s.read_jobs)
        assert any("899" in str(c) for c in s.emit.await_args_list),s.emit.await_args_list
        assert not s.start_instant.called and len(s.spoken_queue)==1
        event.set()
        await asyncio.wait_for(s.spoken_runner,1)
        s.start_instant.assert_called_once()
        assert not s.spoken_queue
        await s.close()
    asyncio.run(run())

def test_live_tab_intent_before_generic_open():
    from skyfall.audio.handsfree import spoken_request
    from skyfall import workflows
    assert workflows.tab_operation(spoken_request("Switch to the Photoshop tab."))==("focusTab","photoshop")
    assert workflows.tab_operation(spoken_request("Sho my Chrome tabs."))==("list","")
    assert not workflows.tab_operation(spoken_request("Do not close the Photoshop tab."))

def test_live_tab_series_through_endpoint():
    async def run():
        s=session()
        s.local=False
        s.transcribe=AsyncMock(side_effect=["Switch to the Photoshop tab.","Close the Anthropic tab.","Show my Chrome tabs.","Close the Orchard minutes tab."])
        await s.live_start("local:stream")
        live=s.live
        for _ in range(4):
            live.feed_audio(b"\x00\x08"*480*14 + bytes(960*32))
            await live.worker
        actions=[c.kwargs.get('action') for c in s.emit.await_args_list if c.args[0] in ('apps.close','browser.inspect')]
        assert actions==['focusTab','namedTab','tabs','namedTab'], actions
        await s.live_stop()
        await s.close()
    asyncio.run(run())

def test_tab_voice_variations():
    from skyfall.audio.handsfree import spoken_request
    from skyfall.workflows import tab_operation
    assert tab_operation(spoken_request("Could you switch to the photo shop tap?"))==("focusTab","photoshop")
    assert tab_operation(spoken_request("Go back to the Orchard minutes tab."))==("focusTab","orchard minutes")
    assert not tab_operation(spoken_request("Close this table"))
    assert not tab_operation(spoken_request("Close the Orchard tap"))

def test_api_status_local(monkeypatch):
    from skyfall.providers.gemini import GeminiProvider
    import time
    monkeypatch.setattr(GeminiProvider,"_search_resume",time.monotonic()+30)
    async def run():
        s=session()
        await s.start("Check API status",user=True)
        assert any("429" in str(c) and "billing" in str(c) for c in s.emit.await_args_list)
        assert not s.turn_busy()
        await s.close()
    asyncio.run(run())


def test_live_spoken_alphabet_class_switches_symbol(monkeypatch):
    from skyfall import public_lookup

    async def run():
        s = session()
        s.local = False
        s.cfg.provider = "gemini:example"
        s.require_key = Mock()
        monkeypatch.setattr("skyfall.server.session.get_provider", lambda *args: object())
        s.recall_enabled = True
        s.transcribe = AsyncMock(side_effect=[
            "What is the stock price of Anthropic?",
            "G O O G L, A class.",
            "Google Class C.",
        ])
        lookup = AsyncMock(side_effect=[
            "ANT · USD 147", "GOOGL · USD 291", "GOOG · USD 287",
        ])
        monkeypatch.setattr(public_lookup, "lookup", lookup)
        await s.live_start("local:stream")
        for _ in range(3):
            s.live.feed_audio(b"\x00\x08" * 480 * 14 + bytes(960 * 32))
            await s.live.worker
            await asyncio.gather(*s.read_jobs)
        assert [public_lookup.target(c.args[0]) for c in lookup.await_args_list] == [
            ("quote", "Anthropic"), ("quote", "GOOGL"), ("quote", "GOOG"),
        ]
        await s.close()

    asyncio.run(run())


def test_local_editable_queue_replaces_next_and_refuses_stale_edits():
    async def run():
        s = session()
        first_started = asyncio.Event()
        release_first = asyncio.Event()
        s.local = False

        async def start(text, *, user):
            assert user
            if text == "First":
                s.job = asyncio.create_task(release_first.wait())
                first_started.set()
        s.start = AsyncMock(side_effect=start)
        await s.live_start("local:stream")
        live = s.live
        try:
            await live.edit_panel_queue("queue", items=["First", "Second", "Third"])
            await asyncio.wait_for(first_started.wait(), 1)
            await live.edit_panel_queue("replace_next", expected="Second", text="Updated second")
            try:
                await live.edit_panel_queue("replace_next", expected="Second", text="Stale edit")
            except ValueError:
                pass
            else:
                raise AssertionError("stale queue edit was accepted")
            assert list(live.panel_pending) == ["Updated second", "Third"]
            release_first.set()
            await asyncio.wait_for(live.panel_worker, 1)
            assert [call.args[0] for call in s.start.await_args_list] == ["First", "Updated second", "Third"]
        finally:
            await s.close()
    asyncio.run(run())


def test_local_queue_stop_cancels_running_work_and_drops_the_rest():
    async def run():
        import json
        s = session()
        started = asyncio.Event()

        async def start(text, *, user):
            s.job = asyncio.create_task(asyncio.Event().wait())
            started.set()
        s.start = AsyncMock(side_effect=start)
        await s.live_start("local:stream")
        try:
            await s.receive(json.dumps({
                "type": "live.enqueue", "data": {"op": "queue", "items": ["First", "Second"]},
            }))
            await asyncio.wait_for(started.wait(), 1)
            await s.receive(json.dumps({"type": "live.enqueue", "data": {"op": "stop"}}))
            assert s.job.cancelled()
            assert s.live.panel_worker.done()
            assert not s.live.panel_pending and not s.live.panel_running
            s.start.assert_awaited_once()
            s.emit.assert_any_await("live.queue", running="", pending=[], note="Stopped")
        finally:
            await s.close()
    asyncio.run(run())
