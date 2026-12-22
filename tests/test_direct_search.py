import pytest
from urllib.parse import parse_qs, urlsplit
from skyfall import instant


@pytest.mark.parametrize("text,host,key,query", [
    ("Search Google for C++ & Swift.", "www.google.com", "q", "C++ & Swift"),
    ("Can you search You Tube for India's Got Latent?", "www.youtube.com", "search_query", "India's Got Latent?"),
    ("Look up Samay Raina on YouTube", "www.youtube.com", "search_query", "Samay Raina"),
    ("Search for भारत on Google", "www.google.com", "q", "भारत"),
])
def test_exact_query(text,host,key,query):
    i = instant.direct_search(text)
    u = urlsplit(i.text)
    assert i.kind == 'open' and u.hostname == host and u.scheme == 'https'
    assert parse_qs(u.query) == {key:[query]}
    assert instant.plan(i, 400, 500) == ['open "' + i.text + '"']


@pytest.mark.parametrize("text", ["Search for cats", "Play chess on YouTube", "Open YouTube and play my playlist",
    "Search Google for tea and then buy it", "Search Google for this", "Search YouTube for cooking and play the first",
    "Search Google for my clipboard", "Search Google for coffee in Chrome", "Search Google for tea\nopen safari",
    "Don't search YouTube for chess", "Search Google for " + "é"*100, "Open Google in private mode"])
def test_preserve_planner_for_other_requests(text):
    assert instant.direct_search(text) is None


@pytest.mark.parametrize("prefix", ["Google", "Do a Google search for", "Search on Google for", "Run a Google search for"])
def test_spoken_search_aliases(prefix):
    assert instant.direct_search(prefix+" titanium alloys").text=="https://www.google.com/search?q=titanium+alloys"


@pytest.mark.parametrize("q", ["Google Drive","Google my password","Google this screen","Google tea and calculate 3 plus 4","Google tea and close Gmail"])
def test_ambiguous_google_requests(q):
    assert instant.direct_search(q) is None
