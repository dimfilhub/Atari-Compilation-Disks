"""Game details from ScreenScraper (https://www.screenscraper.fr), looked up on demand and cached on disk.

The developer login is shipped with the app (see `dev_credentials`); the user may add their own
ScreenScraper account for bigger quotas. Image URLs returned by the API contain the logins, so they are
never stored: the picture is downloaded at once and only the file is kept.
"""

import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path

from updates import _ssl_context

API = "https://api.screenscraper.fr/api2/"
SOFTNAME = "AtariCompDisksPlayer"
ATARI_ST_ID = 42  # systemesListe.php
CREDENTIALS_NAME = "dev_credentials.json"
MIN_MATCH = 0.85  # how alike two titles must be to count as the same game
MATCHING_VERSION = 3  # raise it when matching improves, so remembered misses are searched again
RETRY_MISSING_AFTER = 30 * 86400  # seconds before a "not found" title is searched again
PAUSE = 1.2  # seconds between requests, to stay inside the per-minute quota
TIMEOUT = 15
LANGUAGES = ("en", "fr", "de")
REGIONS = ("wor", "eu", "us", "uk", "ss")


class ScreenScraperError(Exception):
    """The service could not answer; the message is fit to show to the user."""


class QuotaError(ScreenScraperError):
    """The daily or per-minute limit is used up."""


def dev_credentials(directory):
    """`(devid, devpassword)` from the environment or `dev_credentials.json` in `directory`, else None."""
    devid, password = os.environ.get("SCREENSCRAPER_DEVID"), os.environ.get("SCREENSCRAPER_DEVPASSWORD")
    if not (devid and password):
        try:
            data = json.loads((Path(directory) / CREDENTIALS_NAME).read_text(encoding="utf-8"))
            devid, password = data["devid"], data["devpassword"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
    return (devid, password) if devid and password else None


def http_get(url):
    """The body of `url`; raises ScreenScraperError with a readable message on any failure."""
    request = urllib.request.Request(url, headers={"User-Agent": SOFTNAME})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT, context=_ssl_context()) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        status = error.code
        error.close()
        if status in (429, 430):
            raise QuotaError("ScreenScraper's limit is used up for now. Try again later or tomorrow.") from error
        if status == 404:
            raise LookupError("not found") from error
        if status == 401:
            raise ScreenScraperError("ScreenScraper is closed to some accounts right now "
                                     "(it limits access when busy). Try again later.") from error
        if status == 403:
            raise ScreenScraperError("ScreenScraper refused the login.") from error
        raise ScreenScraperError(f"ScreenScraper answered with error {status}.") from error
    except (urllib.error.URLError, OSError) as error:
        raise ScreenScraperError("Could not reach ScreenScraper.") from error


# Roman numerals that are unlikely to be anything else; I, V and X are left alone ("I, Ludicrous", "Pang X").
ROMAN = {"ii": "2", "iii": "3", "iv": "4", "vi": "6", "vii": "7", "viii": "8", "ix": "9"}
ARABIC = {number: roman.upper() for roman, number in ROMAN.items()}


def normalise(title):
    """A title reduced to lower-case letters and digits, so punctuation, a leading "The" and "II" or "2" do not matter."""
    text = re.sub(r"[^a-z0-9]+", " ", re.sub(r"['\u2019]", "", title.casefold())).strip()
    return " ".join(ROMAN.get(word, word) for word in re.sub(r"^the ", "", text).split())


def clean_title(title):
    """The game's own title: without a leading "DOCS:-" / "DOCS FOR" and a trailing "(B)" disk marker."""
    text = re.sub(r"\s*\([^)]*\)$", "", re.sub(r"^docs\s*(for\b|:-?|-)\s*", "", title.strip(), flags=re.I)).strip()
    return text or title


def swap_numerals(title):
    """The title with Roman numerals written as digits, or digits as Roman numerals; None if it has neither."""
    words = title.split()
    for table in (ROMAN, ARABIC):
        if any(word.casefold() in table for word in words):
            return " ".join(table.get(word.casefold(), word) for word in words)
    return None


