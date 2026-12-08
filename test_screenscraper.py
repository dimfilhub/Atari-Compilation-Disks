"""Self-check for screenscraper (run: python test_screenscraper.py)."""
import json
import tempfile
from pathlib import Path

from screenscraper import QuotaError, ScreenScraper, ScreenScraperError, best_match, clean_title, dev_credentials, normalise, swap_numerals

GAME = {
    "id": "7", "noms": [{"region": "eu", "text": "Rick Dangerous"}],
    "synopsis": [{"langue": "fr", "text": "Bonjour"}, {"langue": "en", "text": "Hello"}],
    "dates": [{"region": "eu", "text": "1989-05-01"}], "genres": [{"noms": [{"langue": "en", "text": "Platform"}]}],
    "developpeur": {"text": "Core Design"}, "editeur": {"text": "Firebird"}, "joueurs": {"text": "1"}, "note": {"text": "14"},
    "medias": [{"type": "box-2D", "region": "eu", "url": "https://x/box?devid=SECRET"},
               {"type": "ss", "region": "wor", "url": "https://x/ss?devid=SECRET"}],
}
calls = []


def fake(url):
    calls.append(url)
    if "jeuRecherche" in url:
        return json.dumps({"response": {"jeux": [{"id": "9", "noms": [{"text": "Rick Dangerous 2"}]}, GAME]}}).encode()
    if "jeuInfos" in url:
        return json.dumps({"response": {"jeu": GAME}}).encode()
    if "ssuserInfos" in url:
        return json.dumps({"response": {"ssuser": {"id": "me", "requeststoday": "3", "maxrequestsperday": "20000"}}}).encode()
    return b"PICTURE"


assert normalise("The Rick-Dangerous!") == "rick dangerous"
assert best_match("RICK DANGEROUS", [GAME]) is GAME and best_match("Elite", [GAME]) is None
with tempfile.TemporaryDirectory() as tmp:
    scraper = ScreenScraper(tmp, ("dev", "pw"), fetch=fake, pause=0)
    details = scraper.lookup("Rick Dangerous")
    assert (details["title"], details["year"], details["genre"], details["synopsis"]) == ("Rick Dangerous", "1989", "Platform", "Hello")
    assert (Path(tmp) / details["image"]).read_bytes() == b"PICTURE" and "SECRET" not in "".join(p.read_text() for p in Path(tmp).glob("*.json"))
    count = len(calls)
    assert scraper.lookup("rick dangerous") == details and len(calls) == count  # served from the cache
    assert scraper.check_login().startswith("Signed in as me")

    def nothing(url):
        raise LookupError("not found")
    missing = ScreenScraper(tmp, ("dev", "pw"), fetch=nothing, pause=0)
    assert missing.lookup("Zzz Unknown") == {} and missing.cached("Zzz Unknown") == {}  # a miss is remembered

    def limited(url):
        raise QuotaError("limit")
    try:
        ScreenScraper(tmp, ("dev", "pw"), fetch=limited, pause=0).lookup("Other Game")
        raise SystemExit("quota error expected")
    except ScreenScraperError:
        assert ScreenScraper(tmp, ("dev", "pw")).cached("Other Game") is None  # nothing cached on failure
    assert dev_credentials(tmp) is None
    (Path(tmp) / "dev_credentials.json").write_text('{"devid": "a", "devpassword": "b"}')
    assert dev_credentials(tmp) == ("a", "b")

assert normalise("Space Quest II") == normalise("Space Quest 2") and normalise("Pang X") != normalise("Pang 10")
assert clean_title("DOCS:- INTO THE EAGLES NEST") == "INTO THE EAGLES NEST" and clean_title("DOCS FOR UTOPIA") == "UTOPIA"
assert clean_title("Indiana Jones III (B)") == "Indiana Jones III" and clean_title("DOCS") == "DOCS" and clean_title("Docs Rule") == "Docs Rule"
assert swap_numerals("Space Quest II") == "Space Quest 2" and swap_numerals("Space Quest 2") == "Space Quest II" and swap_numerals("Elite") is None
# real-world cases seen on ScreenScraper
def names(*texts):
    return {"id": "1", "noms": [{"text": text} for text in texts]}
assert best_match("1943", [names("1943 - The Battle Of Midway", "1943 : The Battle of Midway")])
assert best_match("Into the eagles nest", [names("Into The Eagle's Nest")]) and not best_match("Elite", [names("Elite 2")])
asked = []

def only_when_found(url):
    asked.append(url)
    if "jeuInfos" in url:
        return json.dumps({"response": {"jeu": GAME}}).encode()
    found = [{}]  # an empty search answers a list with one empty entry
    if "systemeid" not in url and "Pacmania" in url:
        found = [names("Pacmania"), names("Pacmania", "Pac-mania")]  # only one of the systems spells it with a hyphen
    if "recherche=Pac-mania&" in url + "&" and "systemeid" in url:
        found = [names("Pac-Mania")]
    if "Into+the+eagle&" in url + "&":
        found = [names("Into The Eagle's Nest")]
    return json.dumps({"response": {"jeux": found}}).encode()


with tempfile.TemporaryDirectory() as tmp:
    scraper = ScreenScraper(tmp, ("dev", "pw"), fetch=only_when_found, pause=0)
    assert scraper.lookup("Pacmania")["title"] == "Rick Dangerous" and "recherche=Pac-mania" in asked[2] and "systemeid" in asked[2]  # spelling borrowed from another system
    asked.clear()
    assert scraper.lookup("Into the eagles nest") and len(asked) == 4  # title, shortened title, details, picture
    asked.clear()
    assert scraper.lookup("DOCS:- Into the eagles nest (B)") and "recherche=Into+the+eagle&" in asked[1] + "&"  # prefix and marker dropped
    assert scraper.lookup("Nothing Known Here") == {}
    old = json.loads(scraper.path("Nothing Known Here").read_text())
    old["version"] = 1
    scraper.path("Nothing Known Here").write_text(json.dumps(old))
    assert scraper.cached("Nothing Known Here") is None  # a miss from older matching is searched again
print("ok")
