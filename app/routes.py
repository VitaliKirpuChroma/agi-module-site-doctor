"""The page's JSON routes: audits, their issue groups, progress, compare, export and watches."""

from kit import HttpError, Request, Response

from .rules import CATEGORIES, LABELS, SEVERITIES


def add_routes(app, doctor) -> None:
    def body(req: Request) -> dict:
        data = req.json()
        if not isinstance(data, dict):
            raise HttpError(400, "send a JSON object")
        return data

    def audits(req: Request):
        rows, total = doctor.db.list(req.arg("site"), req.int_arg("limit", 50, 1, 200), req.int_arg("offset", 0, 0))
        return {"audits": rows, "total": total}

    def start(req: Request):
        data = body(req)
        audit_id, job = doctor.start(str(data.get("url") or ""), data.get("max_pages") or None)
        return {"audit_id": audit_id, "job_id": job.id}

    def one(req: Request):
        audit = doctor.find(req.params["id"])
        return doctor.summary(audit, top=0)

    def issues(req: Request):
        return {"groups": doctor.groups(req.params["id"])}

    def scorecard(req: Request):
        return Response(200, doctor.scorecard(req.params["id"]).encode("utf-8"), "image/svg+xml",
                        {"Cache-Control": "no-store"})

    def compare(req: Request):
        return doctor.compare(req.arg("old"), req.arg("new"))

    def export(req: Request):
        data = body(req) if req.body else {}
        formats = data.get("formats") or None
        return {"files": doctor.export(req.params["id"], formats, str(data.get("out_dir") or ""))}

    def check(req: Request):
        data = body(req)
        return doctor.check_page(str(data.get("url") or ""), bool(data.get("check_links", True)))

    def watches(req: Request):
        return {"watches": doctor.db.watches()}

    def watch(req: Request):
        data = body(req)
        return doctor.watch(str(data.get("url") or ""), data.get("every_days") or None, data.get("max_pages") or None)

    def unwatch(req: Request):
        data = body(req)
        if not doctor.unwatch(str(data.get("site") or "")):
            raise HttpError(404, "that site is not watched")
        return {"ok": True}

    def meta(req: Request):
        return {"categories": [{"id": c, "label": LABELS[c]} for c in CATEGORIES], "severities": list(SEVERITIES),
                "max_pages": doctor.settings.max_pages, "status": doctor.status()}

    app.route("GET", "api/meta", meta)
    app.route("GET", "api/audits", audits)
    app.route("POST", "api/audits", start)
    app.route("GET", "api/audits/{id}", one)
    app.route("GET", "api/audits/{id}/issues", issues)
    app.route("GET", "api/audits/{id}/scorecard.svg", scorecard)
    app.route("POST", "api/audits/{id}/export", export)
    app.route("GET", "api/compare", compare)
    app.route("POST", "api/check", check)
    app.route("GET", "api/watches", watches)
    app.route("POST", "api/watches", watch)
    app.route("POST", "api/watches/remove", unwatch)