def closeness(title, game):
    """How alike `title` and the most similar name of an API game are, from 0 to 1."""
    wanted = normalise(title)
    best = 0.0
    for name in game_names(game):
        other = normalise(name)
        same = wanted.replace(" ", "") == other.replace(" ", "")  # "Pacmania" is "Pac-Mania"; "Elite" is not "Elite 2"
        best = max(best, 1.0 if same else SequenceMatcher(None, wanted, other).ratio())
    return best


def close_matches(title, candidates):
    """The candidate games (API dicts) close enough to `title` to be the same game."""
    return [game for game in candidates if closeness(title, game) >= MIN_MATCH]


def best_match(title, candidates):
    """The candidate game most like `title`, or None if none is close enough."""
    return max(close_matches(title, candidates), key=lambda game: closeness(title, game), default=None)


def game_names(game):
    """Every title the API lists for a game."""
    names = game.get("noms")
    full = [entry["text"] for entry in names if isinstance(entry, dict) and entry.get("text")] if isinstance(names, list) else []
    # "1943 - The Battle of Midway" is also known as plain "1943" on a compilation menu
    return full + [re.split(r"\s+[-:]\s+|:\s+", name, maxsplit=1)[0] for name in full]


def pick(entries, key="text", preferred=LANGUAGES, field="langue"):
    """The text of the entry in the most preferred language (or region) that exists, else the first one."""
    if not isinstance(entries, list):
        return ""
    entries = [entry for entry in entries if isinstance(entry, dict) and entry.get(key)]
    for wanted in preferred:
        for entry in entries:
            if entry.get(field) == wanted:
                return entry[key]
    return entries[0][key] if entries else ""


def summarise(game):
    """The few fields the app shows, taken from an API game."""
    dates = pick(game.get("dates"), field="region", preferred=REGIONS)
    genre = ""
    for entry in game.get("genres") or []:
        genre = pick(entry.get("noms"))
        if genre:
            break
    rating = (game.get("note") or {}).get("text", "")
    return {
        "title": pick(game.get("noms"), field="region", preferred=REGIONS),
        "year": dates[:4],
        "genre": genre,
        "developer": (game.get("developpeur") or {}).get("text", ""),
        "publisher": (game.get("editeur") or {}).get("text", ""),
        "players": (game.get("joueurs") or {}).get("text", ""),
        "rating": rating,  # out of 20
        "synopsis": pick(game.get("synopsis")),
    }


def image_url(game):
    """URL of the best picture of a game (in-game screenshot first, then the box), or None."""
    media = [entry for entry in game.get("medias") or [] if isinstance(entry, dict) and entry.get("url")]
    for kind in ("ss", "box-2D", "sstitle"):
        of_kind = [entry for entry in media if entry.get("type") == kind]
        for region in REGIONS:
            for entry in of_kind:
                if entry.get("region") == region:
                    return entry["url"]
        if of_kind:
            return of_kind[0]["url"]
    return None


