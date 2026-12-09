"""Site Doctor's composition root: builds the doctor, its tools, its page and its watch thread, and serves them."""

from pathlib import Path

from app.db import AuditDb
from app.routes import add_routes
from app.service import Doctor
from app.settings import AuditSettings
from app.tools import all_tools
from app.watcher import Watcher
from kit import App, Config, HttpAgi, Jobs, ToolRegistry, serve

INSTRUCTIONS = ("Site Doctor audits websites: start_audit crawls a site and grades SEO, accessibility, links, security, "
                "privacy and performance; get_audit and list_issues explain what to fix; export_report writes a report "
                "to send to a developer; check_page verifies one page after a fix.")


def build(cfg: Config, agi=None, cert_check=None, watch: bool = False) -> App:
    jobs = Jobs(workers=2)
    settings = AuditSettings.from_config(cfg)
    extra = {"cert_check": cert_check} if cert_check else {}
    doctor = Doctor(AuditDb(cfg.data_path("site-doctor.db")), jobs, agi or HttpAgi(cfg.agi_url, cfg.key), settings,
                    cfg.out_dir, **extra)
    app = App(cfg, ToolRegistry(all_tools(doctor)), instructions=INSTRUCTIONS, jobs=jobs)
    app.doctor = doctor
    app.page(Path(__file__).resolve().parent / "ui", subtitle="Crawl a site, get a scored health report with plain-language fixes")
    add_routes(app, doctor)
    if watch:
        Watcher(doctor).start()
    return app


if __name__ == "__main__":
    serve(build(Config.from_env(), watch=True))
