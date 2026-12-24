"""What the Mac reads on the screen, and finding what the user names there."""
import pytest

from skyfall import sight, spoken

YOUTUBE = [("Custom feed", 270, 218, 80, 18), ("G2 THUNDER | Adivi Sesh | Emraan Hashmi | Wamiqa", 278, 520, 350, 20),
           ("Gabbi | Vinay Sirigineedi | PMF, AAA & AK", 278, 540, 270, 20), ("Varanasi: Rana Kumbha (Audio) |Mahesh Babu", 722, 520, 300, 20),
           ("Marvel's Iron Man | Official Reveal Trailer", 1158, 520, 270, 20), ("Music", 424, 218, 36, 18)]


def screen(rows=YOUTUBE, now=10.0, s=None):
    s = s or sight.Sight()
    s.receive({"frame_seq": 1, "frame": [1568, 1015], "text": [dict(zip("sxywh", r)) for r in rows]}, now)
    return s


@pytest.mark.parametrize("said, title", [
    ("play the Imran Hashmi video", "G2 THUNDER"), ("play the imraan hashmi one in the top left corner", "G2 THUNDER"),
    ("can you play the Iron Man trailer", "Marvel"), ("please play the video by Mahesh Babu", "Varanasi"), ("play the Vinay Sirigineedi video", "G2 THUNDER"),
])
def test_a_video_on_the_screen_is_found_also_when_speech_spelled_it_another_way(said, title):
    assert screen().find(sight.play_request(said))[0][0].startswith(title)


@pytest.mark.parametrize("said", ["play the Shah Rukh Khan video", "play the Batman trailer"])
def test_what_is_not_there_is_not_found(said):
    assert not screen().find(sight.play_request(said))


@pytest.mark.parametrize("said", ["play some music", "play the video", "press enter", "click here", "press command t"])
def test_a_request_without_a_name_is_not_looked_for(said):
    assert not sight.play_request(said) and not sight.press_request(said)


def test_what_went_by_is_remembered_for_a_while_and_flicker_is_not():
    s = screen(now=0.0)
    screen(YOUTUBE[1:] + [("Sale ends in 5 minutes", 5, 5, 50, 9)], now=5.0, s=s)
    screen(YOUTUBE[1:], now=5.2, s=s)
    text = s.report(6.0)
    assert '6 s ago gone' not in text and '1 s ago gone: "Custom feed"' in text and "Sale" not in text
    assert "Emraan Hashmi" in text and not s.report(60.0)
    screen(YOUTUBE[1:], now=5 + sight.KEEP_IDLE_S + 1, s=s)
    assert "gone" not in s.report(5 + sight.KEEP_IDLE_S + 1)


def test_secrets_are_left_out_of_what_a_model_gets():
    assert "hunter" not in screen([("password: hunter2", 1, 1, 9, 9), ("Hello", 1, 30, 9, 9)]).report(10.0)


@pytest.mark.parametrize("said, seconds, name", [
    ("play it from 1 minute 10 seconds", 70, ""), ("play it from one minute ten seconds", 70, ""), ("Play it from 1:10.", 70, ""),
    ("the trailer that you opened, I want you to set it to 1 minute 10 seconds", 70, ""), ("start it from the beginning", 0, ""),
    ("play it from minute 1 10", None, ""), ("go to 2 minutes 30", 150, ""), ("can you skip to 2:30", 150, ""), ("set the video to one minute twenty five", 85, ""),
    ("play the Dune trailer from 1:10", 70, "dune"), ("start from 45 seconds", 45, ""), ("jump to one hour two minutes", 3720, ""),
])
def test_a_moment_in_a_video_is_understood_without_a_model(said, seconds, name):
    assert spoken.moment(said) == (None if seconds is None else (seconds, name))
    if seconds is not None and not name:
        assert spoken.understand(said).control == "seek_to" and spoken.understand(said).value == str(seconds)


@pytest.mark.parametrize("said", ["set a timer to 1 minute 10 seconds", "remind me at 2:30", "move the meeting to 2:30", "set the volume to 10", "open the door at 5",
                                  "wake me at 7:30", "go to 5 star hotels", "send it to 10 people", "play the next song"])
def test_other_times_are_not_a_video(said):
    assert spoken.moment(said) is None


@pytest.mark.parametrize("said, name", [("Play the Imran Hashmi video", True), ("play the dune trailer", True), ("play the holiday video in my downloads folder", False),
                                        ("play blinding lights", False), ("play the Friends video on Netflix", False), ("play the video", False)])
def test_a_named_video_is_youtube_unless_another_place_is_named(said, name):
    assert bool(sight.video_request(said)) == name


def test_a_channel_is_not_its_video_and_the_old_video_is_not_the_new_one():
    assert not sight.is_title("Gordon Ramsay", "Gordon Ramsay") and sight.is_title("Gordon Ramsay", "I Cooked Against Gordon Ramsay")
    assert sight.same_title("I Cooked Against Gordon Ramsay - YouTube", "I Cooked Against Gordon Ramsay 23 minutes")
    assert not sight.same_title("Gordon Ramsay Can't Stop Laughing", "I Cooked Against Gordon Ramsay 23 minutes")