class ScreenScraper:
    """Looks up games and keeps every answer (and every miss) in `directory`."""
    def __init__(self, directory, dev, user="", password="", fetch=http_get, clock=time.time, pause=PAUSE):
        """`dev` is `(devid, devpassword)`; `user` and `password` are the optional personal account."""
        self.directory = Path(directory)
        self.dev, self.user, self.password = dev, user, password
        self.fetch, self.clock, self.pause = fetch, clock, pause
        self.lock = threading.Lock()
        self.last_request = 0.0

    def url(self, page, **parameters):
        """The API address for `page`; contains the logins, so never log or store it."""
        query = {"devid": self.dev[0], "devpassword": self.dev[1], "softname": SOFTNAME, "output": "json", **parameters}
        if self.user and self.password:
            query.update(ssid=self.user, sspassword=self.password)
        return API + page + "?" + urllib.parse.urlencode(query)

    def request(self, page, **parameters):
        """The `response` part of an API answer; LookupError when the game is unknown."""
        with self.lock:  # one request at a time, spaced out
            wait = self.last_request + self.pause - self.clock()
            if wait > 0:
                time.sleep(wait)
            try:
                body = self.fetch(self.url(page, **parameters))
            finally:
                self.last_request = self.clock()
        try:
            return json.loads(body)["response"]
        except (ValueError, KeyError, TypeError) as error:
            if b"quota" in body.lower():
                raise QuotaError("ScreenScraper's limit is used up for now. Try again later or tomorrow.") from error
            raise LookupError("not found") from error

    def check_login(self):
        """Describe the signed-in account and its quota, for the Settings dialog."""
        try:
            user = self.request("ssuserInfos.php")["ssuser"]
        except (LookupError, TypeError) as error:
            raise ScreenScraperError("ScreenScraper did not recognise this login.") from error
        return f"Signed in as {user.get('id', self.user)}: {user.get('requeststoday', '?')} of {user.get('maxrequestsperday', '?')} requests used today."

    def path(self, title, suffix=".json"):
        """The cache file for `title`."""
        return self.directory / (hashlib.sha1(normalise(title).encode()).hexdigest()[:16] + suffix)

    def cached(self, title):
        """The saved details of `title`, `{}` for a recent miss, or None when it must be looked up."""
        try:
            data = json.loads(self.path(title).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        if data.get("missing"):  # misses saved by an older matching are tried again
            return {} if data.get("version") == MATCHING_VERSION and self.clock() - data.get("checked", 0) < RETRY_MISSING_AFTER else None
        return data

    def lookup(self, title):
        """Details of `title` as a dict (with an "image" file name when there is a picture), or `{}` if unknown.

        Raises ScreenScraperError (QuotaError for limits) when the service cannot answer; nothing is cached then.
        """
        known = self.cached(title)
        if known is not None:
            return known
        details = {}
        try:
            game = self.find_game(title)
            if game and game.get("id"):
                game = self.request("jeuInfos.php", gameid=game["id"])["jeu"]
                details = summarise(game)
                details["image"] = self.save_image(title, image_url(game))
        except LookupError:
            details = {}
        saved = details or {"missing": True, "checked": self.clock(), "version": MATCHING_VERSION}
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            self.path(title).write_text(json.dumps(saved), encoding="utf-8")
        except OSError:
            pass  # an unwritable cache only means the next click asks again
        return details

    def search(self, query, system):
        """The games ScreenScraper finds for `query` on one system (or on any, when `system` is None)."""
        try:
            found = self.request("jeuRecherche.php", recherche=query, **({"systemeid": system} if system else {})).get("jeux")
        except LookupError:
            return []
        return [entry for entry in found or [] if isinstance(entry, dict) and entry.get("id")]

    def find_game(self, title):
        """The Atari ST game for `title`, or a same-named game from another system, or None.

        The search only matches whole words ("Eagles" does not find "Eagle's", "Pacmania" not "Pac-Mania"), so
        after a miss the app tries a shortened title, then borrows the spellings other systems use for the game.
        """
        title = clean_title(title)
        words = title.split()
        queries = [title] + [query for query in (swap_numerals(title), " ".join(words[:-1]).rstrip("sS") if len(words) > 2 else None) if query]
        for query in queries:
            game = best_match(title, self.search(query, ATARI_ST_ID))
            if game:
                return game
        elsewhere = close_matches(title, self.search(title, None))
        tried = {normalise(query) for query in queries}
        spellings = [name for game in elsewhere for name in game_names(game) if normalise(name) not in tried]
        for name in list(dict.fromkeys(spellings))[:2]:
            game = best_match(title, self.search(name, ATARI_ST_ID))
            if game:
                return game
        return max(elsewhere, key=lambda game: closeness(title, game), default=None)

    def save_image(self, title, url):
        """Download the picture at `url` next to the cache entry and return its file name ("" if none)."""
        if not url:
            return ""
        try:
            data = self.fetch(url)
        except (ScreenScraperError, LookupError):
            return ""  # the text is still worth keeping
        target = self.path(title, ".img")
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        except OSError:
            return ""
        return target.name
