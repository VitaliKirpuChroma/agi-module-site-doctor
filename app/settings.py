"""The person's settings for audits, read once from the module's config."""

from dataclasses import dataclass


@dataclass
class AuditSettings:
    max_pages: int = 200
    max_depth: int = 6
    delay: float = 0.3
    timeout: float = 15.0
    check_external: bool = True
    max_external: int = 150
    cert_warn_days: int = 21
    score_drop: int = 5
    watch_days: float = 7.0
    user_agent: str = "SINNON-SiteDoctor/0.1.0"
    workers: int = 4

    @classmethod
    def from_config(cls, cfg) -> "AuditSettings":
        return cls(
            max_pages=max(1, min(5000, int(cfg.number("max_pages", 200)))),
            max_depth=max(0, min(50, int(cfg.number("max_depth", 6)))),
            delay=max(0.0, min(30.0, cfg.number("crawl_delay_ms", 300) / 1000)),
            timeout=max(2.0, min(120.0, cfg.number("timeout_s", 15))),
            check_external=cfg.flag("check_external", True),
            max_external=max(0, min(2000, int(cfg.number("max_external", 150)))),
            cert_warn_days=max(1, int(cfg.number("cert_warn_days", 21))),
            score_drop=max(1, int(cfg.number("score_drop", 5))),
            watch_days=max(0.01, cfg.number("watch_days", 7)),
            user_agent=f"SINNON-SiteDoctor/{cfg.version}",
        )
