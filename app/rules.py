"""The catalogue of checks: each rule's category, severity, title and the plain-language fix a person can hand to their developer."""

from dataclasses import dataclass
from typing import Dict

CATEGORIES = ("seo", "accessibility", "links", "security", "privacy", "performance")
LABELS = {"seo": "SEO", "accessibility": "Accessibility", "links": "Links", "security": "Security",
          "privacy": "Privacy", "performance": "Performance"}
SEVERITIES = ("critical", "error", "warning", "notice")
WEIGHTS = {"critical": 40.0, "error": 12.0, "warning": 5.0, "notice": 1.5}
CATEGORY_WEIGHTS = {"seo": 1.0, "accessibility": 1.0, "links": 1.0, "security": 1.2, "privacy": 0.8, "performance": 0.8}


@dataclass(frozen=True)
class Rule:
    id: str
    category: str
    severity: str
    title: str
    fix: str
    site: bool = False


_ALL = [
    Rule("seo.title_missing", "seo", "error", "Page has no title",
         "Add a <title> in the <head> that says what the page is about in 50-60 characters, with the main keyword first and the brand last."),
    Rule("seo.title_length", "seo", "notice", "Title too short or too long",
         "Keep titles between 15 and 65 characters so search results show them whole and they still say what the page offers."),
    Rule("seo.title_duplicate", "seo", "warning", "Same title on several pages",
         "Give every page its own title. Pages with the same title compete with each other in search results."),
    Rule("seo.description_missing", "seo", "warning", "No meta description",
         "Add <meta name=\"description\" content=\"...\"> with one or two sentences (70-160 characters) that make people want to click."),
    Rule("seo.description_length", "seo", "notice", "Meta description too short or too long",
         "Write 70-160 characters: shorter ones waste the space in search results, longer ones are cut off."),
    Rule("seo.description_duplicate", "seo", "notice", "Same meta description on several pages",
         "Write a description for each page; search engines ignore repeated ones and write their own."),
    Rule("seo.h1_missing", "seo", "warning", "No main heading (h1)",
         "Give the page exactly one <h1> that says what the page is about, like a newspaper headline."),
    Rule("seo.h1_multiple", "seo", "notice", "More than one h1",
         "Keep one <h1> per page and use <h2>/<h3> for sections, so search engines and screen readers see the structure."),
    Rule("seo.heading_order", "seo", "notice", "Heading levels skip",
         "Do not jump levels (an h2 followed by an h4). Use headings for structure and CSS for size."),
    Rule("seo.canonical_missing", "seo", "notice", "No canonical URL",
         "Add <link rel=\"canonical\" href=\"https://your-site/page\"> so search engines know the one address of the page."),
    Rule("seo.canonical_problem", "seo", "warning", "Canonical URL looks wrong",
         "Use one canonical link per page, pointing to a working page on your own site (usually the page itself)."),
    Rule("seo.noindex", "seo", "warning", "Page tells search engines not to list it",
         "This page has noindex (meta robots or X-Robots-Tag). If it should appear in Google, remove noindex; if not, also take it out of the sitemap."),
    Rule("seo.hreflang", "seo", "warning", "Language alternates (hreflang) are broken",
         "Use valid codes (en, en-GB, x-default), absolute URLs, and include the page itself in its own hreflang list."),
    Rule("seo.img_alt", "seo", "notice", "Images without alt text",
         "Describe images in alt text: search engines read it to understand and rank images."),
    Rule("seo.open_graph", "seo", "notice", "Open Graph tags missing",
         "Add og:title, og:description and og:image so links to this page look good when shared on social media and in chat apps."),
    Rule("seo.twitter_card", "seo", "notice", "No Twitter/X card",
         "Add <meta name=\"twitter:card\" content=\"summary_large_image\"> (it reuses your Open Graph tags)."),
    Rule("seo.structured_data_missing", "seo", "notice", "No structured data on the home page",
         "Add JSON-LD (schema.org Organization or LocalBusiness, WebSite) so search engines can show rich results.", site=True),
    Rule("seo.structured_data_invalid", "seo", "warning", "Structured data cannot be read",
         "Fix the JSON-LD block: it must be valid JSON with @context \"https://schema.org\" and a @type. Test it in Google's Rich Results Test."),
    Rule("seo.sitemap_missing", "seo", "warning", "No sitemap.xml",
         "Publish /sitemap.xml listing your pages and add a 'Sitemap:' line to robots.txt; most site builders can generate it.", site=True),
    Rule("seo.sitemap_problem", "seo", "warning", "Sitemap lists pages that do not work",
         "List only working, final URLs (status 200, no redirects) in the sitemap; remove or fix the others.", site=True),
    Rule("seo.robots_missing", "seo", "notice", "No robots.txt",
         "Add /robots.txt (even a short one with 'User-agent: *' and a 'Sitemap:' line) so crawlers know the rules.", site=True),
    Rule("seo.robots_blocks_all", "seo", "critical", "robots.txt blocks the whole site",
         "robots.txt says 'Disallow: /' for every crawler, so search engines will not crawl the site. Remove that line unless the site is meant to be hidden.", site=True),
    Rule("seo.slow_page", "seo", "warning", "Slow server response",
         "The server took long to answer. Turn on page caching, use a CDN, or upgrade hosting; aim for under 0.8 s."),
    Rule("seo.huge_page", "seo", "warning", "Very large HTML",
         "The HTML alone is over 500 KB. Remove inlined data, huge menus or base64 images; search engines may stop reading."),

    Rule("a11y.img_alt", "accessibility", "error", "Images without alt attribute",
         "Add alt text describing each image (alt=\"\" for purely decorative ones) so screen reader users know what is there."),
    Rule("a11y.link_empty", "accessibility", "error", "Links with no text",
         "Every link needs text a screen reader can read: visible words, an image with alt, or aria-label on icon links."),
    Rule("a11y.button_empty", "accessibility", "error", "Buttons with no text",
         "Give icon buttons a name with aria-label=\"Close\" (or visually hidden text)."),
    Rule("a11y.input_label", "accessibility", "error", "Form fields without a label",
         "Connect a <label for=\"id\"> to each field (or wrap the field in the label). A placeholder is not a label."),
    Rule("a11y.lang", "accessibility", "error", "Page language missing or invalid",
         "Add the language to the html tag, like <html lang=\"en\">, so screen readers pronounce the text correctly."),
    Rule("a11y.contrast", "accessibility", "warning", "Low colour contrast",
         "Text needs a contrast ratio of at least 4.5:1 with its background (3:1 for large text). Darken the text or lighten the background."),
    Rule("a11y.duplicate_id", "accessibility", "warning", "Duplicate ids",
         "Each id must be unique on the page; labels, skip links and ARIA point to the wrong element otherwise."),
    Rule("a11y.skip_link", "accessibility", "notice", "No skip link",
         "Add a 'Skip to content' link as the first focusable element so keyboard users can jump past the menu."),
    Rule("a11y.tabindex", "accessibility", "warning", "Positive tabindex",
         "Remove tabindex values above 0: they break the natural keyboard order. Use 0 or -1, and fix the order in the HTML."),
    Rule("a11y.autoplay", "accessibility", "warning", "Media plays by itself",
         "Do not autoplay sound. If video must autoplay, add muted and controls so people can stop it."),
    Rule("a11y.iframe_title", "accessibility", "warning", "Frames without a title",
         "Add title=\"...\" to each iframe (maps, videos) so screen reader users know what it contains."),
    Rule("a11y.zoom_disabled", "accessibility", "warning", "Zoom is disabled",
         "Remove user-scalable=no and maximum-scale=1 from the viewport meta tag; people with low vision need to zoom."),

    Rule("links.broken_internal", "links", "error", "Broken links to your own pages",
         "Fix or remove links that lead to missing pages (404) or server errors, or redirect the old address to the right page."),
    Rule("links.broken_external", "links", "warning", "Broken links to other sites",
         "Update or remove links to other sites that no longer work."),
    Rule("links.broken_resource", "links", "error", "Missing images, scripts or styles",
         "Some files the page loads are missing. Re-upload them or fix their paths."),
    Rule("links.redirect_chain", "links", "warning", "Links go through redirect chains",
         "Point links straight at the final address: each extra redirect costs time and search ranking."),
    Rule("links.redirect", "links", "notice", "Links point to redirects",
         "Update these links to the address they redirect to."),

    Rule("sec.no_https", "security", "critical", "Not served over HTTPS",
         "Get a free certificate (Let's Encrypt, or your host's 'SSL' switch), serve every page over HTTPS and redirect http:// to https://."),
    Rule("sec.cert_invalid", "security", "critical", "TLS certificate is not trusted",
         "Browsers will warn visitors away. Renew or reissue the certificate for this exact domain, with the full chain.", site=True),
    Rule("sec.cert_expiring", "security", "error", "TLS certificate expires soon",
         "Renew the certificate now and turn on automatic renewal (certbot, your host's auto-SSL).", site=True),
    Rule("sec.hsts", "security", "warning", "No HSTS (or too short)",
         "Send Strict-Transport-Security: max-age=31536000; includeSubDomains so browsers always use HTTPS."),
    Rule("sec.csp", "security", "warning", "No Content-Security-Policy",
         "Add a Content-Security-Policy header listing where scripts may come from; it stops most injected-script attacks. Start with Content-Security-Policy-Report-Only to test."),
    Rule("sec.csp_weak", "security", "notice", "Content-Security-Policy allows unsafe scripts",
         "Remove 'unsafe-inline' and 'unsafe-eval' from script-src; use nonces or hashes for the inline scripts you need."),
    Rule("sec.nosniff", "security", "warning", "No X-Content-Type-Options",
         "Send X-Content-Type-Options: nosniff so browsers do not guess file types."),
    Rule("sec.framing", "security", "warning", "Page can be framed by other sites",
         "Send Content-Security-Policy: frame-ancestors 'self' (or X-Frame-Options: SAMEORIGIN) to stop clickjacking."),
    Rule("sec.referrer_policy", "security", "notice", "No Referrer-Policy",
         "Send Referrer-Policy: strict-origin-when-cross-origin so full URLs are not leaked to other sites."),
    Rule("sec.permissions_policy", "security", "notice", "No Permissions-Policy",
         "Send Permissions-Policy: camera=(), microphone=(), geolocation=() to switch off browser features you do not use."),
    Rule("sec.cookie_secure", "security", "warning", "Cookies without Secure",
         "Add the Secure flag to every cookie so it is only sent over HTTPS."),
    Rule("sec.cookie_httponly", "security", "warning", "Session cookies readable by scripts",
         "Add HttpOnly to session and login cookies so injected scripts cannot steal them."),
    Rule("sec.cookie_samesite", "security", "notice", "Cookies without SameSite",
         "Add SameSite=Lax (or Strict) to cookies to protect against cross-site request forgery."),
    Rule("sec.mixed_content", "security", "error", "HTTPS page loads http:// files",
         "Change these addresses to https:// (or relative paths); browsers block or warn about insecure files on secure pages."),
    Rule("sec.password_http", "security", "critical", "Password field on a page without HTTPS",
         "Passwords typed here travel unencrypted. Serve the site over HTTPS before anything else."),
    Rule("sec.server_banner", "security", "notice", "Server reveals its software version",
         "Hide version numbers in the Server and X-Powered-By headers; they tell attackers which exploits to try."),

    Rule("privacy.trackers", "privacy", "warning", "Tracking scripts on the page",
         "List these trackers in your privacy policy, and load them only after the visitor agrees (GDPR/ePrivacy). Remove the ones you do not use."),
    Rule("privacy.no_consent", "privacy", "warning", "Trackers without a consent banner",
         "Trackers load but no consent tool was found. Add a consent banner (Cookiebot, CookieYes, Klaro...) that blocks them until the visitor agrees."),
    Rule("privacy.tracking_cookies", "privacy", "error", "Tracking cookies set before consent",
         "The server sets tracking cookies on the first visit, before anyone could agree. Set them only after consent."),
    Rule("privacy.third_parties", "privacy", "notice", "Many third-party domains",
         "Every outside domain learns your visitors' IP addresses. Host fonts and scripts yourself where you can."),
    Rule("privacy.youtube", "privacy", "notice", "YouTube embeds set cookies",
         "Use youtube-nocookie.com in embed URLs, or show a click-to-load preview."),
    Rule("privacy.policy_missing", "privacy", "warning", "No privacy policy link",
         "Link a privacy policy from every page (usually the footer); it is required in most countries when you collect any data.", site=True),

    Rule("perf.render_blocking", "performance", "warning", "Scripts block the first paint",
         "Add defer (or async) to scripts in the <head>, or move them to the end of <body>, so the page shows before they load."),
    Rule("perf.img_dimensions", "performance", "notice", "Images without width and height",
         "Set width and height on images so the layout does not jump while they load (it hurts Core Web Vitals)."),
    Rule("perf.many_requests", "performance", "warning", "Too many files",
         "The page loads over 50 files. Combine scripts and styles, remove unused plugins, and lazy-load images below the fold."),
    Rule("perf.no_compression", "performance", "warning", "HTML not compressed",
         "Turn on gzip or Brotli compression on the server (often one switch in hosting or one line in the config); pages get 3-5 times smaller."),
    Rule("perf.no_caching", "performance", "notice", "Static files without caching",
         "Send Cache-Control: max-age=31536000 (with versioned file names) for images, scripts and styles so return visits are instant."),
    Rule("perf.page_weight", "performance", "warning", "Heavy page",
         "The page and its own files weigh over 2.5 MB. Compress images (WebP/AVIF), resize them to their display size and drop unused scripts."),
]

RULES: Dict[str, Rule] = {r.id: r for r in _ALL}


def rule(rule_id: str) -> Rule:
    return RULES[rule_id]
