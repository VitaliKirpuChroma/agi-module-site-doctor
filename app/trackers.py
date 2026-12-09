"""The trackers and consent tools Site Doctor knows: the domains their scripts load from, signatures in inline code, and the cookies they set."""

from typing import Iterable, List, Set
from urllib.parse import urlsplit

TRACKERS = [
    ("Google Analytics", ("google-analytics.com", "analytics.google.com", "googletagmanager.com/gtag/js"),
     ("gtag('config'", 'gtag("config"', "ga('create'", "google-analytics.com/analytics.js"), ("_ga", "_gid", "_gat")),
    ("Google Tag Manager", ("googletagmanager.com/gtm.js", "googletagmanager.com/ns.html"), ("gtm.start", "'GTM-", '"GTM-'), ()),
    ("Google Ads", ("googleadservices.com", "doubleclick.net", "googlesyndication.com", "adservice.google."),
     ("'AW-", '"AW-'), ("_gcl_au", "_gcl_aw")),
    ("Meta Pixel", ("connect.facebook.net", "facebook.com/tr"), ("fbq('init'", 'fbq("init"'), ("_fbp", "_fbc")),
    ("Hotjar", ("hotjar.com",), ("hjid:", "static.hotjar.com"), ("_hj",)),
    ("Microsoft Clarity", ("clarity.ms",), ("clarity.ms/tag",), ("_clck", "_clsk")),
    ("LinkedIn Insight", ("snap.licdn.com", "px.ads.linkedin.com"), ("_linkedin_partner_id",), ("li_sugr", "bcookie", "lidc")),
    ("TikTok Pixel", ("analytics.tiktok.com",), ("ttq.load",), ("_ttp",)),
    ("X (Twitter) Pixel", ("static.ads-twitter.com", "analytics.twitter.com"), ("twq('init'", "twq('config'"), ("personalization_id",)),
    ("Pinterest Tag", ("s.pinimg.com/ct", "ct.pinterest.com"), ("pintrk('load'",), ("_pin_unauth", "_pinterest_ct")),
    ("Snap Pixel", ("sc-static.net",), ("snaptr('init'",), ("_scid",)),
    ("Bing Ads (UET)", ("bat.bing.com",), ("uetq",), ("_uetsid", "_uetvid")),
    ("Reddit Pixel", ("redditstatic.com/ads",), ("rdt('init'",), ("_rdt_uuid",)),
    ("Yandex Metrica", ("mc.yandex.ru", "mc.yandex.com"), ("mc.yandex.ru/metrika",), ("_ym_",)),
    ("HubSpot", ("js.hs-scripts.com", "js.hs-analytics.net", "js.hsforms.net", "js.hs-banner.com"), (), ("__hstc", "hubspotutk", "__hssc")),
    ("Segment", ("cdn.segment.com",), ("analytics.load(",), ("ajs_",)),
    ("Mixpanel", ("cdn.mxpnl.com", "mixpanel.com"), ("mixpanel.init(",), ("mp_",)),
    ("Amplitude", ("cdn.amplitude.com", "amplitude.com/libs"), ("amplitude.getInstance()",), ("amp_",)),
    ("Heap", ("cdn.heapanalytics.com", "heapanalytics.com"), ("heap.load(",), ("_hp2_",)),
    ("FullStory", ("fullstory.com",), ("_fs_org",), ("fs_uid",)),
    ("Matomo", ("matomo.js", "piwik.js", "matomo.cloud"), ("_paq.push",), ("_pk_id", "_pk_ses")),
    ("Intercom", ("widget.intercom.io", "js.intercomcdn.com"), ("intercomSettings",), ("intercom-",)),
    ("Criteo", ("static.criteo.net", "criteo.com"), (), ("cto_",)),
    ("Taboola", ("cdn.taboola.com",), ("_tfa.push",), ("t_gid",)),
    ("Outbrain", ("widgets.outbrain.com", "amplify.outbrain.com"), (), ("obuid",)),
    ("Quantcast", ("quantserve.com",), ("_qevents",), ("__qca",)),
    ("Adobe Analytics", ("omtrdc.net", "2o7.net", "demdex.net", "adobedtm.com"), (), ("s_cc", "s_vi", "AMCV_")),
    ("Mouseflow", ("cdn.mouseflow.com",), ("_mfq",), ("mf_",)),
    ("Crazy Egg", ("script.crazyegg.com",), (), ("_ceir", "is_returning")),
    ("Lucky Orange", ("luckyorange.com", "luckyorange.net"), (), ("_lo_",)),
    ("Smartlook", ("smartlook.com",), ("smartlook('init'",), ()),
    ("Plausible", ("plausible.io/js",), (), ()),
]
CONSENT = ("cookiebot.com", "cookielaw.org", "onetrust.com", "cookieyes.com", "usercentrics.eu", "klaro", "osano.com",
           "iubenda.com", "termly.io", "didomi.io", "complianz", "cookieconsent", "consensu.org", "consentmanager.net",
           "trustarc.com", "cookie-script.com", "borlabs", "cookiefirst.com", "gdpr-cookie", "civicuk.com",
           "tarteaucitron", "cookiehub", "silktide")
PRIVACY_FRIENDLY = {"Plausible", "Matomo"}
SESSION = ("sess", "sid", "auth", "token", "login", "jwt", "connect.sid", "phpsessid", "jsessionid",
           "asp.net_sessionid", "laravel_session", "remember")


def from_urls(urls: Iterable[str]) -> Set[str]:
    found: Set[str] = set()
    for url in urls:
        low = (url or "").lower()
        if not low:
            continue
        if low.startswith("//"):
            low = "https:" + low
        parts = urlsplit(low)
        target = (parts.hostname or "") + parts.path
        for name, domains, _, _ in TRACKERS:
            if any(d in target for d in domains):
                found.add(name)
    return found


def from_code(texts: Iterable[str]) -> Set[str]:
    found: Set[str] = set()
    for text in texts:
        if not text:
            continue
        for name, _, signatures, _ in TRACKERS:
            if any(sig in text for sig in signatures):
                found.add(name)
    return found


def from_cookies(names: Iterable[str]) -> List[str]:
    found: List[str] = []
    for cookie in names:
        for name, _, _, prefixes in TRACKERS:
            if name in PRIVACY_FRIENDLY:
                continue
            if any(cookie == p or cookie.startswith(p) for p in prefixes):
                found.append(f"{cookie} ({name})")
                break
    return found


def consent_tool(urls: Iterable[str], texts: Iterable[str]) -> bool:
    for value in list(urls) + list(texts):
        low = (value or "").lower()
        if any(c in low for c in CONSENT):
            return True
    return False


def is_session_cookie(name: str) -> bool:
    low = name.lower()
    return any(s in low for s in SESSION)
